"""Verify results, data splits, length decisions and frozen release hashes."""
import hashlib,json,re
from pathlib import Path
from summarize_results import summarize
ROOT=Path(__file__).resolve().parents[1]

def validate():
    raw=json.loads((ROOT/'results/tblite/records.json').read_text(encoding='utf-8'))
    assert len(raw['records'])==600
    summary=summarize(raw['records'])
    for model,x in summary.items():
        assert abs(x['mean']['mean_score']-raw['score_means'][model]['two_round_mean'])<1e-12
    tasks=[{r['task'] for r in raw['records'] if r['model']==m and r['round']==n} for m in summary for n in (1,2)]
    assert all(t==tasks[0] for t in tasks)
    for r in raw['records']:
        assert r['score'] is None or 0<=r['score']<=1
        assert not(r['X'] and r['V']), 'V is additional to X in this published metric'
        assert re.fullmatch('[a-f0-9]{64}',r['sha256'])
    split=json.loads((ROOT/'data/manifests/preference-split.json').read_text())['split']
    assert split['train_pairs']==1822 and split['val_pairs']==202
    assert not set(split['train_pair_ids'])&set(split['val_pair_ids'])
    assert split['task_overlap']==split['source_overlap']==split['prompt_overlap']==0
    selection=json.loads((ROOT/'data/manifests/preference-length-selection.json').read_text())
    assert selection['retained_pairs']==1804 and len(selection['excluded'])==18
    assert selection['max_pair_tokens']==22000
    assert summary['SFT78']['rounds'][1]['timeout_full']==1
    manifest=ROOT/'release-sha256.json'
    if manifest.exists():
        for name,expected in json.loads(manifest.read_text()).items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
    return {'passed':True,'records':600,'tasks':100,'models':3,'rounds_per_model':2,
            'preference_train_pairs':1804,'preference_val_pairs':202,'gpu_used':False}

if __name__=='__main__':print(json.dumps(validate(),indent=2))
