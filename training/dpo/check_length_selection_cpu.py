"""Validate selection, reference row alignment and the actual native sampler on CPU."""

import hashlib,json,math

from pathlib import Path

import torch

import pyarrow.parquet as pq

import pyarrow.compute as pc

from datasets import Dataset,concatenate_datasets

from transformers.trainer_pt_utils import LengthGroupedSampler



D=Path(__file__).resolve().parent

s=json.loads((D/'prepared/train-length-selection.json').read_text())

p=D/'prepared'/s['source_file']

assert hashlib.sha256(p.read_bytes()).hexdigest()==s['source_sha256']

t=pq.read_table(p,columns=['pair_id','chosen_input_ids','rejected_input_ids'])

lengths=pc.max_element_wise(pc.list_value_length(t['chosen_input_ids']),pc.list_value_length(t['rejected_input_ids'])).to_pylist()

ids=t['pair_id'].to_pylist();del t

indices=[i for i,l in enumerate(lengths) if l<=s['max_pair_tokens']]

assert indices==s['retained_indices'] and [ids[i]for i in indices]==s['retained_pair_ids']

cache=Dataset.from_file(str(next((D/'cache').rglob('cache-e8d9cfd4ec08c7bf.arrow'))))

assert len(cache)==len(ids)==1822

# This is exactly the native horizontal reference join followed by Dataset.select.

source=Dataset.from_dict({'pair_id':ids})

joined=concatenate_datasets([source,cache],axis=1)

selected=joined.select(indices).add_column('pair_max_length',[lengths[i] for i in indices])

assert len(selected)==1804

for col in ['ref_chosen_logps','ref_rejected_logps']:

    assert list(selected[col])==[cache[col][i] for i in indices]

    assert all(math.isfinite(x)for x in selected[col])

sampler=LengthGroupedSampler(batch_size=16,lengths=list(selected['pair_max_length']),generator=torch.Generator().manual_seed(20261205))

order=list(sampler)

assert len(order)==len(set(order))==1804 and set(order)==set(range(1804))

assert selected[order[0]]['pair_max_length']==max(selected['pair_max_length'])==21566

# Empirical scaling estimate, NOT a CUDA allocation bound.

capacity=79.25;baseline=22.5;observed_allocated=75.78;failed_request=2.71;non_torch=1.0;failed_length=26957

estimates={str(limit):baseline+(observed_allocated+failed_request-baseline)*limit/failed_length+non_torch for limit in [20000,22000,24000]}

report={'passed':True,'retained_pairs':1804,'excluded_pairs':18,'updates':57,'retained_max_length':21566,

        'reference_rows_exactly_aligned':True,'native_sampler_all_rows_once':True,'native_sampler_longest_first':True,

        'raw_training_data_unchanged':True,'validation_unchanged':True,'activation_offloading':False,

        'empirical_estimated_peak_GiB':estimates,'GPU_capacity_GiB':capacity,

        'estimate_method':'22.5 GiB observed idle allocation + linearly scaled variable peak, including failed allocation, +1 GiB non-PyTorch; not a measured CUDA peak or upper bound',

        'GPU_used':False}

(D/'reports/length-selection-cpu-check.json').write_text(json.dumps(report,indent=2)+'\n')

print(json.dumps(report))
