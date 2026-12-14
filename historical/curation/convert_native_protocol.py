"""Convert all isolated candidates, then gate on actual native endings and masks."""
from pathlib import Path
from collections import Counter
import gzip,hashlib,importlib.util,json,multiprocessing,os,time
import pyarrow as pa
import pyarrow.parquet as pq
from native_protocol_core import convert_record,tokenize_and_mask

OUT=Path(__file__).resolve().parent
TOKENIZER=None;SCANNER=None;PROMPT=None


def initialize():
    global TOKENIZER,SCANNER,PROMPT
    from transformers import AutoTokenizer
    TOKENIZER=AutoTokenizer.from_pretrained(str(OUT/'frozen/model'),local_files_only=True,use_fast=True)
    TOKENIZER.chat_template=(OUT/'frozen/chat_template.jinja').read_text();TOKENIZER.model_max_length=10**9
    spec=importlib.util.spec_from_file_location('mask_original',OUT/'frozen/upstream/seta_mask_original.py')
    SCANNER=importlib.util.module_from_spec(spec);spec.loader.exec_module(SCANNER)
    PROMPT=(OUT/'frozen/prompt.txt').read_text()


def one(item):
    row,previous=item
    base={k:row[k] for k in ['row_id','source','category','task_id']}
    try:
        c=convert_record(row,PROMPT)
        issues=list(c['issues']);prior_hard=[e for e in previous['hard'] if e['reason'] not in ['terminal_commands_without_recorded_feedback','estimated_target_over_32768']]
        prior_review=previous['pending']
        ids,mask,spans=tokenize_and_mask(c,TOKENIZER,SCANNER)
        if len(ids)>32768:issues.append('native_full_trajectory_over_32768')
        if not sum(mask):issues.append('no_supervised_tokens')
        last_eos=bool(spans and ids[spans[-1]['end_token_index']]==TOKENIZER.eos_token_id)
        final_supervised=bool(spans and mask[spans[-1]['end_token_index']])
        if c['clean_ending'] and not final_supervised:issues.append('completion_target_masked')
        if prior_hard or 'native_full_trajectory_over_32768' in issues:status='exclude'
        elif not c['clean_ending']:status='review' if c['native_completion_confirmed'] else 'unfinished'
        elif issues or prior_review:status='review'
        else:status='ready'
        annotation=dict(base,status=status,issues=issues,prior_hard=prior_hard,prior_review=prior_review,
          old_status=previous['status'],old_missing_tail=any(e['reason']=='terminal_commands_without_recorded_feedback' for e in previous['hard']),
          upstream_success=previous.get('upstream_success'),upstream_success_basis=previous.get('upstream_success_basis'),
          tokens=len(ids),supervised_tokens=sum(mask),masked_assistant_messages=sum(not p['supervise'] for p in c['policies'] if p),
          field_masks=sum(len(p['mask_fields']) for p in c['policies'] if p),clean_ending=c['clean_ending'],native_completion_confirmed=c['native_completion_confirmed'],
          positive_verification=c['positive_verification'],last_assistant_eos=last_eos,final_eos_supervised=final_supervised,
          max_assistant_tokens=max((s['generated_tokens'] for s in spans),default=0),
          source_record_sha256=hashlib.sha256(row['raw_record_json'].encode()).hexdigest(),
          control_expansions=c['control_expansions'])
        lineage={k:c[k] for k in ['lineage','policies','verification','command_correspondence','source_feedback_messages_preserved','notes']}
        record=dict(base,repo=row['repo'],revision=row['revision'],source_file=row['source_file'],source_row=row['source_row'],
          messages_json=json.dumps(c['messages'],ensure_ascii=False),lineage_json=json.dumps(lineage,ensure_ascii=False),
          input_ids=ids,loss_mask=mask)
        return annotation,record
    except Exception as exc:
        return dict(base,status='conversion_error',issues=[repr(exc)[:500]],old_status=previous['status'],
          old_missing_tail=any(e['reason']=='terminal_commands_without_recorded_feedback' for e in previous['hard']),
          source_record_sha256=hashlib.sha256(row['raw_record_json'].encode()).hexdigest()),None


def main():
    assert not (OUT/'conversion-summary.json').exists()
    schema=pa.schema([('row_id',pa.string()),('source',pa.string()),('category',pa.string()),('task_id',pa.string()),
      ('repo',pa.string()),('revision',pa.string()),('source_file',pa.string()),('source_row',pa.int64()),
      ('messages_json',pa.large_string()),('lineage_json',pa.large_string()),('input_ids',pa.list_(pa.int32())),('loss_mask',pa.list_(pa.int8()))])
    started=time.time();summary={'protocol':'native-terminus-json-v1','splits':{},'truncation_used':False,'source_tasks_executed':False,'gpu_used':False,
      'ready_meaning':'Native protocol, structural/mask/length/clean-ending checks pass and explicit positive verification is recorded. Not independent full task verifier replay.',
      'all_raw_sources_unchanged':True,'old_six_tool_length_estimate_used':False}
    with multiprocessing.get_context('spawn').Pool(4,initializer=initialize) as pool:
        for split in ['train','validation']:
            counts=Counter();issues=Counter();sources=Counter();old_tail=Counter();lengths=[];supervised=0;masked=0;fields=0;max_step=0
            with gzip.open(OUT.parent/'validation-hard-v1'/(split+'-annotations.jsonl.gz'),'rt') as f:prior={a['row_id']:a for a in map(json.loads,f)}
            pf=pq.ParquetFile(OUT.parent/'validation-hard-v1'/(split+'-isolated.parquet'))
            writers={s:pq.ParquetWriter(OUT/(split+'.'+s+'.parquet'),schema,compression='zstd') for s in ['ready','review','unfinished','exclude']}
            with gzip.open(OUT/(split+'.annotations.jsonl.gz'),'wt',encoding='utf-8') as f:
                for batch in pf.iter_batches(batch_size=32):
                    rows=batch.to_pylist();results=pool.map(one,[(r,prior[r['row_id']]) for r in rows],chunksize=2)
                    grouped={s:[] for s in writers}
                    for annotation,record in results:
                        status=annotation['status'];counts[status]+=1;sources[annotation['source']+'/'+status]+=1
                        issues.update(annotation.get('issues',[]));old_tail[status]+=bool(annotation['old_missing_tail'])
                        if status=='ready':
                            supervised+=annotation['supervised_tokens'];lengths.append(annotation['tokens']);masked+=annotation['masked_assistant_messages'];fields+=annotation['field_masks'];max_step=max(max_step,annotation['max_assistant_tokens'])
                        f.write(json.dumps(annotation,ensure_ascii=False)+'\n')
                        if record:grouped[status].append(record)
                    for status,items in grouped.items():
                        if items:writers[status].write_table(pa.Table.from_pylist(items,schema=schema))
                    if sum(counts.values())%1024==0:print(json.dumps({'split':split,'processed':sum(counts.values()),'counts':dict(counts)}),flush=True)
            for w in writers.values():w.close()
            lengths.sort();summary['splits'][split]={'input':pf.metadata.num_rows,'counts':dict(counts),'issues_multilabel':dict(issues),
              'source_status':dict(sources),'old_missing_tail_status':dict(old_tail),'ready_total_tokens':sum(lengths),
              'ready_supervised_tokens':supervised,'ready_masked_assistant_messages':masked,'ready_masked_fields':fields,
              'ready_max_assistant_tokens':max_step,'ready_length':{'median':lengths[len(lengths)//2] if lengths else None,
                'p95':lengths[min(len(lengths)-1,int(.95*len(lengths)))] if lengths else None,'max':max(lengths) if lengths else None}}
            assert sum(counts.values())==pf.metadata.num_rows
    summary['seconds']=time.time()-started;(OUT/'conversion-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
