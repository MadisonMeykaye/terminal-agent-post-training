# Terminal Agent Post-Training

**Qwen3-4B 的终端 Agent 后训练：基础能力 SFT，以及针对生成失控的 SFT+DPO。**

从 Base 评测定位问题，完成 NVIDIA/TMax 轨迹选择、质量筛选、工具协议统一、全参 SFT、偏好数据构造及联合 SFT+DPO。通过同一批 TBLite100、每个模型两轮的 **600 次任务评测**，同时观察任务得分、交卷行为、JSON 错误、机械复读和跨轮循环。

项目展示完整实验过程：**基础能力提升 → SFT 后单轮机械复读恶化 → 偏好训练显著抑制单轮机械复读，跨轮循环仍未解决。**

## 在线 RL 与同分布泛化

[三次训练与失败分析](docs/11-rl.md) · [640 次逐题结果](results/rl/endless32.csv) · [训练与验证划分](data/manifests/rl429.json) · [复算脚本](scripts/compare_rl.py)

在相同 Endless32 留出题上，各模型独立评测五轮。DPO 为 53.125%，第二次 RL step11 为 50.000%，第三次 RL step10 为 **56.875%**，step20 回落至 51.875%。第三次 RL 在 TBLite100 的满分数从 6 降至 3，跨轮循环也未改善。两个任务集分别报告。

## Base、SFT 与 SFT+DPO 的主要结果

每格为两轮平均；计数单位是每100题的平均题数。平均任务分保留部分分，和满分率分开报告。

| TBLite100 | Base | SFT step78 | SFT+DPO step57 |
|---|---:|---:|---:|
| 平均任务分（0–1） | 0.00550 | 0.05666 | **0.07305** |
| 满分率 | 0.5% | 5.5% | **6.0%** |
| 满分题数：两轮分别 | 1 / 0 | 7 / 4 | 6 / 6 |
| 部分分题数 | 0.5 | 0.5 | **2.5** |
| 正常交卷 | 23.0 | 11.5 | **24.5** |
| 上下文超限 | 72.5 | 84.0 | **72.5** |
| 单轮原样机械复读 | 3.0 | 35.0 | **7.5** |
| 跨轮完整回复原样重发 | 72.5 | 21.5 | **17.0** |
| 跨轮循环合计 | 73.0 | 38.0 | 39.5 |
| 收到超长动作未执行反馈 | 5.0 | 46.0 | **10.5** |

SFT 相比 Base 增加 **5.0个百分点**满分率，但单轮机械复读从3.0增至35.0题。联合训练相比 SFT 将单轮机械复读从35.0降至7.5题，**减少78.6%**，平均任务分增加0.01639，约 **1.64个百分点**；跨轮循环总量没有改善。

JSON 方面也存在不同方向的变化：语法拒绝反馈题数为13.5→2.5→6.0，严格JSON解析失败（含输出截断）为47.5→65.0→49.0。**没有宣称 JSON 错误消失，也没有把所有超限归为复读。** 完整指标见 [结果表](results/tblite/stage-metrics.csv) 和 [口径说明](docs/07-evaluation-protocol.md)。

两轮是重复的单次尝试评测，不是 pass@2；温度0下仍观察到轮间差异，原始轮次逐条保留。Endless16是单轮探索验证，独立列在[详细结果](docs/06-sft-dpo-results.md)，不并入 TBLite。

![TBLite two-round results](assets/results.png)

## 实验路线

```mermaid
flowchart LR
  A[Base 终端能力诊断] --> B[NVIDIA + TMax 筛选与协议统一]
  B --> C[全参 SFT / step78]
  C --> D[失败轨迹归因与重复模式分析]
  D --> E[保留原正例 + 构造失控负例]
  E --> F[全参 SFT+DPO / step57]
  F --> G[同协议两轮 TBLite + 逐题审计]
```

| 阶段 | 数据与关键配置 |
|---|---|
| SFT | 最终12,988训练 / 607验证；global batch128，2×A80080GB，每卡micro2，累积32；峰值lr2e-5，cosine，warmup21；最多2epoch |
| SFT 选择 | 全验证集每13步评估，patience3；实际至91步导出故障，使用最后完整导出的best step78；不是已收敛早停 |
| 偏好数据 | 目标2,048，实际接受2,024；正例保持原样，合成负例覆盖24个子类；同源任务/前缀隔离划分 |
| SFT+DPO | 1,804训练 / 202验证，18个过长训练对排除；global batch32；全参FSDP2；lr1e-6，1epoch/57步；β=0.1，`L = L_DPO + 0.2 L_SFT` |
| 长度控制 | 正负 **参与loss的assistant目标token数严格相等**；完整上下文长度允许不同；不截断原正例 |
| 评测 | T0、seed42、单轮8192、上下文32768、总并发8、TP1×2、BF16、独立引擎显存预留0.85；冻结模板、harness、任务和评分 |

## 阅读顺序

1. [Base诊断](docs/01-base-evaluation.md)：具体缺什么能力，评分、格式和结束行为有何区别。
2. [数据筛选](docs/02-data-curation.md)：来源、初始配比、每轮删除/恢复数量、最终监督token配比。
3. [SFT训练](docs/03-sft-training.md)：参数、验证与早停、step91导出失败及修复。
4. [SFT收益与退化](docs/04-sft-results.md)：两轮结果、复读模式和机制排查证据。
5. [偏好数据](docs/05-preference-data.md)：正例审核、负例构造、长度控制、选择联合损失的理由。
6. [SFT+DPO结果](docs/06-sft-dpo-results.md)：配置、TBLite与Endless分开报告、改善/丢分案例。
7. [评测协议与统计口径](docs/07-evaluation-protocol.md)、[100题逐题对照](docs/08-tblite-task-analysis.md)。
8. [复现与运行](docs/09-reproduction.md)、[工程问题](docs/10-engineering.md)、[数据说明](data/README.md)。

## 本地查看和验证

只复算结果与检查证据不需要GPU，也不需要安装训练框架：

```bash
python scripts/summarize_results.py
python scripts/validate_release.py
python -m unittest discover -s tests -v
```

训练入口是对既有 TRL 原生损失和FSDP2的封装。`historical/`保留脱敏的实际脚本供审计，和可配置入口分开；完整上游训练数据、模型权重及机器镜像不打进Git。具体环境、数据依赖和可执行范围见[复现说明](docs/09-reproduction.md)。

## 目录

```text
configs/             实际配方、监控策略、统一评测参数、模板
data/manifests/      上游revision、划分/长度/来源清单与构造统计
docs/                完整实验过程、逐题归因、工程排错和参考资料
historical/          脱敏的原始SFT、清洗、偏好构造与DPO脚本
training/dpo/        原生TRL适配器、配置和可配置训练入口
results/             六轮逐题分数、行为标签、检查记录与曲线数据
scripts/             结果复算、数据契约检查、证据校验、图表生成
tests/               数据契约与统计口径检查
```

## 来源与边界

框架：[SkyRL](https://github.com/skyrl-project/SkyRL)、[TRL](https://huggingface.co/docs/trl/dpo_trainer)、[Harbor](https://github.com/harbor-framework/harbor)、[vLLM](https://docs.vllm.ai/en/stable/usage/reproducibility/)。数据：[NVIDIA Nemotron-Terminal-Corpus](https://huggingface.co/datasets/nvidia/Nemotron-Terminal-Corpus)、[TMax SFT](https://huggingface.co/datasets/allenai/tmax-sft)。来源revision、许可与引用见 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md)。

这里的任务分数绝对值仍然较低。项目证明的是特定数据与训练流程下观测到的能力和行为变化；未完成数据配比、β、SFT系数、LoRA/全参的独立消融。合成负例的工具反馈含回放内容，不冒充teacher真实执行。在线 RL 使用独立评测表。
