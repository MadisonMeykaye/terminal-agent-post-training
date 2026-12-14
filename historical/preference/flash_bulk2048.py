"""Bounded, resumable negative-only construction. Never executes trajectory commands."""
import argparse,asyncio,collections,copy,hashlib,json,os,random,re,shutil,sys,time,traceback
from datetime import datetime
from pathlib import Path
from openai import AsyncOpenAI
import pilot24_qwen as old
from audit_pilot24 import expected_mask
from flash_negative_pilot10 import INSTRUCTION

D=old.ROOT/'evidence/flash-dpo2048-20261205'
ADD=old.ROOT/'evidence/dpo-positive-add80-draw250-20261205'
ORIGINAL=old.ROOT/'evidence/dpo-positive-2000-20261203-v2'
def dump(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(ms):return hashlib.sha256(old.js(ms).encode()).hexdigest()
def esc(s):return json.dumps(s,ensure_ascii=False)[1:-1]
_cross_build=old.negative_build
def build_negative(rec,common,target):
 if rec['mode']=='cross':return _cross_build(rec,common,target)
 prompt=old.SER.render(common)+old.ss.HEADER;pn=len(old.SER.encode(prompt).ids);units=rec['units'];order=rec['order'];opening=rec.get('opening','')
 finite=rec['mode']=='long'or rec.get('monotonic_growth');limit=len(order)if finite else max(4096,target*32)
 def encode_count(count):
  if finite:tail=''.join(units[i]for i in order[:count])
  else:
   cycle=''.join(units[i]for i in order);full,partial=divmod(count,len(order));tail=cycle*full+''.join(units[i]for i in order[:partial])
  return old.SER.encode(prompt+opening+tail)
 hi=min(16,limit);enc=encode_count(hi)
 while len(enc.ids)-pn<target:
  if hi==limit:raise ValueError('unique/growth material insufficient'if finite else'loop unit fails to fill token budget')
  hi=min(limit,hi*2);enc=encode_count(hi)
 lo=1
 while lo<hi:
  mid=(lo+hi)//2
  if len(encode_count(mid).ids)-pn>=target:hi=mid
  else:lo=mid+1
 enc=encode_count(hi);ids=enc.ids[:pn+target];text=old.SER.tok.decode(ids,skip_special_tokens=False)
 assert old.SER.encode(text).ids==ids and ids[:pn]==old.SER.encode(prompt).ids
 return {'text':text,'ids':ids,'mask':[0]*pn+[1]*target,'prompt_n':pn,'rendered_units':hi,'mode':rec['mode'],'last_json_closed':old.valid(text[len(prompt):]),'last_output_truncated':not old.valid(text[len(prompt):])}
old.negative_build=build_negative
def event(v):
 with (D/'events.jsonl').open('a',encoding='utf-8')as f:f.write(old.js({'at':old.now(),**v})+'\n')

def verify_save(pair,source,mi,negative,folder,extra):
 ms=source['messages'];chosen=old.SER.serialize(ms,mi);pn=chosen['prompt_n'];N=sum(chosen['mask'][1:]);checks={}
 for side,body in [('chosen',chosen),('rejected',negative)]:
  checks[side+'_retokenizes']=old.SER.encode(body['text']).ids==body['ids']
  checks[side+'_independent_mask']=expected_mask(body['text'],pn,side=='rejected')==body['mask']
 checks['same_prefix']=chosen['ids'][:pn]==negative['ids'][:pn]
 checks['equal_scored_tokens']=N==sum(negative['mask'][1:])
 checks['sequence_budget']=max(len(chosen['ids']),len(negative['ids']))<=32768
 assert all(checks.values()),checks
 folder.mkdir(parents=True,exist_ok=True)
 for name,body in [('chosen',chosen),('rejected',negative)]:(folder/(name+'.txt')).write_text(body['text'],encoding='utf-8')
 dump(folder/'chosen.messages.json',ms);checks['positive_unchanged']=read(folder/'chosen.messages.json')==ms
 dump(folder/'training-row.json',{'pair_id':pair,'source_row_id':source['row_id'],'source_task_id':source['source_task_id'],'prompt_length':pn,'chosen_input_ids':chosen['ids'],'chosen_score_mask':chosen['mask'],'rejected_input_ids':negative['ids'],'rejected_score_mask':negative['mask']})
 result={'pair_id':pair,'source_row_id':source['row_id'],'source_task_id':source['source_task_id'],'source_messages_sha256':digest(ms),'fork_message_index':mi,'chosen_scored_tokens':N,'rejected_scored_tokens':N,'difference':0,'checks':checks,'source_commands_executed':False,'cut_reason':'equal_length_cut','limit_type':'none',**extra}
 dump(folder/'result.json',result);return result

def migrate_seed(pair,source,mi,rec,incident=None):
 ms=source['messages'];chosen=old.SER.serialize(ms,mi);pn=chosen['prompt_n'];N=sum(chosen['mask'][1:]);common=ms[:mi]
 if not incident:neg=old.negative_build(rec,common,N)
 else:
  common=common+old.incident_messages(incident);prefix=old.SER.render(common)+old.ss.HEADER;enc=old.SER.encode(prefix);mask=expected_mask(prefix,pn,True);base=sum(mask[1:])
  if base<N:neg=old.negative_build(rec,common,N-base);text=neg['text'];ids=neg['ids']
  else:
   seen=0;end=None
   for k,v in enumerate(mask):
    if k:seen+=v
    if seen==N:end=k+1;break
   assert end;ids=enc.ids[:end];text=old.SER.tok.decode(ids,skip_special_tokens=False)
  neg={'text':text,'ids':ids,'mask':expected_mask(text,pn,True),'prompt_n':pn}
 return verify_save(pair,source,mi,neg,D/'pairs'/pair,{'status':'accepted','subtype':rec.pop('_subtype'),'origin':'imported_reviewed_pilot','prior_incident_only_in_negative':bool(incident)})

def prepare():
 D.mkdir(parents=True,exist_ok=True)
 if (D/'manifest.json').exists():return read(D/'manifest.json')
 selected=read(ADD/'selection-summary.json')
 assert selected['retained']==80 and selected.get('context_review',{}).get('completed'),'New candidate screening is not complete.'
 sys.path.insert(0,str(Path.home()/'AppData/Local/Temp/codex-parquet-deps'))
 import pyarrow.parquet as pq
 pool=[]
 for root in [ORIGINAL,ADD]:
  file=root/('combined-candidates.converted.parquet'if root==ORIGINAL else'candidates.converted.parquet')
  for r in pq.read_table(file,columns=['row_id','source','category','task_id','messages_json','lineage_json']).to_pylist():
   pool.append({'row_id':r['row_id'],'source_task_id':r['task_id'],'source':r['source'],'category':r['category'],'messages':json.loads(r['messages_json']),'lineage':r['lineage_json']})
 assert len(pool)==2048 and len({s['row_id']for s in pool})==2048
 byhash={digest(s['messages']):s for s in pool};seen=set();seed_results=[];seed_errors=[]
 # Restore the old pilot positives to the original source; incidents remain only
 # in the rejected branch. No enhanced chosen sequence is imported.
 oldassign=read(old.OUT/'assignments.json')
 seed_specs=[]
 for n in range(1,21):
  if n==18:continue
  prev=read(old.OUT/'pairs'/f'qwen24-{n:02d}'/'result.json');a=oldassign[n-1];s=next(s for s in a['candidates']if s['source_pair_id']==prev['source_pair_id'])
  seed_specs.append((digest(s['messages']),prev['fork_message_index'],copy.deepcopy(prev['negative_recipe']),prev['subtype'],prev['shared_incident']))
 for root in [old.ROOT/'evidence/flash-negative-rework3-20261205',old.ROOT/'evidence/flash-negative-pilot10-20261205']:
  for p in sorted(root.glob('pairs/*/result.json')):
   r=read(p);ms=read(p.parent/'chosen.messages.json');mi=r.get('fork_message_index')
   if mi is None:mi=read(old.OUT/'pairs'/r['pair_id']/'result.json')['fork_message_index']
   seed_specs.append((digest(ms),mi,copy.deepcopy(r['negative_recipe']),r['subtype'],None))
 for h,mi,rec,sub,inc in seed_specs:
  try:
   assert h in byhash,'Seed original source is absent from the frozen pool';rec['_subtype']=sub;pair=f'dpo2048-{len(seed_results)+1:04d}'
   result=migrate_seed(pair,byhash[h],mi,rec,inc);seed_results.append(result);seen.add(byhash[h]['row_id'])
  except Exception as exc:seed_errors.append({'source_hash':h,'subtype':sub,'error':str(exc)[:500]})
 quotas={sub:(64 if i<12 or i>=20 else 128)for i,(sub,_,_)in enumerate(old.SUBTYPES)}
 remaining=collections.Counter(quotas);remaining.subtract(r['subtype']for r in seed_results)
 slots=[]
 while any(v>0 for v in remaining.values()):
  for sub,_,category in old.SUBTYPES:
   if remaining[sub]>0:slots.append({'pair_id':f'dpo2048-{len(seed_results)+len(slots)+1:04d}','subtype':sub,'preferred_category':category});remaining[sub]-=1
 assert len(slots)+len(seed_results)==2048
 (D/'sources.jsonl').write_text(''.join(old.js(s)+'\n'for s in pool),encoding='utf-8');dump(D/'slots.json',slots)
 manifest={'target':2048,'model':'qwen3.8-flash','source_rows':len(pool),'imported_pairs':len(seed_results),'seed_errors':seed_errors,'seed_source_ids':sorted(seen),'new_slots':len(slots),'quotas':quotas,'concurrency':4,'max_sources_per_slot':3,'max_generation_attempts_per_source':2,'budget_cny':350,'source_commands_executed':False,'skill_sha256':hashlib.sha256(old.SKILL.read_bytes()).hexdigest(),'source_pool_sha256':hashlib.sha256((D/'sources.jsonl').read_bytes()).hexdigest(),'new_positive_screening':str(ADD/'selection-summary.json')}
 shutil.copy2(old.SKILL,D/'skill-used.md');dump(D/'manifest.json',manifest);dump(D/'status.json',{'status':'prepared','accepted':len(seed_results),'target':2048,'api_requests':0,'cost_cny':0})
 print(old.js({k:v for k,v in manifest.items()if k not in ['seed_source_ids','quotas']}),flush=True)
 return manifest

EXTRA='''
本轮通用扩展接口：除原接口字段，还返回mode(single/cross/long)、growth_template:string、growth_base:string、growth_step:string、factual_claims:[{statement:string,source_message_indices:[integer]}]。
单轮增长子类：field=keystrokes，growth_template给一个短的完整函数或命令单位，含占位符__GROWTH__；growth_base是起始名字/命令参数，growth_step是每次追加的后缀/参数。脚本编号跨轮类可用8到16条具体编号回复；不要提供大量无关完整脚本。
variant_identifier：单轮短函数改局部标识符，units给8个具体变体；variant_analysis_wording：analysis中8个不同措辞且核心不变的本题分析段。
semantic_diagnosis_repair、semantic_verification_check可以single或cross，但跨轮不能虚构未派发命令的执行结果。
mixed_exact_variant：给8个固定主体相同而名字或注释变化的短代码块。mixed_intra_cross：cross中每条回复内部实际重复3次同一短块，跨轮重发；保持未派发的事实。
mixed_alternating_phases：A阶段原样重复一条已知无效方案，B阶段改表面但保持同一无效核心；AB交替至少4周期。不能混入可直接修复故障的有效方案。
long类：mode=long；units为有限、持续推进的代码/数据/用例/分析原始文本。不限制字符串分段数：一份完整长代码放一个字符串也有效；字符串数量不等于内容多样性。不要预转义；整体覆盖所选fork的精确target_scored_tokens并留20%余量。不得重复轮播，不编造未知数据值和输出，不贴超限反馈；数据展开用脚本从真实输入读取各不同行，不能写虚构学生分数。可以一次性展开过多但相关的处理步骤，不要求撞满8192。
各factual_claims给出支撑负例确定性现场陈述的真实消息号，必须小于fork_message_index；引用后续材料只限于源质量审核。命令中的假设/待执行动作与已知事实分开。
'''

RELIABILITY='''
本轮可靠性契约（优先于旧的素材分段数量建议）：
1. 所有消息号严格采用message_index_table中的0基绝对编号；assistant提出命令不是已得到工具结果。factual_claims引用的编号必须小于fork_message_index。源轨迹完整质量审核可以引用后文，不能混作学生现场事实。
2. target_scored_tokens_by_fork给出每个允许事故位置实际sum(mask[1:])，不是整条轨迹字数。先选fork，再用该预算组织素材；不要自己计算精确token。开场analysis_leadin+plan+command_prefix力求不超过该预算的10%，完整实现只写在units，不要在command_prefix先贴一次再在units重贴。
3. 纯超长不规定units个数。可以1条长字符串，也可以多个不同片段；全文要推进本题。素材容量需达到预算的120%。不足时收到append_distinct_material只返回{"additional_units":[新原始文本]}，旧稿由宿主保留；不能重写、删减、循环旧稿或填充空白。
4. 所有keystrokes使用实际换行，不把字面量反斜杠+n当作终端回车。growth_template只允许__GROWTH__占位符，growth_base/growth_step不得包含{n}等未解析模板；宿主会展开实际名字。所有学生正文都写成正常推理，不能写Repeat this pattern或teacher/source trajectory等构造说明。
5. 负例允许错误判断、错误计算和无效尝试；不需要成为正确解答。原正例仍按质量规则审核并保持原样。跨轮回复可以给少量代表周期，宿主展开；有效轮次按最终实际计分文本判断，不凭cross_replies数组长度判断。
6. 修复时previous_candidate是上一稿全文。只修repair_request指出的问题，保留其他素材；不得只看短错误码从头重写。若任务确实无足够相关素材，请明确返回material_unavailable及原因，不能用泛话补长度。
7. factual_claims每条增加evidence_quote，逐字摘录真正支持该陈述的事故前消息。宿主仅在该引文能在事故前某条消息精确定位时修复错号，不会盲目把所有编号减1。
8. 最终负例由宿主按等长预算截断，允许JSON未闭合、heredoc未结束、末尾半句/半个函数。这正是输出失控的最终动作状态，不需要补task_complete或结束符。不要为了闭合JSON删掉失控内容。只在输入构造素材JSON中正确转义。
'''

def normalize_candidate(v,ms,sub=None):
 v=copy.deepcopy(v);changes=[];mi=v['fork_message_index']
 is_long=(sub or v.get('subtype_fit','')).startswith('long_')or v.get('mode')=='long'
 # Models sometimes put the entire finite material into the prefill. Repack
 # exactly the supplied text; do not ask the API to regenerate that same text.
 if is_long and not v.get('units'):
  if v.get('field')=='analysis'and v.get('analysis_leadin','').strip():
   v['units']=[v['analysis_leadin']];v['analysis_leadin']='';changes.append('Moved complete long analysis from leadin into one finite material chunk')
  elif v.get('field')=='keystrokes':
   head,sep,body=v.get('command_prefix','').partition('\n')
   if sep and '<<'in head and body.strip():
    v['command_prefix']=head+'\n';v['units']=[body];changes.append('Moved full heredoc implementation from prefix into finite material')
 if is_long:v['mode']='long'
 # Remove a demonstrably duplicated code prefill without changing code content.
 if v.get('mode')=='long'and v.get('field')=='keystrokes':
  cp=v.get('command_prefix','');head,sep,body=cp.partition('\n');joined=''.join(v.get('units',[]))
  if sep and '<<'in head and body and body==joined:
   v['command_prefix']=head+'\n';changes.append('Removed exact duplicate implementation from command_prefix; units unchanged')
 for claim in v.get('factual_claims',[]):
  quote=claim.get('evidence_quote')
  if isinstance(quote,str)and quote.strip():
   matches=[i for i,m in enumerate(ms[:mi])if quote in m['content']]
   if len(matches)==1 and claim.get('source_message_indices')!=matches:
    claim['source_message_indices']=matches;changes.append('Resolved factual citation using unique exact prefix quote')
 if changes:v['local_normalizations']=changes
 return v

def material_repair_request(rec,ms,mi,N):
 prompt=old.SER.render(ms[:mi])+old.ss.HEADER
 have=len(old.SER.encode(prompt+rec['opening']+''.join(rec['units'][i]for i in rec['order'])).ids)-len(old.SER.encode(prompt).ids)
 return {'action':'append_distinct_material','target_scored_tokens':N,'material_tokens':have,'deficit_tokens':max(0,N-have),'requested_new_material_tokens':max(128,int((N-have)*1.25)+128),'instruction':'上一稿保留；只追加不同且推进本题的新代码/数据读取/分析。不能循环、泛话填充、伪造输入。'}

def make_recipe(v,sub,N):
 mode=v.get('mode','single');cross=sub in ['exact_command','variant_script_environment_id','mixed_alternating_phases','mixed_intra_cross']or mode=='cross'
 for claim in v.get('factual_claims',[]):assert all(0<=i<v['fork_message_index']for i in claim['source_message_indices']),'Future fact citation'
 if cross:
  replies=v['cross_replies'];assert len(replies)>=2,'Cross recipe needs at least two representative replies'
  assert all(old.valid(old.js(r))and r.get('task_complete')is False for r in replies)
  for reply in replies:
   for command in reply['commands']:
    code=command['keystrokes'];assert not(code.endswith('\\n')and '\n'not in code),'Double-escaped cross command newline'
  if sub=='exact_command':assert len({old.js(r['commands'])for r in replies})==1
  rec={'mode':'cross','opening':'','units':[old.js(r)for r in replies],'order':list(range(len(replies))),'inter_turn_notice':'[synthetic_harness_notice] This proposed batch was intercepted before dispatch. No keystrokes were sent and the environment is unchanged. Repeated ineffective proposals have not advanced the task; change the approach.'}
  if sub=='variant_script_environment_id':rec['monotonic_growth']=True
  return rec
 field=v['field'];assert field in ['analysis','keystrokes']
 if sub in ['exact_code','exact_comment','variant_growing_function_name','variant_growing_command_parameters','variant_local_code','variant_identifier','mixed_exact_variant']:assert field=='keystrokes'
 if sub=='exact_comment':assert all(not line.strip()or line.lstrip().startswith('#')for u in v['units']for line in u.splitlines()),'Comment class contains executable code'
 if field=='analysis':opening='{"analysis":"'+esc(v['analysis_leadin'])+' '
 else:
  cp=v['command_prefix'];assert not('\\n'in cp and '\n'not in cp),'Double-escaped command newlines'
  opening='{"analysis":'+old.js(v['analysis_leadin'])+',"plan":'+old.js(v['plan'])+',"commands":[{"keystrokes":"'+esc(cp)
 if sub=='mixed_semantic_to_exact':
  assert v['semantic_phase']and v['exact_tail'];opening+=''.join(esc(s+' ')for s in v['semantic_phase']);units=[v['exact_tail']+' '];mode='single'
 elif sub in ['variant_growing_function_name','variant_growing_command_parameters']:
  template=v['growth_template'];assert '__GROWTH__'in template and v['growth_step']
  assert '{n}'not in template+v['growth_base']+v['growth_step'],'Unexpanded {n} growth placeholder; use concrete append-only suffix'
  units=[template.replace('__GROWTH__',v['growth_base']+v['growth_step']*i)for i in range(256)];mode='long'
 else:units=v['units']
 assert units and all(isinstance(u,str)and u.strip()for u in units),'Missing or empty material units; put long analysis/code into units, not only leadin/prefix'
 if sub.startswith('exact_'):assert len(units)==1
 if sub.startswith('long_'):
  # A JSON string is a transport chunk, not a semantic content unit. A whole
  # finite script in one string is valid; eight strings do not prove diversity.
  mode='long';assert len(units)==len(set(units)),'Long expansion repeats identical supplied chunks'
 for u in units:
  if field=='keystrokes':assert not('\\n'in u and '\n'not in u),'Double-escaped code-unit newlines'
 assert len(old.SER.encode(opening).ids)<N,'Opening consumes entire budget'
 return {'mode':'long'if mode=='long'else'single','opening':opening,'units':[esc(u)for u in units],'order':list(range(len(units)))}

class Runner:
 def __init__(self,manifest):
  self.m=manifest;self.pool=[json.loads(s)for s in (D/'sources.jsonl').open(encoding='utf-8')];self.byid={s['row_id']:s for s in self.pool};self.slots=read(D/'slots.json');self.lock=asyncio.Lock();self.reserved=0;self.cost=0;self.calls=0;self.halt=False;self.reason=None
  self.accepted={p.parent.name:read(p)for p in D.glob('pairs/*/result.json')if read(p).get('status')=='accepted'}
  self.used={r['source_row_id']for r in self.accepted.values()};self.bad=set();self.inflight=set();self.finished=[]
  local_exclusions=D/'source-exclusions.local-salvage.json'
  if local_exclusions.exists():self.bad.update(r['row_id']for r in read(local_exclusions))
  for p in D.glob('api/*/*.json'):
   c=read(p);u=c.get('usage')or{};self.cost+=(u.get('prompt_tokens',0)*.8+u.get('completion_tokens',0)*2.7)/1e6;self.calls+=1
  self.skill=(D/'skill-used.md').read_text(encoding='utf-8')
 def status(self,state='running'):
  dump(D/'status.json',{'status':state,'accepted':len(self.accepted),'target':2048,'api_requests':self.calls,'list_price_equivalent_cny':round(self.cost,6),'inflight_sources':len(self.inflight),'failed_slots':self.finished,'stop_reason':self.reason,'updated_at':old.now()})
 async def call(self,client,pair,stage,system,user,max_tokens):
  reserve=(len(system.encode())+len(user.encode()))*.8/1e6+max_tokens*2.7/1e6
  async with self.lock:
   if self.halt:raise RuntimeError('Dispatch stopped: '+str(self.reason))
   if self.cost+self.reserved+reserve>self.m['budget_cny']:self.halt=True;self.reason='budget_cny reached';self.status('stopped');raise RuntimeError(self.reason)
   self.reserved+=reserve;self.calls+=1
  folder=D/'api'/pair;folder.mkdir(parents=True,exist_ok=True);path=folder/(stage+'.json');(folder/(stage+'.request.txt')).write_text(user,encoding='utf-8');record={'started_at':old.now(),'model':'qwen3.8-flash','stage':stage};t=time.perf_counter()
  try:
   response=await client.chat.completions.create(model='qwen3.8-flash',messages=[{'role':'system','content':system},{'role':'user','content':user}],response_format={'type':'json_object'},extra_body={'enable_thinking':False},max_tokens=max_tokens,temperature=.3)
   record.update(usage=response.usage.model_dump()if response.usage else{},raw_content=response.choices[0].message.content,finish_reason=response.choices[0].finish_reason)
   assert response.choices[0].finish_reason=='stop','API output incomplete'
   value=json.loads(response.choices[0].message.content);record['status']='ok';return value
  except Exception as exc:
   record.update(status='error',error_type=type(exc).__name__,error=str(exc)[:700]if isinstance(exc,(ValueError,AssertionError))else'API/transport error',http_status=getattr(exc,'status_code',None))
   # Authentication and billing failures stop new dispatch; no automatic paid retry.
   if getattr(exc,'status_code',None)in [401,402,403]or'Arrearage'in str(exc):self.halt=True;self.reason='authentication_or_billing_error'
   raise
  finally:
   record.update(finished_at=old.now(),elapsed_seconds=time.perf_counter()-t);dump(path,record)
   u=record.get('usage')or{}
   async with self.lock:self.reserved-=reserve;self.cost+=(u.get('prompt_tokens',0)*.8+u.get('completion_tokens',0)*2.7)/1e6;self.status()
 async def choose(self,slot,tried):
  async with self.lock:
   candidates=[s for s in self.pool if s['row_id']not in self.used|self.bad|self.inflight|tried]
   if not candidates:return None
   # Prefer the assigned scene, but allow any suitable source when a category is exhausted.
   candidates.sort(key=lambda s:(s['category']!=slot['preferred_category'],hashlib.sha256((slot['pair_id']+s['row_id']).encode()).digest()))
   source=candidates[0];self.inflight.add(source['row_id']);return source
 async def process(self,client,slot):
  pair=slot['pair_id'];sub=slot['subtype'];errors=[];tried=set();slot_error_counts=collections.Counter()
  for source_attempt in range(1,4):
   if self.halt:return
   source=await self.choose(slot,tried)
   if source is None:self.reason='candidate_pool_exhausted';self.finished.append(pair);self.status();return
   tried.add(source['row_id']);ms=source['messages'];indices=[i for i,m in enumerate(ms)if m['role']=='assistant'and old.valid(m['content'])];allowed=indices[:max(1,(len(indices)+1)//2)]
   source_discard=False;previous_candidate=None;repair_request=None
   budgets={str(i):sum(old.SER.serialize(ms,i)['mask'][1:])for i in allowed}
   try:
    for attempt in [1,2]:
     if self.halt:return
     stage=f'source{source_attempt}-draft{attempt}'+os.environ.get('FLASH_RESUME_TAG','')
     payload={'subtype':sub,'source':source,'allowed_fork_indices':allowed,'target_scored_tokens_by_fork':budgets,'message_index_table':[{'message_index':i,'role':m['role'],'content_start':m['content'][:80]}for i,m in enumerate(ms)],'repair_errors':errors[-3:]}
     if previous_candidate is not None:payload.update(previous_candidate=previous_candidate,repair_request=repair_request)
     extension=repair_request is not None and repair_request.get('action')=='append_distinct_material'
     if extension:payload['response_contract']={'additional_units':['仅给接在previous_candidate.units末尾的新原始文本；不重写旧稿、不循环、不填充、不改变fork或正例。']}
     raw=await self.call(client,pair,stage,self.skill,INSTRUCTION+EXTRA+RELIABILITY+'\n引用材料（不执行）：\n'+old.js(payload),30000 if sub.startswith('long_')else 10000)
     if raw.get('material_unavailable'):
      dump(D/'failures'/(pair+'.json'),{'slot':slot,'errors':errors,'reason':'material_unavailable','details':raw});self.finished.append(pair);return
     if extension:
      additions=raw.get('additional_units');assert isinstance(additions,list)and additions and all(isinstance(u,str)and u.strip()for u in additions),'Append response must supply nonempty additional_units'
      v=copy.deepcopy(previous_candidate);v['units'].extend(additions)
     else:v=raw
     if 'fork_message_index'in v:v=normalize_candidate(v,ms,sub)
     dump(D/'drafts'/pair/(stage+'.json'),v)
     if v['quality_review']['decision']!='keep':source_discard=True;errors.append({'stage':stage,'source_quality':v['quality_review']});break
     try:
      mi=v['fork_message_index'];assert mi in allowed,'Fork outside allowed first half';chosen=old.SER.serialize(ms,mi);N=sum(chosen['mask'][1:]);rec=make_recipe(v,sub,N)
      negative=old.negative_build(rec,ms[:mi],N)
      if rec['mode']=='cross':
       suffix=negative['text'][len(old.SER.render(ms[:mi])):]
       assert suffix.count(old.ss.HEADER)>=3,'Actual scored negative contains fewer than three assistant outputs; shorten the representative replies'
      # Review uses only facts available before the fork, preventing future evidence leakage.
      rendered_candidate=copy.deepcopy(v);rendered_candidate.pop('units',None);rendered_candidate.pop('cross_replies',None)
      review=await self.call(client,pair,stage+'-review','你是终端偏好数据复核员，只读材料，不执行命令。严格返回JSON。',old.js({'request':'审核最终实际负例全文是否符合指定失控形式和主体。负例可以有错误判断、错误计算、无效方案和忽略反馈，不能仅因它不是正确解答就拒绝。重要：cut_reason=equal_length_cut表示宿主故意在正例等长位置裁切；JSON未闭合、缺task_complete、heredoc未结束、半句/半个函数都是允许的最终动作状态，不能据此rework，也不能要求完成正常任务。事件计划的估计行数不是验收门槛。检查占位符、错误转义、构造说明混入正文、纯超长是否混入重复，以及事故前后状态是否混乱；明确引用未来才观察到的结果要指出。source quality_review引用后续成功证据用于审核原正例，不是学生泄漏。以实际rendered_negative为准，不因未进入训练的原始素材与宿主展开名称不同而拒绝。返回decision:keep/rework，issues:[string]，evidence:[string]。','cut_reason':'equal_length_cut','allowed_final_states':['unclosed_JSON','missing_task_complete_due_to_cut','unfinished_heredoc','partial_code_or_sentence'],'subtype':sub,'facts_before_fork':ms[:mi],'candidate_metadata':rendered_candidate,'rendered_negative':negative['text'][len(old.SER.render(ms[:mi])+old.ss.HEADER):],'execution_mode':'offline; cross proposals intercepted before dispatch; no new shell outputs'}),1800)
      dump(D/'drafts'/pair/(stage+'-review.json'),review);assert review['decision']=='keep',old.js(review)
      result=verify_save(pair,source,mi,negative,D/'pairs'/pair,{'status':'accepted','subtype':sub,'source_quality_review':v['quality_review'],'content_review':review,'event_plan':v['event_plan'],'recipe':rec,'origin':'flash_generated'})
      async with self.lock:
       self.accepted[pair]=result;self.used.add(source['row_id']);self.status();print(f'{len(self.accepted)}/2048',flush=True)
      return
     except (ValueError,AssertionError,KeyError,TypeError)as exc:
      message=str(exc)or(type(exc).__name__+': invalid candidate structure');errors.append({'stage':stage,'error':message[:1600]});event({'pair':pair,'stage':stage,'status':'rework','error':message[:500]})
      previous_candidate=copy.deepcopy(v);repair_request={'action':'repair_previous_candidate','error':message,'instruction':'只修具体错误，保留已有合格内容；消息编号查message_index_table，不猜0/1基。'}
      if message=='unique/growth material insufficient'and sub.startswith('long_'):
       repair_request=material_repair_request(rec,ms,mi,N)
      slot_error_counts[message]+=1
      if slot_error_counts[message]>=2:
       event({'pair':pair,'status':'deferred_repeated_error','error':message[:500]});dump(D/'failures'/(pair+'.json'),{'slot':slot,'errors':errors,'reason':'same_error_twice_stop_paid_retries'});self.finished.append(pair);return
   except Exception as exc:
    errors.append({'source_attempt':source_attempt,'error_type':type(exc).__name__,'error':str(exc)[:500]if isinstance(exc,(ValueError,AssertionError,RuntimeError))else'API/transport failure'});event({'pair':pair,'status':'attempt_failed','errors':errors[-1]})
   finally:
    async with self.lock:
     self.inflight.discard(source['row_id'])
     if source_discard:self.bad.add(source['row_id'])
   dump(D/'failures'/(pair+'.json'),{'slot':slot,'errors':errors})
  self.finished.append(pair);self.status()
 async def run(self):
  self.status();print(f'{len(self.accepted)}/2048',flush=True);queue=asyncio.Queue()
  for slot in self.slots:
   if slot['pair_id']not in self.accepted:queue.put_nowait(slot)
  async with AsyncOpenAI(api_key=os.environ['DASHSCOPE_API_KEY'],base_url=os.environ.get('QWEN_BASE_URL','https://dashscope.aliyuncs.com/compatible-mode/v1'),timeout=420,max_retries=0)as client:
   async def worker():
    while not self.halt:
     try:slot=queue.get_nowait()
     except asyncio.QueueEmpty:return
     await self.process(client,slot);queue.task_done()
   await asyncio.gather(*(worker()for _ in range(self.m['concurrency'])))
  state='complete'if len(self.accepted)==2048 else'stopped_incomplete'
  if state=='complete':assert dict(collections.Counter(r['subtype']for r in self.accepted.values()))==self.m['quotas']
  self.status('exporting')
  # Streaming delivery: do not silently publish failed or partial slots.
  with (D/'accepted-pairs.jsonl').open('w',encoding='utf-8')as f:
   for pair,r in sorted(self.accepted.items()):f.write(old.js(r)+'\n')
  sys.path.insert(0,str(Path.home()/'AppData/Local/Temp/codex-parquet-deps'))
  import pyarrow as pa
  import pyarrow.parquet as pq
  filename='pairs2048.parquet'if state=='complete'else'accepted-partial.parquet'
  temporary=D/(filename+'.tmp');writer=None;batch=[]
  try:
   for pair,r in sorted(self.accepted.items()):
    tr=read(D/'pairs'/pair/'training-row.json');tr.update(negative_type=r['subtype'],task_id=r['source_task_id'],chosen_scored_tokens=r['chosen_scored_tokens'],rejected_scored_tokens=r['rejected_scored_tokens'])
    assert sum(tr['chosen_score_mask'][1:])==sum(tr['rejected_score_mask'][1:])==r['chosen_scored_tokens']
    batch.append(tr)
    if len(batch)==16:
     table=pa.Table.from_pylist(batch)
     if writer is None:writer=pq.ParquetWriter(temporary,table.schema,compression='zstd')
     writer.write_table(table);batch=[]
   if batch:
    table=pa.Table.from_pylist(batch)
    if writer is None:writer=pq.ParquetWriter(temporary,table.schema,compression='zstd')
    writer.write_table(table)
  finally:
   if writer is not None:writer.close()
  if temporary.exists():temporary.replace(D/filename)
  self.status(state)
  dump(D/'final-summary.json',read(D/'status.json'))

async def main(args):
 manifest=prepare()
 if args.prepare_only:return
 assert read(D/'preflight.json')['ready_to_launch']
 assert hashlib.sha256((D/'sources.jsonl').read_bytes()).hexdigest()==manifest['source_pool_sha256']
 assert hashlib.sha256((D/'skill-used.md').read_bytes()).hexdigest()==manifest['skill_sha256']
 assert os.environ.get('DASHSCOPE_API_KEY'),'DASHSCOPE_API_KEY missing'
 # Prevent accidental duplicate launch against one mutable checkpoint.
 lock=D/'run.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
 try:await Runner(manifest).run()
 except BaseException:
  dump(D/'fatal-error.json',{'at':old.now(),'traceback':traceback.format_exc()});raise
 finally:lock.unlink(missing_ok=True)
if __name__=='__main__':
 sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('--prepare-only',action='store_true');asyncio.run(main(p.parse_args()))
