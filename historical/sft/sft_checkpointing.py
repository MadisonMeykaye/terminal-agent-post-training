"""SkyRL serialization adapted to NeMo's pinned checkpoint lifecycle.

The upstream lifecycle owns reservation, incomplete markers, pointer publication,
and retention. Native SkyRL owns every model/optimizer/scheduler/RNG tensor file.
Only its legacy pointer/rotation side effects are isolated in a staging root.
"""
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace
import zipfile

import torch
from loguru import logger
from skyrl.train.sft_trainer import SFTTrainer
from third_party.nemo_checkpoint.lifecycle import CheckpointLifecycle
from third_party.nemo_checkpoint.utils import (
    is_checkpoint_incomplete,list_automodel_checkpoints,
    resolve_restore_from_to_checkpoint_dir,
)
from sft_checkpoint_io import atomic_json


def same_training_signature(saved,current):
    """Saving frequency may change on resume; every training field stays strict."""
    return ({k:v for k,v in saved.items() if k!='ckpt_interval'} ==
            {k:v for k,v in current.items() if k!='ckpt_interval'})


def lifecycle(root):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    return CheckpointLifecycle(SimpleNamespace(checkpoint_dir=str(root),max_recent_checkpoints=1))


def owned_directory(root,path):
    root=Path(root).resolve();path=Path(path)
    if path.is_symlink() or path.resolve().parent!=root:
        raise ValueError('Checkpoint directory must be a direct owned child: '+str(path))
    return path


def file_manifest(path):
    files={}
    for item in Path(path).rglob('*'):
        if item.is_symlink():raise ValueError('Unexpected symlink inside checkpoint: '+str(item))
        if item.is_file() and item.name not in ['.incomplete','CHECKPOINT_COMMIT.json']:
            if item.stat().st_size==0:raise ValueError('Empty checkpoint component: '+str(item))
            files[str(item.relative_to(path))]=item.stat().st_size
    return files


def validate_hf_export(directory):
    """Check the small safetensors headers and shard index without reading GBs twice."""
    directory=Path(directory)
    json.loads((directory/'config.json').read_text())
    shards=sorted(directory.glob('*.safetensors'))
    if not shards:raise ValueError('HF export has no weight shards')
    for shard in shards:
        with shard.open('rb') as stream:
            length=int.from_bytes(stream.read(8),'little')
            if length<=0 or length>16*1024*1024:raise ValueError('Invalid safetensors header')
            header=json.loads(stream.read(length))
        data_bytes=shard.stat().st_size-8-length
        for key,value in header.items():
            if key=='__metadata__':continue
            start,end=value['data_offsets']
            if not 0<=start<=end<=data_bytes:raise ValueError('Truncated HF weight shard')
    index=directory/'model.safetensors.index.json'
    if index.exists():
        for name in set(json.loads(index.read_text())['weight_map'].values()):
            if Path(name).name!=name or not (directory/name).is_file():raise ValueError('HF shard index references a missing shard')


def hf_staging_root(exports):
    """A local staging directory; SKYRL_* reaches the existing Ray runtime env."""
    root=Path(os.environ.get('SKYRL_HF_STAGING_DIR',tempfile.gettempdir())).resolve()
    root.mkdir(parents=True,exist_ok=True)
    if (os.environ.get('SKYRL_HF_STAGING_REQUIRE_LOCAL')=='1'
            and root.stat().st_dev==Path(exports).stat().st_dev):
        raise ValueError('HF staging must use a different local filesystem from network exports')
    required=int(os.environ.get('SKYRL_HF_STAGING_RESERVE_BYTES','0'))
    if required<0:raise ValueError('HF staging reserve must not be negative')
    available=shutil.disk_usage(root).free
    if available<required:
        raise OSError(f'HF local staging needs {required} free bytes; found {available} at {root}')
    return root


def archive_hf_directory(source,destination):
    """Copy only after native distributed export returns; publish is separate."""
    source=Path(source);destination=Path(destination)
    expected=file_manifest(source)
    # NeMo reserved this directory with .incomplete. Keep that marker throughout
    # cross-filesystem copy and validation; readers continue to use the old best.
    shutil.copytree(source,destination,dirs_exist_ok=True)
    if file_manifest(destination)!=expected:raise ValueError('Incomplete HF archive copy')
    validate_hf_export(destination/'policy')
    for relative in expected:
        with (destination/relative).open('rb') as stream:os.fsync(stream.fileno())


class ManagedSFTTrainer(SFTTrainer):
    """Native trainer with filesystem checkpoint publication adapted from NeMo."""
    def __init__(self,*args,monitor,**kwargs):
        self.monitor=monitor
        super().__init__(*args,callbacks=[monitor],**kwargs)
        if self.sft_cfg.strategy!='fsdp':raise ValueError('This accepted checkpoint adapter targets native SkyRL FSDP2')

    def _checkpoint_root(self):return Path(self.sft_cfg.ckpt_path).resolve()

    def _validate_checkpoint(self,directory,allow_incomplete=False):
        directory=owned_directory(self._checkpoint_root(),directory)
        if not directory.is_dir() or (is_checkpoint_incomplete(directory) and not allow_incomplete):
            raise ValueError('Checkpoint is not published: '+str(directory))
        manifest=json.loads((directory/'CHECKPOINT_COMMIT.json').read_text())
        if not same_training_signature(manifest['signature'],self.monitor.signature):raise ValueError('Checkpoint run signature changed')
        if manifest['files']!=file_manifest(directory):raise ValueError('Checkpoint files changed or are incomplete')
        world=self.sft_cfg.placement.num_nodes*self.sft_cfg.placement.num_gpus_per_node
        for rank in range(world):
            for kind in ['model','optim','extra_state']:
                component=directory/'policy'/f'{kind}_world_size_{world}_rank_{rank}.pt'
                if not zipfile.is_zipfile(component):raise ValueError('Truncated native component: '+str(component))
        state=torch.load(directory/'trainer_state.pt',map_location='cpu',weights_only=False)
        step=int(directory.name.removeprefix('global_step_'))
        if state['global_step']!=step:raise ValueError('Checkpoint step does not match its model')
        torch.load(directory/'data.pt',map_location='cpu',weights_only=False)
        monitor=json.loads((directory/'sft_monitoring_state.json').read_text())
        if not same_training_signature(monitor['signature'],self.monitor.signature) or monitor['completed_step']!=step:
            raise ValueError('Monitoring state does not match the checkpoint')
        return step

    def load_checkpoint(self):
        self.monitor.prepare(self.sft_cfg)
        requested=self.sft_cfg.resume_from
        if not requested:return 0
        root=self._checkpoint_root();selected=None;errors=[]
        if requested=='latest':
            preferred=resolve_restore_from_to_checkpoint_dir(root,'LATEST')
            candidates=([Path(preferred)] if preferred else [])+list(reversed(list_automodel_checkpoints(root)))
        else:
            candidates=[Path(resolve_restore_from_to_checkpoint_dir(root,str(requested)))]
        seen=set()
        for path in candidates:
            if str(path) in seen:continue
            seen.add(str(path))
            if is_checkpoint_incomplete(path):continue
            try:self._validate_checkpoint(path);selected=path;break
            except (OSError,ValueError,KeyError,EOFError,RuntimeError) as error:
                errors.append(str(error))
                if requested!='latest':raise
        if selected is None:
            if errors:raise RuntimeError('No valid committed checkpoint: '+'; '.join(errors))
            if requested!='latest':raise FileNotFoundError(requested)
            return 0
        self._formal_resume_checkpoint=selected
        # A concrete path bypasses the old native latest-pointer consistency check,
        # which does not understand marked incomplete directories.
        self.sft_cfg.resume_from=str(selected)
        try:return super().load_checkpoint()
        finally:self.sft_cfg.resume_from=requested

    def save_checkpoint(self):
        self.monitor.prepare(self.sft_cfg)
        root=self._checkpoint_root();manager=lifecycle(root)
        final=owned_directory(root,root/f'global_step_{self.global_step}')
        manager.reserve(str(final))
        previous_path=self.sft_cfg.ckpt_path;previous_keep=self.sft_cfg.max_ckpts_to_keep
        with tempfile.TemporaryDirectory(prefix='.native-save-',dir=root) as temporary:
            try:
                self.sft_cfg.ckpt_path=temporary;self.sft_cfg.max_ckpts_to_keep=-1
                native=Path(super().save_checkpoint())
                self.dispatch.finalize_pending_saves('policy')
            finally:
                self.sft_cfg.ckpt_path=previous_path;self.sft_cfg.max_ckpts_to_keep=previous_keep
            # Keep the saved trainer configuration pointing at its real run root.
            trainer_state=torch.load(native/'trainer_state.pt',map_location='cpu',weights_only=False)
            trainer_state['config']['ckpt_path']=previous_path
            trainer_state['config']['max_ckpts_to_keep']=previous_keep
            torch.save(trainer_state,native/'trainer_state.pt')
            atomic_json(native/'sft_monitoring_state.json',self.monitor.snapshot(self.global_step))
            for child in native.iterdir():os.replace(child,final/child.name)
        atomic_json(final/'CHECKPOINT_COMMIT.json',{'schema':1,'signature':self.monitor.signature,'files':file_manifest(final)})
        self._validate_checkpoint(final,allow_incomplete=True)
        # Public NeMo ordering: publish complete state, update LATEST, then prune.
        manager.publish(str(final),best_val_metric=None,metric_key=None)
        return str(final)

    def export_best(self,loss):
        if self.sft_cfg.placement.num_nodes!=1:
            raise ValueError('Local HF staging requires the accepted single-node configuration')
        root=self.monitor.exports;staging=hf_staging_root(root);manager=lifecycle(root)
        # Same-step replay may produce another candidate. Keep published artifacts
        # immutable, using the version-counter convention of Lightning ModelCheckpoint.
        final=root/f'global_step_{self.global_step}';version=1
        # Partial cross-filesystem archives are immutable as well. A retry uses
        # another version, never merges fresh weights into a previous partial copy.
        while final.exists():
            final=root/f'global_step_{self.global_step}_v{version}';version+=1
        owned_directory(root,final);manager.reserve(str(final))
        previous=self.cfg.trainer.export_path
        with tempfile.TemporaryDirectory(prefix='.native-export-',dir=staging) as temporary:
            started=time.monotonic()
            logger.info('HF step {}: native export to local staging {}',self.global_step,temporary)
            try:
                self.cfg.trainer.export_path=temporary
                super().save_hf_model()
            finally:self.cfg.trainer.export_path=previous
            native=Path(temporary)/f'global_step_{self.global_step}'
            validate_hf_export(native/'policy')
            exported=time.monotonic()
            logger.info('HF step {}: native export and rank synchronization finished in {:.2f}s; archiving to {}',
                        self.global_step,exported-started,final)
            info={'step':self.global_step,'loss':loss,'path':str(final/'policy'),
                  'epoch':self.global_step/self._steps_per_epoch,'signature':self.monitor.signature}
            atomic_json(native/'export_state.json',info)
            atomic_json(native/'losses.json',{'val_loss':loss})
            archive_hf_directory(native,final)
            logger.info('HF step {}: network archive validated in {:.2f}s',self.global_step,time.monotonic()-exported)
        manager.publish(str(final),best_val_metric=loss,metric_key='val_loss')
        return info
