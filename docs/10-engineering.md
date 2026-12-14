# 工程实现与故障处理

## 远端sandbox与预构建

GPU实例负责模型，CPU Docker环境负责执行任务，减少任务容器对GPU主机磁盘、CPU和运行时的占用。需要冻结任务/镜像版本，区分SSH/Docker不可达与模型破坏环境；网络、拉镜像和依赖检查尽量在租卡前完成。

任务初始化依赖（包括tmux）、评分依赖和系统工具优先预装镜像。构建成功不等于任务有效。终端是持久会话，前台程序、引号和heredoc续行可能吸收后续输入，和API未响应是不同问题。

## SFT保存失败

step91导出时rank0向共享AutoFS写约17.65GB FP32 HF权重，rank1先进入barrier，默认Gloo600秒超时；新导出未完成。原记录未确认CUDA OOM或ENOSPC。CPU等尺寸写盘对照与FUSE等待支持共享存储长尾等待诊断，详见[完整排查](engineering/sft-export-failure.md)。

修复包括：核对原生超时配置；本地SSD先序列化/验证，再归档共享盘，完成标记与best指针最后发布；未完成的新文件不能删除旧best。HF推理权重与包含optimizer、scheduler、RNG、dataloader和监控状态的恢复断点分开管理。已有[CPU保存/恢复验收](../results/checks/sft-save-fix-acceptance.json)，没有把CPU测试写成完整SFT重跑成功。

## DPO显存和速度

一个偏好对含chosen/rejected两个分支，计分token等长不代表工具上下文/padding显存相等。原最长27,429，最终排除18对超过22K的训练样本，保留1,804；验证202不变，最长22,029。

FSDP2 FULL_SHARD、activation checkpointing、每卡micro1、累积16、`sync_each_batch=true`、SDPA、fused AdamW，不做CPU参数/激活卸载。每次同步降低累积峰值但增加通信，不能宣称无成本提速。按长度组批且先暴露最长样本，尽早检查峰值。

固定reference由原生TRL预计算，减少每次更新的reference前向。预计算不是optimizer更新。验证每10步，训练逐步记录loss、reward/margin、grad norm与耗时。

## 日志与备份

单窗格只读tmux监督；重启后先确保session存在。保存原始轨迹、错误和验证输出，备份逐文件SHA256核对后再回收实例。公开仓库不发布凭据、机器地址和远程关机脚本。

## 验证边界

CPU已检查数据/mask契约、目标等长、划分隔离、混合loss数值和梯度加权、长度选择、保存重载。真实实验包含SFT至91步及有效78权重、联合训练57步、已发布600条TBLite评测。数据配比、系数、LoRA/全参等独立消融未做。
