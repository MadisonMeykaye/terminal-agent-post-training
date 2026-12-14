"""Post-smoke acceptance. CUDA/model load requires --execute explicitly."""

import argparse,json,math

from pathlib import Path

D=Path(__file__).resolve().parent

def main():

    ap=argparse.ArgumentParser();ap.add_argument('run');ap.add_argument('--execute',action='store_true');a=ap.parse_args();p=Path(a.run)

    if not a.execute:print(json.dumps({'run':str(p),'execute':False,'action':'post-smoke native HF reload and parameter-delta checks'}));return

    from preflight import check_model

    manifest=json.loads((D/'prepared/manifest.json').read_text());launch=json.loads((p/'launch.json').read_text());completion=json.loads((p/'completion.json').read_text())

    expected=2 if launch['mode']=='smoke' else __import__('math').ceil(launch['train_pairs']/launch['global_batch'])*json.loads((D/'config.json').read_text())['num_train_epochs']

    assert completion['global_step']==expected

    headers=check_model(p/'final',manifest)

    import torch

    from safetensors import safe_open

    def sample(root):

        for f in sorted(Path(root).glob('*.safetensors')):

            with safe_open(f,framework='pt',device='cpu') as h:

                keys=[k for k in h.keys() if k.endswith('self_attn.q_proj.weight')]

                if keys:return keys[0],h.get_slice(keys[0])[:16,:16].clone()

        raise AssertionError('No attention projection')

    name,before=sample(launch['model']);after_name,after=sample(p/'final');assert name==after_name

    delta=(after.float()-before.float()).abs();assert delta.max().item()>0,'Exported parameters unchanged after smoke'

    from transformers import AutoModelForCausalLM

    import pyarrow.parquet as pq

    rows=pq.read_table(D/'prepared/val202.parquet').to_pylist();row=min(rows,key=lambda r:len(r['chosen_input_ids']))

    model=AutoModelForCausalLM.from_pretrained(p/'final',dtype=torch.float32,attn_implementation='sdpa',local_files_only=True).to('cuda:0').eval()

    ids=torch.tensor([row['chosen_input_ids']],device='cuda:0');mask=torch.tensor([row['chosen_score_mask']],device='cuda:0',dtype=torch.bool)

    with torch.no_grad(),torch.autocast('cuda',dtype=torch.bfloat16):

        logits=model(ids,attention_mask=torch.ones_like(ids),use_cache=False).logits

        lp=logits[:,:-1].float().log_softmax(-1).gather(-1,ids[:,1:,None]).squeeze(-1)

        value=torch.where(mask[:,1:],lp,0.).sum().item()

    assert math.isfinite(value)

    result={'passed':True,'parameter_sample':name,'parameter_max_abs_delta':delta.max().item(),'reload_pair_id':row['pair_id'],'reload_chosen_logp':value,'export_metadata':headers,'optimizer_steps_in_reload':0}

    (p/'reload-verification.json').write_text(json.dumps(result,indent=2)+'\n');completion['reload_check_pending']=False;completion['reload_passed']=True

    (p/'completion.json').write_text(json.dumps(completion,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
