# 第91步HF导出失败排查

## 后续更新：已定位到AutoFS写入等待（2026-12-03）

不能只延长超时。新增了磁盘/内存只读检查、历史监控核查、256MiB和1GiB分阶段实验，以及真实78步权重原尺寸对照。全部探测不使用GPU，未停止评测；写入文件均位于独立拥有的临时目录，结束后已清除。

**已确证的瓶颈：HF权重同步直写AutoFS共享存储，客户端在文件扩展、write及close中等待FUSE服务回复。** 这段等待位于分布式导出的末尾barrier之前。不能把具体某次等待直接归因成某种厂商服务端故障；容器内看不到宿主AutoFS服务进程、连接统计或服务端日志。

### 原尺寸对照，不靠小文件外推

只读加载78步原文件，使用同一安装版本`safetensors.torch.save_file`保存同一批399个F32张量，输出文件都是17,645,743,048字节。源读取的major faults均为0。各条件一次，不把它冒称稳定带宽基准或统计检验。

| 目标 | 原生save_file | 额外fsync | CPU时间（save_file阶段） |
|---|---:|---:|---:|
| 本地系统盘SSD `/tmp` | 7.187秒 | 13.387秒 | 7.149秒 |
| AutoFS共享盘 | 143.908秒 | 0.001秒 | 6.615秒 |

因此本次AutoFS保存阶段约137秒不是客户端CPU计算时间。系统盘连同同步为20.574秒，AutoFS连同同步为143.909秒，约7倍差异。仅比save_file则约20倍；两者口径不能混淆。相同大文件在本地很快完成，说明16GiB序列化本身不必耗时数分钟。

实时采样AutoFS阶段反复出现`request_wait_answer`，同时系统调用为`write(1)`、`close(3)`和`ftruncate(77)`。这些调用的文件描述符明确指向本次AutoFS临时文件。Linux FUSE源码中该等待点等待用户态服务处理请求；这是存储请求等待的直接证据，而不是从GPU利用率猜测。采样次数不是精确的系统调用耗时剖析。见`fullsize-samples.json`、`fullsize-results.json`及`fullsize-completion.json`。

256MiB对照的总速率：本地SSD约780–887MiB/s，内存盘约3050–3088MiB/s，AutoFS约39–54MiB/s。1GiB的普通写入、预扩展后写入、单tensor/400tensor safetensors均能正常完成；原始write约9–12秒，close约3.7–4.4秒，独立fsync和rename很小。1GiB预扩展本身约0.003秒，未发现一个稳定的“safetensors预扩展必然异常”缺陷。不同时间/文件大小的带宽有明显变化，不能将256MiB速率直接外推给16GiB。

### 排除与历史监控

- cgroup v1内存上限240GiB，历史峰值约96.45GiB；`memory.failcnt=0`、`oom_kill=0`、无swap。
- 网络存储空闲约121.38GiB，inode还剩189,776/200,000；未见容量/inode耗尽。容器块设备的bps/iops节流配置为空；这不能排除宿主或服务端QoS。
- 平台只读监控数据库保留5秒粒度历史。91步验证结束后约11秒，GPU活动已降至接近0，内存稳定约25GiB，CPU使用量明显下降，并一直维持到退出。同期系统盘和本地数据盘占用没有大幅增长，不支持本地临时盘写满或主机内存不足解释。监控不含AutoFS吞吐量，不能从它还原具体服务端限速曲线。见`monitor-export91-window.json`和`historical-resource-summary.json`。
- HF输出全部399个张量为F32，单文件16.43GiB；写出量因此很大。计算使用BF16不意味着HF导出自动是BF16。不能为了减小推理导出文件而擅自修改训练master参数精度或完整恢复断点。

### 处置方向修正

优先把HF本地序列化与网络归档分开，让本地SSD承担热写入，再按已验证的发布/保留逻辑归档到网络盘。AutoDL官方明确把文件存储定位为IO一般的共享网络存储，建议高IO内容使用本地数据盘。当前系统盘约28.75GiB空闲，可以容纳单份16.43GiB临时HF；数据盘约14.3GiB空闲，不能假定它也放得下。约45GiB完整恢复断点还需单独规划空间。

本地序列化后若仍同步等待网络复制，总等待时间仍会存在；只有正确衔接后台归档、完成标记和旧best保护，才可能把网络复制移出训练停顿。不能仅换临时目录就宣称训练已提速。已查PyTorch原生异步DCP及SkyRL保存代码：DCP异步能力不等于当前HF导出已经支持异步，不能未经适配/验收直接替换当前格式。当前尚未修改保存路径、序列化或训练进程。

3600秒超时只保留为防御措施，不再将它作为主修复。对91步当时异常拥塞/限速/宿主缓存的更细区分，需要对应时刻的宿主AutoFS日志；当前可以确证到FUSE存储等待这一层，不编造更深原因。

新增来源：[AutoDL文件存储](https://api.autodl.com/docs/fs/)、[safetensors v0.8.0写入实现](https://github.com/huggingface/safetensors/blob/v0.8.0/safetensors/src/tensor.rs)、[Linux FUSE等待处理](https://github.com/torvalds/linux/blob/v5.4/fs/fuse/dev.c)、[PyTorch异步DCP方案及边界](https://docs.pytorch.org/tutorials/recipes/distributed_async_checkpoint_recipe.html)。以下为前一轮现场与超时机制分析。

直接故障已经定位：第91步训练与验证完成后，rank0仍在写HF权重，rank1进入导出末尾的默认进程组barrier；等待达到600秒后，Gloo抛出接收超时，原生训练退出。当前证据支持“写权重阶段过慢或阻塞，使同步等待先到期”。尚不能证明AutoDL文件存储后端发生了哪一种具体故障。

## 现场证据

- `capture.json`保存完整错误栈：`FSDPStrategy.save_hf_model`第611行的`dist.barrier()`抛出`Timed out waiting 600000ms for recv operation to complete`。错误由pid115168报告。
- 原训练的底层日志是`/tmp/skyrl-logs/infra-261202_220130.log`，不是Ray重定向后的空worker日志。rank0已经创建91步导出目录并进入`Writing model shards: 0/1`，没有写完标记。
- 同一路径13/26/39/52/65/78步的实际权重写入耗时分别为126.78、140.41、134.51、407.06、190.88、266.15秒。这里是写权重耗时，不含完整训练或验证耗时。
- HF权重文件为17,645,743,048字节，约16.43GiB，目标位于`fuse.autofs`网络文件存储。单份权重若600秒才写完，平均速度约需28.05MiB/s；写前整理及元数据操作还会占用等待时间。此前完整60步恢复断点整体保存约25分钟，但其各rank都在写各自状态，与HF单rank写入、其他rank立即等待的情况不同。
- 现场未见CUDA OOM、ENOSPC或Ray内存驱逐的明确报错。内核日志无读取权限，因此没有据此宣称已经排除所有主机级故障。
- 91步导出仅留下`.incomplete`标记，不能作为完整模型或恢复点使用。

## 原生能力与最小处置

安装版本的`skyrl/env_vars.py`第22行定义了`SKYRL_WORKER_NCCL_TIMEOUT_IN_S`，默认600秒。`DistributedTorchRayActor.init_worker_process_group`将它传给`backend="cpu:gloo,cuda:nccl"`的默认进程组，因此这个名称虽然包含NCCL，也控制本次使用的Gloo同步等待。原生`prepare_runtime_environment`会把`SKYRL_*`环境变量传给Ray workers。

已准备下一次恢复使用的环境文件`/root/autodl-tmp/skyrl-harbor-repro/reports/sft-export91-failure-20261203/resume-environment.json`：

```json
{"SKYRL_WORKER_NCCL_TIMEOUT_IN_S": "3600"}
```

3600秒是针对当前网络存储和既有长保存耗时提出的工程容错值，不是论文参数，也不是磁盘故障的修复证明。它扩大所有默认进程组操作的等待上限，真实通信故障也可能更晚被报告。继续保留整体运行时限及完整性检查，不忽略保存异常、不重试已经失效的进程组。无需改写权重序列化或保存算法。

该文件目前仅是恢复配置草案；未改动正在运行的TBLite评测、未重启SFT，未改动训练数据、优化器、学习率、204步上限或60/110/160/204保存计划。

## 已执行验证与边界

1. 实验室使用安装源码中未改写的方法体、真实tiny Qwen3 HF保存、两个真实CPU Gloo进程：注入rank0慢写3秒，在等待1秒时复现相同`unbound_buffer.cc:78`超时；等待10秒时两进程通过，并实际重新加载HF权重。临时测试权重已随独立临时目录清理。见`cpu-barrier-reproduction.json`。
2. 在云端安装版本中，原生环境准备函数实际转发`3600`；调用两个rank的原生worker初始化方法，拦截进程组创建参数，均收到`cpu:gloo,cuda:nccl`和3600秒。硬件探测、进程组创建和CUDA mesh被mock，未分配GPU。见`native-timeout-wiring.json`。这不是双卡恢复或慢AutoFS实测验收。
3. 初次配置探测调用原生peer-access检查时自动启动了无GPU Ray实例，导致等待GPU资源而超时；后续显式隔离该硬件探测。已确认没有遗留Ray后台服务，评测GPU进程仍为163270、163263，未被停止。保留探测失败记录，不把它算作通过。

## 可用恢复资产

- 60步完整恢复断点的文件尺寸清单、6份rank ZIP头及LATEST核验通过；本次训练此前确已从它恢复并继续运行。
- 78步最优HF完整保留，已被双卡vLLM实际加载并正在评测；这是推理权重，不能替代60步的Adam、调度器、随机状态和数据游标。
- 从完整断点恢复需要回到60步，重跑61至91步。不能用78步权重配60步优化器伪装成完整续训。

先完成base与78步TBLite测量。恢复前仍须使用原有冻结输入校验、明确60步恢复路径和原整体时间上限，并实际确认新进程组超时配置。GPU保存路径尚未在3600秒配置下实测，不能称为已经彻底修复。

## 查证来源

- [SkyRL原生环境变量定义](https://github.com/NovaSky-AI/SkyRL/blob/main/skyrl/env_vars.py)
- [SkyRL原生worker初始化](https://github.com/NovaSky-AI/SkyRL/blob/main/skyrl/backends/skyrl_train/workers/worker.py)
- [SkyRL原生HF导出](https://github.com/NovaSky-AI/SkyRL/blob/main/skyrl/backends/skyrl_train/distributed/fsdp_strategy.py)
- [PyTorch 2.14进程组与barrier超时说明](https://docs.pytorch.org/docs/2.14/distributed.html)
- [SkyRL已有HF导出超时讨论#266](https://github.com/NovaSky-AI/SkyRL/issues/266)：用于查证社区存在相似症状；不据此认定本次底层原因完全相同。
- [AutoDL文件存储说明](https://api.autodl.com/docs/fs/)：用于核对存储类型；不据此证明特定时刻的服务端故障。
