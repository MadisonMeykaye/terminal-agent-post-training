"""Recompute held-out scores and behavior counts without GPU dependencies."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    with (ROOT / 'results/rl' / name).open(encoding='utf8', newline='') as stream:
        return list(csv.DictReader(stream))


def main():
    split = json.loads((ROOT / 'data/manifests/rl429.json').read_text())
    tasks = set(split['endless'])
    assert len(tasks) == 32 and len(set(split['train'])) == 429
    assert tasks.isdisjoint(split['train'])
    groups = defaultdict(lambda: defaultdict(list))
    for row in read('endless32.csv'):
        assert row['infra'] == 'False'
        groups[row['model']][row['run']].append(row)
    assert set(groups) == {'step57', 'step10', 'step20', 'rl2-step11'}
    for model, runs in groups.items():
        assert len(runs) == 5
        scores, limits = [], []
        for key in sorted(runs):
            rows = runs[key]
            assert len(rows) == 32 and {r['task'] for r in rows} == tasks
            scores.append(sum(float(r['effective_score']) for r in rows))
            limits.append(sum(r['exception'] == 'ContextLengthExceededError' for r in rows))
        print(model, scores, 'mean', mean(scores)/32, 'sd', stdev(scores)/32, 'context', mean(limits))
    first = read('rl1-tblite32.csv')
    assert len(first) == 128
    assert sum(r['score_source'] == 'recorded-command-replay' for r in first) == 11
    for model in ('step57-T1', 'RL16', 'RL32', 'RL48'):
        rows = [r for r in first if r['model'] == model]
        assert len({r['task'] for r in rows}) == 32
        print(model, 'original/reviewed', *[mean(float(r[k] or 0) for r in rows)
                                           for k in ('score', 'effective_score')])
    third = read('step57-step10-step20-per-task.csv')
    assert len({r['task'] for r in third}) == len(third) == 100
    for model in ('step57', 'step10', 'step20'):
        counts = [sum(r[model+'_'+k] == 'True' for r in third) for k in 'MXV']
        print(model, 'M/X/V', counts, 'full', sum(float(r[model+'_score'] or 0)==1 for r in third))
    training = read('rl1-training.csv')
    assert [int(r['step']) for r in training] == list(range(1,49))
    print('RL1 active groups', sum(float(r['grpo/active_groups']) for r in training))


if __name__ == '__main__':
    main()
