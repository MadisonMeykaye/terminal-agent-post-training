"""Uniform, without-replacement sampling BEFORE deduplication or filtering."""
from collections import Counter
import hashlib
import importlib.metadata
import json
from pathlib import Path
import time

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

OUT=Path(__file__).resolve().parent
SEED=42


def instruction_of(row,source):
    messages=row.get('conversations') or row.get('messages') or []
    user=next((m.get('content') or '' for m in messages if m.get('role')=='user'),'')
    if source in ('easy','medium') and 'Task Description:' in user:
        return user.split('Task Description:',1)[1].split('Current terminal state:',1)[0].strip(),'terminus_template'
    if source=='tmax' and user.startswith('Please solve this task:'):
        return user.removeprefix('Please solve this task:').split('## Recommended Workflow',1)[0].strip(),'tmax_template'
    return user.strip(),'fallback_full_user'


def main():
    started=time.time()
    manifest=json.loads((OUT.parent/'active-candidate-sources.json').read_text())
    assert len(manifest['files'])==13
    plan=[]
    for source,total in [('easy',10000),('medium',6000),('tmax',4000)]:
        entries=sorted([x for x in manifest['files'] if x['source']==source],key=lambda x:x['path'])
        assert len(entries)==(1 if source=='tmax' else 6)
        quotas=[total//len(entries)]*len(entries)
        for index in np.random.default_rng(SEED).permutation(len(entries))[:total%len(entries)]:quotas[int(index)]+=1
        for entry,quota in zip(entries,quotas):
            category=entry['path'].split('/')[-2] if source!='tmax' else 'only_success'
            assert source=='tmax' or category not in {'model_training','scientific_computing','data_querying','security'}
            assert not (source=='medium' and category=='data_science')
            if source=='tmax':assert 'thinking_only_success/' in entry['path']
            path=Path(entry['local_path'])
            assert path.stat().st_size==entry['bytes'] and entry['verified']
            n=pq.ParquetFile(path).metadata.num_rows
            assert n>=quota,(source,category,n,quota)
            seed=int.from_bytes(hashlib.sha256(f'{SEED}|{source}|{category}'.encode()).digest()[:8],'little')
            selected=np.random.default_rng(seed).choice(n,size=quota,replace=False).tolist()
            plan.append(dict(entry,category=category,available_rows=n,sample_rows=quota,row_indices=sorted(selected),group_seed=seed))
    target=OUT/'sampled.parquet'
    assert not target.exists(),'Keep existing random sample immutable; use a new namespace for another seed.'
    (OUT/'sampling-plan.json').write_text(json.dumps({'seed':SEED,'method':'NumPy default_rng.choice without replacement, equal category quotas',
       'numpy_version':np.__version__,'groups':plan,'resampling_after_cleaning':False},indent=2))
    schema=pa.schema([(k,pa.string()) for k in ['row_id','source','category','repo','revision','source_file','task_id',
        'instruction','instruction_extraction','raw_record_json']]+[('source_row',pa.int64()),('retention_rank',pa.uint64())])
    rows_by_group=Counter();extraction=Counter();task_sets={};buffer=[]
    with pq.ParquetWriter(target,schema,compression='zstd') as writer:
        for group in plan:
            pf=pq.ParquetFile(group['local_path']);wanted=set(group['row_indices']);offset=0
            for batch in pf.iter_batches(batch_size=64):
                indices=sorted(i-offset for i in wanted if offset<=i<offset+batch.num_rows)
                if indices:
                    for local_idx,row in zip(indices,batch.take(pa.array(indices,type=pa.int64())).to_pylist()):
                        index=offset+local_idx;source=group['source'];metadata=row.get('metadata') or {}
                        tid=str(row.get('task') or metadata.get('task') or '')
                        instruction,status=instruction_of(row,source)
                        identity=f"{group['repo']}@{group['revision']}:{group['path']}:{index}"
                        rid=hashlib.sha256(identity.encode()).hexdigest()
                        record={'row_id':rid,'source':source,'category':group['category'],'repo':group['repo'],'revision':group['revision'],
                          'source_file':group['path'],'source_row':index,'task_id':tid,'instruction':instruction,'instruction_extraction':status,
                          'raw_record_json':json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')),
                          'retention_rank':int.from_bytes(hashlib.sha256(f'{SEED}|keep|{rid}'.encode()).digest()[:8],'little')}
                        buffer.append(record);rows_by_group[f"{source}/{group['category']}"]+=1;extraction[status]+=1
                        task_sets.setdefault(source,set()).add((group['category'],tid))
                        if len(buffer)>=64:writer.write_table(pa.Table.from_pylist(buffer,schema=schema));buffer=[]
                offset+=batch.num_rows
            assert rows_by_group[f"{group['source']}/{group['category']}"]==group['sample_rows']
            print(json.dumps({'event':'sampled','source':group['source'],'category':group['category'],'rows':group['sample_rows']}),flush=True)
        if buffer:writer.write_table(pa.Table.from_pylist(buffer,schema=schema))
    assert pq.ParquetFile(target).metadata.num_rows==20000
    summary={'seed':SEED,'sampled_rows':20000,'source_rows':{'easy':10000,'medium':6000,'tmax':4000},
      'category_rows':dict(rows_by_group),'sampled_distinct_task_ids_by_source':{k:len(v) for k,v in task_sets.items()},
      'instruction_extraction':dict(extraction),'seconds':time.time()-started,'sample_file':str(target),
      'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
      'quality_filter_applied':False,'deduplication_applied':False,'contamination_filter_applied':False,'resampling_after_cleaning':False}
    (OUT/'sampling-summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
