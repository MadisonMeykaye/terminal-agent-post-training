"""Small durable metadata operations used by the native checkpoint adapter."""
import json
import os
from pathlib import Path
import tempfile


def atomic_text(path, text):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    name=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,
                                         prefix='.'+path.name+'.',delete=False) as stream:
            name=stream.name;stream.write(text);stream.flush();os.fsync(stream.fileno())
        os.replace(name,path);name=None
    finally:
        if name is not None:Path(name).unlink(missing_ok=True)


def atomic_json(path,value):
    atomic_text(path,json.dumps(value,indent=2,allow_nan=False)+'\n')


def read_metric_rows(path):
    """Only an unterminated final JSONL record may be dropped after a crash."""
    path=Path(path)
    if not path.exists():return []
    lines=path.read_text(encoding='utf-8').splitlines(keepends=True);rows=[]
    for index,line in enumerate(lines):
        if not line.strip():continue
        try:rows.append(json.loads(line))
        except json.JSONDecodeError:
            if index!=len(lines)-1 or line.endswith('\n'):raise
            atomic_text(path.with_name(path.name+'.torn-tail'),line)
            atomic_text(path,''.join(json.dumps(row)+'\n' for row in rows))
    return rows
