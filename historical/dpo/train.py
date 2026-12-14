"""Explicitly gated TRL entrypoint. Default is a CPU dry-run plan only."""

import argparse,hashlib,json,math,os,time,subprocess

from pathlib import Path

D=Path(__file__).resolve().parent

def main():

    ap=argparse.ArgumentParser();ap.add_argument('--mode',choices=['smoke','formal'],default='smoke');ap.add_argument('--model');ap.add_argument('--output');ap.add_argument('--execute',action='store_true');a=ap.parse_args()

    c=json.loads((D/'config.json').read_text());model=a.model or c['policy_path'];data=D/'prepared'/('smoke16.parquet' if a.mode=='smoke' else c['train_file']);val=D/'prepared'/('val-smoke4.parquet' if a.mode=='smoke' else c['val_file'])

    manifest=json.loads((D/'prepared/manifest.json').read_text());assert hashlib.sha256(data.read_bytes()).hexdigest()==manifest['prepared_sha256'][data.name]

    selection=json.loads((D/'prepared'/c['train_selection_file']).read_text()) if a.mode=='formal' else None

    if selection:assert selection['source_sha256']==manifest['prepared_sha256'][data.name]

    assert hashlib.sha256(val.read_bytes()).hexdigest()==manifest['prepared_sha256'][val.name]

    output=Path(a.output or D/'runs'/f'{a.mode}-{time.strftime("%Y%m%d-%H%M%S")}')

    plan={'mode':a.mode,'model':model,'reference':c['reference'],'data':str(data),'data_sha256':manifest['prepared_sha256'][data.name],

          'output':str(output),'expected_world_size':c['expected_world_size'],'global_batch':c['expected_world_size']*c['per_device_train_batch_size']*c['gradient_accumulation_steps'],

          'max_steps':c['smoke_steps'] if a.mode=='smoke' else -1,'max_length':c['max_length'],'execute':a.execute,'training_mode':c['training_mode'],

          'train_pairs':c['smoke_pairs'] if a.mode=='smoke' else selection['retained_pairs'],'validation_data':str(val),'validation_pairs':4 if a.mode=='smoke' else manifest['split']['val_pairs'],

          'train_selection':None if selection is None else {'path':c['train_selection_file'],'sha256':hashlib.sha256((D/'prepared'/c['train_selection_file']).read_bytes()).hexdigest(),'max_pair_tokens':selection['max_pair_tokens'],'excluded_pairs':len(selection['excluded'])}}

    print(json.dumps(plan,indent=2),flush=True)

    if not a.execute:return

    assert a.output,'Provide one shared output path for every distributed rank'

    # Everything that initializes CUDA or loads step78 is below this explicit gate.

    assert int(os.environ.get('WORLD_SIZE','1'))==c['expected_world_size'],'Use the prepared two-GPU launcher'

    assert not output.exists(),'Use a new output directory; never overwrite a previous run'

    import torch

    # Establish the rank device before model loading can attach Accelerate

    # placement hooks; torchrun itself does not select the CUDA device.

    local_rank=int(os.environ['LOCAL_RANK'])

    torch.cuda.set_device(local_rank)

    assert torch.cuda.current_device()==local_rank

    from datasets import load_dataset

    import pyarrow.parquet as pq

    from transformers import AutoModelForCausalLM,AutoTokenizer,TrainerCallback

    from runtime_config import make_args

    from adapter import TrajectoryCollator,TrajectoryDPOTrainer

    from preflight import check_model

    metadata=check_model(model,manifest)

    args=make_args(c,a.mode,output)

    tokenizer=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)

    policy=AutoModelForCausalLM.from_pretrained(model,dtype=torch.float32,device_map=None,attn_implementation='sdpa',local_files_only=True,trust_remote_code=False)

    assert all(p.dtype==torch.float32 for p in policy.parameters() if p.requires_grad),'Keep FP32 master parameters for small updates'

    assert Path(policy.config._name_or_path).resolve()==Path(model).resolve(),'Native reference must reload the actual step78 export'

    policy.config.use_cache=False

    class Audit(TrainerCallback):

        def on_step_end(self,args,state,control,**kw):

            if state.is_world_process_zero:

                print('MEMORY_GIB',state.global_step,torch.cuda.memory_allocated()/2**30,torch.cuda.memory_reserved()/2**30,torch.cuda.max_memory_allocated()/2**30,flush=True)

        def on_log(self,args,state,control,logs=None,**kw):

            if not state.is_world_process_zero or not logs:return

            for k,v in logs.items():

                if isinstance(v,(float,int)) and not math.isfinite(v):raise RuntimeError(f'Non-finite metric {k}')

            with (output/'audit.jsonl').open('a') as f:f.write(json.dumps({'step':state.global_step,**logs})+'\n')

            from loss_curves import export_metrics

            export_metrics(output)

            if 'eval_loss' in logs:

                subprocess.run([c['plot_python'],str(D/'loss_curves.py'),str(output)],check=True)

    # Disk-backed datasets give every rank the same native reference-cache path.

    # In-memory from_list datasets otherwise use process-private /tmp folders.

    shared_cache=D/'cache/datasets';shared_cache.mkdir(parents=True,exist_ok=True)

    train_data=load_dataset('parquet',data_files=str(data),split='train',cache_dir=str(shared_cache))

    val_data=load_dataset('parquet',data_files=str(val),split='train',cache_dir=str(shared_cache))

    assert train_data.cache_files and val_data.cache_files

    trainer=TrajectoryDPOTrainer(model=policy,ref_model=None,args=args,processing_class=tokenizer,

        train_dataset=train_data,eval_dataset=val_data,

        data_collator=TrajectoryCollator(tokenizer.pad_token_id,c['max_length']),callbacks=[Audit()])

    # Add sampling metadata only after native reference-cache lookup, preserving its fingerprint.

    # The native length-grouped sampler places the longest pair first.

    import pyarrow.compute as pc

    lengths_table=pq.read_table(data,columns=['chosen_input_ids','rejected_input_ids'])

    pair_lengths=pc.max_element_wise(pc.list_value_length(lengths_table['chosen_input_ids']),pc.list_value_length(lengths_table['rejected_input_ids'])).to_pylist()

    del lengths_table

    if selection:

        indices=selection['retained_indices']

        assert len(indices)==selection['retained_pairs'] and len(set(indices))==len(indices)

        pair_ids=trainer.train_dataset['pair_id']

        assert [pair_ids[i] for i in indices]==selection['retained_pair_ids']

        trainer.train_dataset=trainer.train_dataset.select(indices)

        pair_lengths=[pair_lengths[i] for i in indices]

        assert max(pair_lengths)==selection['retained_max_length']<=selection['max_pair_tokens']

    trainer.train_dataset=trainer.train_dataset.add_column('pair_max_length',pair_lengths)

    lengths_table=pq.read_table(val,columns=['chosen_input_ids','rejected_input_ids'])

    val_lengths=pc.max_element_wise(pc.list_value_length(lengths_table['chosen_input_ids']),pc.list_value_length(lengths_table['rejected_input_ids'])).to_pylist()

    del lengths_table

    trainer.eval_dataset=trainer.eval_dataset.add_column('pair_max_length',val_lengths)

    # Validate both native sampler paths before spending any optimizer steps.

    assert trainer._get_train_sampler() is not None

    assert trainer._get_eval_sampler(trainer.eval_dataset) is not None

    if trainer.is_world_process_zero():

        output.mkdir(parents=True,exist_ok=True);(output/'launch.json').write_text(json.dumps(plan|{'model_metadata':metadata},indent=2)+'\n')

    resume=os.environ.get('DPO_RESUME_CHECKPOINT')

    assert trainer.accelerator.gradient_state.plugin_kwargs.get('sync_each_batch') is True

    assert not args.activation_offloading,'Keep the fast path; no activation CPU offload'

    assert trainer.ref_model is None,'Cached-reference training must release the reference model'

    print('ACTIVATION_OFFLOADING_DISABLED','REFERENCE_RELEASED',flush=True)

    if resume and trainer.is_world_process_zero():

        prior=Path(resume).parent/'audit.jsonl'

        step=json.loads((Path(resume)/'trainer_state.json').read_text())['global_step']

        with (output/'audit.jsonl').open('w') as f:

            for line in prior.read_text().splitlines():

                if json.loads(line)['step']<=step:f.write(line+'\n')

        (output/'resume-provenance.json').write_text(json.dumps({'checkpoint':resume,'step':step,'optimizer_state_available':(Path(resume)/'optimizer.pt').exists(),'reason':'sync_each_batch memory repair; native Trainer restores weights and data position; optimizer restarted because old checkpoint saved model only'},indent=2))

    if not resume and trainer.is_world_process_zero():

        baseline=Path('/root/autodl-fs/sft-terminal-qwen3-4b-2a800-v1/DPO2024_formal/20261205-224733')

        baseline_plan=json.loads((baseline/'launch.json').read_text())

        assert baseline_plan['model']==model and baseline_plan['data_sha256']==plan['data_sha256']

        assert baseline_plan['validation_data']==plan['validation_data']

        prior_manifest=json.loads((baseline/'evidence/manifest.json').read_text())

        assert prior_manifest['prepared_sha256'][val.name]==manifest['prepared_sha256'][val.name]

        event=next(json.loads(line) for line in (baseline/'audit.jsonl').read_text().splitlines() if json.loads(line).get('step')==0 and 'eval_loss' in json.loads(line))

        if c['loss_type']==['sigmoid','sft']:

            cached=json.loads((D/'prepared/initial-mixed-eval.json').read_text())

            assert cached['val_sha256']==manifest['prepared_sha256'][val.name]

            event.update(eval_dpo_loss=event['eval_loss'],eval_sft_loss=cached['sft_loss'],eval_loss=c['loss_weights'][0]*event['eval_loss']+c['loss_weights'][1]*cached['sft_loss'],baseline_method='DPO initial loss plus SFT NLL calculated from fixed step78 reference cache')

        event.update(reused_initial_eval=True,reused_from=str(baseline/'audit.jsonl'))

        with (output/'audit.jsonl').open('w') as f:f.write(json.dumps(event)+'\n')

        print('REUSED_INITIAL_EVAL_LOSS',event['eval_loss'],'LOSS_TYPES',c['loss_type'],'WEIGHTS',c.get('loss_weights'),flush=True)

    print('SYNC_EACH_BATCH_CONFIRMED',trainer.accelerator.gradient_state.plugin_kwargs,flush=True)

    result=trainer.train(resume_from_checkpoint=resume)

    # Explicit final validation covers the partial final batch (step57 for 1804 pairs).

    if trainer.state.global_step%int(args.eval_steps):trainer.evaluate()

    trainer.save_model(str(output/'final'));trainer.save_state()

    if trainer.is_world_process_zero():

        events=[json.loads(s) for s in (output/'audit.jsonl').read_text().splitlines()]

        grads=[e['grad_norm'] for e in events if 'grad_norm' in e]

        assert grads and all(math.isfinite(x) and x>=0 for x in grads) and any(x>0 for x in grads),'Require finite gradients and actual learning updates'

        if a.mode=='smoke':

            first_loss=next(e['loss'] for e in events if 'loss' in e)

            assert abs(first_loss-math.log(2))<.02,'Initial policy/reference alignment failed'

        assert any('eval_loss' in e and e['step']==0 for e in events),'Require initial heldout validation'

        assert any('eval_loss' in e and e['step']==trainer.state.global_step for e in events),'Require final heldout validation'

        assert trainer.state.global_step==(c['smoke_steps'] if a.mode=='smoke' else math.ceil(plan['train_pairs']/plan['global_batch'])*c['num_train_epochs'])

        from loss_curves import export_metrics

        export_metrics(output)

        subprocess.run([c['plot_python'],str(D/'loss_curves.py'),str(output)],check=True)

        (output/'completion.json').write_text(json.dumps({'training_complete':True,'global_step':trainer.state.global_step,'grad_norms':grads,'metrics':result.metrics,'reload_check_pending':True},indent=2)+'\n')

if __name__=='__main__':main()
