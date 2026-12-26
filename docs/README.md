# 技术报告目录

详细章节从原实验报告保留数据流水、参数依据、故障过程和逐题分析，更新为三模型各两轮TBLite结果。[在线 RL 专章](11-rl.md) 单独报告三次训练及横向复测。

| 章节 | 内容 |
|---|---|
| [01 Base](01-base-evaluation.md) | 初始能力缺口、格式、结束和反馈处理 |
| [02 数据](02-data-curation.md) | 来源revision、采样、去重/隔离、审核、误删恢复、最终配比 |
| [03 SFT](03-sft-training.md) | 参数设计、验证早停、保存故障和起点选择 |
| [04 SFT结果](04-sft-results.md) | 得分变化、复读恶化、机制排查与候选方案 |
| [05 偏好数据](05-preference-data.md) | 目标模式、审核、24子类、合成属性、长度契约 |
| [06 联合训练](06-sft-dpo-results.md) | SFT+DPO理由、参数、收益、丢分和遗留循环 |
| [07 评测协议](07-evaluation-protocol.md) | 两轮统计、超时保留真实分、JSON与复读标签 |
| [08 逐题](08-tblite-task-analysis.md) | 100题、三模型、两轮的评分与失败过程 |
| [09 复现](09-reproduction.md) | 环境、可执行入口和所需外部资产 |
| [10 工程](10-engineering.md) | 远端sandbox、预构建、OOM、写盘和备份 |

`historical/`中的三份详细分析来自原116题单轮审计，用于保留故障原文及过程。TBLite主数字以新的600条统一记录为准；Endless16仍独立单轮报告。它们不是额外600条实验。
