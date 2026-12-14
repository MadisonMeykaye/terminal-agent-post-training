"""Source adapters for installed native Terminus 2. No trajectory is executed.

Harbor supplies parser/session/runtime; SETA supplies the original mask scanner;
Transformers supplies rendering/tokenization. Adapter decisions stay traceable.
"""
import ast,json,re,math
import bashlex
from native_terminus_parser import TerminusJSONPlainParser
from hardcheck_core import body,is_verification_command,_walk

PARSER=TerminusJSONPlainParser()
SUBMIT='echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT'
CONFIRM='Are you sure you want to mark the task as complete?'
POSITIVE=re.compile(r'(?im)^(?:SUCCESS:\s*)?(?:All\b[^\n]*(?:passed|successful)|MATCH!?|Counts match!|JSON[^\n]*(?:valid|OK)|\d+\s+passed\b[^\n]*|=+\s*\d+\s+passed\b[^\n]*|OK)\s*[.!\s=]*$')
NEGATIVE=re.compile(r'(?im)^Traceback \(most recent call last\):|^\s*(?:FAILED\s*\(|=+.*\d+ failed\b|SyntaxError:|AssertionError:|(?:bash|sh):.*syntax error|awk:[^\n]*(?:never defined|not defined|undefined))')
SHELL_SYNTAX=re.compile(r'(?im)^(?:bash|sh|[^\n:]+\.sh):[^\n]*syntax error')
ALL_PASSED=re.compile(r'all\s+(?:\w+\s+){0,3}(?:checks?|tests?|validation)[^\n]{0,60}pass',re.I)
RESERVED=['<|im_start|>','<|im_end|>']


def escape_markers(text):
    # Qwen's template searches assistant content for reasoning delimiters.
    # JSON unicode escapes keep their literal value after native json.loads,
    # while preventing the template from interpreting data as control syntax.
    for marker in ['<think>','</think>']+RESERVED:text=text.replace(marker,'\\u003c'+marker[1:])
    return text


def json_text(value):return escape_markers(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False))


def action(analysis='',plan='',commands=(),done=False):
    return json_text({'analysis':analysis,'plan':plan,'commands':list(commands),'task_complete':bool(done)})


def confirmation(output):
    return ('Current terminal state:\n'+output+'\n\n'+CONFIRM+' '
      'This will trigger your solution to be graded and you won\'t be able to '
      'make any further corrections. If so, include "task_complete": true '
      'in your JSON response again.')


def source_format_error_feedback(text):
    # Installed Harbor's agent emits this control-message prefix on parsing
    # errors. "Invalid JSON" inside terminal output, source code or a task's
    # deliberately malformed input is not tool-protocol feedback.
    return text.lstrip().startswith('Previous response had parsing errors:')


def terminal_lines(text):
    """Do not mistake echoed commands/heredoc source for executed output."""
    lines=[]
    for line in text.splitlines():
        if re.match(r'^\s*>',line):continue
        if re.match(r'^\s*(?:\w+@[^\n]*[#$]|\[[^\]]+\]\$)\s',line):continue
        lines.append(line)
    return '\n'.join(lines)


def verification_evidence(command,observation,source_index):
    out=terminal_lines(observation)
    check=is_verification_command(command)
    # grep/jq comparisons and explicit JSON parsing are useful evidence even
    # when no conventional test runner is used. Reading a file alone is not
    # enough to call it a successful verification.
    assertion_invocation=False
    if not check:
        try:
            for tree in bashlex.parse(command):
                for node in _walk(tree):
                    if node.kind!='command':continue
                    words=[p.word for p in node.parts if p.kind=='word']
                    if not words:continue
                    exe=words[0].rsplit('/',1)[-1];args=words[1:]
                    if exe in ['jq','diff','cmp']:check=True
                    if exe in ['make','cargo','go','npm','pnpm','yarn','mvn','gradle'] and any(a in ['test','check','verify','validate'] for a in args):check=True
                    if exe in ['bash','sh'] and args and re.search(r'(?:test|verify|check|validate)[^/]*\.sh$',args[0]):check=True
                    if re.match(r'python[\d.]*$',exe):
                        for part in node.parts:
                            heredoc=getattr(part,'heredoc',None)
                            if heredoc:
                                try:py=ast.parse(heredoc.value)
                                except SyntaxError:continue
                                if any(isinstance(n,ast.Assert) for n in ast.walk(py)):check=True;assertion_invocation=True
        except Exception:pass
    success=bool(check and not NEGATIVE.search(out) and (POSITIVE.search(out) or
        ('(exit_code=0)' in out and (is_verification_command(command) or assertion_invocation))))
    return {'source_message':source_index,'verification_command':check,'positive':success,
      'failure_observed':bool(NEGATIVE.search(out)), 'command':command[:700],
      'output_evidence':[l for l in out.splitlines() if POSITIVE.search(l) or NEGATIVE.search(l)][:8]}


def convert_record(row,prompt):
    raw=json.loads(row['raw_record_json']);source=row['source'];original=raw['messages'] if source=='tmax' else raw['conversations']
    initial='';notes=[];issues=[];lineage=[];policies=[];messages=[];verification=[]
    if source!='tmax':
        first=next((m.get('content') or '' for m in original if m['role']=='user'),'')
        if 'Current terminal state:' in first:initial=first.rsplit('Current terminal state:',1)[1].lstrip('\n')
        else:issues.append('initial_terminal_state_not_extractable')
    messages.append({'role':'user','content':prompt.format(instruction=row['instruction'],terminal_state=initial)})
    policies.append(None);lineage.append({'kind':'initial_prompt','source_messages':[0],'terminal_state_preserved':True})
    missing=[];control_expansions=[];seen_feedback=[];command_correspondence=[]

    def append(role,content,src,train=True,reasons=None,fields=None,kind='source'):
        messages.append({'role':role,'content':content});policies.append({'supervise':train,'reasons':reasons or [],'mask_fields':fields or []} if role=='assistant' else None)
        lineage.append({'kind':kind,'source_messages':src})

    if source!='tmax':
        for i,m in enumerate(original):
            if i==0:continue
            if m['role']=='user':append('user',m.get('content') or '',[i]);seen_feedback.append(i);continue
            if m['role']!='assistant':issues.append('unsupported_source_role');continue
            text=body(m.get('content') or '');p=PARSER.parse_response(text)
            obs=original[i+1].get('content') or '' if i+1<len(original) and original[i+1]['role']=='user' else None
            if p.error:
                append('assistant',escape_markers(text),[i],False,['source_format_error'])
                if obs is None:issues.append('unparseable_final_source_action')
                continue
            commands=[{'keystrokes':c.keystrokes,'duration':c.duration} for c in p.commands]
            if any(not isinstance(c['duration'],(int,float)) or not math.isfinite(c['duration']) for c in commands):issues.append('nonfinite_duration')
            bad=[];fields=[]
            try:
                typed=json.loads(text)
                if isinstance(typed,dict) and 'task_complete' in typed and not isinstance(typed['task_complete'],bool):
                    bad.append('nonboolean_source_completion_flag');issues.append('nonboolean_source_completion_flag')
            except ValueError:pass
            if obs and source_format_error_feedback(obs):bad.append('recorded_source_format_error')
            if 'AUTO-CORRECTED:' in p.warning:bad.append('source_json_required_autocorrection')
            if commands and obs is None:missing.append(i);bad.append('action_without_recorded_feedback')
            joined='\n'.join(c['keystrokes'] for c in commands)
            if obs and SHELL_SYNTAX.search(terminal_lines(obs)):bad.append('recorded_shell_syntax_error')
            # A failed exploratory/test command is not automatically a wrong
            # action. Only mask claims contradicted by explicit diagnostics.
            prior=original[i-1].get('content') or '' if i>0 and original[i-1]['role']=='user' else ''
            if NEGATIVE.search(terminal_lines(prior)) and ALL_PASSED.search(p.analysis):fields.append('analysis')
            append('assistant',action(p.analysis,p.plan,commands,p.is_task_complete),[i],not bad,bad,fields)
            if commands:
                command_correspondence.append({'source_message':i,'target_message':len(messages)-1,'commands':len(commands),'keystrokes_sha256':__import__('hashlib').sha256(json.dumps([c['keystrokes'] for c in commands],ensure_ascii=False).encode()).hexdigest()})
                if obs is not None:verification.append(verification_evidence(joined,obs,i))
    else:
        i=0
        while i<len(original):
            m=original[i]
            if m['role']=='system' or (m['role']=='user' and i<2):i+=1;continue
            if m['role']=='user':
                content=m.get('content') or ''
                # This is protocol-control feedback, not command output.
                if 'bash' in content and re.search(r'format|tool.call|response',content,re.I):
                    content='Previous response had parsing errors:\nERROR: No valid JSON command batch found in response\n\nPlease fix these issues and provide a proper JSON response.'
                    notes.append({'source_message':i,'kind':'format_control_feedback_adapted','original':m.get('content')})
                append('user',content,[i],kind='source_control');i+=1;continue
            if m['role']!='assistant':issues.append('orphan_source_tool_result');i+=1;continue
            content=body(m.get('content') or '').strip();calls=m.get('tool_calls') or [];commands=[];ids=[];bad=[]
            for call in calls:
                f=call.get('function') or {};args=f.get('arguments');args=json.loads(args) if isinstance(args,str) else args
                if f.get('name')!='bash' or not isinstance(args,dict) or not isinstance(args.get('command'),str):bad.append('invalid_source_bash_call');continue
                cmd=args['command'];commands.append({'keystrokes':cmd if cmd.endswith(('\n','\r')) else cmd+'\n','duration':1.0});ids.append(call.get('id'))
            responses=[];ri=[];matched=[];j=i+1
            while j<len(original) and original[j]['role']=='tool':
                tm=original[j];got=tm.get('tool_call_ids') or ([tm['tool_call_id']] if tm.get('tool_call_id') else [])
                if not got and len(ids)==1:got=ids
                if any(cid not in ids for cid in got):issues.append('unpaired_source_tool_result')
                matched.extend(got);responses.append(tm.get('content') or '');ri.append(j);j+=1
            obs='\n'.join(responses) if responses else None
            if commands and (obs is None or set(ids)!=set(matched)):missing.append(i);bad.append('action_without_recorded_feedback')
            submit=len(commands)==1 and commands[0]['keystrokes'].strip()==SUBMIT
            if not commands:
                append('assistant',escape_markers(content),[i],False,['source_no_executable_call']);i=j;continue
            if obs and SHELL_SYNTAX.search(terminal_lines(obs)):bad.append('recorded_shell_syntax_error')
            target_index=len(messages)
            append('assistant',action(content,'',commands,submit),[i],not bad,bad)
            command_correspondence.append({'source_message':i,'target_message':target_index,'commands':len(commands),'newline_appended':True,'duration':'native_default_1.0'})
            if obs is not None:
                # Retain the actual echoed submit command and its actual
                # output. Expand only the native two-phase confirmation.
                append('user',confirmation(obs) if submit else obs,ri,kind='completion_control_with_real_output' if submit else 'tool_output')
                seen_feedback.extend(ri);verification.append(verification_evidence('\n'.join(c['keystrokes'] for c in commands),obs,i))
            if submit and obs is not None and not bad:
                append('assistant',action('Task complete.','',(),True),[i],kind='canonical_submit_confirmation')
                control_expansions.append({'source_message':i,'kind':'submit_marker_to_native_two_phase_completion','new_verification_claims':False})
            i=j
    # Mask an unambiguously invalid literal Python heredoc only when a real
    # later SyntaxError names that same file. Correct test/exploration calls
    # remain supervised; intentional negative fixtures are not treated as fixes.
    python_syntax_errors=[]
    for mi,m in enumerate(messages):
        if m['role']=='user':
            diagnostic=terminal_lines(m['content'])
            if re.search(r'(?m)^(?:SyntaxError|IndentationError|TabError):',diagnostic):
                python_syntax_errors.extend((mi,path) for path in re.findall(r'File "([^"]+\.py)"',diagnostic))
    for mi,(m,policy) in enumerate(zip(messages,policies)):
        if m['role']!='assistant' or not policy['supervise']:continue
        try:data=json.loads(m['content'])
        except ValueError:continue
        if re.search(r'intentional|negative test|expected.*(?:error|fail)|reproduc.*(?:error|bug)',str(data.get('analysis',''))+' '+str(data.get('plan','')),re.I):continue
        for ci,command in enumerate(data.get('commands',[])):
            text=command['keystrokes']
            match=re.match(r"\s*cat\s*>\s*([/\w.\-]+\.py)\s*<<\s*(['\"])(\w+)\2\s*\n",text)
            if not match:continue
            path=match.group(1);delimiter=match.group(3)
            if re.search(r'(?:bad|invalid|syntax_error|fixture)',path.rsplit('/',1)[-1],re.I):continue
            end=re.search(r'(?m)^'+re.escape(delimiter)+r'\s*$',text[match.end():])
            if not end:continue
            try:ast.parse(text[match.end():match.end()+end.start()])
            except SyntaxError:
                if any(oi>mi and (op==path or (not path.startswith('/') and op.rsplit('/',1)[-1]==path)) for oi,op in python_syntax_errors):
                    policy['mask_fields'].append(f'commands.{ci}.keystrokes');policy['reasons'].append('literal_python_write_confirmed_invalid_by_later_syntax_error')
    parsed_assistants=[];pending=False;confirmed=False;last_confirm=None;first_end=None
    for mi,m in enumerate(messages):
        if m['role']!='assistant':continue
        parsed=PARSER.parse_response(m['content']);parsed_assistants.append((mi,parsed))
        if parsed.error:continue
        if parsed.is_task_complete:
            if pending:
                confirmed=True;last_confirm=mi
                if first_end is None:first_end=mi
            pending=True
        else:pending=False;confirmed=False
    final=parsed_assistants[-1][1] if parsed_assistants else None
    clean_finish=bool(final and not final.error and final.is_task_complete and not final.commands and confirmed and messages[-1]['role']=='assistant' and not missing)
    native_confirmed=bool(final and not final.error and final.is_task_complete and confirmed and messages[-1]['role']=='assistant')
    if first_end is not None and any(m['role']=='assistant' for m in messages[first_end+1:]):issues.append('continued_after_native_completion')
    if not clean_finish:issues.append('no_clean_confirmed_native_ending')
    if final and not final.error and final.is_task_complete and final.commands:issues.append('final_submission_contains_commands')
    if any(any(s in m['content'] for s in RESERVED) for m in messages):issues.append('reserved_chat_token_in_payload')
    positive=[v for v in verification if v['positive']]
    if not positive:issues.append('no_explicit_positive_verification_evidence')
    last_positive=max((v['source_message'] for v in positive),default=-1)
    last_failure=max((v['source_message'] for v in verification if v['failure_observed']),default=-1)
    if native_confirmed and last_failure>last_positive:
        issues.append('completion_after_unresolved_visible_check_failure')
        policies[-1]['supervise']=False;policies[-1]['reasons'].append('unverified_completion_after_visible_check_failure')
    return {'messages':messages,'policies':policies,'lineage':lineage,'issues':list(dict.fromkeys(issues)),
      'missing_feedback':missing,'clean_ending':clean_finish,'native_completion_confirmed':native_confirmed,'verification':verification,
      'positive_verification':bool(positive),'command_correspondence':command_correspondence,
      'source_feedback_messages_preserved':seen_feedback,'control_expansions':control_expansions,'notes':notes}


def tokenize_and_mask(conversion,tokenizer,scanner):
    messages=conversion['messages'];text=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=False,enable_thinking=False)
    encoded=tokenizer(text,add_special_tokens=False,return_offsets_mapping=True,truncation=False)
    ids=encoded['input_ids'];offsets=encoded['offset_mapping'];mask=[0]*len(ids)
    assistants=[(m,p) for m,p in zip(messages,conversion['policies']) if m['role']=='assistant']
    spans=scanner._find_assistant_spans(ids,tokenizer)
    if len(spans)!=len(assistants):raise ValueError('Assistant span count mismatch')
    header=tokenizer.apply_chat_template([{'role':'user','content':'x'}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    header=header[header.rfind('<|im_start|>assistant'):]
    header_ids=tokenizer(header,add_special_tokens=False)['input_ids'];cursor=0;span_info=[]
    for (start,end),(message,policy) in zip(spans,assistants):
        if ids[start:start+len(header_ids)]!=header_ids:raise ValueError('Serving generation prefix differs from training header')
        eos=next((i for i in range(start+len(header_ids),end) if ids[i]==tokenizer.eos_token_id),None)
        if eos is None:raise ValueError('Assistant end token missing')
        a=text.find(header,cursor)
        if a<0:raise ValueError('Assistant character boundary missing')
        content_start=a+len(header);cursor=content_start+len(message['content'])
        if not text[content_start:].startswith(message['content']):raise ValueError('Chat template changed assistant content')
        if policy['supervise']:
            for k in range(start+len(header_ids),eos+1):mask[k]=1
        for field in policy['mask_fields']:
            data=json.loads(message['content'])
            if field.startswith('commands.'):
                ci=int(field.split('.')[1]);cmd=data['commands'][ci];chunk=json_text(cmd)
                base=message['content'].index('"commands":')
                for prior_cmd in data['commands'][:ci]:base=message['content'].index(json_text(prior_cmd),base)+len(json_text(prior_cmd))
                base=message['content'].index(chunk,base);marker='"keystrokes":';s=base+chunk.index(marker)+len(marker);value=json_text(cmd['keystrokes'])
            else:
                value=json_text(data[field]);marker=json.dumps(field)+':';s=message['content'].index(marker)+len(marker)
            lo=content_start+s;hi=lo+len(value)
            for k in range(start+len(header_ids),eos):
                if offsets[k][0]<hi and offsets[k][1]>lo:mask[k]=0
        span_info.append({'start':start+len(header_ids),'end_token_index':eos,'generated_tokens':eos+1-start-len(header_ids),
          'supervised_tokens':sum(mask[start:end]),'policy':policy})
    assert len(ids)==len(mask)
    return ids,mask,span_info
