"""Narrow audit of record structure and already verified full token lengths.

Reuse the frozen conversion and its whole-corpus acceptance. No new tokenizer,
quality filter, duplicate detection, source task execution or ending gate.
"""
from collections import Counter
from pathlib import Path
import gzip,hashlib,json,time
import pyarrow.compute as pc
import pyarrow.parquet as pq

OUT=Path(__file__).resolve().parent
BASE=OUT.parent
NATIVE=BASE/'protocol-native-v2'


def structure_errors(row):
    try:raw=json.loads(row['raw_record_json'])
    except (TypeError,ValueError):return ['invalid_record_json']
    if not isinstance(raw,dict):return ['record_not_object']
    key='messages' if row['source']=='tmax' else 'conversations'
    messages=raw.get(key)
    if not isinstance(messages,list) or not messages:return ['missing_message_list']
    errors=[]
    if not isinstance(row.get('instruction'),str) or not row['instruction'].strip():errors.append('missing_task_instruction')
    assistants=0
    for i,message in enumerate(messages):
        if not isinstance(message,dict):errors.append(f'message_not_object:{i}');continue
        if message.get('role') not in ['system','user','assistant','tool']:errors.append(f'invalid_role:{i}')
        assistants+=message.get('role')=='assistant'
        if message.get('content') is not None and not isinstance(message['content'],str):errors.append(f'nontext_content:{i}')
        calls=message.get('tool_calls')
        if calls is not None and (not isinstance(calls,list) or any(not isinstance(c,dict) for c in calls)):errors.append(f'broken_tool_call_container:{i}')
    if not assistants:errors.append('no_assistant_message')
    return errors


def rows(path,columns=None):
    for batch in pq.ParquetFile(path).iter_batches(batch_size=32,columns=columns):yield from batch.to_pylist()


def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def main():
    started=time.time()
    # Regression: a recorded bad model response is not a broken source record.
    fixture={'source':'easy','instruction':'Task','raw_record_json':json.dumps({'conversations':[
      {'role':'assistant','content':'{invalid JSON'},
      {'role':'user','content':'Previous response had parsing errors'}]})}
    assert structure_errors(fixture)==[]
    assert structure_errors(dict(fixture,raw_record_json='{broken'))==['invalid_record_json']
    assert structure_errors(dict(fixture,raw_record_json='{"conversations":[]}'))==['missing_message_list']
    accepted=json.loads((NATIVE/'acceptance.json').read_text());assert accepted['all_checks_passed']
    manifest=json.loads((NATIVE/'protocol-manifest.json').read_text())
    for name,digest in manifest['files_sha256'].items():assert sha(NATIVE/'frozen'/name)==digest,name
    assert not (OUT/'summary.json').exists(),'Keep completed audit immutable'
    report={'scope':'Only raw record/message structure and actual full converted token length',
      'token_limit':32768,'length_basis':'Actual input_ids length, checked against accepted full-corpus conversion',
      'protocol_manifest_sha256':sha(NATIVE/'protocol-manifest.json'),
      'prior_full_acceptance_sha256':sha(NATIVE/'acceptance.json'),
      'prior_dedup_and_benchmark_isolation_reused':True,'resampled':False,
      'verification_or_completion_quality_gates_used':False,'source_tasks_executed':False,'gpu_used':False,'splits':{}}
    for split in ['train','validation']:
        with gzip.open(NATIVE/(split+'.annotations.jsonl.gz'),'rt') as f:annotations={a['row_id']:a for a in map(json.loads,f)}
        lengths={}
        for status in ['ready','review','unfinished','exclude']:
            for batch in pq.ParquetFile(NATIVE/(split+'.'+status+'.parquet')).iter_batches(batch_size=32,columns=['row_id','input_ids','loss_mask']):
                actual=pc.list_value_length(batch.column('input_ids')).to_pylist()
                masks=pc.list_value_length(batch.column('loss_mask')).to_pylist()
                for rid,n,m in zip(batch.column('row_id').to_pylist(),actual,masks):
                    assert rid not in lengths and n==m==annotations[rid]['tokens']
                    lengths[rid]=n
        assert len(lengths)==len(annotations)
        counts=Counter();by_source={};reasons=Counter();excluded=[];flagged_action_records=0
        with (OUT/(split+'.structure-length.jsonl')).open('w') as index:
            for row in rows(BASE/'validation-hard-v1'/(split+'-isolated.parquet')):
                rid=row['row_id'];a=annotations[rid]
                assert hashlib.sha256(row['raw_record_json'].encode()).hexdigest()==a['source_record_sha256']
                errors=structure_errors(row);n=lengths[rid];over=n>32768
                reasons.update(errors)
                passes=not errors and not over
                counts['input']+=1;counts['structure_damaged']+=bool(errors);counts['over_32768']+=over
                counts['passed_these_two_checks']+=passes
                source=by_source.setdefault(row['source'],Counter());source['input']+=1
                source['structure_damaged']+=bool(errors);source['over_32768']+=over;source['passed_these_two_checks']+=passes
                record={'row_id':rid,'source':row['source'],'category':row['category'],'task_id':row['task_id'],
                  'tokens':n,'structure_errors':errors,'over_32768':over,'passes_structure_and_length':passes}
                index.write(json.dumps(record)+'\n')
                if not passes:excluded.append(record)
                flagged_action_records+=any(e['reason'] in ['cut_or_unparseable_final_action','invalid_bash_call_schema'] for e in a['prior_hard'])
        assert counts['input']==len(annotations)
        report['splits'][split]={'counts':dict(counts),'by_source':{k:dict(v) for k,v in by_source.items()},
          'structure_error_reasons':dict(reasons),'max_full_tokens':max(lengths.values()),
          'prior_action_parse_flags_not_treated_as_record_damage':flagged_action_records,
          'failed_records':excluded,'source_input':str(BASE/'validation-hard-v1'/(split+'-isolated.parquet')),
          'index':str(OUT/(split+'.structure-length.jsonl')),'index_sha256':sha(OUT/(split+'.structure-length.jsonl'))}
        print(json.dumps({'split':split,'counts':dict(counts)}),flush=True)
    report.update(completed=True,seconds=time.time()-started,
      meaning='Passing these two checks is not approval of safety, recovery behavior or task completion. All prior semantic flags remain available and no training has started.')
    (OUT/'summary.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({'completed':True,'seconds':report['seconds']}),flush=True)


if __name__=='__main__':main()
