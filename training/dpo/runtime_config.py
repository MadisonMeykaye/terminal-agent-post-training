"""One native TRL configuration builder, also parsed by CPU readiness checks."""

from trl import DPOConfig

def make_args(c,mode,output,cpu_check=False):

    return DPOConfig(output_dir=str(output),learning_rate=c['learning_rate'],beta=c['beta'],loss_type=c['loss_type'],loss_weights=c.get('loss_weights'),tf32=not cpu_check,num_train_epochs=c['num_train_epochs'],

        max_steps=c['smoke_steps'] if mode=='smoke' else -1,per_device_train_batch_size=1,per_device_eval_batch_size=1,gradient_accumulation_steps=c['gradient_accumulation_steps'],

        use_cpu=cpu_check,bf16=not cpu_check,fp16=False,gradient_checkpointing=c['gradient_checkpointing'],

        max_length=c['max_length'],padding_free=False,precompute_ref_log_probs=True,precompute_ref_batch_size=1,

        activation_offloading=c['activation_offloading'] and not cpu_check,

        train_sampling_strategy='group_by_length',length_column_name='pair_max_length',

        remove_unused_columns=False,report_to='none',seed=c['seed'],data_seed=c['seed'],logging_steps=1,logging_first_step=True,

        eval_strategy='steps',eval_steps=1 if mode=='smoke' else c['eval_steps'],eval_on_start=False,prediction_loss_only=True,

        save_strategy='no',save_steps=c['formal_save_steps'],save_total_limit=3,save_only_model=True,

        lr_scheduler_type=c['lr_scheduler_type'],warmup_steps=c['warmup_steps'],weight_decay=c['weight_decay'],max_grad_norm=c['max_grad_norm'],optim=c['optim'],

        adam_beta1=c['adam_beta1'],adam_beta2=c['adam_beta2'],adam_epsilon=c['adam_epsilon'],

        accelerator_config={'gradient_accumulation_kwargs':{'sync_each_batch':True}},label_smoothing=0.,use_weighting=False,ld_alpha=None,sync_ref_model=False,

        model_init_kwargs={'device_map':None,'local_files_only':True},

        fsdp=True,fsdp_config={'version':2,'auto_wrap_policy':'TRANSFORMER_BASED_WRAP','transformer_layer_cls_to_wrap':['Qwen3DecoderLayer'],

        'reshard_after_forward':True,'state_dict_type':'FULL_STATE_DICT','cpu_offload':False,

        'cpu_ram_efficient_loading':False,'activation_checkpointing':c['fsdp_activation_checkpointing']},dataloader_num_workers=0)
