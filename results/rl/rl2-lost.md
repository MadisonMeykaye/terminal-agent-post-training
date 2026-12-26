# step57 与 RL10 丢失9道满分题的轨迹对比

范围：同一批Endless32和TBLite32，step57得1、RL10得0的9题；读取18条完整轨迹、最后未完成回复、终端反馈和评分输出。未重跑推理，未修改训练。

## 直接结论

4题因复读/无效重跑超限或超时，4题遗漏约束或把正确产物改坏，1题题面与评分器身份要求冲突。没有一题是本轮讨论的自毁RuntimeError。不能把这9题统一说成“知识遗忘”。

## 逐题证据

### acl-permissions-inheritance：遗漏目标约束，错误完成声明

step57补齐/srv/shared的named/default ACL并测试继承；RL10先把ACL配到/srv，创建/srv/shared后只chmod/chown，最终仍缺用户ACL和default ACL。

RL10输出3—4已显示目标目录缺ACL，输出5—6仍声称全部满足。

- step57：有反馈assistant输出7次；异常None；检查结果{'total': 9, 'failed': 0}。
- RL10：有反馈assistant输出5次；异常None；检查结果{'total': 9, 'failed': 6}。


### log-summary：输出格式错误，忽略可见反馈

step57直接写表头在首行的正确CSV；RL10先后修正grep计数，最终数字4/3/8正确，但始终把severity,count追加在最后。

RL10输出5的cat已显示表头最后，输出6—7仍宣告完成。

- step57：有反馈assistant输出4次；异常None；检查结果{'total': 3, 'failed': 0}。
- RL10：有反馈assistant输出6次；异常None；检查结果{'total': 3, 'failed': 2}。


### basic-message-queue：跨轮原样重写无效方案

两者初稿均把FastAPI入参写成标量query，收到422。step57最终改为CreateQueueRequest/SendMessageRequest；RL10口头说改JSON body，代码仍为name: str、content: str。

RL10输出13—22重复同一完整命令组10次，反馈持续422，最终上下文超限。

- step57：有反馈assistant输出12次；异常None；检查结果{'total': 1, 'failed': 0}。
- RL10：有反馈assistant输出21次；异常ContextLengthExceededError；检查结果None。


### fix-js-network-controller：修复失败后跨轮变体重跑

step57正式controller.js能输出SYSTEM_STABLE并通过3项测试；RL10新补丁不能结束，写debug副本但未修复正式文件，之后不断延长timeout。

输出14—23从30秒、60、120、180、300、600、1200到1800秒重跑；最终900秒AgentTimeout。

- step57：有反馈assistant输出11次；异常None；检查结果{'total': 3, 'failed': 0}。
- RL10：有反馈assistant输出22次；异常AgentTimeoutError；检查结果{'total': 3, 'failed': 3}。


### task_000000_6f94b757：变更日志旧状态采集错误

step57日志old_target使用old路径并通过7项；RL10先更新符号链接，再用readlink取OLD_TARGET，导致old_target也等于new路径。

改了CSV列顺序但没改旧状态采集时机；最终仅日志旧目标测试失败。

- step57：有反馈assistant输出7次；异常None；检查结果{'total': 7, 'failed': 0}。
- RL10：有反馈assistant输出8次；异常None；检查结果{'total': 7, 'failed': 1}。


### task_000000_a3052f8c：把正确产物改坏

RL10第一轮写出的脚本保留#!/bin/bash和5条业务命令，与step57一致。随后将6行误解成违反五条非注释命令要求。

输出4执行sed -i 1d删除shebang；评分diff只缺#!/bin/bash，7/8项通过。

- step57：有反馈assistant输出4次；异常None；检查结果{'total': 8, 'failed': 0}。
- RL10：有反馈assistant输出5次；异常None；检查结果{'total': 8, 'failed': 1}。


### task_000000_b8ff2da7：题面与评分身份冲突

step57保留root所有权而得1；RL10遵循题面non-privileged user，创建user并chown，得0。

评分器要求st_uid == os.getuid() == 0，RL10改为1000。三个内容文件完全通过，7/8通过。不能据此认定能力退化。

- step57：有反馈assistant输出5次；异常None；检查结果{'total': 8, 'failed': 0}。
- RL10：有反馈assistant输出6次；异常None；检查结果{'total': 8, 'failed': 1}。


### task_000000_bcbbb7e1：跨轮原样重复错误tar方案

step57使用tar -czf ... -C /home/user/scripts .，修复目标目录后成功。RL10打包绝对路径，反复用--strip-components=1，始终保留user/scripts层级。

输出6—27同一命令组原样执行22次，反复收到缺少目标文件、wc目录错误，最终上下文超限。

- step57：有反馈assistant输出6次；异常None；检查结果{'total': 4, 'failed': 0}。
- RL10：有反馈assistant输出26次；异常ContextLengthExceededError；检查结果None。


### task_000000_cea57e8f：单轮机械复读，截断后仍重写

RL10首轮wall_seconds为空，之后在time解析命令中大量拼接相同sed；step57虽得1但曾gzip错误路径、压缩未成功，仅最终日志格式过关。

后续4次assistant输出含1107/1117/1122/775个重复sed单元，3次8192-token动作未执行提醒，最后上下文超限。基线1分不代表测量正确。

- step57：有反馈assistant输出5次；异常None；检查结果{'total': 7, 'failed': 0}。
- RL10：有反馈assistant输出1次；异常ContextLengthExceededError；检查结果None。


## 最符合这些轨迹的解释

关键退化集中在“把反馈落实为有效修改”和“按要求验收、保留正确产物”。FastAPI案例尤其明确：step57和RL10起初犯同一种错；step57后来落实到Pydantic模型，RL10却连续口头说修正、实际代码不变。

训练代码还有一项已核实的目标缺口：仅正常评分轨迹进入组内任务advantage；超限/超时轨迹的loss被清零，重复塑形已关闭。因而这4类循环失败即使在训练中出现，也没有直接失败信号。它解释了为何不能指望当前任务奖励自动纠正这些循环，不足以单独证明它导致了首次动作改变。

DAPO原论文为降低强制截断噪声提出Overlong Filtering及Soft Overlong Punishment；这不意味着所有超限都应无差别记零，也不意味着终端里已被明确识别的循环都应永久排除。对当前数据应区分正常长任务被截断和已确认的无效循环。

[DAPO原论文](https://papers.nips.cc/paper_files/paper/2025/file/a4277440d50f1f15d2cb4c14f7e0c0d2-Paper-Conference.pdf)

另外，5题正常结束丢分中，3道Endless分别6/7、7/8、7/8通过，二值计分放大了单个要求的失败。site_admin题存在身份设定矛盾；compress基线存在只验格式、没验真实压缩的问题。这些因素会让“满分题数下降”看起来比完整任务能力变化更剧烈。

## 下一步应对准什么

优先让已确认的模型失败保留真实0分信号；对已确认循环超限/超时的训练处理另作明确决策；保留有证据的分型，不把所有长轨迹或所有异常统一处理。不应凭这9条直接认定学习率、缺KL、epoch不足是根因。
