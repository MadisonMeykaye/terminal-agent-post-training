"""Portable launcher; native TRL losses/reference/FSDP2, no custom loss."""
import argparse,json,math,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from check_pairs import rows
from pair_contract import validate_pair

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model',required=True);ap.add_argument('--train',type=Path,required=True)
    ap.add_argument('--validation',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--config',type=Path,default=ROOT/'configs/dpo.json');ap.add_argument('--execute',action='store_true')
    a=ap.parse_args();c=json.loads(a.config.read_text());counts={};lengths={}
    for name,path in [('train',a.train),('validation',a.validation)]:
        lengths[name]=[]
        for row in rows(path):
            val=validate_pair(row,c['max_length']);length=max(val['chosen_full_tokens'],val['rejected_full_tokens'])
            if name=='train' and length>22000:raise ValueError('Apply 22K training selection before launch; no truncation')
            lengths[name].append(length)
        if not lengths[name]:raise ValueError('Empty '+name)
        counts[name]=len(lengths[name])
    world=int(os.environ.get('WORLD_SIZE',c['expected_world_size']))
    batch=world*c['per_device_train_batch_size']*c['gradient_accumulation_steps']
    print(json.dumps({'data_rows':counts,'world_size':world,'global_batch':batch,
      'expected_updates':math.ceil(counts['train']/batch),'execute':a.execute,
      'loss':'native sigmoid DPO + 0.2 chosen SFT','beta':c['beta']},indent=2),flush=True)
    if not a.execute:return
    if world!=2:raise ValueError('The recorded recipe requires two ranks')
    if a.output.exists():raise ValueError('Use a new output directory')
    import torch
    from datasets import load_dataset
    from transformers import AutoModelForCausalLM,AutoTokenizer,TrainerCallback
    from adapter import TrajectoryDPOTrainer,TrajectoryCollator
    from runtime_config import make_args
    torch.cuda.set_device(int(os.environ['LOCAL_RANK']))
    tokenizer=AutoTokenizer.from_pretrained(a.model,trust_remote_code=False)
    policy=AutoModelForCausalLM.from_pretrained(a.model,dtype=torch.float32,
      attn_implementation=c['attention_implementation'],device_map=None,trust_remote_code=False)
    policy.config.use_cache=False
    args=make_args(c,'formal',a.output)
    datasets={}
    for name,path in [('train',a.train),('validation',a.validation)]:
        kind='parquet' if path.suffix=='.parquet' else 'json'
        datasets[name]=load_dataset(kind,data_files=str(path),split='train',cache_dir=str(a.output.parent/'dataset-cache'))
    class Audit(TrainerCallback):
        def on_log(self,args,state,control,logs=None,**kwargs):
            if state.is_world_process_zero and logs:
                with (a.output/'audit.jsonl').open('a') as f:f.write(json.dumps({'step':state.global_step,**logs})+'\n')
    trainer=TrajectoryDPOTrainer(model=policy,ref_model=None,args=args,processing_class=tokenizer,
       train_dataset=datasets['train'],eval_dataset=datasets['validation'],callbacks=[Audit()],
       data_collator=TrajectoryCollator(tokenizer.pad_token_id,c['max_length']))
    # As in the historical implementation: native reference preparation first,
    # sampling-length metadata second, preserving dataset-cache fingerprints.
    trainer.train_dataset=trainer.train_dataset.add_column('pair_max_length',lengths['train'])
    trainer.eval_dataset=trainer.eval_dataset.add_column('pair_max_length',lengths['validation'])
    trainer.train();trainer.evaluate();trainer.save_model(str(a.output/'final'))
    if trainer.is_world_process_zero():
        tokenizer.save_pretrained(a.output/'final')
        (a.output/'trainer-log-history.json').write_text(json.dumps(trainer.state.log_history,indent=2)+'\n')

if __name__=='__main__':main()
