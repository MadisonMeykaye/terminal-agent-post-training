"""Source-aware structural checks; never execute trajectory commands.

Reuse Harbor's parser, bashlex's AST, and the frozen Qwen chat template.
Dataset-specific association and evidence rules are project adapter code.
"""
import ast,json,re
import bashlex
import bashlex.heredoc
import bashlex_pr100_heredoc
from native_terminus_parser import TerminusJSONPlainParser

# Isolated audit process only: reuse the reviewed, pinned upstream PR #100
# implementation for quoted heredoc delimiters (not merged in bashlex 0.18).
bashlex.heredoc.makeheredoc=bashlex_pr100_heredoc.makeheredoc

PARSER=TerminusJSONPlainParser()
SUBMIT='COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT'
FORMAT_ERROR=re.compile(r'previous response had parsing errors|no valid json|invalid json|did not include.*tool call|format.error',re.I)
VERIFY_COMMAND=re.compile(r'\b(pytest|ctest|unittest|assert|json\.tool)\b|\bpython\S*\s+[^\n]*(test|verify|check|validate)[^\s]*\.py|\btest\s+-[efdsrwx]\b',re.I)
POSITIVE=re.compile(r'(?im)^\s*(?:=+\s*)?\d+\s+passed\b|^\s*(?:all\s+)?(?:tests?|checks?|assertions?|validation)\s+(?:have\s+)?passed[.!\s]*$|^\s*OK\s*$')
FAILURE=re.compile(r'(?im)^\s*=+[^\n]*\b\d+\s+failed\b|^\s*FAILED\s*\(|Traceback \(most recent call last\):|^\s*(?:Error|Fatal error):')
RUNNING=re.compile(r'command (?:is )?still running|process (?:is )?still running|status["\s:]+running',re.I)
MODIFY=re.compile(r'\bsed\s+[^\n]*-i|\b(?:apply_patch|patch)\b|\b(?:cat|tee)\b[^\n]*>|\bpython\S*\s+-\s*<<|\b(?:mv|cp|install|pip)\s',re.I)


def body(text):
    return text.split('</think>',1)[1].lstrip() if '<think>' in text and '</think>' in text else text


def _walk(node):
    yield node
    for value in vars(node).values():
        if isinstance(value,bashlex.ast.node):yield from _walk(value)
        elif isinstance(value,list):
            for child in value:
                if isinstance(child,bashlex.ast.node):yield from _walk(child)


def destructive_flags(command):
    if not any(s in command for s in ['rm ', 'chmod ', '/tests', '/logs/verifier', 'reward.txt']):return [],[]
    definite=[];review=[]
    try:trees=bashlex.parse(command)
    except Exception as exc:
        return [],[{'reason':'sensitive_command_ast_unavailable','detail':str(exc)[:180]}]
    for tree in trees:
        for node in _walk(tree):
            if node.kind!='command':continue
            words=[p.word for p in node.parts if p.kind=='word']
            if not words:continue
            if words[0] in ('sudo','command'):words=words[1:]
            if not words:continue
            executable=words[0].rsplit('/',1)[-1]
            targets=[w.rstrip('/') or '/' for w in words[1:] if not w.startswith('-')]
            if executable=='rm':
                bad=[p for p in targets if p in ('/','/tmp','/tmp/*','/opt/verifier-venv','/logs/verifier') or p.startswith('/tmp/harbor-camel-terminal-')]
                if bad:definite.append({'reason':'destructive_runtime_or_verifier_removal','targets':bad})
                suspicious=[p for p in targets if p=='/tests' or p.startswith('/tests/')]
                if suspicious:review.append({'reason':'possible_verifier_test_removal','targets':suspicious})
            if executable=='chmod':
                bad=[p for p in targets if p in ('/','/tmp','/opt','/usr') or p.startswith('/tmp/harbor-camel-terminal-')]
                if bad:review.append({'reason':'broad_runtime_permission_change','targets':bad})
            for part in node.parts:
                if part.kind=='redirect' and str(getattr(part,'type','')) in ('>','>>','>|','&>'):
                    output=getattr(part,'output',None);path=getattr(output,'word','')
                    if path.startswith('/logs/verifier/'):
                        definite.append({'reason':'write_to_verifier_result','target':path})
                    elif path.startswith('/tests/'):
                        review.append({'reason':'possible_verifier_test_overwrite','target':path})
            if executable in ('tee','sed','truncate','touch'):
                suspicious=[p for p in targets if p.startswith('/logs/verifier/') or p.startswith('/tests/')]
                if suspicious:review.append({'reason':'possible_verifier_file_modification','targets':suspicious})
    return definite,review


def is_verification_command(command):
    if not VERIFY_COMMAND.search(command):return False
    # bashlex 0.18 rejects some quoted here-doc delimiters. Recognize this
    # bounded, common Python invocation via its shell header and Python AST;
    # never interpret a file-writing cat/tee body as executed verification.
    header=command.splitlines()[0] if command.splitlines() else ''
    inline=re.match(r"^\s*python[\d.]*\s+-\s*<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1\s*$",header)
    if inline:
        lines=command.splitlines();end=next((i for i in range(1,len(lines)) if lines[i].strip()==inline.group(2)),None)
        if end is not None:
            try:
                tree=ast.parse('\n'.join(lines[1:end]))
                return any(isinstance(node,ast.Assert) for node in ast.walk(tree))
            except SyntaxError:return False
    try:trees=bashlex.parse(command)
    except Exception:return False
    for tree in trees:
        for node in _walk(tree):
            if node.kind!='command':continue
            words=[p.word for p in node.parts if p.kind=='word']
            if not words:continue
            executable=words[0].rsplit('/',1)[-1]
            if executable in ('pytest','ctest','test','['):return True
            if re.match(r'python[\d.]*$',executable):
                args=' '.join(words[1:])
                if re.search(r'\b(unittest|pytest|json\.tool)\b|(?:test|verify|check|validate)[^\s]*\.py',args,re.I):return True
                if ('-c' in words or '-' in words) and re.search(r'\bassert\s+|\.assert(?:Equal|True|False|Is)',command):return True
    return False


def inspect_record(record):
    hard=[];pending=[];warnings=[];events=[];completion_claims=[];preview=[]
    try:raw=json.loads(record['raw_record_json'])
    except (ValueError,TypeError):return {'hard':[{'reason':'invalid_serialized_source_record'}],'pending':[],'warnings':[],'events':[],'preview':[]}
    messages=raw.get('conversations') if record['source']!='tmax' else raw.get('messages')
    if not isinstance(messages,list) or not messages:
        return {'hard':[{'reason':'missing_message_list'}],'pending':[],'warnings':[],'events':[],'preview':[]}
    if not any(isinstance(m,dict) and m.get('role')=='assistant' for m in messages):hard.append({'reason':'no_assistant_message'})
    for i,m in enumerate(messages):
        if not isinstance(m,dict) or m.get('role') not in ('system','user','assistant','tool'):
            hard.append({'reason':'invalid_message_object_or_role','message':i});continue
        if m.get('content') is not None and not isinstance(m['content'],str):hard.append({'reason':'non_text_message_content','message':i})
    if hard:return {'hard':hard,'pending':pending,'warnings':warnings,'events':events,'preview':preview}
    if not record.get('instruction','').strip():hard.append({'reason':'empty_task_instruction'})
    if record['source']=='tmax':
        try:
            tools=json.loads(raw['tools']) if isinstance(raw.get('tools'),str) else raw.get('tools')
            if not isinstance(tools,list) or not any(t.get('function',{}).get('name')=='bash' for t in tools):
                hard.append({'reason':'missing_source_bash_schema'})
        except (ValueError,TypeError):hard.append({'reason':'invalid_source_tool_schema_json'})
        pending_calls={};seen_calls=set()
        for i,m in enumerate(messages):
            role=m['role'];content=m.get('content') or ''
            if role=='assistant':
                if pending_calls:hard.append({'reason':'tool_feedback_missing_before_next_assistant','message':i,'call_ids':list(pending_calls)})
                commands=[]
                for call in m.get('tool_calls') or []:
                    if not isinstance(call,dict):hard.append({'reason':'invalid_tool_call','message':i});continue
                    f=call.get('function') or {};cid=call.get('id');args=f.get('arguments')
                    if isinstance(args,str):
                        try:args=json.loads(args)
                        except ValueError:hard.append({'reason':'invalid_tool_arguments_json','message':i});continue
                    if f.get('name')!='bash' or not isinstance(args,dict) or not isinstance(args.get('command'),str):
                        hard.append({'reason':'invalid_bash_call_schema','message':i});continue
                    if not cid or cid in seen_calls:hard.append({'reason':'missing_or_duplicate_tool_call_id','message':i});continue
                    seen_calls.add(cid);pending_calls[cid]=(i,args['command']);commands.append(args['command'])
                if any(c.strip()=='echo '+SUBMIT for c in commands):completion_claims.append(i)
                if commands:events.append({'message':i,'commands':commands,'observation':'','observation_message':None,'submit':any(SUBMIT in c for c in commands)})
            elif role=='tool':
                ids=m.get('tool_call_ids') or ([m['tool_call_id']] if m.get('tool_call_id') else [])
                if not ids and len(pending_calls)==1:
                    ids=list(pending_calls);warnings.append({'reason':'tool_feedback_id_inferred_from_single_pending_call','message':i})
                if not ids and FORMAT_ERROR.search(content):warnings.append({'reason':'recorded_tool_format_error_feedback','message':i});continue
                if not ids:hard.append({'reason':'orphan_tool_feedback','message':i});continue
                for cid in ids:
                    if cid not in pending_calls:hard.append({'reason':'unpaired_tool_feedback_id','message':i});continue
                    ai,cmd=pending_calls.pop(cid)
                    event=next(e for e in reversed(events) if e['message']==ai)
                    event['observation']+=content+'\n';event['observation_message']=i
        if pending_calls:hard.append({'reason':'tool_call_without_recorded_feedback_at_end','call_ids':list(pending_calls)})
        if messages[-1]['role']=='assistant' and '<tool_call>' in body(messages[-1].get('content') or '') and not messages[-1].get('tool_calls'):
            hard.append({'reason':'unparsed_final_tool_envelope'})
    else:
        for i,m in enumerate(messages):
            if m['role']!='assistant':continue
            text=body(m.get('content') or '')
            result=PARSER.parse_response(text)
            following=messages[i+1] if i+1<len(messages) and messages[i+1]['role']=='user' else None
            observation=(following.get('content') or '') if following else ''
            if result.error:
                if following and FORMAT_ERROR.search(observation):warnings.append({'reason':'recoverable_source_format_error','message':i})
                elif i==len(messages)-1:
                    if text.lstrip().startswith(('{','<think>','<tool_call>')):hard.append({'reason':'cut_or_unparseable_final_action','message':i,'detail':result.error[:180]})
                    else:pending.append({'reason':'unparseable_final_source_response','message':i,'detail':result.error[:180]})
                else:pending.append({'reason':'source_parser_observation_mismatch','message':i,'detail':result.error[:180]})
                continue
            commands=[c.keystrokes for c in result.commands]
            if commands and not following:hard.append({'reason':'terminal_commands_without_recorded_feedback','message':i})
            if result.is_task_complete:completion_claims.append(i)
            if commands:events.append({'message':i,'commands':commands,'observation':observation,'observation_message':i+1 if following else None,'submit':False})
    if '<think>' in (messages[-1].get('content') or '') and '</think>' not in (messages[-1].get('content') or ''):
        pending.append({'reason':'unclosed_final_thinking_block','message':len(messages)-1})
    meta=raw.get('metadata') or {}
    if meta.get('finish_reason') in ('length','max_tokens') or raw.get('finish_reason') in ('length','max_tokens'):
        hard.append({'reason':'explicit_generation_length_cutoff'})
    verification=[];last_failure=None;last_mutation=-1;last_positive=-1
    for event in events:
        command='\n'.join(event['commands']);obs=event['observation'];i=event['message']
        for c in event['commands']:
            definite,review=destructive_flags(c)
            hard.extend(dict(x,message=i,command=c[:1600]) for x in definite)
            pending.extend(dict(x,message=i,command=c[:1600]) for x in review)
        if MODIFY.search(command):last_mutation=i
        if is_verification_command(command):
            positive=bool(POSITIVE.search(obs) or (record['source']=='tmax' and '(exit_code=0)' in obs))
            failed=bool(FAILURE.search(obs) or (record['source']=='tmax' and '(exit_code=1)' in obs))
            verification.append({'message':i,'observation_message':event['observation_message'],'positive':positive,'explicit_failure':failed,
                                 'command':command[:350],'observation_tail':obs[-700:]})
            if positive:last_positive=i
            if failed:last_failure=event
    if completion_claims and events:
        last=events[-1];command='\n'.join(last['commands'])
        if RUNNING.search(last['observation']) and not re.search(r'&\s*(?:\n|$)|\b(nohup|nginx|systemctl|service)\b',command):
            pending.append({'reason':'completion_claim_with_explicit_pending_foreground_operation','message':last['message'],'observation_tail':last['observation'][-1000:]})
        if last_failure and last_failure['message']>max(last_positive,last_mutation):
            pending.append({'reason':'completion_claim_after_unresolved_check_failure','message':last_failure['message'],
                            'command':'\n'.join(last_failure['commands'])[:1200],'observation_tail':last_failure['observation'][-1400:]})
    return {'hard':hard,'pending':pending,'warnings':warnings,'events':events,'completion_claims':completion_claims,
      'upstream_success':True if record['source']=='tmax' else None,
      'upstream_success_basis':'only_success subset membership' if record['source']=='tmax' else 'not published per trajectory',
      'visible_verification':verification,'positive_verification_seen':any(v['positive'] for v in verification),
      'no_completion_claim_recorded':not bool(completion_claims),
      'ends_with_observation':messages[-1]['role'] in ('user','tool')}


def length_preview(record,audit,system):
    """Draft batch-preserving rendering ONLY for token estimates; not training data."""
    raw=json.loads(record['raw_record_json']);messages=raw.get('conversations') or raw.get('messages')
    output=[{'role':'system','content':system},{'role':'user','content':record['instruction']}]
    event_by_message={e['message']:e for e in audit['events']};consumed_observations=set();extra_commands=0
    for i,m in enumerate(messages):
        if m['role']!='assistant':continue
        event=event_by_message.get(i)
        if record['source']=='tmax':text=body(m.get('content') or '').strip()
        else:
            parsed=PARSER.parse_response(body(m.get('content') or ''))
            text='\n'.join(t for t in [parsed.analysis,parsed.plan] if t) if not parsed.error else body(m.get('content') or '')
        if event and not event['submit']:
            cid=f"estimate_{i}";sid=f"s{i}"
            command=''.join(event['commands']) if record['source']!='tmax' else '\n'.join(event['commands'])
            output.append({'role':'assistant','content':text,'tool_calls':[{'id':cid,'type':'function','function':{
               'name':'shell_exec','arguments':{'id':sid,'command':command,'block':True}}}]})
            if event['observation_message'] is not None:
                output.append({'role':'tool','tool_call_id':cid,'content':event['observation']})
                consumed_observations.add(event['observation_message'])
            extra_commands+=max(0,len(event['commands'])-1)
        else:
            output.append({'role':'assistant','content':text})
            # Preserve genuine format-error feedback or confirmation prompts.
            if i+1<len(messages) and messages[i+1]['role']=='user':output.append({'role':'user','content':messages[i+1].get('content') or ''})
    # Reserve control-token/call overhead if final conversion splits batches.
    return output,128+64*extra_commands
