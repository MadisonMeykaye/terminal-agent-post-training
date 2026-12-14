"""Native SkyRL SFT with public monitoring callbacks and checked stop support."""
import inspect
import json
import math
import os
from pathlib import Path
import sys

import pyarrow.parquet as pq
import ray
from skyrl.train.config.sft_config import SFTConfig,validate_sft_cfg,build_skyrl_config_for_sft
from skyrl.train.sft_trainer import SFTTrainer
from skyrl.train.utils.callbacks import TrainingControl
from skyrl.train.utils.utils import initialize_ray
from sft_formal_callbacks import FormalSFTMonitoring,atomic_json
from sft_checkpointing import ManagedSFTTrainer
from filelock import FileLock


@ray.remote(num_cpus=1)
def train_native(cfg,skyrl_cfg,policy):
    stop=policy['early_stopping']
    callback=FormalSFTMonitoring(Path(cfg.ckpt_path).parent/'logs',cfg.export_path,
        patience=stop['patience_evaluation_calls'],min_delta=stop['min_delta'],plot_every=0,
        first_checkpoint_step=policy['resume_checkpoints'].get('first_optimizer_step'),
        checkpoint_steps=policy['resume_checkpoints'].get('optimizer_steps'))
    with FileLock(str(Path(cfg.ckpt_path).parent/'.sft-run.lock'),timeout=0):
        trainer=ManagedSFTTrainer(cfg,skyrl_cfg=skyrl_cfg,monitor=callback)
        try:
            trainer.setup();trainer.train()
        finally:trainer.shutdown()


def load_policy():
    project=Path(__file__).resolve().parent
    if project.name=='scripts':project=project.parent
    default=project/'evidence/sft-recipe-review-20261202/monitoring.policy.json'
    return json.loads(Path(os.environ.get('SFT_FORMAL_POLICY',str(default))).read_text(encoding='utf-8'))


def main():
    policy=load_policy()
    assert policy.get('execution_enabled') is True,'Checkpoint/resume integration has not been accepted; formal execution remains disabled'
    cfg=SFTConfig.from_cli_overrides(sys.argv[1:]);validate_sft_cfg(cfg)
    assert hasattr(TrainingControl(),'should_training_stop') and 'SFT_STOP_CONTROL_V2' in inspect.getsource(SFTTrainer.train),'Install and verify the accepted native stop-control patch first'
    import matplotlib  # Fail before Ray/GPU allocation if plotting dependencies are missing.
    count=sum(pq.ParquetFile(path).metadata.num_rows for path in cfg.pretokenized_dataset_paths)
    per_epoch=math.ceil(count/cfg.batch_size)
    assert cfg.num_steps==2*per_epoch and cfg.eval_interval==policy['validation_interval_optimizer_steps']
    assert cfg.ckpt_interval==policy['resume_checkpoints']['interval_optimizer_steps'] and cfg.hf_save_interval==0
    assert cfg.batch_size==128 and cfg.micro_train_batch_size_per_gpu==2 and cfg.eval_before_train
    assert cfg.eval_dataset_names==['heldout-overall'] and cfg.max_ckpts_to_keep==1
    schedule={'max_epochs':2,'examples':count,'steps_per_epoch':per_epoch,'max_steps':cfg.num_steps,
              'validation_every_updates':cfg.eval_interval,'resume_checkpoint_every_updates':cfg.ckpt_interval,
              'first_resume_checkpoint_step':policy['resume_checkpoints'].get('first_optimizer_step'),
              'explicit_resume_checkpoint_steps':policy['resume_checkpoints'].get('optimizer_steps'),
              'validation_scope':'full heldout dataset','early_stopping_patience':policy['early_stopping']['patience_evaluation_calls'],
              'early_stopping_min_delta':policy['early_stopping']['min_delta'],'selection':'lowest trained-model validation loss; tie keeps earlier model',
              'baseline_step_zero':'diagnostic only','matplotlib_version':matplotlib.__version__}
    atomic_json(Path(cfg.ckpt_path).parent/'logs/resolved_schedule.json',schedule)
    inner=build_skyrl_config_for_sft(cfg)
    inner.trainer.export_path=cfg.export_path  # Native bridge only sets this when interval exports are enabled.
    initialize_ray(inner);ray.get(train_native.remote(cfg,inner,policy))


if __name__=='__main__':main()
