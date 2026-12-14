# 全参SFT+DPO正式参数（2026-12-06更新）



2026-12-05。Policy与固定reference均使用step78；1822对训练、202对验证，按源任务、源记录及相同token前缀分组后随机划分，seed=20261205。全量、训练、验证各自打乱。原始正例、token IDs和mask保持不变。



|参数|决定|

|---|---|

|硬件|2×A800 80GB，沿用上一轮FSDP2运行环境|

|每卡micro batch|1个偏好对；forward包含chosen和rejected两个分支|

|梯度累计|16次|

|全局batch|32个偏好对=2卡×1×16|

|轮数/更新数|原1822对中排除完整序列超过22000的18对，1804对训练，1轮，ceil(1804/32)=57次更新；原始文件保留|

|学习率|1e-6，constant，warmup=0|

|损失|原生sigmoid DPO + chosen token平均SFT NLL，权重[1.0,0.2]；beta=0.1；复用固定step78 reference缓存|

|优化器|fused AdamW，betas=(0.9,0.999)，eps=1e-8，weight decay=0，clip=1|

|精度|FP32 master、BF16 compute；FSDP activation checkpointing；SDPA|

|长度|原最长27429；本轮训练最长21566；验证集202对不变，最长22029；不截断、不补EOS；保持原计分mask及正负计分token等长|

|内存/采样|FSDP2、sync_each_batch=true；不做CPU参数/激活卸载；native group_by_length将最长训练样本放在开头；长度元数据在reference缓存合并后添加|

|验证/保存|复用step0验证，每10步及最终57步验证；只保存final|

|日志|每步train loss、完整val均值、reward/margin、grad norm；自动更新loss曲线|

|评测|final权重TBLite100题，沿用step78相同题目、协议和推理预算|



依据：[原始DPO附录B](https://arxiv.org/html/2305.18290v2#S0.SS2)提供beta=0.1、学习率1e-6等实验起点；[TRL官方DPO文档](https://huggingface.co/docs/trl/dpo_trainer)和本项目锁定的TRL 1.19.0源码提供原生sigmoid/reference路径；[Transformers梯度累计文档](https://huggingface.co/docs/transformers/main/grad_accumulation)解释有效batch由设备数、micro batch和累计次数共同决定。



全局32是结合本地数据规模和已跑通micro batch=1路径的工程选择。相较全局8约228次更新，全局32将本轮控制在57次更新，同时每步覆盖更多混合类型；相较全局64约29次更新，保留更多训练及验证观察点。micro batch不提升到2，以免两个长轨迹偏好对padding放大峰值。累计次数本身不保证更快吞吐，也不能保证纠正效果。参数选择依据不是把论文batch照搬到本地。



本轮不跑DPO_smoke。正式训练从step78重新初始化，使用独立目录、数据与reference缓存。训练结束做导出reload检查（无优化器更新），再运行TBLite并写step78对比。完整权重、曲线、轨迹和对比保存在autodl-fs，sync后关机。
