"""Clean only the frozen sample using official ngrams and datasketch MinHash."""
from collections import Counter,defaultdict
import hashlib
import importlib.metadata
import json
from pathlib import Path
import time
import unicodedata

from datasketch import MinHash,MinHashLSH
import pyarrow as pa
import pyarrow.parquet as pq
from official_tmax_ngram import tokenize,iter_ngrams
from native_terminus_parser import TerminusJSONPlainParser

OUT=Path(__file__).resolve().parent
NEAR_THRESHOLD=.95
NATIVE_PARSER=TerminusJSONPlainParser()


def normalized(text):
    return ' '.join(unicodedata.normalize('NFKC',text).split())


def canonical_trace(raw):
    row=json.loads(raw)
    messages=row.get('conversations') or row.get('messages') or []
    # Random call IDs identify runs, not different action/observation content.
    clean=[];commands=[];parse_errors=0
    for message in messages:
        clean.append({'role':message.get('role'),'content':message.get('content'),
          'reasoning_content':message.get('reasoning_content'),
          'tool_functions':[call.get('function') for call in (message.get('tool_calls') or [])]})
        if message.get('role')=='assistant':
            if 'conversations' in row:
                parsed=NATIVE_PARSER.parse_response(message.get('content') or '')
                parse_errors+=bool(parsed.error)
                commands.extend(c.keystrokes for c in parsed.commands)
            else:
                for call in message.get('tool_calls') or []:
                    function=call.get('function') or {};arguments=function.get('arguments') or {}
                    if isinstance(arguments,str):
                        try:arguments=json.loads(arguments)
                        except ValueError:parse_errors+=1;continue
                    command=arguments.get('command')
                    if isinstance(command,str):commands.append(command)
    digest=hashlib.sha256(json.dumps(clean,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return digest,'\n'.join(commands),parse_errors


def counts(rows):
    return dict(Counter(r['source'] for r in rows))


def main():
    started=time.time()
    prep=json.loads((OUT/'preparation.json').read_text())
    assert prep['dependency_returncode']==0
    assert prep['tb2_instructions']==89 and prep['other_instructions']==132
    assert not (OUT/'cleaning-summary.json').exists(),'Keep completed cleaning immutable'
    sampled=OUT/'sampled.parquet'
    assert pq.ParquetFile(sampled).metadata.num_rows==20000
    records=[]
    for batch in pq.ParquetFile(sampled).iter_batches(batch_size=32):
        for row in batch.to_pylist():
            row['trace_sha256'],row['action_text'],row['action_parse_errors']=canonical_trace(row.pop('raw_record_json'))
            row['normalized_prompt_sha256']=hashlib.sha256(normalized(row['instruction']).encode()).hexdigest()
            records.append(row)
    assert len({r['row_id'] for r in records})==20000
    records.sort(key=lambda r:r['retention_rank'])
    row_by_id={r['row_id']:r for r in records}
    removed={};trace_seen={};prompt_seen={};task_seen={};task_conflicts=[];exact=[]
    for row in records:
        rid=row['row_id'];prompt=row['normalized_prompt_sha256']
        task_key=(row['repo'],row['source'],row['category'],row['task_id'])
        if row['trace_sha256'] in trace_seen:
            removed[rid]={'reason':'exact_trajectory_duplicate','keeper':trace_seen[row['trace_sha256']]};continue
        if task_key in task_seen and row_by_id[task_seen[task_key]]['normalized_prompt_sha256']!=prompt:
            old=row_by_id[task_seen[task_key]]
            task_conflicts.append({'row_id':rid,'other':old['row_id'],'note':'same scoped task ID but different prompt; not automatically removed'})
        trace_seen[row['trace_sha256']]=rid;prompt_seen.setdefault(prompt,rid);task_seen.setdefault(task_key,rid)
        exact.append(row)
    print(json.dumps({'event':'exact_dedup','remaining':len(exact),'by_source':counts(exact)}),flush=True)

    lsh=MinHashLSH(threshold=.9,num_perm=128)
    sets={};near=[];near_pairs=[];candidate_pairs=0
    for index,row in enumerate(exact):
        rid=row['row_id'];tokens=tokenize(row['instruction'])
        prompt_shingles={' '.join(t) for t in iter_ngrams(tokens,5)}
        action_shingles={' '.join(t) for t in iter_ngrams(tokenize(row['action_text']),5)}
        if len(action_shingles)<5 or row['action_parse_errors']:near.append(row);continue
        shingles={'P:'+s for s in prompt_shingles}|{'A:'+s for s in action_shingles}
        sketch=MinHash(num_perm=128,seed=42)
        sketch.update_batch([s.encode() for s in sorted(shingles)])
        duplicate=None
        for other in sorted(lsh.query(sketch),key=lambda x:row_by_id[x]['retention_rank']):
            candidate_pairs+=1;right=sets[other]
            right_actions,right_prompt=right['actions'],right['prompt']
            if min(len(action_shingles),len(right_actions))/max(len(action_shingles),len(right_actions))<NEAR_THRESHOLD:continue
            action_similarity=len(action_shingles & right_actions)/len(action_shingles | right_actions)
            prompt_similarity=len(prompt_shingles & right_prompt)/max(1,len(prompt_shingles | right_prompt))
            if action_similarity>=NEAR_THRESHOLD and prompt_similarity>=NEAR_THRESHOLD:
                similarity=len(shingles & right['combined'])/len(shingles | right['combined'])
                duplicate=(other,similarity,action_similarity,prompt_similarity);break
        if duplicate:
            other,similarity,action_similarity,prompt_similarity=duplicate
            removed[rid]={'reason':'near_duplicate_task_and_actions','keeper':other,'jaccard':similarity,
                          'action_jaccard':action_similarity,'prompt_jaccard':prompt_similarity}
            near_pairs.append(dict(row_id=rid,**removed[rid]))
        else:
            lsh.insert(rid,sketch);sets[rid]={'combined':shingles,'actions':action_shingles,'prompt':prompt_shingles};near.append(row)
        if index%2000==0:print(json.dumps({'event':'near_dedup','processed':index,'retained':len(near)}),flush=True)
    def keeper(rid):
        while rid in removed:rid=removed[rid]['keeper']
        return rid

    benchmarks=json.loads((OUT/'eval-instructions.json').read_text())
    gram_index=defaultdict(set)
    for bindex,benchmark in enumerate(benchmarks):
        for gram in iter_ngrams(tokenize(benchmark['instruction']),13):gram_index[gram].add(bindex)
    contamination=[];contaminated_groups=defaultdict(list)
    for row in records:
        hits=defaultdict(list)
        for gram in iter_ngrams(tokenize(row['instruction']),13):
            if gram in gram_index:
                for bindex in gram_index[gram]:
                    if len(hits[bindex])<3:hits[bindex].append(' '.join(gram))
        if hits:
            record={'row_id':row['row_id'],'source':row['source'],'category':row['category'],
                    'task_id':row['task_id'],'matches':[{'task_id':benchmarks[b]['task_id'],
                    'manifest':benchmarks[b]['manifest'],'matching_13grams':grams} for b,grams in hits.items()]}
            contamination.append(record);contaminated_groups[keeper(row['row_id'])].append(row['row_id'])
    retained=[r for r in near if r['row_id'] not in contaminated_groups]
    kept_ids={r['row_id'] for r in retained}
    near_review=sorted(near_pairs,key=lambda p:p['jaccard'])[:20]+sorted(near_pairs,key=lambda p:-p['jaccard'])[:10]
    for pair in near_review:
        a,b=row_by_id[pair['row_id']],row_by_id[pair['keeper']]
        pair.update(left_source=a['source'],right_source=b['source'],left_task=a['task_id'],right_task=b['task_id'],
                    left_instruction=a['instruction'],right_instruction=b['instruction'],left_actions=a['action_text'],right_actions=b['action_text'])
    (OUT/'near-duplicate-review.json').write_text(json.dumps(near_review,ensure_ascii=False,indent=2))
    (OUT/'duplicate-removals.json').write_text(json.dumps(removed,indent=2))
    (OUT/'contamination-matches.json').write_text(json.dumps(contamination,ensure_ascii=False,indent=2))
    (OUT/'task-id-prompt-conflicts.json').write_text(json.dumps(task_conflicts,indent=2))
    (OUT/'retained-row-ids.json').write_text(json.dumps(sorted(kept_ids),indent=2))
    # Preserve source records, rather than converting or splitting trajectories.
    pf=pq.ParquetFile(sampled)
    with pq.ParquetWriter(OUT/'cleaned.parquet',pf.schema_arrow,compression='zstd') as writer:
        for batch in pf.iter_batches(batch_size=64):
            mask=[rid in kept_ids for rid in batch.column(batch.schema.get_field_index('row_id')).to_pylist()]
            chosen=batch.filter(pa.array(mask))
            if chosen.num_rows:writer.write_table(pa.Table.from_batches([chosen]))
    assert pq.ParquetFile(OUT/'cleaned.parquet').metadata.num_rows==len(retained)
    summary={'sampled':{'rows':len(records),'by_source':counts(records)},
      'after_exact_dedup':{'rows':len(exact),'by_source':counts(exact)},
      'after_near_dedup':{'rows':len(near),'by_source':counts(near)},
      'after_contamination_quarantine':{'rows':len(retained),'by_source':counts(retained)},
      'category_counts':{phase:dict(Counter(r['source']+'/'+r['category'] for r in values))
                         for phase,values in [('sampled',records),('exact',exact),('near',near),('cleaned',retained)]},
      'duplicate_removal_reasons':dict(Counter(x['reason'] for x in removed.values())),
      'contamination_flagged_original_rows':len(contamination),'contamination_quarantined_representatives':len(near)-len(retained),
      'benchmark_instructions':len(benchmarks),'benchmarks':dict(Counter(x['manifest'] for x in benchmarks)),
      'same_id_different_prompt_conflicts':len(task_conflicts),'seed':42,'resampled':False,
      'sampled_distinct_prompt_groups':len({r['normalized_prompt_sha256'] for r in records}),
      'cleaned_distinct_task_ids_by_source':{s:len({(r['category'],r['task_id']) for r in retained if r['source']==s}) for s in ['easy','medium','tmax']},
      'near_dedup':{'library':'datasketch','version':importlib.metadata.version('datasketch'),'lsh_threshold':.9,
                    'verified_jaccard_threshold':NEAR_THRESHOLD,'word_ngram':5,'num_perm':128,'candidate_pairs_checked':candidate_pairs,
                    'selection':'Both task instruction AND action-sequence shingles must meet threshold; same task alone is not removed; random representative'},
      'contamination_rule':'Official Tmax tokenizer + any exact 13-word-gram match, quarantined across duplicate groups',
      'quality_filter_applied':False,'protocol_conversion_applied':False,'semantic_paraphrase_detection_exhaustive':False,
      'seconds':time.time()-started,'cleaned_file':str(OUT/'cleaned.parquet')}
    (OUT/'cleaning-summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
