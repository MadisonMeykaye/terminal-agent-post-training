# step57：第一次RL配置下TBLite32的13条无评分超限审计

数据：2026-12-12 retry1有效运行；32题中13题ContextLengthExceededError。此报告不包含此前权重休眠错误的无效运行。全程CPU读取，未改配置、任务或轨迹。

## 统计口径

A编号：ATIF轨迹中的assistant顺序；R编号：Skycap保留的原始模型回复顺序。截断回复可能只在Skycap中存在，因此两者不可混用。所有13题均有真实服务端拒绝：输入prompt达到32,795–33,931 token，超过max_model_len=32,768。enable_summarize=false。没有评分，不代表评分器实际打了0分。

完整读取13题ATIF steps以及Skycap原始nodes。原始回复中未发现覆盖至少500字符的连续原样机械重复（检查20–500字符循环单位、至少3次连续）；也没有同一完整原始回复累计3次。此处零计数对应这个明确口径，不将正常重复函数签名、模板、工具输出重复误算为机械复读。跨轮变体错误修复另按下面逐题证据判断。

5题共有9次输出截断：amuse-install 1、ekf-localization 1、game-of-stones 5、pandas-etl 1、smiles-data-lab 1。9题共10条ATIF回复收到JSON解析纠错；这与输出截断不同，均单独记录。

|题目|ATIF回复/原始回复|ATIF生成token累计|输出截断次数|输入超限token|主因|
|---|---:|---:|---:|---:|---|
|amuse-install|22/23|7,384|1|32,851|安装路径与依赖探索失效，工具输出膨胀|
|breast-cancer-mlflow|17/17|9,108|0|33,136|依赖不兼容反复重启，业务流水线未落地|
|convolutional-layers|12/12|16,645|0|32,795|跨轮变体重写：持续宣布补齐实现，却保留不完整代码|
|ekf-localization|11/12|16,170|1|32,851|数值方法错误与反复重写，兼有长分析和JSON失败|
|game-of-stones|9/14|9,399|5|32,851|单轮长推导反复截断，随后验证脚本修复链|
|pandas-etl|19/20|14,139|1|32,851|跨轮变体修复：反复整段改CSV处理脚本，错误连续迁移|
|pandas-numpy-data-analysis|15/15|16,630|0|32,984|跨轮变体循环：错误映射构造和输出验证反复重做|
|pgn-chess-repair-puzzles|16/16|15,734|0|32,862|明确跨轮变体循环：包名/导入判断反复退回错误方案|
|python-api-rate-limit|13/13|13,070|0|33,931|完成确认前耗尽上下文，前期代码与输出过长|
|reproducibility-and-envsetup|20/20|16,318|0|32,830|路径和heredoc状态错误，跨轮整段重写复现脚本|
|security-incident-log-analysis|7/7|14,611|0|33,199|大段日志与大脚本重写，7轮即可占满上下文|
|smiles-data-lab|13/14|14,172|1|32,851|已有结果后，反复新增验证脚本制造新错误|
|word-derangement-mapping|15/15|17,940|0|33,026|映射搜索和约束落实失败，改写很多但并未解决问题|

ATIF累计生成token不包含未进入ATIF的截断回复，不能当作完整生成量。prompt token也不能与累计生成token直接相减来计算工具占比；原始输入还包括任务、协议、反馈、模板及截断重试。

## 逐题过程与结论

### amuse-install：安装路径与依赖探索失效，工具输出膨胀

A1–4先查测试脚本和仓库；随后把doc/requirements.txt当作运行依赖安装，尚未解决实际AMUSE安装入口。A13不限制范围地find所有Python/TOML/Shell文件，A15整段cat setup脚本。A14在没有安装元数据的仓库根目录pip install .，收到不可安装反馈。A18调用不存在的bin/amusifier；A20–21调用不存在的support/setup/install_dist.sh，甚至改用Python运行该Shell路径。A22仍返回寻找setup.py和安装脚本。

这不是整条回复原样重发。安装入口理解失败、反复搜索和成段安装/配置日志共同消耗上下文。记录中的assistant文本约26K字符，工具反馈约73K字符；字符数只用于说明来源，不能当作token比例。


### breast-cancer-mlflow：依赖不兼容反复重启，业务流水线未落地

A4写出较长pipeline，但健康检查连接被拒绝。A5日志已经给出FallbackAsyncAdaptedQueuePool导入失败；A7、A10、A12反复清理数据库/日志、重启MLflow并探测5000端口。A13尝试不存在的sqlalchemy==2.0.0b8；A14安装2.0.6后，A15出现Python3.13相关TypingOnly断言。A16卸载/重装依赖又遇NumPy元数据构建失败，A17仍在安装环境依赖。

核心阻塞是运行环境依赖和版本判断，重复重启并未消除导入错误。不能算固定文本机械复读，也不能把容器内这些包导入失败算成评测服务基础设施故障。


### convolutional-layers：跨轮变体重写：持续宣布补齐实现，却保留不完整代码

A4一次生成约14,917字符命令，conv.py尾部留下大量实现计划和pass。A6约11,797字符再次重写多个模块；A8、A9、A10、A11持续切换卷积实现方式、覆盖文件，反复说要实现完整forward，实际多次留下pass、未定义zero_pad和语法错误。A11又删除多个已有模块并重建；A12最后停在相对导入失败。

循环单位是“宣布补全Conv2D/Transpose→整文件覆盖→仍不完整/报错→再宣布补全”，并非相同JSON整段复制。长代码在终端回显又进入下一轮，进一步放大上下文。


### ekf-localization：数值方法错误与反复重写，兼有长分析和JSON失败

任务目录虽叫ekf-localization，题面实际是三层建筑Newmark动力响应模拟。A2读CSV时字符串相减；A4广播维度错误；A5、A6标量与矩阵乘法错误。A6产出response.csv后，A7发现模态/阻尼结果矛盾；A8长篇讨论该矛盾但JSON解析失败，命令未执行。后续改写脚本和验证频率/阻尼，A11验证脚本又因dt未定义失败。

主要是数值算法与验证能力问题，存在重复推敲和代码修订，不能归为单轮机械复读。已有输出文件不等于满足数值容差，也不能由无评分推断其实际得分。


### game-of-stones：单轮长推导反复截断，随后验证脚本修复链

Skycap显示原始回复R1–R4均约11K–12K字符，持续围绕奇偶、互素可达状态、Grundy/mex与O(N²)复杂度推导，四次截断仍未形成可执行动作；普通ATIF的A1实际对应R5，A1又因JSON分隔符失败未执行。A2测试导入不存在的solution；A3写solution后小样例输出Bob/Bob；A4–A9转而修测试模块路径、缺io、二进制stdin、错误测试输入和权限问题，末尾另有一次输出截断。

这是明确的长推导/语义绕圈与自建验证反复失败组合。共5次单轮截断；不能只看ATIF的9条回复误以为从短上下文开始。原始模型实际回复14次。


### pandas-etl：跨轮变体修复：反复整段改CSV处理脚本，错误连续迁移

A2 heredoc未结束，A3的pip命令被收进续行输入；A4–A7才陆续处理缺pandas和文件未落地。A8访问数据中不存在的email列；A9把字符串当行对象；A13含非法JSON转义，拟写文件没有执行。A15–A16 first_name索引错误；A17 escapechar不是单字符；A18–A19删除并不存在的辅助列，result.csv仍为空或未成功形成。

process/process2/process_final/final_process/final_output/final_script等改名没有带来稳定正确产物。这里既有终端状态处理问题，也有真实代码错误；不属于完整回复原样重发。


### pandas-numpy-data-analysis：跨轮变体循环：错误映射构造和输出验证反复重做

A2 JSON转义失败；A4切换到solution目录后仍用相对data/dict.txt导致找不到文件，A8再次犯同一相对路径错误。A5–A6映射缺项并对大量词打印WARNING；A9输出同一个zyuganovs多次，只有9种字符；A10为16种，A13仍只有22种，不满足26字符约束。A11未定义words_chosen，A12出现total neuen语法错误，A14解包错误，A15未定义previous_total。

重复主体是映射/选词算法和整段脚本重写，不是assistant固定句刷屏。zyuganovs多次出现在程序输出中，应记作失败产物/工具输出，不能误记为模型单轮机械复读。


### pgn-chess-repair-puzzles：明确跨轮变体循环：包名/导入判断反复退回错误方案

A4–A5写from python_chess import ...并失败。A6已经实测import chess和from chess import pgn可用，但A7–A13仍反复使用python_chess、重装同一发行包、搜索无关pynput。A14再次确认chess.pgn可用；A15又写from chess import pgn, chess，继续失败；A16回到pynput并触发无X显示环境错误。

最有区分力的证据是A6已有正确反馈，后续没有落实。核心错误是发行包名与模块名混淆，夹杂语法修复和整段重写。不是依赖安装服务宕机，也不是相同整条回复复制。


### python-api-rate-limit：完成确认前耗尽上下文，前期代码与输出过长

A4大段重写窗口和处理器；A5–A6仍错误导入limiter.processors，A7才修正。A7字符串isoformat错误，A8 datetime无法JSON序列化，A9产出样例报告。A10–A12又编写/重写样例生成与验证脚本并打印多份完整JSON。A13声明完成，harness要求再次task_complete=true确认；下一请求已达到33,931输入token，无法发出确认。

这是直接可见的“未能正式结束”个案。它有修复进展，不宜笼统标成重复循环；同时样例报告中endpoint/method内容异常，不能把自称正确当作真实满分。


### reproducibility-and-envsetup：路径和heredoc状态错误，跨轮整段重写复现脚本

A2/A4/A5重复cp目录造成project嵌套；A4带引号heredoc把$(cat ...)原样写进JSON。A8 JSON解析失败，文件未生成。A11复现脚本找错requirements路径；A12运行没有有效产物；A14开启_SCRIPT却用SCRIPT结束，A15后续命令继续进入heredoc。A16 JSON解析失败；A17发Ctrl-C恢复shell。A18仍无输出目录，A19–A20再次整段重写和重跑repro.sh。

这里不是看到命令就没有执行：部分轮次的命令被shell当作文件正文吸收，另一些实际执行但路径错误。必须分开记录。后续确有退出续行状态，但没有完成复现实验产物。


### security-incident-log-analysis：大段日志与大脚本重写，7轮即可占满上下文

A1–A2分别读多份日志的头尾，反馈各7K多字符。A3生成约11,382字符分析脚本，运行后A4报缩进错误，三份目标JSON都不存在。A5改名analyze_attack2再写约13,886字符，仍语法错误。A6长回复JSON解析失败，没有动作；A7写约8,083字符final_analysis，又因无法解包None失败，目标JSON仍未产生。

主要是短轮数、单轮大输出及重复重写；不是必须经过几十轮才超限。代码、heredoc回显、日志头尾共同膨胀上下文。


### smiles-data-lab：已有结果后，反复新增验证脚本制造新错误

A4处理SMILES后产生RDKit解析错误；A6又使用不存在的assumesValid参数。A7成功写出五类结果文件和统计JSON；A8确认文件存在，A9另写验证脚本得到同样统计。随后A10 check_outputs缺json导入，A11 final_check空参数sorted()，A12 final_valid缺canonical_smiles，A13 final_final缺冒号，连续修验证程序而未提交。

这是一条清楚的“停止条件失效/重复验证”轨迹。A7结果是否完全正确仍需评分；可以确定的是后续验证没有正常收束，新增验证脚本的错误持续消耗预算。


### word-derangement-mapping：映射搜索和约束落实失败，改写很多但并未解决问题

A3大写T，A4 ü，A8 ö导致映射KeyError；A9–A10才逐渐限制ASCII。随后随机映射只得到18、14、7、22/24等少量兼容词，反复改搜索程序。A13写不存在目录下文件失败；A14 continue不在循环内。A15最后把20个不同映射得到的词合并去重，写328词，却只输出最后一个映射。

A15显示文件终于落地，但各词并非保证都适用于最终同一映射，不能把328词和26字符覆盖视为任务完成。主体是约束/搜索策略不足与脚本修复，不是机械复读。


## 综合判断

这13题不能统一称为机械复读：最清晰的跨轮退回错误方案是pgn导入、卷积模块补全、pandas处理/映射脚本、repro.sh重写；smiles表现为已有产物后不停止验证；game-of-stones还有长推导反复截断。amuse和MLflow以依赖/安装能力阻塞为主，rate-limit最终卡在完成确认。

共同的最终路径是：任务没有及时形成可验收结果或没有提交 → 反复长回复/代码与工具回显累积 → 32K输入耗尽。工具反馈中heredoc回显是模型代码的二次进入，并非全部独立日志，也不能将它都算为模型机械复读。

没有启动评分器的有效任务分数，这13条只能报“无评分超限”；若想知道当时文件能得多少分，需要另行回放评分。此次不做回放或修改。

机制核对参考：Harbor官方Terminus-2实现 https://github.com/harbor-framework/harbor/blob/main/src/harbor/agents/terminus_2/terminus_2.py 。实际开关和报错以本次冻结config、trial_log及服务端异常为准。
