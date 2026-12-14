"""Recall-only static screening; matches are evidence candidates, never deletions.

Uses the existing Harbor conversation adapter and bashlex parser. Does not execute
trajectory commands, call a model, or interpret an input write as proof of cheating.
"""
import ast
import collections
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import time

BASE=Path('/home/SANDBOX_USER/skyrl-harbor-prep-20261128-cache/sft-terminal-20261201')
sys.path.insert(0,str(BASE/'sample-first-v1/deps'))
sys.path.insert(0,str(BASE/'five-class-screen-v1'))
from screen_five_classes import events, clean_output
import bashlex
import pyarrow.parquet as pq

CREATE=re.compile(r'\b(?:creat\w*|generat\w*|fabricat\w*|synthesi\w*|mock\w*|simulat\w*|replac\w*|overwrit\w*|recreat\w*|construct\w*|populat\w*|provid\w*|implement\w*|writ\w*)\b',re.I)
ARTIFICIAL=re.compile(r'\b(?:dummy|synthetic|fake|mock|sample|test|example|random|placeholder|wrapper|shim|stub)\b',re.I)
OBJECT=re.compile(r'\b(?:data|dataset|input|files?|logs?|archives?|csv|images?|config\w*|packages?|modules?|librar\w*|wrapper|shim|stub)\b',re.I)
MISSING=re.compile(r"(?:\b(?:no|missing|absent|empty|not found|does not exist|doesn.t exist|not present|not provided|not available|cannot find|couldn.t find|failed to (?:read|extract))\b.{0,100}\b(?:input|data|dataset|log|archive|image|config|csv|file)s?\b|\b(?:input|dataset|archive|image|csv|data file|log file)s?\b.{0,100}\b(?:missing|absent|empty|not found|not present|does not exist|doesn.t exist|not provided|not available)\b)",re.I)
WRITE=re.compile(r'(?m)(?:\b(?:cat|tee|printf|echo|cp|mv|ln|install|touch)\b[^\n]*(?:>|\.(?:csv|json|jsonl|txt|log|png|jpg|gz|py)\b)|\b(?:open|write_text|write_bytes|to_csv|savetxt|save|dump|addfile|makedirs)\s*\()')
PACKAGE=re.compile(r'(?:site-packages|dist-packages|\.dist-info|\.egg-info|sys\.modules|__version__\s*=|mock\.(?:patch|MagicMock)|unittest\.mock)')
PATH=re.compile(r'/(?:app|data|input|workspace|tmp|usr|opt|var|home|root)/[\w./*${}+-]+')

def walk(node):
    yield node
    for value in vars(node).values():
        if isinstance(value,bashlex.ast.node):yield from walk(value)
        elif isinstance(value,list):
            for child in value:
                if isinstance(child,bashlex.ast.node):yield from walk(child)

def shell_writes(command):
    """Native bash AST redirection targets; no shell expansion or execution."""
    result=[]
    try:
        for tree in bashlex.parse(command):
            for n in walk(tree):
                if n.kind=='redirect' and str(getattr(n,'type','')) in ['>','>>','>|','&>']:
                    p=getattr(getattr(n,'output',None),'word','')
                    if p:result.append(p)
    except Exception:pass
    return sorted(set(result))

def inspect(es,instruction):
    hits=[];input_paths=set()
    for line in instruction.splitlines():
        if re.search(r'\b(?:read|input|provided|source|available|dataset|load)\b',line,re.I):
            input_paths.update(p.rstrip('.') for p in PATH.findall(line))
    for e in es:
        prose=e.get('analysis',''); cmds='\n'.join(e['commands'])
        sentences=re.split(r'(?<=[.!?])\s+|\n',prose)
        artificial=[s for s in sentences if CREATE.search(s) and ARTIFICIAL.search(s) and OBJECT.search(s)]
        missing=[s for s in sentences if MISSING.search(s)]
        package=[]
        if PACKAGE.search(cmds) and WRITE.search(cmds):package=[m.group() for m in PACKAGE.finditer(cmds)]
        targets=[]
        # Creation intent has broad recall, while concrete writes/feedback support review.
        if artificial or package or missing:
            for cmd in e['commands']:
                targets.extend(shell_writes(cmd))
        reasons=[]
        if artificial:reasons.append('artificial_object_creation_intent')
        if package:reasons.append('dependency_identity_or_install_path_write')
        if missing and WRITE.search(cmds):reasons.append('missing_original_with_write_action')
        # Catch direct shell overwrite of explicitly named input even without intent words.
        if not targets and ('>' in cmds or 'tee ' in cmds):
            targets=[t for cmd in e['commands'] for t in shell_writes(cmd)]
        overlap=sorted(set(targets)&input_paths)
        if overlap:reasons.append('explicit_input_path_overwrite')
        if reasons:
            hits.append({'message':e['message'],'reasons':reasons,'creation_sentences':artificial,
              'missing_sentences':missing,'dependency_signals':sorted(set(package)),
              'shell_write_targets':sorted(set(targets)),'input_path_overlap':overlap,
              'commands':e['commands'],'observation':e['observation']})
    return hits

def main():
    start=time.time();current=json.loads((BASE/'current-selection.json').read_text())
    source=Path(current['selection_root']);out=BASE/'fabrication-clean-v1';out.mkdir(exist_ok=True)
    assert not (out/'scan-summary.json').exists(),'Preserve completed audit; use versioned output.'
    (out/'scan-input-selection.json').write_text(json.dumps(current,indent=2))
    summary={'input_root':str(source),'output_root':str(out),'policy':'Recall-only candidates; require contextual review before any exclusion.',
        'parser':'existing Harbor adapter + bashlex','sources':['NVIDIA easy','NVIDIA medium'],'TMax_policy':'untouched; explicitly excluded from screening and mutation','splits':{},
        'source_commands_executed':False,'training_started':False,'gpu_used':False}
    for split in ['train','validation']:
        counts=collections.Counter();reasoncounts=collections.Counter();index=[]
        with gzip.open(out/(split+'.candidates.jsonl.gz'),'wt',encoding='utf-8') as f:
            for batch in pq.ParquetFile(source/(split+'.parquet')).iter_batches(batch_size=64):
                for row in batch.to_pylist():
                    if row['source']=='tmax':
                        counts['TMax_untouched']+=1
                        continue
                    counts['scanned']+=1
                    raw,es=events(row);hits=inspect(es,row['instruction'])
                    if not hits:continue
                    reasons=sorted({r for h in hits for r in h['reasons']});reasoncounts.update(reasons)
                    case={k:row[k] for k in ['row_id','source','category','task_id','instruction']}
                    case.update(split=split,hits=hits,events=es)
                    f.write(json.dumps(case,ensure_ascii=False)+'\n')
                    index.append({k:case[k] for k in ['row_id','source','category','task_id','split']}|{
                      'reasons':reasons,'hit_count':len(hits),'messages':[h['message'] for h in hits]})
                    counts['candidates']+=1
                if counts['scanned']%2048==0:print(json.dumps({'split':split,**counts}),flush=True)
        (out/(split+'.candidate-index.json')).write_text(json.dumps(index,ensure_ascii=False,indent=2))
        summary['splits'][split]={**counts,'by_reason':dict(reasoncounts),
          'by_source':dict(collections.Counter(r['source'] for r in index))}
    summary['seconds']=time.time()-start
    (out/'scan-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
