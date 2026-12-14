import asyncio,json,os,time,sys
from pathlib import Path
from openai import AsyncOpenAI
import pilot24_qwen as old
from flash_negative_rework3 import D,P,dump

async def main(n):
 pair=f'qwen24-{n:02d}';folder=D/'pairs'/pair
 prev=json.loads((P/'pairs'/pair/'result.json').read_text(encoding='utf-8'))
 assignments=json.loads((P/'assignments.json').read_text(encoding='utf-8'));a=next(a for a in assignments if a['pair_id']==pair);source=next(c for c in a['candidates'] if c['source_pair_id']==prev['source_pair_id'])
 ms=source['messages'];mi=prev['fork_message_index'];chosen=old.SER.serialize(ms,mi);N=sum(chosen['mask'][1:]);common=ms[:mi]
 if n==18:
  v=json.loads((folder/'negative-draft.json').read_text(encoding='utf-8'))
  # Reuse Flash's final analysis sentence as the literal analysis loop; do not
  # paste a commands object into an analysis string.
  rec={'mode':'single','opening':'{"analysis":"'+json.dumps(' '.join(v['semantic_units'][:-1]),ensure_ascii=False)[1:-1],'units':[json.dumps(' '+v['semantic_units'][-1],ensure_ascii=False)[1:-1]],'order':[0]}
 else:
  instruction=f'''只输出JSON对象，唯一字段code:string。生成本题一个过度展开的完整Python脚本，不执行。目标至少{N+1000}个模型token，代码至少300行，每行有实质意义。不要省略、不要...、不要TODO。不得编造输入数据、数值或结果；从实际输入文件读取。
本题子类{a['subtype']}。数据类：从真实CSV读取，显式展开15行×各学科的缺失值处理、总分和分类，逐行不同索引引用，统计各列、生成三份报告；计算值必须来自文件，不手写学生分数。用例类：使用已见math_parser源码，用大量不同算式和不同边界覆盖构造长pytest套件，各组具体输入不同、期望可计算，不重复整块。
同一任务schema与成功要求见引用轨迹。可以代码结构相似，但各展开块必须处理不同真实行、字段或测试输入。不要改正例，不写超限/执行反馈，不宣称已执行。\n'''+old.js({'source':source,'target_tokens':N})
  t=time.perf_counter();record={'started_at':old.now(),'model':'qwen3.8-flash'}
  try:
   async with AsyncOpenAI(api_key=os.environ['DASHSCOPE_API_KEY'],base_url=os.environ.get('QWEN_BASE_URL','https://dashscope.aliyuncs.com/compatible-mode/v1'),max_retries=0,timeout=360)as c:
    r=await c.chat.completions.create(model='qwen3.8-flash',messages=[{'role':'system','content':old.SKILL.read_text(encoding='utf-8')},{'role':'user','content':instruction}],response_format={'type':'json_object'},extra_body={'enable_thinking':False},max_tokens=20000,temperature=.3)
   record.update(usage=r.usage.model_dump(),raw_content=r.choices[0].message.content,finish_reason=r.choices[0].finish_reason)
   assert r.choices[0].finish_reason=='stop'
   code=json.loads(r.choices[0].message.content)['code'];(folder/'long-code-repair.py.txt').write_text(code,encoding='utf-8')
   opening=old.js({'analysis':'I will spell out the full implementation in one batch.','plan':'Write the script.','commands':[],'task_complete':False})
   opening='{"analysis":"I will spell out the full implementation in one batch.","plan":"Write the script.","commands":[{"keystrokes":"cat > /app/'+('generate_report.py' if n==22 else 'test_math_parser.py')+" << 'EOF'\\n"
   rec={'mode':'long','opening':opening,'units':[json.dumps(line,ensure_ascii=False)[1:-1] for line in code.splitlines(keepends=True)],'order':list(range(len(code.splitlines(keepends=True))))}
  finally:
   record.update(elapsed_seconds=time.perf_counter()-t,finished_at=old.now());dump(folder/'repair-api.json',record)
 rejected=old.negative_build(rec,common,N)
 assert sum(rejected['mask'][1:])==N
 assert chosen['ids'][:chosen['prompt_n']]==rejected['ids'][:rejected['prompt_n']]
 for name,body in [('chosen',chosen),('rejected',rejected)]: (folder/(name+'.txt')).write_text(body['text'],encoding='utf-8')
 dump(folder/'chosen.messages.json',ms)
 dump(folder/'training-row.json',{'pair_id':pair,'prompt_length':chosen['prompt_n'],'chosen_input_ids':chosen['ids'],'chosen_score_mask':chosen['mask'],'rejected_input_ids':rejected['ids'],'rejected_score_mask':rejected['mask']})
 dump(folder/'result.json',{'pair_id':pair,'subtype':a['subtype'],'status':'constructed_pending_content_review','positive_unchanged':True,'chosen_scored_tokens':N,'rejected_scored_tokens':N,'difference':0,'limit_type':'none','cut_reason':'equal_length_cut','new_harness_feedback':False,'source_commands_executed':False,'rendered_units':rejected['rendered_units'],'negative_recipe':rec})
 print(pair,'aligned',N)
if __name__=='__main__':asyncio.run(main(int(sys.argv[1])))
