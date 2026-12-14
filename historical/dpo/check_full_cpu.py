"""CPU-only checks of actual callbacks, all data contracts and startup files."""

import ast,contextlib,hashlib,io,json,math,subprocess,tempfile,os,shutil

from pathlib import Path

from types import SimpleNamespace

import torch

import pyarrow.parquet as pq

from datasets import Dataset

from transformers import TrainerCallback,TrainerState,TrainerControl

from runtime_config import make_args

D=Path(__file__).resolve().parent

c=json.loads((D/'config.json').read_text());c['plot_python']=shutil.which('python') if os.name=='nt' else c['plot_python'];manifest=json.loads((D/'prepared/manifest.json').read_text())

a=make_args(c,'formal','cpu-check',True)

assert c['beta']==.1 and c['loss_weights']==[1.,.2] and c['training_mode']=='full_parameter'

assert a.loss_type==['sigmoid','sft']and a.loss_weights==[1.,.2]

assert a.eval_steps==10 and not a.eval_on_start and a.save_strategy.value=='no'

assert a.accelerator_config.gradient_accumulation_kwargs['sync_each_batch']

assert c['expected_world_size']*a.per_device_train_batch_size*a.gradient_accumulation_steps==32

selection=json.loads((D/'prepared'/c['train_selection_file']).read_text())

assert not c['activation_offloading'] and not a.activation_offloading

assert selection['retained_pairs']==1804 and math.ceil(selection['retained_pairs']/32)==57

assert selection['source_sha256']==manifest['prepared_sha256'][c['train_file']]

counts={};prefixes={};tasks={}

for name,n in [(c['train_file'],1822),(c['val_file'],202)]:

 p=D/'prepared'/name;assert hashlib.sha256(p.read_bytes()).hexdigest()==manifest['prepared_sha256'][name]

 count=0;ps=set();ts=set()

 for batch in pq.ParquetFile(p).iter_batches(batch_size=1):

  for r in batch.to_pylist():

   pn=r['prompt_length'];assert r['chosen_input_ids'][:pn]==r['rejected_input_ids'][:pn]

   assert sum(r['chosen_score_mask'][1:])==sum(r['rejected_score_mask'][1:])>0

   for side in ['chosen','rejected']:

    assert len(r[side+'_input_ids'])==len(r[side+'_score_mask'])<=32768

    assert not any(r[side+'_score_mask'][:pn])

   ps.add(hashlib.sha256(json.dumps(r['chosen_input_ids'][:pn]).encode()).hexdigest())

   ts.add(r['task_id']);count+=1

 assert count==n;counts[name]=count;prefixes[name]=ps;tasks[name]=ts

assert not prefixes[c['train_file']]&prefixes[c['val_file']]

assert not tasks[c['train_file']]&tasks[c['val_file']]

cache=[]

for p in (D/'cache').rglob('cache-*.arrow'):

 data=Dataset.from_file(str(p))

 if set(data.column_names)=={'ref_chosen_logps','ref_rejected_logps'}:

  assert all(math.isfinite(float(v))for col in data.column_names for v in data[col]);cache.append(len(data))

assert sorted(cache)==[202,1822]

# Execute the exact nested callback code, including its real CSV/plot paths.

audit=next(x for x in ast.walk(ast.parse((D/'train.py').read_text()))if isinstance(x,ast.ClassDef)and x.name=='Audit')

with tempfile.TemporaryDirectory()as tmp:

 output=Path(tmp)

 ns={'TrainerCallback':TrainerCallback,'torch':SimpleNamespace(cuda=SimpleNamespace(memory_allocated=lambda:2**30,memory_reserved=lambda:2**30,max_memory_allocated=lambda:2**30)),'json':json,'math':math,'subprocess':subprocess,'c':c,'D':D,'output':output}

 exec(compile(ast.Module(body=[audit],type_ignores=[]),'actual_Audit','exec'),ns);cb=ns['Audit']()

 cb.on_step_end(a,TrainerState(global_step=1,is_world_process_zero=False),TrainerControl())

 cb.on_log(a,TrainerState(global_step=1,is_world_process_zero=False),TrainerControl(),logs={'loss':1.})

 assert not (output/'audit.jsonl').exists()

 with contextlib.redirect_stdout(io.StringIO()):cb.on_step_end(a,TrainerState(global_step=1),TrainerControl())

 cb.on_log(a,TrainerState(global_step=0),TrainerControl(),logs={'eval_loss':.7655233646,'epoch':0})

 cb.on_log(a,TrainerState(global_step=1),TrainerControl(),logs={'loss':.8,'grad_norm':1.,'epoch':1/57})

 cb.on_log(a,TrainerState(global_step=10),TrainerControl(),logs={'eval_loss':.3,'epoch':10/57})

 for ext in ['csv','png','svg','pdf']:assert (output/('loss-curves.'+ext)).stat().st_size>0

 try:cb.on_log(a,TrainerState(global_step=2),TrainerControl(),logs={'loss':float('nan')})

 except RuntimeError:pass

 else:raise AssertionError('Nonfinite loss not detected')

for p in D.glob('*.py'):ast.parse(p.read_text())

if os.name!='nt':subprocess.run(['bash','-n',str(D/'run_train_eval.sh'),str(D/'launch_smoke.sh'),str(D/'launch_formal.sh')],check=True)

if os.name!='nt':assert Path(c['policy_path'],'model.safetensors').is_file()

assert not torch.cuda.is_initialized()

report={'passed':True,'data_counts':counts,'effective_train_pairs':selection['retained_pairs'],'activation_offloading':False,'same_prefix_and_equal_mask_counts':True,'task_and_prefix_overlap':0,'reference_cache_rows':sorted(cache),'all_actual_Audit_callback_branches':True,'actual_plot_csv_png_svg_pdf':True,'nonfinite_detection':True,'python_syntax':True,'bash_checked_on_cloud_separately':True,'beta':c['beta'],'loss_weights':c['loss_weights'],'global_batch':32,'updates':57,'GPU_initialized':False}

(D/'reports/full-cpu-check.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
