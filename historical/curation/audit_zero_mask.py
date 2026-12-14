"""Reproduce and repair only the 40 audited zero-mask records, CPU only."""
from pathlib import Path
from collections import Counter
import hashlib,importlib.util,json
import pyarrow as pa
import pyarrow.parquet as pq
from transformers import AutoTokenizer
from native_protocol_core import convert_record,tokenize_and_mask

OUT=Path(__file__).resolve().parent


def main():
    diagnosis=json.loads((OUT/'diagnosis.json').read_text())
    tokenizer=AutoTokenizer.from_pretrained(str(OUT/'frozen/model'),local_files_only=True)
    tokenizer.chat_template=(OUT/'frozen/chat_template.jinja').read_text();tokenizer.model_max_length=10**9
    spec=importlib.util.spec_from_file_location('span_original',OUT/'frozen/upstream/seta_mask_original.py')
    scanner=importlib.util.module_from_spec(spec);spec.loader.exec_module(scanner)
    prompt=(OUT/'frozen/prompt.txt').read_text()
    decisions=[];patches=[];stats={split:Counter() for split in ['train','validation']}
    for record in diagnosis['records']:
        rid=record['row_id'];split=record['split'];case=json.loads((OUT/(rid+'.json')).read_text())
        source=case['original'];old=case['converted'];old_lineage=json.loads(old['lineage_json'])
        new=convert_record(source,prompt);ids,mask,spans=tokenize_and_mask(new,tokenizer,scanner)
        assert ids==old['input_ids'] and len(ids)<=32768
        assert new['messages']==json.loads(old['messages_json'])
        assert new['command_correspondence']==old_lineage['command_correspondence']
        assert sum(old['loss_mask'])==0
        restored=[]
        for i,(previous,current) in enumerate(zip(old_lineage['policies'],new['policies'])):
            if previous is None:assert current is None;continue
            if previous==current:continue
            assert 'recorded_source_format_error' in previous['reasons']
            assert previous['reasons']==['recorded_source_format_error'] and not previous['supervise']
            assert current['supervise'] and not current['reasons']
            assert previous['mask_fields']==current['mask_fields']
            observation=new['messages'][i+1]['content']
            assert observation.startswith('New Terminal Output:')
            assert 'invalid json' in observation.lower()
            restored.append({'target_message':i,'source_message':new['lineage'][i]['source_messages'][0]})
        assert bool(sum(mask))==bool(restored)
        raw=json.loads(source['raw_record_json']);messages=raw['conversations']
        if restored:
            outcome='confirmed_format_feedback_false_positive_fixed'
            patches.append({'row_id':rid,'split':split,'input_ids':ids,'loss_mask':mask,
              'messages_json':old['messages_json'],'lineage_json':json.dumps(dict(old_lineage,policies=new['policies']),ensure_ascii=False)})
        else:
            outcome='source_contains_only_unobserved_first_action'
            assert len(messages)==2 and [m['role'] for m in messages]==['user','assistant']
            assert new['policies'][1]['reasons']==['action_without_recorded_feedback']
            assert mask==old['loss_mask']
        stats[split][outcome]+=1;stats[split]['supervised_tokens_restored']+=sum(mask)
        decisions.append({'row_id':rid,'split':split,'source':record['source'],'category':record['category'],
          'task_id':record['task_id'],'outcome':outcome,'old_supervised_tokens':0,'new_supervised_tokens':sum(mask),
          'restored_turns':restored,'tokens_unchanged':True,'messages_and_commands_unchanged':True,
          'original_record_sha256':hashlib.sha256(source['raw_record_json'].encode()).hexdigest()})
    assert len(decisions)==40 and len(patches)==6
    schema=pa.schema([('row_id',pa.string()),('split',pa.string()),('input_ids',pa.list_(pa.int32())),
      ('loss_mask',pa.list_(pa.int8())),('messages_json',pa.large_string()),('lineage_json',pa.large_string())])
    patch=OUT/'six-record-mask-patch.parquet';pq.write_table(pa.Table.from_pylist(patches,schema=schema),patch,compression='zstd')
    assert pq.read_table(patch).num_rows==6
    report={'checked_records':40,'all_assertions_passed':True,'splits':{s:dict(c) for s,c in stats.items()},
      'records_deleted':0,'source_messages_changed':False,'token_ids_changed':False,'missing_feedback_fabricated':False,
      'terminal_commands_executed':False,'gpu_used':False,'training_started':False,
      'patch_path':str(patch),'patch_applied_to_frozen_v2':False,
      'remaining_zero_mask_records':34,
      'remaining_reason':'Only task and first assistant command batch are recorded; no command result, recovery, verification or submission exists in these records.',
      'scope':'Audited these 40 only. The fixed helper must be propagated when rebuilding final masks; frozen v2 remains immutable.',
      'decisions':decisions}
    (OUT/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='decisions'},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
