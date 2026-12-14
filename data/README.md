# 数据、划分与发布内容

## SFT

固定上游revision见[upstream.json](manifests/upstream.json)。选择NVIDIA easy/medium通用终端技能轨迹和TMax `thinking_only_success`。原始所选池84,048条，先抽20,000，初始50% easy / 30% medium / 20% TMax。

最终训练12,988条，验证607条。训练easy7,856、medium1,255、TMax3,877；条数比60.49%/9.66%/29.85%，监督token比60.14%/14.44%/25.43%。训练完整token105,998,129，其中监督37,455,451；验证监督1,910,495。

去重、评测指令隔离、任务隔离验证、真实结束状态检查、伪造/危险行为审核、28K完整序列上限，及纠正误删的每步账本见[完整筛选流水](../docs/02-data-curation.md)。不通过简单关键词一刀切，不把上游文件名当成功证明。

训练监督assistant内容及EOS；工具反馈保留为上下文，不参与监督。对“JSON错误”反馈的识别曾误伤普通日志，修正为harness专用前缀。全量复读复核确认43条含监督问题片段，见[位置与原因](../results/data-audit/sft-repeat-confirmed43.csv)。这批缺陷没有被写成所有复读退化的唯一原因。

## Preference

候选1,968条，加抽250并保留80条补充。目标2,048，实际接受2,024，候选耗尽停止。主模型运行标识为`qwen3.8-flash`，导入32条既有样本。原正例保持不变，负例来自当前任务的代码、命令、推导和反馈，覆盖原样/变体/语义/混合循环及纯超长的24个子类。具体skill见[完整构造规则](../docs/recipes/negative-construction-skill.md)。

不是在线真实失败采集库：负例包含合成的重复输出与原工具反馈回放。真实模型失控轨迹用于确定故障形态，不把回放反馈写成真实执行。

按任务ID、源记录ID和共同前缀的连通组划分，seed20261205。训练1,822/验证202，任务、来源、共同前缀重叠均0。训练再排除18对完整分支超过22,000token的样本，实际1,804对，57次更新。验证202不变，最长22,029。

### Token数据契约

每条记录包含：

```text
pair_id, task_id, negative_type, prompt_length
chosen_input_ids, rejected_input_ids
chosen_score_mask, rejected_score_mask
```

必须满足：

```python
chosen_input_ids[:prompt_length] == rejected_input_ids[:prompt_length]
len(chosen_input_ids) == len(chosen_score_mask)
len(rejected_input_ids) == len(rejected_score_mask)
sum(chosen_score_mask[1:]) == sum(rejected_score_mask[1:]) > 0
not any(chosen_score_mask[:prompt_length])
not any(rejected_score_mask[:prompt_length])
```

`mask[t]=1`表示第t个token是受监督目标，实际语言模型使用前一位置预测它，因此比较`mask[1:]`。完整输入包含不计分的前缀和工具返回，长度可不同。等长控制直接作用于DPO求和log-prob中的目标token数量；它不消除所有内容、轮数或上下文带来的偏好线索。

运行 `python scripts/check_pairs.py FILE.jsonl`（也支持安装pyarrow后的Parquet），检查上面契约。检查失败不自动修改数据、补EOS或裁正例。

## 发布边界

Git仓库发布筛选说明、实际划分ID/哈希、长度排除清单、监督统计和结果审计；未上传模型、完整上游原始轨迹或训练Parquet。原始数据需遵守各上游条款；API密钥、实验室地址和私有运行目录不发布。历史脚本的外部快照/人工审核账本依赖在[复现说明](../docs/09-reproduction.md)列出。

## 可直接查看的真实构造样例

两对来自已接受的数据，保留原始token IDs和mask。

| 样例 | 正例 | 负例 | 检查 |
|---|---|---|---|
| 脚本编号变体 | [chosen](examples/dpo2048-0351/chosen.md) | [rejected](examples/dpo2048-0351/rejected.md) | [770/770目标token](examples/dpo2048-0351/checks.json) |
| 验证语义循环 | [chosen](examples/dpo2048-1808/chosen.md) | [rejected](examples/dpo2048-1808/rejected.md) | [805/805目标token](examples/dpo2048-1808/checks.json) |

`python scripts/check_pairs.py data/examples/pairs.jsonl` 可独立复查。样例来自NVIDIA语料，原内容依CC BY 4.0归属NVIDIA；负例为本项目合成改编。它们用于展示构造及mask，不是一个训练集。
