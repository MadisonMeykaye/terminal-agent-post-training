"""Paired task outcome comparison; infrastructure errors remain separate."""
import argparse,csv,hashlib,json
from collections import Counter
from pathlib import Path
def collect(directory):
    rows={}
    for p in (directory/'jobs').glob('*/*/result.json'):
        r=json.loads(p.read_text());tid=r['task_name'];assert tid not in rows
        exception=(r.get('exception_info') or {}).get('exception_type')
        reward=((r.get('verifier_result') or {}).get('rewards') or {}).get('reward')
        if exception in ['ContextLengthExceededError','AgentTimeoutError']:reward=0
        rows[tid]={'reward':reward,'exception':exception,'path':str(p)}
    return rows
def adjudicate_baseline(directory,rows):
    evidence=directory/'statistics.adjudicated.json';record=json.loads(evidence.read_text())
    ruling=record['terminal_failure_adjudication'];tid=ruling['task'];r=rows[tid]
    assert tid=='scan-linux-persistence-artifacts' and ruling['classification']=='model_operation_failure'
    raw=json.loads(Path(r['path']).read_text());error=raw['exception_info']
    assert error['exception_type']=='RuntimeError' and 'no server running on /tmp/tmux-0/default' in error['exception_message']
    r.update(reward=0,exception='ModelOperationFailure',original_exception='RuntimeError',adjudication=ruling,
        raw_result_sha256=hashlib.sha256(Path(r['path']).read_bytes()).hexdigest(),adjudication_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest())
    assert len(rows)==record['task_count']==100 and sum(x['reward']==1 for x in rows.values())==record['confirmed_strict_passes']==7
    return {'task':tid,'ruling':ruling,'raw_result_sha256':r['raw_result_sha256'],'evidence_sha256':r['adjudication_sha256']}
def stats(rows):return {'tasks':len(rows),'pass1':sum(r['reward']==1 for r in rows.values())/len(rows),'mean_reward':sum(r['reward'] for r in rows.values())/len(rows),'context_exceeded':sum(r['exception']=='ContextLengthExceededError' for r in rows.values()),'agent_timeouts':sum(r['exception']=='AgentTimeoutError' for r in rows.values()),'adjudicated_model_operation_failures':sum(r['exception']=='ModelOperationFailure' for r in rows.values())}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('directory',type=Path);ap.add_argument('--baseline-check',action='store_true');ap.add_argument('--baseline',type=Path,default=Path('/root/autodl-tmp/skyrl-harbor-repro/reports/sft-step110-tblite-20261203/best78'));a=ap.parse_args()
    base=collect(a.baseline);ruling=adjudicate_baseline(a.baseline,base)
    if a.baseline_check:
        result={'baseline':stats(base),'adjudication':ruling,'raw_results_unchanged':True}
        (a.directory/'baseline-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));return
    expected=set(json.loads((a.directory/'plan.json').read_text())['task_ids']);new=collect(a.directory)
    assert set(base)==set(new)==expected and len(expected)==100,'Require complete paired100 evaluation'
    allowed={None,'ContextLengthExceededError','AgentTimeoutError','ModelOperationFailure'}
    assert all(r['exception'] in allowed and isinstance(r['reward'],(int,float)) and not isinstance(r['reward'],bool) and 0<=r['reward']<=1 for r in [*base.values(),*new.values()]),'Resolve infrastructure failures before comparison'
    result={'baseline':stats(base),'dpo':stats(new),'baseline_adjudication':ruling,'newly_solved':sorted(t for t in expected if base[t]['reward']!=1 and new[t]['reward']==1),'regressed':sorted(t for t in expected if base[t]['reward']==1 and new[t]['reward']!=1)}
    (a.directory/'step78-comparison.json').write_text(json.dumps(result,indent=2)+'\n')
    with (a.directory/'step78-comparison.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['task','step78_reward','dpo_reward','step78_exception','dpo_exception'])
        for t in sorted(expected):w.writerow([t,base[t]['reward'],new[t]['reward'],base[t]['exception'],new[t]['exception']])
    print(json.dumps(result))
if __name__=='__main__':main()
