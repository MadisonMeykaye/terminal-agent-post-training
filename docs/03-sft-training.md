# 03-sft-training

## 3  SFT：公开配方、双卡适配、验证与保存故障

### 3.1 关键配置及理由

| 参数 | 实际设置 | 设计依据 |
| --- | --- | --- |
| 全参/硬件 | FSDP2、2×A80080GB、DP2/SP1、LoRA0 | 基础能力补训；延续完整终端SFT路线 |
| 数据与epoch | 12,988条；上限2epoch/204updates | Nemotron、TMax公开2epoch；ceil(12988/128)=102步/epoch |
| batch | global128；每卡micro2；累积32 | 保留公开有效batch；micro4实测OOM，micro2最长对压力通过 |
| lr与调度 | 峰值2e−5；cosine；warmup21 | Nemotron主配方；21/204≈10.29%；不按GPU数线性缩放 |
| AdamW | betas .9/.95；eps1e−8；WD1e−4 | betas/WD来自主配方；eps为工程常用值 |
| 数值与显存 | BF16计算、FP32主参数/归约；clip1；activation checkpointing | 维持全参稳定性；长序列节省激活 |
| 上下文 | runtime32768；数据上限28000；不截尾 | 留出最长微批显存空间，同时保留完整轨迹 |
| 加速 | FA2、原生去padding、异步组批；无controller packing/CPU offload | 复用已装SkyRL；避免为4B另加并行维度或CPU慢路径 |

初版每卡micro1，后来在两卡最长对压力验收后改micro2；micro2长对59,529token、Adam状态和累积梯度建立后完整更新通过，采样显存78.9GiB，余量小，最终进一步收紧到28K。实际训练监督仅assistant内容和EOS，工具反馈仍在上下文中但不计loss。

### 3.2 验证、早停和最佳模型

正式验证每13次更新，对完整607条计算监督token加权交叉熵；step0仅诊断，不参与最佳训练模型排名或patience。使用Transformers EarlyStoppingCallback，patience=3次完整验证、min_delta=0，严格低于best才重置计数，相同也计无改善。保存一个受保护全局best HF；最新完整恢复断点独立管理，包含model/optimizer/scheduler/RNG/dataloader/monitor。保留逐步train loss、val loss、lr、grad norm与耗时曲线。

早期讨论过每epoch、每26、每5步验证，最终实际采用13步。检查点保存计划也从每20步调整到稀疏显式保存；实际可用完整恢复资产为step60。报告以实际运行/保存记录为准，不将旧预案当正式参数。

### 3.3 SFT没有自然停在78步

| step | 验证loss | 含义 |
| --- | --- | --- |
| 52 | 0.36691 | 仍下降 |
| 65 | 0.35660 | 仍下降 |
| 78 | 0.34983 | 最后成功导出的最佳HF |
| 91 | 0.34450 | 验证完成，导出失败，未获得完整HF |

SFT实际训练至91步；早停没有触发，第一epoch约102步才完成。step78已消费9,984条唯一轨迹，约0.769个完整数据遍历；没有“恢复重复喂同一批数据”的证据。后续选择78是可用资产选择，不是证明78为行为最优或已经收敛。

### 3.4 故障根因及修复层次

第91步HF导出时rank0仍向AutoFS共享网络存储写17,645,743,048字节F32 safetensors，rank1已进入barrier；默认Gloo同步600秒到期，抛Timed out waiting 600000ms，训练退出，只留incomplete。故障不是日志中确认的CUDA OOM或ENOSPC。CPU原尺寸对照：同399张量、本地save7.187秒+fsync13.387秒；AutoFS save143.908秒+fsync0.001秒；AutoFS反复出现FUSE request_wait_answer，支持网络存储写入/文件扩展/close等待。

处置先核实SkyRL原生超时变量SKYRL_WORKER_NCCL_TIMEOUT_IN_S，同时控制cpu:gloo/cuda:nccl；下一次设置3600秒，避免已知慢保存先被同步超时截断。更根本的路径是本地SSD序列化，再按原子发布/完成标记/旧best保护归档共享盘。该SFT staging补丁完成22项CPU回归及真实CPU双rank原生保存/重载；当时尚未重新启动SFT做GPU验收，不写成已经重跑成功。

### 3.5 为什么没有继续把SFT跑满

跨chat核对后的决策不是“收益已耗尽”。78→91验证loss仅再降约1.52%，尚无后续检查点的同协议任务收益；已有step78上的2,024对偏好训练链。换SFT起点需要重新DPO与完整评测。完整续训必须从60步恢复，重跑61—91；78的HF没有Adam、scheduler、RNG和数据游标，不能与60优化器拼成伪断点。因此固定78先验证复读修复，避免为未确认的任务收益重做整条链。这是收益/成本取舍。

证据：sft.formal.overrides.json；monitoring.policy.json；第91步HF导出失败排查；chat“汇总实验记录并生成Word文档”的续训讨论。
