"""Recompute summaries from all 600 published scored/annotated records."""
import argparse,json
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def summarize(records):
    groups=defaultdict(list)
    for row in records:groups[(row['model'],row['round'])].append(row)
    result={}
    for model in ('Base','SFT78','DPO57'):
        rounds=[]
        for rnd in (1,2):
            rs=groups[(model,rnd)]
            if len(rs)!=100 or len({r['task'] for r in rs})!=100:raise ValueError('Incomplete or duplicate task round')
            rounds.append({'round':rnd,'tasks':len(rs),'mean_score':sum(r['score'] or 0.0 for r in rs)/len(rs),
                'full':sum(r['score']==1 for r in rs),'partial':sum(r['score'] is not None and 0<r['score']<1 for r in rs),
                'zero_scored':sum(r['score']==0 for r in rs),'unscored':sum(r['score'] is None for r in rs),
                'normal':sum(r['normal'] for r in rs),
                'context_limit':sum(r['exception']=='ContextLengthExceededError' for r in rs),
                'timeout':sum(r['exception']=='AgentTimeoutError' for r in rs),
                'timeout_full':sum(r['exception']=='AgentTimeoutError' and r['score']==1 for r in rs),
                'mechanical':sum(r['M'] for r in rs),'cross_exact':sum(r['X'] for r in rs),
                'cross_variant_additional':sum(r['V'] for r in rs),'cross_any':sum(bool(r['X'] or r['V']) for r in rs),
                'json_parse_failure':sum(r['J']>0 for r in rs),'syntax_feedback':sum(r['P'] for r in rs),
                'oversize_feedback':sum(r['L'] for r in rs)})
        result[model]={'rounds':rounds,'mean':{k:sum(r[k] for r in rounds)/2 for k in rounds[0] if k!='round'}}
    return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--json',action='store_true');ap.add_argument('--output',type=Path);a=ap.parse_args()
    records=json.loads((ROOT/'results/tblite/records.json').read_text(encoding='utf-8'))['records'];result=summarize(records)
    if a.output:a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if a.json:print(json.dumps(result,ensure_ascii=False,indent=2));return
    print('| Model | Score R1/R2 | Mean | Full R1/R2 | Mechanical | Cross exact | Cross all |')
    print('|---|---|---:|---|---:|---:|---:|')
    for model,x in result.items():
        r1,r2=x['rounds'];m=x['mean']
        print(f"| {model} | {r1['mean_score']:.6f}/{r2['mean_score']:.6f} | {m['mean_score']:.6f} | {r1['full']}/{r2['full']} | {m['mechanical']:g} | {m['cross_exact']:g} | {m['cross_any']:g} |")

if __name__=='__main__':main()
