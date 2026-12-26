"""Conservative offline detector; emits assistant-turn character ranges, never changes training."""
from __future__ import annotations
import json,re
import regex
import warnings
from collections import defaultdict,Counter

def _text(value):
    if isinstance(value,str): return value
    return json.dumps(value,ensure_ascii=False,sort_keys=True)

# The installed regex engine supports bounded-time backreference matching.
_TANDEM = regex.compile(r'(?P<unit>\S.{0,5999}?)(?P=unit){2,}', regex.DOTALL)

def _inline_runs(text):
    runs=[]
    if len(text)<500:return runs
    try:
        for match in _TANDEM.finditer(text, timeout=0.1):
            unit=match.group('unit')
            if re.fullmatch(r'(?:[0-9\s]|\\[nrt])*',unit):continue
            # A truncated final copy is also repetition; preserve the first complete copy.
            end=match.end();partial=0
            while partial<len(unit) and end+partial<len(text) and text[end+partial]==unit[partial]:partial+=1
            if end+partial-match.start()>=500:
                start=match.start()+len(unit)
                # A tandem match can rotate its cycle to the preceding newline.
                # Keep that separator with the first attempt, including raw JSON
                # escapes, instead of targeting the first copy's final newline.
                while start<end+partial:
                    if text[start].isspace():start+=1
                    elif text.startswith(('\\n','\\r','\\t'),start):start+=2
                    elif start>0 and text[start-1]=='\\' and text[start] in 'nrt':start+=1
                    else:break
                if start<end+partial:runs.append((start,end+partial,'single_exact'))
    except TimeoutError:
        warnings.warn('Exact-repeat fallback reached its 100ms limit; retaining only verified matches', RuntimeWarning)
    return runs

def _unit_runs(text):
    """Find exact repeated spans in assistant text, preserving raw character offsets."""
    runs=_inline_runs(text)
    # Reuse the previously audited tandem-repeat method, retaining raw JSON escape boundaries.
    segments=re.split(r'(?<=\n)|(?<=\\n)',text)
    counts=Counter(segments)
    anchors=[s for s,n in counts.most_common() if n>=3 and len(s.strip())>=6 and len(s)*(n-1)>=120]
    for anchor in sorted(anchors,key=lambda s:len(s)*counts[s],reverse=True)[:24]:
        positions=[];start=0
        while True:
            at=text.find(anchor,start)
            if at<0:break
            positions.append(at);start=at+len(anchor)
        periods=Counter(b-a for a,b in zip(positions,positions[1:]));positions_set=set(positions)
        for period,_ in periods.most_common(4):
            if not 6<=period<=6000:continue
            for start in positions:
                if start-period in positions_set:continue
                unit=text[start:start+period];end=start+period
                if len(unit)!=period or re.fullmatch(r'(?:[0-9\s]|\\[nrt])*',unit):continue
                while text.startswith(unit,end):end+=period
                if (end-start)//period<3:continue
                partial=0
                while partial<period and end+partial<len(text) and text[end+partial]==unit[partial]:partial+=1
                end+=partial
                if end-start>=500:runs.append((start+period,end,'single_exact'))
    return runs

def _cmd(text):
    try: v=json.loads(text)
    except (ValueError,TypeError):return ''
    commands=v.get('commands',[]) if isinstance(v,dict) else []
    if not isinstance(commands,list) or not commands:return ''
    if any(not isinstance(c,dict) or not isinstance(c.get('keystrokes'),str) for c in commands):return ''
    return '\n'.join(c['keystrokes'] for c in commands).strip()

def _words(s):
    # Local tokenization: Unicode word/number runs and individual punctuation.
    # Preserve case, identifiers and numbers; never normalize script/error IDs.
    return set(re.findall(r'\w+|[^\w\s]',s))
def _setsim(a,b):return len(a&b)/len(a|b) if a and b else 0.

def detect(messages,stop_reason):
    """Exact single-turn runs and RIVER command AND observation similarity.

    Cross-turn events cover only the CURRENT assistant reply (including reasoning,
    as in RIVER), never an intervening history interval. Both comparisons must
    match the SAME prior turn. Missing observations do not establish a match.
    """
    if stop_reason not in ('context_length','agent_timeout'):return []
    turns=[]
    for index,m in enumerate(messages):
        if m.get('role')!='assistant':continue
        text=_text(m.get('content') or '')
        feedback=[]
        for n in messages[index+1:]:
            if n.get('role')=='assistant':break
            if n.get('role') in ('user','tool'):feedback.append(_text(n.get('content') or ''))
        command=_cmd(text);observation='\n'.join(feedback)
        turns.append({'index':index,'text':text,'command':command,'feedback':observation,
                      'cmd_words':_words(command),'feedback_words':_words(observation)})
    result=[]
    for turn in turns:
        result.extend({'message_index':turn['index'],'start':a,'end':b,'kind':kind} for a,b,kind in _unit_runs(turn['text']))
    for i,t in enumerate(turns):
        if not t['cmd_words'] or not t['feedback_words']:continue
        for p in turns[:i]:
            command_similarity=_setsim(p['cmd_words'],t['cmd_words'])
            if command_similarity<=.8:continue
            feedback_similarity=_setsim(p['feedback_words'],t['feedback_words'])
            if feedback_similarity<=.8:continue
            result.append({'message_index':t['index'],'start':0,'end':len(t['text']),
                           'kind':'cross_river','reference_message_index':p['index'],
                           'command_similarity':command_similarity,'feedback_similarity':feedback_similarity})
            break  # Multiple historical matches never stack the shaping signal.
    return result

def merge_penalty_spans(events):
    """Union overlapping repeat spans per message; preserve sources without stacking penalties."""
    grouped=defaultdict(list)
    for event in events:
        if event['kind'] not in ('single_exact','cross_river'):
            continue
        start,end=event['start'],event['end']
        if not isinstance(start,int) or not isinstance(end,int) or start<0 or end<=start:
            raise ValueError('invalid repetition span')
        grouped[event['message_index']].append((start,end,event['kind']))
    result=[]
    for index,spans in sorted(grouped.items()):
        merged=[]
        for start,end,kind in sorted(spans):
            if merged and start<=merged[-1]['end']:
                merged[-1]['end']=max(merged[-1]['end'],end)
                merged[-1]['kinds'].add(kind)
            else:
                merged.append({'message_index':index,'start':start,'end':end,'kinds':{kind}})
        for span in merged:
            span['kinds']=sorted(span['kinds']);result.append(span)
    return result
