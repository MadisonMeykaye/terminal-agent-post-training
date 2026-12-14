"""Exercise fused AdamW on actual sharded DTensor parameters, CPU/Gloo."""
import json,tempfile
from pathlib import Path
import torch
import torch.distributed as dist
from torch.distributed.device_mesh import init_device_mesh
from torch.distributed.tensor import distribute_tensor,Shard
with tempfile.TemporaryDirectory()as directory:
 dist.init_process_group('gloo',init_method=(Path(directory)/'store').as_uri(),rank=0,world_size=1)
 try:
  mesh=init_device_mesh('cpu',(1,))
  original=torch.arange(32,dtype=torch.float32).reshape(8,4)/32
  p=torch.nn.Parameter(distribute_tensor(original.clone(),mesh,[Shard(0)]))
  ref=torch.nn.Parameter(original.clone())
  fused=torch.optim.AdamW([p],lr=1e-6,weight_decay=0.,fused=True)
  regular=torch.optim.AdamW([ref],lr=1e-6,weight_decay=0.,foreach=False)
  for step in range(57):
   p.grad=torch.ones_like(p);ref.grad=torch.ones_like(ref)
   fused.step();regular.step();fused.zero_grad(set_to_none=True);regular.zero_grad(set_to_none=True)
  assert torch.allclose(p.full_tensor(),ref,atol=1e-7,rtol=1e-6)
  assert not torch.equal(p.full_tensor(),original)
  print(json.dumps({'passed':True,'fused_AdamW_on_DTensors':True,'optimizer_updates':57,'matches_regular_AdamW':True,'GPU_used':False,'torch_version':torch.__version__}))
 finally:dist.destroy_process_group()
