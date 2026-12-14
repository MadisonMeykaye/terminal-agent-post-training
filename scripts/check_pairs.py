"""Read-only validation; never truncate, append EOS, or change source records."""
import argparse,json
from pathlib import Path
from pair_contract import validate_pair

def rows(path):
    if path.suffix=='.parquet':
        import pyarrow.parquet as pq
        for batch in pq.ParquetFile(path).iter_batches(batch_size=128):
            yield from batch.to_pylist()
    else:
        with path.open(encoding='utf-8') as f:
            for line in f:
                if line.strip():yield json.loads(line)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('file',type=Path);ap.add_argument('--max-length',type=int,default=32768);a=ap.parse_args()
    count=0;maximum=0
    for i,row in enumerate(rows(a.file),1):
        try:result=validate_pair(row,a.max_length)
        except ValueError as e:raise SystemExit(f'row {i} / {row.get("pair_id", "unknown")}: {e}')
        count+=1;maximum=max(maximum,result['chosen_full_tokens'],result['rejected_full_tokens'])
    if not count:raise SystemExit('No pairs found')
    print(json.dumps({'pairs':count,'max_full_tokens':maximum,'all_scored_lengths_equal':True,'source_modified':False},indent=2))

if __name__=='__main__':main()
