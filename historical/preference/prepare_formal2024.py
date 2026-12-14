"""Prepare an isolated shuffled, source-disjoint formal run; no CUDA/API."""
import collections,hashlib,json,random,shutil,sys
from pathlib import Path
sys.path.insert(0,str(Path.home()/'AppData/Local/Temp/codex-parquet-deps'))
import pyarrow as pa
import pyarrow.parquet as pq
D=Path(__file__).resolve().parent
B=D.parent/'evidence/flash-dpo2048-20261205'
O=D.parent/'dpo-formal2024'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def main():
 O.mkdir(exist_ok=True)
 for name in ['train.py','adapter.py','runtime_config.py','preflight.py','loss_curves.py','reload_verify.py','tblite_eval.py','tblite_compare.py','shutdown_guard.py','launch_smoke.sh','launch_formal.sh','uv.lock','requirements.txt']:
  shutil.copy2(D/name,O/name)
 for name in ['prepared','upstream','reports']:(O/name).mkdir(exist_ok=True)
 for name in ['tokenizer.json','chat_template.jinja']:shutil.copy2(D/'prepared'/name,O/'prepared'/name)
 for name in ['source-contract.json','step78-tokenizer.json']:shutil.copy2(D/'upstream'/name,O/'upstream'/name)
 rows=pq.read_table(B/'accepted-partial.parquet').to_pylist();assert len(rows)==2024
 frozen={r['row_id']:r for r in map(json.loads,(B/'sources.jsonl').open(encoding='utf-8'))}
 metadata={r['pair_id']:json.loads((B/'pairs'/r['pair_id']/'result.json').read_text(encoding='utf-8'))for r in rows}
 for r in rows:
  pn=r['prompt_length'];m=metadata[r['pair_id']]
  assert all(m['checks'].values())
  assert json.loads((B/'pairs'/r['pair_id']/'chosen.messages.json').read_text(encoding='utf-8'))==frozen[m['source_row_id']]['messages']
  assert r['chosen_input_ids'][:pn]==r['rejected_input_ids'][:pn]
  assert sum(r['chosen_score_mask'][1:])==sum(r['rejected_score_mask'][1:])>0
  for s in ['chosen','rejected']:assert len(r[s+'_input_ids'])==len(r[s+'_score_mask'])<=32768 and not any(r[s+'_score_mask'][:pn])
 # Union task IDs, source IDs, and identical scored prefixes before random split.
 parent=list(range(len(rows)))
 def find(x):
  while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
  return x
 seen={}
 for i,r in enumerate(rows):
  m=metadata[r['pair_id']];prefix=hashlib.sha256(json.dumps(r['chosen_input_ids'][:r['prompt_length']]).encode()).hexdigest()
  for key in [('task',r['task_id']),('source',m['source_row_id']),('prefix',prefix)]:
   if key in seen:parent[find(i)]=find(seen[key])
   else:seen[key]=i
 groups=collections.defaultdict(list)
 for i,r in enumerate(rows):groups[find(i)].append(r)
 rng=random.Random(20261205);groups=list(groups.values());rng.shuffle(groups);val=[];train=[]
 for g in groups:
  if len(val)+len(g)<=202:val.extend(g)
  else:train.extend(g)
 assert len(val)==202 and len(train)==1822
 rng.shuffle(rows);rng.shuffle(train);rng.shuffle(val)
 assert not {r['task_id']for r in train}&{r['task_id']for r in val}
 for name,data in [('all2024',rows),('train1822',train),('val202',val)]:pq.write_table(pa.Table.from_pylist(data),O/'prepared'/(name+'.parquet'),compression='zstd')
 manifest={'pairs':2024,'source_sha256':sha(B/'accepted-partial.parquet'),'max_sequence_tokens':max(len(r[s+'_input_ids'])for r in rows for s in ['chosen','rejected']),
 'tokenizer_sha256':sha(O/'prepared/tokenizer.json'),'template_sha256':sha(O/'prepared/chat_template.jinja'),
 'split':{'seed':20261205,'train_pairs':1822,'val_pairs':202,'task_overlap':0,'source_overlap':0,'prompt_overlap':0,'train_pair_ids':[r['pair_id']for r in train],'val_pair_ids':[r['pair_id']for r in val],'train_types':dict(collections.Counter(r['negative_type']for r in train)),'val_types':dict(collections.Counter(r['negative_type']for r in val))},
 'prepared_sha256':{n+'.parquet':sha(O/'prepared'/(n+'.parquet'))for n in ['all2024','train1822','val202']},'retokenized':False,'truncated':False,'positive_unchanged':True}
 dump(O/'prepared/manifest.json',manifest)
 c=json.loads((D/'config.json').read_text());c.update(source_dataset='../evidence/flash-dpo2048-20261205/accepted-partial.parquet',train_file='train1822.parquet',val_file='val202.parquet',gradient_accumulation_steps=16,seed=20261205,eval_steps=8,formal_save_steps=8)
 dump(O/'config.json',c)
 p=O/'preflight.py';p.write_text(p.read_text().replace("cert['branches']==1000","cert['branches']==2*manifest['pairs']"),encoding='utf-8')
 launch=O/'launch_smoke.sh';launch.write_text(launch.read_text().replace('export CUDA_LAUNCH_BLOCKING=1','export CUDA_LAUNCH_BLOCKING=0').replace('training_timeout=14400','training_timeout=21600').replace('guard_minutes=255','guard_minutes=375').replace('stage="DPO_${mode}"','stage="DPO2024_${mode}"'),encoding='utf-8')
 sample=random.Random(7112024).sample(rows,10);dump(O/'reports/sample10.json',[{'pair_id':r['pair_id'],'subtype':r['negative_type'],'task_id':r['task_id'],'tokens':r['chosen_scored_tokens']}for r in sample])
 with (O/'reports/sample10.txt').open('w',encoding='utf-8')as f:
  for r in sample:
   m=metadata[r['pair_id']];pn=r['prompt_length'];f.write('\nPAIR '+r['pair_id']+' '+r['negative_type']+' '+str(r['chosen_scored_tokens'])+'\n')
   for s in ['chosen','rejected']:
    text=(B/'pairs'/r['pair_id']/(s+'.txt')).read_text(encoding='utf-8');prefix=(B/'pairs'/r['pair_id']/'chosen.txt').read_text(encoding='utf-8');from tokenizers import Tokenizer
    tok=Tokenizer.from_file(str(O/'prepared/tokenizer.json'));tail=tok.decode(r[s+'_input_ids'][pn:],skip_special_tokens=False)
    f.write(s+'\n'+tail[:1300]+'\n[MIDDLE]\n'+tail[len(tail)//2:len(tail)//2+800]+'\n[END]\n'+tail[-600:]+'\n')
 print(json.dumps({'train':1822,'val':202,'max_tokens':manifest['max_sequence_tokens'],'global_batch':32,'steps':57}))
if __name__=='__main__':main()
