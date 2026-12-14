"""HF early stopping and NeMo-protected best exports for native SkyRL SFT."""
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import time
from types import SimpleNamespace
from uuid import uuid4
import torch

from skyrl.train.utils.callbacks import TrainingCallback
from transformers.trainer_callback import EarlyStoppingCallback,TrainerControl,TrainerState
from transformers import get_scheduler
from third_party.nemo_checkpoint.utils import is_checkpoint_incomplete,list_automodel_checkpoints
from sft_checkpoint_io import atomic_json,atomic_text,read_metric_rows
from sft_checkpointing import lifecycle,owned_directory,validate_hf_export,same_training_signature


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(8*1024*1024),b''):h.update(chunk)
    return h.hexdigest()


class FormalSFTMonitoring(TrainingCallback):
    def __init__(self,logs,exports,metric='heldout-overall/loss',patience=3,min_delta=0.0,
                 plot_every=0,plot_enabled=True,first_checkpoint_step=None,checkpoint_steps=None):
        if patience<1 or min_delta<0:raise ValueError('Invalid early-stopping policy')
        self.logs=Path(logs);self.exports=Path(exports).resolve()
        self.logs.mkdir(parents=True,exist_ok=True);self.exports.mkdir(parents=True,exist_ok=True)
        self.policy={'metric':metric,'patience':patience,'min_delta':min_delta,'first_checkpoint_step':first_checkpoint_step}
        if checkpoint_steps is not None:
            if (not checkpoint_steps or any(type(s) is not int or s<=0 for s in checkpoint_steps)
                    or list(checkpoint_steps)!=sorted(set(checkpoint_steps))):
                raise ValueError('Checkpoint steps must be sorted unique positive integers')
            self.policy['checkpoint_steps']=list(checkpoint_steps)
        self.stopper=EarlyStoppingCallback(early_stopping_patience=patience,early_stopping_threshold=min_delta)
        self.best=None  # Global artifact best; deliberately independent of resumed patience history.
        self.best_loss=None;self.last_eval=-1;self.last_loss=None;self.stopped=False
        self.checkpoint=None;self.signature=None;self.current_step=0
        self.plot_every=plot_every;self.plot_enabled=plot_enabled

    def prepare(self,cfg):
        if self.signature is not None:return
        keys=['num_steps','batch_size','micro_train_batch_size_per_gpu','seed','max_length',
              'eval_interval','ckpt_interval','train_on_what','remove_microbatch_padding','use_sequence_packing']
        signature={k:str(getattr(cfg,k)) if k=='train_on_what' else getattr(cfg,k) for k in keys}
        signature['optimizer']=asdict(cfg.optimizer_config)
        signature['data']={split:[{'name':Path(p).name,'sha256':digest(p)} for p in paths]
                           for split,paths in [('train',cfg.pretokenized_dataset_paths or []),
                                               ('validation',cfg.eval_pretokenized_dataset_paths or [])]}
        model=Path(cfg.model.path)
        signature['model']={'name':model.name,'metadata':{p.name:digest(p) for p in
            [model/n for n in ['config.json','tokenizer_config.json','chat_template.jinja']] if p.is_file()}}
        # JSON round-trip normalizes enums/tuples exactly as checkpoint metadata does.
        self.signature=json.loads(json.dumps(signature))
        # Reuse the same HF scheduler to record the configured LR, explicitly
        # labelled as scheduled rather than a GPU-worker measurement.
        optimizer=torch.optim.AdamW([torch.nn.Parameter(torch.zeros(1))],lr=cfg.optimizer_config.lr)
        scheduler=get_scheduler(cfg.optimizer_config.scheduler,optimizer,
            num_warmup_steps=cfg.optimizer_config.num_warmup_steps,num_training_steps=cfg.num_steps)
        multiplier=scheduler.lr_lambdas[0]
        self.scheduled_lr=lambda step:cfg.optimizer_config.lr*multiplier(step)

    def snapshot(self,completed_step):
        return {'format_version':2,'policy':self.policy,'signature':self.signature,
                'completed_step':int(completed_step),'local_best_loss':self.best_loss,
                'last_evaluated_step':self.last_eval,'last_loss':self.last_loss,
                'early_stopping_state':self.stopper.state(),'stopped':self.stopped}

    def event(self,kind,step,values):
        row={'time':time.time(),'event':kind,'global_step':int(step)}
        for key,value in values.items():
            try:row[key]=float(value)
            except (ValueError,TypeError):continue
        if any(not math.isfinite(v) for v in row.values() if isinstance(v,float)):
            raise FloatingPointError('Nonfinite monitoring event')
        with (self.logs/'metrics.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(row)+'\n');stream.flush();os.fsync(stream.fileno())

    def _commit(self):
        atomic_json(self.logs/'selection_state.json',{**self.snapshot(self.current_step),'global_best':self.best})
        if self.best:atomic_json(self.logs/'best_model.json',{'metric':self.policy['metric'],'greater_is_better':False,**self.best})

    def _recover_best(self):
        candidates=[]
        for directory in list_automodel_checkpoints(self.exports):
            owned_directory(self.exports,directory)
            if is_checkpoint_incomplete(directory):continue
            info=json.loads((directory/'export_state.json').read_text())
            if not same_training_signature(info['signature'],self.signature):raise ValueError('Best export belongs to another frozen run')
            if info['path']!=str(directory/'policy') or not math.isfinite(info['loss']):
                raise ValueError('Invalid committed best-export metadata')
            validate_hf_export(directory/'policy');candidates.append((directory,info))
        if candidates:
            directory,self.best=min(candidates,key=lambda pair:(pair[1]['loss'],pair[1]['step'],pair[0].name))
            manager=lifecycle(self.exports)
            # Recover a completed export even if a crash occurred between publishing
            # its directory and updating the metric pointer or human-readable JSON.
            manager.publish(str(directory),best_val_metric=self.best['loss'],metric_key='val_loss')
            manager._update_checkpoint_pointer('LOWEST_VAL',str(directory))
            manager._prune_old_checkpoints()
        elif (self.logs/'best_model.json').exists():
            raise ValueError('Best-model pointer exists but no complete best export is available')

    def _render(self,trainer):
        if not self.plot_enabled:return
        from plot_training_curves import render_training_curves
        result=render_training_curves(self.logs/'metrics.jsonl',self.logs,
            title='Qwen3-4B terminal SFT: measured losses',steps_per_epoch=trainer._steps_per_epoch,
            max_steps=trainer.sft_cfg.num_steps,best_step=self.best['step'] if self.best else None)
        atomic_json(self.logs/'plot_status.json',{'passed':True,**result})

    def on_train_start(self,trainer,callback_input,control):
        cfg=trainer.sft_cfg;self.prepare(cfg)
        explicit=self.policy.get('checkpoint_steps')
        if cfg.eval_interval<=0 or (cfg.ckpt_interval<=0 and explicit is None) or cfg.hf_save_interval!=0:
            raise ValueError('Monitored training requires validation, checkpoints, and best-only HF exports')
        if explicit is not None and (cfg.ckpt_interval!=0 or max(explicit)>cfg.num_steps):
            raise ValueError('Explicit checkpoint steps require interval=0 and steps within the training horizon')
        start=int(callback_input.global_step);self.current_step=start
        if start:
            self.checkpoint=Path(trainer._formal_resume_checkpoint)
            state=json.loads((self.checkpoint/'sft_monitoring_state.json').read_text())
            scheduling={'first_checkpoint_step','checkpoint_steps'}
            old_policy={k:v for k,v in state['policy'].items() if k not in scheduling}
            new_policy={k:v for k,v in self.policy.items() if k not in scheduling}
            if state['format_version']!=2 or old_policy!=new_policy or not same_training_signature(state['signature'],self.signature):
                raise ValueError('Monitoring policy or frozen run changed on resume')
            if state['policy']!=self.policy or state['signature']!=self.signature:
                atomic_json(self.logs/'checkpoint_schedule_change.json',{'resumed_step':start,
                    'old_policy':state['policy'],'new_policy':self.policy,
                    'old_ckpt_interval':state['signature']['ckpt_interval'],'new_ckpt_interval':self.signature['ckpt_interval'],
                    'all_training_fields_match':True})
            self.best_loss=state['local_best_loss'];self.last_eval=state['last_evaluated_step'];self.last_loss=state['last_loss']
            self.stopper=EarlyStoppingCallback.from_state(state['early_stopping_state']);self.stopped=state['stopped']
            if self.last_eval>start:raise ValueError('Monitoring state is ahead of its checkpoint')
        rows=read_metric_rows(self.logs/'metrics.jsonl')
        if not start and rows and not cfg.resume_from:
            raise RuntimeError('Fresh training cannot reuse an existing metrics history')
        keep=[row for row in rows if row['global_step']<=start] if start else []
        rollback=[row for row in rows if row not in keep]
        if rollback:atomic_json(self.logs/f'rolled-back-after-step-{start}-{uuid4().hex}.json',rollback)
        atomic_text(self.logs/'metrics.jsonl',''.join(json.dumps(row)+'\n' for row in keep))
        self._recover_best()  # Global best survives checkpoint-local history rollback.
        control.should_training_stop=self.stopped
        trainer._formal_last_evaluated_step=self.last_eval if self.last_eval>=0 else None
        # Orphan staging directories are private adapter output; the run's FileLock
        # excludes a simultaneous writer. Incomplete canonical directories are left
        # to the upstream lifecycle's replace/prune rules.
        for root,prefix in [(Path(cfg.ckpt_path).resolve(),'.native-save-'),(self.exports,'.native-export-')]:
            for directory in root.glob(prefix+'*'):
                owned_directory(root,directory)
                if directory.is_dir():shutil.rmtree(directory)
        self._commit()

    def on_step_end(self,trainer,callback_input,control):
        metrics=callback_input.metrics or {};self.current_step=int(callback_input.global_step)
        for key in ['loss','grad_norm']:
            if not math.isfinite(float(metrics[key])):raise FloatingPointError(f'Nonfinite SFT {key}')
        self.event('train',self.current_step,{'train/loss':metrics['loss'],'train/grad_norm':metrics['grad_norm'],
                   'train/scheduled_learning_rate':self.scheduled_lr(self.current_step-1),
                   **{'timing/'+k:v for k,v in metrics.get('timings',{}).items()}})
        explicit=self.policy.get('checkpoint_steps')
        if ((explicit is not None and self.current_step in explicit) or
                (explicit is None and self.current_step==self.policy['first_checkpoint_step'])):control.should_save=True

    def on_eval_end(self,trainer,callback_input,control):
        loss=float((callback_input.metrics or {})[self.policy['metric']]);step=int(callback_input.global_step)
        if not math.isfinite(loss):raise FloatingPointError('Nonfinite validation loss')
        if step<self.last_eval:raise RuntimeError('Validation went backwards without checkpoint restore')
        if step==self.last_eval:return
        self.current_step=step;self.event('eval',step,{'validation_loss':loss})
        if step>0:
            state=TrainerState(best_metric=self.best_loss);hf_control=TrainerControl()
            self.stopper.on_evaluate(SimpleNamespace(metric_for_best_model='loss',greater_is_better=False),
                                    state,hf_control,{'eval_loss':loss})
            self.best_loss=min(self.best_loss,loss) if self.best_loss is not None else loss
            if self.best is None or loss<self.best['loss']:self.best=trainer.export_best(loss)
            self.stopped=bool(hf_control.should_training_stop);control.should_training_stop=self.stopped
        self.last_eval=step;self.last_loss=loss;trainer._formal_last_evaluated_step=step
        self._commit();self._render(trainer)

    def on_save(self,trainer,callback_input,control):
        # All state was already committed INSIDE save_checkpoint, before NeMo
        # publication/rotation. This callback only updates a derived log pointer.
        self.checkpoint=Path(callback_input.ckpt_path)
        atomic_json(self.logs/'latest_resume.json',{'step':callback_input.global_step,'path':str(self.checkpoint),
                    'model_optimizer_scheduler_rng_dataloader_monitoring':True})

    def on_log(self,trainer,callback_input,control):
        self.event('log',callback_input.global_step,callback_input.logs or {})
        if self.plot_every and callback_input.global_step%self.plot_every==0:self._render(trainer)

    def on_train_end(self,trainer,callback_input,control):
        if self.best is None:raise RuntimeError('No validated trained-model export was produced')
        self.current_step=int(trainer.global_step);self._commit()
        atomic_json(self.logs/'training_summary.json',{'completed_step':trainer.global_step,'requested_steps':trainer.sft_cfg.num_steps,
            'early_stopped':self.stopped and trainer.global_step<trainer.sft_cfg.num_steps,'best_model':self.best,
            'latest_resume':str(self.checkpoint),'validation_metric':self.policy['metric'],
            'patience_counter':self.stopper.early_stopping_patience_counter})
        self._render(trainer)
