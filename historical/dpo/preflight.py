"""CPU-only file/version/model metadata checks. Never loads model weights."""

import argparse,hashlib,importlib.metadata as md,json,os,struct,sys

from pathlib import Path

D=Path(__file__).resolve().parent

PINS={'trl':'1.19.0','transformers':'5.16.1','accelerate':'1.12.0','datasets':'4.7.0','pyarrow':'21.0.0','tokenizers':'0.23.2','huggingface-hub':'1.15.0','safetensors':'0.8.0'}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def stream_sha(p):

    h=hashlib.sha256()

    with p.open('rb') as f:

        for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)

    return h.hexdigest()

def check_model(path,manifest):

    p=Path(path);c=json.loads((p/'config.json').read_text());assert c['model_type']=='qwen3' and c['vocab_size']==151936

    assert c.get('max_position_embeddings',0)>=32768

    actual=json.loads((p/'tokenizer.json').read_text());frozen=json.loads((D/'prepared/tokenizer.json').read_text())

    for key in ['model','normalizer','post_processor','added_tokens']:

        assert actual.get(key)==frozen.get(key),f'Checkpoint tokenizer component differs: {key}'

    cert=json.loads((D/'prepared/tokenizer-compat.json').read_text())

    actual_canonical=hashlib.sha256(json.dumps(actual,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

    assert cert['passed'] and cert['branches']==2*manifest['pairs'] and cert['checkpoint_tokenizer_canonical_sha256']==actual_canonical

    assert cert['frozen_tokenizer_sha256']==manifest['tokenizer_sha256']

    assert cert['prepared_manifest_sha256']==sha(D/'prepared/manifest.json')

    template=p/'chat_template.jinja'

    if template.exists():assert template.read_text()==(D/'prepared/chat_template.jinja').read_text(),'Checkpoint template text differs after universal-newline normalization'

    shards=sorted(p.glob('*.safetensors'));assert shards,'No exported step78 safetensors'

    tensors={};sizes={}

    for shard in shards:

        with shard.open('rb') as f:

            n=struct.unpack('<Q',f.read(8))[0];assert n<100_000_000

            header=json.loads(f.read(n))

        for key,value in header.items():

            if key=='__metadata__':continue

            assert key not in tensors;tensors[key]=value

            assert value['data_offsets'][1]<=shard.stat().st_size-8-n

        sizes[shard.name]=shard.stat().st_size

    index=p/'model.safetensors.index.json'

    if index.exists():assert set(json.loads(index.read_text())['weight_map'])==set(tensors)

    assert 'model.embed_tokens.weight' in tensors

    import torch

    from transformers import Qwen3Config,Qwen3ForCausalLM

    with torch.device('meta'):meta=Qwen3ForCausalLM(Qwen3Config.from_dict(c))

    from transformers.models.qwen3.modeling_qwen3 import Qwen3RotaryEmbedding

    rotary=Qwen3RotaryEmbedding(meta.config,device='cpu')

    theta=c['rope_parameters']['rope_theta'];dim=c['head_dim']

    expected_freq=1./(theta**(torch.arange(0,dim,2,dtype=torch.float32)/dim))

    assert torch.allclose(rotary.inv_freq,expected_freq,rtol=1e-6,atol=1e-8),'Checkpoint RoPE configuration interpreted incorrectly'

    expected=meta.state_dict();missing=set(expected)-set(tensors)

    if c.get('tie_word_embeddings'):missing.discard('lm_head.weight')

    assert not missing and not set(tensors)-set(expected),('Missing/unexpected checkpoint tensors',missing,set(tensors)-set(expected))

    for key,value in tensors.items():assert list(expected[key].shape)==value['shape'],('Tensor shape mismatch',key)

    return {'path':str(p),'config_sha256':sha(p/'config.json'),'model_type':c['model_type'],'num_hidden_layers':c['num_hidden_layers'],'torch_dtype':c.get('torch_dtype',c.get('dtype')),'vocab_size':c['vocab_size'],'rope_theta':theta,'native_rope_frequency_check':True,'shard_bytes':sizes,'tensor_count':len(tensors),'headers_valid':True,'weights_loaded':False}

def main():

    ap=argparse.ArgumentParser();ap.add_argument('--model');ap.add_argument('--hash-weights',action='store_true');args=ap.parse_args()

    m=json.loads((D/'prepared/manifest.json').read_text());versions={p:md.version(p) for p in PINS}

    assert versions==PINS,(versions,PINS)

    for name,h in m['prepared_sha256'].items():assert sha(D/'prepared'/name)==h

    assert sha(D/'prepared/tokenizer.json')==m['tokenizer_sha256']

    assert sha(D/'prepared/chat_template.jinja')==m['template_sha256']

    result={'versions':versions,'torch_version':md.version('torch'),'prepared_files_verified':True,'max_sequence_tokens':m['max_sequence_tokens'],'gpu_initialized':False,'model_check':'not_requested'}

    if args.model:result['model_check']=check_model(args.model,m)

    if args.model:

        assert md.version('torch')=='2.14.0+cu130','Target the existing CUDA 13.0 PyTorch build'

        assert sys.version_info[:2]==(3,12),'Target Python 3.12'

        if args.hash_weights:result['weight_sha256']={p.name:stream_sha(p) for p in sorted(Path(args.model).glob('*.safetensors'))}

    import inspect,torch

    from trl import DPOTrainer

    native_hash=sha(Path(inspect.getfile(DPOTrainer)))

    contract=json.loads((D/'upstream/source-contract.json').read_text())

    assert native_hash==contract['dpo_trainer_sha256'],'Native TRL implementation changed'

    result['native_dpo_trainer_sha256']=native_hash

    assert not torch.cuda.is_initialized();result['gpu_initialized']=torch.cuda.is_initialized()

    out=D/'reports';out.mkdir(exist_ok=True)

    if 'weight_sha256' in result:(out/'step78-weight-manifest.json').write_text(json.dumps({'model':result['model_check'],'weight_sha256':result['weight_sha256']},indent=2)+'\n')

    (out/'preflight.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
