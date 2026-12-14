"""Keep actual source-protocol closures, independently of task success.

Run with the frozen Harbor parser available on sys.path. Never execute commands.
"""
import collections
import json
import os
import sys
from pathlib import Path

BASE = Path('/home/SANDBOX_USER/skyrl-harbor-prep-20261128-cache/sft-terminal-20261201')
sys.path.insert(0, str(BASE/'protocol-native-v2'))
from native_terminus_parser import TerminusJSONPlainParser

PARSER = TerminusJSONPlainParser()
CONFIRM = 'Are you sure you want to mark the task as complete?'
SUBMIT = 'echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT'


def parse(text):
    if text.lstrip().startswith('<think>') and '</think>' in text:
        text = text.split('</think>', 1)[1].lstrip()
    return PARSER.parse_response(text)


def native_end(messages):
    if not messages or messages[-1]['role'] != 'assistant':
        return 'ends_on_feedback_without_final_submission'
    last = parse(messages[-1].get('content') or '')
    if last.error:
        return 'unparseable_final_response'
    if not last.is_task_complete:
        return 'no_final_completion_submission'
    if last.commands:
        return 'final_commands_without_recorded_feedback'
    # Harbor continues on parser errors *before* changing pending completion.
    # Confirmation can therefore survive one or more malformed replies.
    pending = False
    recorded_confirmation = False
    for i, message in enumerate(messages[:-1]):
        if message['role'] != 'assistant':
            continue
        parsed = parse(message.get('content') or '')
        observation = (messages[i+1].get('content') or '') if i+1 < len(messages) and messages[i+1]['role'] == 'user' else ''
        if parsed.error or observation.lstrip().startswith('Previous response had parsing errors:'):
            continue
        if parsed.is_task_complete:
            pending = True
            recorded_confirmation = recorded_confirmation or CONFIRM in observation
        else:
            pending = False
            recorded_confirmation = False
    if not pending or not recorded_confirmation:
        return 'completion_not_confirmed_by_protocol'
    return None


def source_end(row):
    raw = json.loads(row['raw_record_json'])
    if row['source'] != 'tmax':
        return native_end(raw['conversations'])
    messages = raw['messages']
    assistants = [i for i,m in enumerate(messages) if m['role'] == 'assistant']
    if not assistants:
        return 'no_assistant_response'
    idx = assistants[-1]
    calls = messages[idx].get('tool_calls') or []
    if len(calls) != 1:
        return 'no_final_submit_tool_call'
    call = calls[0]
    f = call.get('function') or {}
    args = f.get('arguments')
    try:
        args = json.loads(args) if isinstance(args,str) else args
    except ValueError:
        return 'unparseable_final_tool_arguments'
    if f.get('name') != 'bash' or not isinstance(args,dict) or (args.get('command') or '').strip() != SUBMIT:
        return 'no_final_submit_tool_call'
    tail = messages[idx+1:]
    if not tail or any(m['role'] != 'tool' for m in tail):
        return 'final_submission_without_recorded_feedback'
    # Match the actual call and response; do not trust metadata.has_task_complete.
    matching = []
    for m in tail:
        ids = m.get('tool_call_ids') or ([m['tool_call_id']] if m.get('tool_call_id') else [])
        if call.get('id') in ids:
            matching.append(m.get('content') or '')
    if not matching:
        return 'final_submission_without_matching_feedback'
    if not any('COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT' in t.splitlines() for t in matching):
        return 'final_submission_not_acknowledged'
    return None


def main():
    import pyarrow as pa
    import pyarrow.parquet as pq
    src = BASE/'five-class-clean-v1'
    out = BASE/'normal-ending-only-v1'
    out.mkdir(exist_ok=True)
    assert not (out/'summary.json').exists(), 'Existing completed output must not be overwritten.'
    summary = {'input_root':str(src),'output_root':str(out),
        'policy':'Exclude every trajectory without a complete recorded source-protocol ending. Normal termination is not a success label.',
        'sources':['NVIDIA easy/medium','Tmax only_success'],'RST_included':False,
        'no_task_success_or_verification_text_gate':True,'training_started':False,
        'terminal_commands_executed':False,'gpu_used':False,'splits':{},
        'protocol_reference':'https://github.com/laude-institute/harbor/blob/main/src/harbor/agents/terminus_2/terminus_2.py'}
    patch = {r['row_id']:r for r in pq.read_table(BASE/'zero-mask-audit-v1/six-record-mask-patch.parquet').to_pylist()}
    repaired_retained = set(); repaired_removed = {}
    all_sets = {}
    for split in ['train','validation']:
        removed = {}; source_counts = collections.Counter(); reason_counts = collections.Counter(); samples = collections.defaultdict(list)
        raw = pq.ParquetFile(src/(split+'.parquet'))
        raw_ids = []
        with pq.ParquetWriter(out/(split+'.parquet.partial'),raw.schema_arrow,compression='zstd') as writer, (out/(split+'.removed.jsonl')).open('w') as log:
            for batch in raw.iter_batches(batch_size=32):
                keep=[]
                for row in batch.to_pylist():
                    reason = source_end(row)
                    keep.append(reason is None)
                    if reason:
                        rid = row['row_id'];removed[rid] = reason;reason_counts[reason]+=1
                        item = {k:row[k] for k in ['row_id','source','category','task_id']}
                        item['reason']=reason;log.write(json.dumps(item)+'\n')
                        if rid in patch:repaired_removed[rid]={'split':split,'reason':reason}
                        if len(samples[reason])<2:
                            record=json.loads(row['raw_record_json']);messages=record.get('messages',record.get('conversations'))
                            item['tail']=[{'role':m['role'],'content':(m.get('content') or '')[-1800:],'tool_calls':m.get('tool_calls')} for m in messages[-3:]]
                            samples[reason].append(item)
                    else:
                        source_counts[row['source']]+=1;raw_ids.append(row['row_id'])
                writer.write_batch(batch.filter(pa.array(keep,type=pa.bool_())))
        os.replace(out/(split+'.parquet.partial'),out/(split+'.parquet'))
        converted=pq.ParquetFile(src/(split+'.converted.parquet'))
        ids=[];maximum=0;supervised=0;masked_final_eos=0
        with pq.ParquetWriter(out/(split+'.converted.parquet.partial'),converted.schema_arrow,compression='zstd') as writer:
            for batch in converted.iter_batches(batch_size=32):
                rids=batch.column(batch.schema.get_field_index('row_id')).to_pylist()
                selected=batch.filter(pa.array([r not in removed for r in rids],type=pa.bool_()))
                for row in selected.select(['row_id','messages_json','input_ids','loss_mask']).to_pylist():
                    assert native_end(json.loads(row['messages_json'])) is None, row['row_id']
                    ids.append(row['row_id']);n=len(row['input_ids']);ns=sum(row['loss_mask'])
                    assert n==len(row['loss_mask']) and n<=32768 and ns>0
                    maximum=max(maximum,n);supervised+=ns;masked_final_eos+=not bool(row['loss_mask'][-1])
                    if row['row_id'] in patch:
                        ref=patch[row['row_id']]
                        assert row['input_ids']==ref['input_ids'] and row['loss_mask']==ref['loss_mask']
                        repaired_retained.add(row['row_id'])
                writer.write_batch(selected)
        assert ids==raw_ids and len(ids)==len(set(ids))
        os.replace(out/(split+'.converted.parquet.partial'),out/(split+'.converted.parquet'))
        assert pq.ParquetFile(out/(split+'.parquet')).metadata.num_rows==len(ids)
        assert pq.ParquetFile(out/(split+'.converted.parquet')).metadata.num_rows==len(ids)
        all_sets[split]=set(ids)
        (out/(split+'.example-tails.json')).write_text(json.dumps(dict(samples),ensure_ascii=False,indent=2))
        summary['splits'][split]={'before':raw.metadata.num_rows,'removed_non_normal_endings':len(removed),'retained':len(ids),
            'by_source':dict(source_counts),'removal_reasons':dict(reason_counts),'maximum_tokens':maximum,'supervised_tokens':supervised,
            'masked_last_token_diagnostic_only':masked_final_eos}
        print(json.dumps({'split':split,**summary['splits'][split]}),flush=True)
    assert not all_sets['train']&all_sets['validation']
    assert repaired_retained|set(repaired_removed)==set(patch)
    summary['six_prior_mask_repairs']={'retained_unchanged':sorted(repaired_retained),'removed_by_new_explicit_ending_rule':repaired_removed}
    summary['verification']={'raw_and_converted_row_ids_order_counts_match':True,'all_retained_source_and_target_endings_checked':True,
        'all_lengths_at_most_32768':True,'all_supervised_token_counts_positive':True,'no_retained_messages_commands_tokens_or_masks_edited':True,
        'prior_group_and_benchmark_isolation_inherited_by_subset':True,'no_resampling_or_refill':True}
    for name in ['current-selection.json','active-candidate-sources.json']:
        (out/('prior-'+name)).write_bytes((BASE/name).read_bytes())
    active=json.loads((BASE/'active-candidate-sources.json').read_text());assert len(active['files'])==13
    active['selection_manifest']=str(out/'summary.json')
    manifest={'status':'normal_source_and_target_endings_required_training_not_started','selection_root':str(out),
        'summary':str(out/'summary.json'),'sources':summary['sources'],'RST_included':False,
        'train_raw':str(out/'train.parquet'),'validation_raw':str(out/'validation.parquet'),
        'train_converted':str(out/'train.converted.parquet'),'validation_converted':str(out/'validation.converted.parquet'),
        'train_rows':len(all_sets['train']),'validation_rows':len(all_sets['validation']),
        'prior_selection':str(src),'original_NVIDIA_outcomes_known':False,'all_trajectories_certified_successful':False,
        'all_retained_trajectories_have_recorded_normal_endings':True}
    for path,obj in [(out/'summary.json',summary),(BASE/'active-candidate-sources.json',active),(BASE/'current-selection.json',manifest)]:
        temporary=path.with_suffix('.json.partial');temporary.write_text(json.dumps(obj,ensure_ascii=False,indent=2));os.replace(temporary,path)
    print(json.dumps({'summary':summary,'current_selection':manifest,'active_sources':active},ensure_ascii=False))


if __name__=='__main__':
    main()
