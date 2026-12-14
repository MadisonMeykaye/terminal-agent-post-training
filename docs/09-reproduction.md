# 复现、运行与环境

## 不需要GPU的证据复算

```bash
git clone https://github.com/MadisonMeykaye/terminal-agent-post-training.git
cd terminal-agent-post-training
python scripts/summarize_results.py
python scripts/validate_release.py
python -m unittest discover -s tests -v
```

Python3.10以上即可。脚本只读取已发布证据，不请求模型API，不执行轨迹中的命令。`python scripts/plot_results.py` 另需matplotlib，重建README图表。

## 原实验环境

| 项 | 记录 |
|---|---|
| GPU | 2×A80080GB |
| Model | Qwen3-4B；全参；BF16计算、FP32 master |
| SFT | SkyRL原生SFT/FSDP2；FA2、去padding、异步组批；项目监控/保存回调 |
| Preference | TRL1.19.0、Transformers5.16.1、Accelerate1.12.0 |
| Data | datasets4.7.0、pyarrow21.0.0、tokenizers0.23.2 |
| Evaluation | vLLM0.33.0、Harbor0.14.0、LiteLLM1.102.1 |

训练依赖见[requirements-training.txt](../requirements-training.txt)，DPO历史完整解析锁见[uv.lock](../historical/dpo/uv.lock)。CUDA/PyTorch/FA2需与机器匹配安装。SFT原入口还检查已安装框架的stop-control补丁，缺少时拒绝执行；不是安装最新版SkyRL就等同历史环境。

## 重建SFT输入

1. 按[固定revision](../data/manifests/upstream.json)取得NVIDIA、TMax和Base tokenizer。
2. 依据[筛选流水](02-data-curation.md)重建抽样、近重复、评测隔离、任务分组划分和质量决定。
3. 使用Harbor Terminus2协议转换，冻结[chat template](../configs/chat_template.jinja)。工具反馈保留为上下文，不监督工具token。
4. 检查28K完整序列上限、EOS、角色/调用/反馈和loss mask，再按[最终配方](../configs/sft-formal.overrides.json)及[监控策略](../configs/sft-monitoring.policy.json)运行。

`historical/curation/`是实际筛选快照，引用的`frozen/`还需要原生Harbor parser、上游mask scanner、冻结数据及人工review账本。外部资产未全部发布，完整相同12,988条筛选不提供伪造的一键入口。发布代码与原文件的哈希映射见[来源清单](../data/manifests/publication-provenance.json)。

`historical/sft/`保存实际训练入口/回调/保存实现。默认路径是脱敏历史路径，应替换为自有数据与模型目录。SFT实际到91步，78是最后成功导出的best；HF权重不含完整optimizer/RNG/游标，不能冒充完整续训断点。

## 偏好数据与联合训练

依照[数据契约](../data/README.md)，先使用发布的split及18对长度排除清单准备训练1,804/验证202。原负例生成脚本位于`historical/preference/`，依赖冻结来源池、序列化器和审核状态，不自动调用付费API。

可配置入口使用预tokenized collator，DPO、chosen SFT、reference打分和FSDP2走原生TRL。检查输入并打印计划，不加载GPU模型：

```bash
python training/dpo/train.py --model /models/step78 \
  --train /data/train1804.parquet --validation /data/val202.parquet \
  --output /runs/sft-dpo
```

安装并核对训练环境后执行：

```bash
torchrun --standalone --nproc_per_node=2 training/dpo/train.py \
  --model /models/step78 --train /data/train1804.parquet \
  --validation /data/val202.parquet --output /runs/sft-dpo --execute
```

原实验每10步及末步验证、仅保存final；可配置入口同样只保存final。reference由原生TRL预计算。原初始验证/缓存只有模型、token、mask、模板和数据版本全部相同才可复用。该可配置封装与原始`historical/dpo/train.py`分开：发布前做语法和数据契约检查，本次打包没有再租GPU重跑。原适配器与联合loss已有[CPU数值和梯度验收](../results/checks/mixed-loss-cpu.json)。

## 评测

[统一评测参数](../configs/evaluation.json)和训练采样参数分开。需要原任务、镜像、评分器、冻结harness与权重。每轮保留请求/回复、命令、反馈、解析/执行状态、验证器原分、异常、耗时和配置哈希；重建引擎与任务容器。

无评分和实际0分分开。超时后评分器已给正分时保留正分。原始镜像和完整云端资产不随Git发布，新机器运行前核对其来源与评分文件哈希。公开依据：[TRL](https://huggingface.co/docs/trl/dpo_trainer)、[SkyRL](https://github.com/skyrl-project/SkyRL)、[Harbor](https://github.com/harbor-framework/harbor)、[vLLM reproducibility](https://docs.vllm.ai/en/stable/usage/reproducibility/)。本地配比、长度、batch和损失系数属于工程选择。
