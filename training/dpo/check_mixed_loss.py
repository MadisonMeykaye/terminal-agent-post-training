"""CPU validation of native mixed loss, gradients, and reused initial NLL."""

import copy,json,tempfile,math,hashlib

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

row={'pair_id':'mixed-check','prompt_length':2,'chosen_input_ids':[3,4,5,6,7,8,9,1],'rejected_input_ids':[3,4,10,11,12,13,14], 'chosen_score_mask':[0,0,1,0,0,1,1,1],'rejected_score_mask':[0,0,1,1,0,1,1]}

collator=TrajectoryCollator(0,128);batch=collator([row])

config=Qwen3Config(vocab_size=64,hidden_size=32,intermediate_size=64,num_hidden_layers=1,num_attention_heads=4,num_key_value_heads=2,head_dim=8,max_position_embeddings=128,pad_token_id=0,eos_token_id=1,attention_dropout=0.)

base=Qwen3ForCausalLM(config);out=[]

with tempfile.TemporaryDirectory()as directory:

 for losses,weights in [(['sigmoid'],[1.]),(['sft'],[1.]),(['sigmoid','sft'],[1.,.2])]:

  model=copy.deepcopy(base)

  args=DPOConfig(output_dir=directory,use_cpu=True,bf16=False,fp16=False,report_to='none',max_length=128,remove_unused_columns=False,precompute_ref_log_probs=False,beta=.1,loss_type=losses,loss_weights=weights,gradient_checkpointing=False)

  trainer=TrajectoryDPOTrainer(model=model,ref_model=copy.deepcopy(base),args=args,processing_class=tok,train_dataset=Dataset.from_list([row]),data_collator=collator)

  loss=trainer.compute_loss(model,batch);loss.backward()

  grad=torch.cat([p.grad.flatten() if p.grad is not None else torch.zeros_like(p).flatten()for p in model.parameters()])

  out.append((loss.item(),grad));assert torch.isfinite(grad).all()and grad.norm()>0

assert abs(out[0][0]-math.log(2))<1e-5

assert abs(out[2][0]-out[0][0]-.2*out[1][0])<1e-5

assert torch.allclose(out[2][1],out[0][1]+.2*out[1][1],atol=2e-5,rtol=2e-4)

val=[row for batch in pq.ParquetFile(D/'prepared/val202.parquet').iter_batches(batch_size=1,columns=['chosen_score_mask']) for row in batch.to_pylist()]

candidates=[Dataset.from_file(str(p))for p in (D/'cache').rglob('cache-*.arrow')]

cached=next(d for d in candidates if len(d)==len(val)and 'ref_chosen_logps'in d.column_names)

nll=sum(-float(cached[i]['ref_chosen_logps'])/sum(r['chosen_score_mask'][1:])for i,r in enumerate(val))/len(val)

initial={'sft_loss':nll,'dpo_loss':math.log(2),'sft_weight':0.2,'combined_loss':math.log(2)+.2*nll,'val_sha256':hashlib.sha256((D/'prepared/val202.parquet').read_bytes()).hexdigest(),'method':'mean per-example chosen masked NLL from existing fixed step78 reference logps, matching eval micro batch 1','GPU_used':False}

(D/'prepared/initial-mixed-eval.json').write_text(json.dumps(initial,indent=2)+'\n')

report={'passed':True,'native_mixed_loss_equals_sum':True,'native_mixed_gradient_equals_sum':True,'toy_losses':[x[0]for x in out],'initial_validation':initial,'GPU_used':False}

(D/'reports/mixed-loss-cpu.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
