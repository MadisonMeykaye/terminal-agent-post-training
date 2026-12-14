"""Exercise actual metadata attachment and native train/eval transitions without CUDA."""
import ast,copy,json,tempfile
from pathlib import Path
import torch
import pyarrow.parquet as pq
from datasets import Dataset
from transformers import Qwen3Config,Qwen3ForCausalLM,PreTrainedTokenizerFast
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from trl import DPOConfig
from adapter import TrajectoryDPOTrainer,TrajectoryCollator

D=Path(__file__).resolve().parent
torch.set_num_threads(2);torch.manual_seed(42)
tok=PreTrainedTokenizerFast(tokenizer_object=Tokenizer(WordLevel({f't{i}':i for i in range(64)},unk_token='t2')),pad_token='t0',eos_token='t1',unk_token='t2')
rows=[{'pair_id':str(i),'prompt_length':2,'chosen_input_ids':[3,4,5,6,7,8,9,1],'rejected_input_ids':[3,4,10,11,12,13,14], 'chosen_score_mask':[0,0,1,0,0,1,1,1],'rejected_score_mask':[0,0,1,1,0,1,1]}for i in range(6)]
cfg=Qwen3Config(vocab_size=64,hidden_size=32,intermediate_size=64,num_hidden_layers=1,num_attention_heads=4,num_key_value_heads=2,head_dim=8,max_position_embeddings=128,pad_token_id=0,eos_token_id=1,attention_dropout=0.)
with tempfile.TemporaryDirectory()as tmp:
    tmp=Path(tmp);data=tmp/'train.parquet';val=tmp/'val.parquet'
    Dataset.from_list(rows).to_parquet(data);Dataset.from_list(rows[:4]).to_parquet(val)
    args=DPOConfig(output_dir=str(tmp/'output'),use_cpu=True,bf16=False,report_to='none',max_length=128,remove_unused_columns=False,beta=.1,loss_type=['sigmoid','sft'],loss_weights=[1.,.2],gradient_checkpointing=False,activation_offloading=False,train_sampling_strategy='group_by_length',length_column_name='pair_max_length',per_device_train_batch_size=1,per_device_eval_batch_size=1,gradient_accumulation_steps=2,max_steps=11,eval_strategy='steps',eval_steps=10,eval_on_start=False,save_strategy='no',logging_steps=1,disable_tqdm=True,dataloader_pin_memory=False)
    model=Qwen3ForCausalLM(cfg)
    trainer=TrajectoryDPOTrainer(model=model,ref_model=copy.deepcopy(model),args=args,processing_class=tok,train_dataset=Dataset.from_list(rows),eval_dataset=Dataset.from_list(rows[:4]),data_collator=TrajectoryCollator(0,128))
    # Reproduce the old failure through the actual native eval dataloader.
    try:trainer.get_eval_dataloader()
    except ValueError as e:assert "input_ids" in str(e)
    else:raise AssertionError('Expected the prior missing-length failure')
    # Execute the exact preparation block from the production entrypoint.
    tree=ast.parse((D/'train.py').read_text());main=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='main')
    start=next(i for i,n in enumerate(main.body)if isinstance(n,ast.Import)and any(a.name=='pyarrow.compute'for a in n.names))
    end=next(i for i in range(start,len(main.body))if isinstance(main.body[i],ast.If)and isinstance(main.body[i].test,ast.Call)and isinstance(main.body[i].test.func,ast.Attribute)and main.body[i].test.func.attr=='is_world_process_zero')
    ns={'trainer':trainer,'data':data,'val':val,'selection':None,'pq':pq}
    exec(compile(ast.Module(body=main.body[start:end],type_ignores=[]),'actual-production-length-metadata','exec'),ns)
    assert sum(len(b['input_ids'])//2 for b in trainer.get_eval_dataloader())==4
    trainer.train()
    assert trainer.state.global_step==11
    assert any(e.get('step')==10 and 'eval_loss'in e for e in trainer.state.log_history)
    assert any(e.get('step')==11 and 'loss'in e for e in trainer.state.log_history)
    final=trainer.evaluate();assert torch.isfinite(torch.tensor(final['eval_loss']))
    trainer.save_model(str(tmp/'final'));assert (tmp/'final/model.safetensors').exists()
report={'passed':True,'old_failure_reproduced':True,'actual_production_metadata_block_executed':True,'native_train_and_eval_dataloaders':True,'train_updates':11,'eval_at_step10_then_training_continues':True,'final_eval_and_save':True,'beta':.1,'loss_weights':[1.,.2],'CPU_offloading':False,'GPU_used':False}
(D/'reports/eval-lifecycle-cpu-check.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
