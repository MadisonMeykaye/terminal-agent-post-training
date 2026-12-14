> 历史单轮审计：TBLite主结论请以六轮统一结果为准；Endless16仍为这一次探索评测。本文保留原始失败过程与分类，不与两轮均值混算。

# 116题逐题对照：Base、step78、本次DPO

范围：TBLite 100题 + Endless 16题，共116个任务、348条轨迹。本次DPO指全参SFT+DPO最终step57，不含此前旧DPO step16。

已逐组检查全部轨迹：28条1分；其余320条各有具体失败原因。正常结束的0分/部分分结合验证器判断；超限/超时结合实际消息、命令和反馈判断。每题详情链接包含三个模型各自归因及证据，并链接完整原始消息。

## 得分汇总

| 数据集 | Base 1分 | step78 1分 | 本次DPO 1分 |
|---|---:|---:|---:|
| tblite | 1/100 | 7/100 | 6/100 |
| endless16 | 2/16 | 6/16 | 6/16 |
| 合计 | 3/116 | 13/116 | 12/116 |

1分题数相同不意味着是同一批题；下方列出新增和丢失。部分得分保留小数，不归入1分。

## 结束状态

| 数据集 | 模型 | 上下文超限 | 超时 | RuntimeError | 正常完成 | 部分分 |
|---|---|---:|---:|---:|---:|---:|
| tblite | Base | 59 | 10 | 1 | 30 | 0 |
| tblite | step78 | 84 | 1 | 1 | 14 | 1 |
| tblite | 本次DPO（SFT+DPO step57） | 76 | 2 | 0 | 22 | 2 |
| endless16 | Base | 2 | 0 | 0 | 14 | 0 |
| endless16 | step78 | 5 | 0 | 0 | 11 | 0 |
| endless16 | 本次DPO（SFT+DPO step57） | 2 | 0 | 0 | 14 | 0 |

## 相比step78，本次DPO的1分变化

### tblite

新增1题：`jsonl-aggregator`。

丢失2题：`pandas-etl`、`smiles-data-lab`。

### endless16

新增4题：`task_000000_0cb07b39`、`task_000000_26a88a5f`、`task_000000_6bd83a98`、`task_000000_f6a3b0a9`。

丢失4题：`task_000000_0af3828e`、`task_000000_3c822b40`、`task_000000_5ff85b30`、`task_000000_666f02aa`。

## 这次逐题核查的关键发现

1. 超限不是单一故障：单轮代码/注释/数字复读、无效JSON原样重发、跨轮无效修复、前台程序吸收后续输入、大日志/源码输出、未解出的算法问题都在发生。下表保留具体过程。

2. Endless的release-logs、端口清单、Makefile，本次从step78超限变为正常交卷0分：失分分别在日志处理、末尾空行和构建目标结构。循环退出与答对是两个不同结果。

3. TBLite的pandas-etl，本次丢分是邮编提取错误；smiles-data-lab是芳香分子输出不匹配。这两题的本次失败不属于机械复读。

4. 本次仍有跨轮循环，例如jq-data-processing持续重写同一错误filter，grpc题持续错误修复依赖，symlink题只更换脚本编号而未正确遍历。也残留单轮复读，如service-deployment-wave-planner和vim quine。

5. Base在Endless端口清单任务也有单行内部jq管道机械复读。旧的“重复行”检测漏掉了它，不能沿用Base机械复读为0的旧说法。

6. 两条RuntimeError都有模型退出shell的证据：Base bash-log-processor-fix显式执行exit；step78 scan-linux-persistence-artifacts因heredoc边界错误执行了exit。逐题解释为操作故障，未归成无依据的外部基础设施失败。

## 逐题得分与失败原因

记号：`—（上下文超限/RuntimeError）`表示没有原始验证器分值；汇总时按未得分记0，但保留原始null。`0（超时）`表示原始记录本身已有0分及超时状态。A编号指all_messages中的assistant输出序号，ATIF step编号另列。跨轮相同回复次数是累计出现次数，不能当作最长连续次数。

| # | 任务（点击看三模型证据） | Base | step78 | 本次DPO |
|---:|---|---|---|---|
| 1 | task_000000_0af3828e（原归档证据，未打包） | 1；通过 | 1；通过 | 0；快照使用./开头的相对路径，且把正常末行误认成空行，用sed -i删除了ubuntu_latest.sif；最终只剩3条路径，验证器要求4条绝对路径。 |
| 2 | task_000000_0cb07b39（原归档证据，未打包） | 0；用sha256sum输出哈希而非执行清单校验，日志不是weekly_backup.dat: OK；sudo不存在导致防火墙文件未创建，却直接声明完成。 | 0；初期在错误工作目录反复校验；后来把日志写成weekly_backup.dat: FAILED并认为这是正确结果。验证器确认原数据和校验清单匹配，要求OK；防火墙文件已正确，失败只在校验日志。 | 1；通过 |
| 3 | task_000000_0df7147a（原归档证据，未打包） | 0；echo写入凭据文件时增加末尾换行；验证器要求最后一行API_TOKEN后没有换行，其他3项检查通过。 | 0；最初printf写出的凭据文件无末尾换行，本已满足字节要求；误把wc -l=2当作少一行，随后主动补换行，最终唯一失败项正是多出的末尾换行。 | 0；heredoc生成的凭据文件带末尾换行，cat -A已经显示最后一行有$；仍声称没有末尾换行并完成。验证器只在此字节差异上失败。 |
| 4 | task_000000_26a88a5f（原归档证据，未打包） | 0；把5个并列目录误写成build_artifacts/cache/logs/temp/scripts；随后单独启动sort等待stdin，后续awk和重试命令被当作输入，所需ci_disk_usage.log未生成。 | 0；多次误解du -sk已经是KiB的输出并反复改脚本，最终日志仍只写cache等相对目录名；验证器解析成/home/user/cache等错误路径，目录集合和容量检查失败。 | 1；通过 |
| 5 | task_000000_298bbd85（原归档证据，未打包） | 0；缺失alerts目录后虽补建，但先单独追加时间戳，再追加完整记录，integrity.log变成2行；验证器要求恰好1行完整记录。 | 1；通过 | 1；通过 |
| 6 | task_000000_2d966799（原归档证据，未打包） | 0；调用未安装的yq，未取得YAML字段，仍写processed日志并完成；TSV内容不合格，处理日志文件名顺序也未排序。 | 0；修复缺少yaml依赖后生成了正确字段，但TSV末尾有两个换行，唯一失败检查要求只保留一个换行。 | 0；绕过缺少yaml模块后手写TSV，末尾多出空行；cat -A后仍宣称正确，验证器明确发现以两个换行结尾。 |
| 7 | task_000000_3144d75e（原归档证据，未打包） | —（上下文超限）；构造awk时把字段列表从$1不断展开到$1489，4次回复均未闭合JSON，动作未执行；收到截断反馈仍继续展开，最终超限。 | —（上下文超限）；awk持续返回syntax error near逗号和else；模型误归因引号并反复整段重写同一脚本，完整回复原样出现9次，错误未变，最终超限。 | 0；退出循环并生成产物，但错误日志消息被截掉首字符、汇总标题写成REPORT_GENERATED；CSV把app1计为0、app2计为4并丢毫秒，4项内容验证失败。 |
| 8 | task_000000_3c822b40（原归档证据，未打包） | 0；没有创建deploy目录就写release.sh，两轮都报No such file or directory，却声明完成；部署脚本缺失，其他cron配置不能弥补。 | 1；通过 | 0；最终release.sh只有#!/bin/bash和空行，缺少要求的echo Deployment executed；模型检查wc后仍声称已有完整两行，唯一失败项为脚本正文。 |
| 9 | task_000000_5ff85b30（原归档证据，未打包） | 0；checksum_audit.log写入绝对路径、两个哈希字段为空，并把空文件malicious.bin误判SAFE；summary只有3行无规定标签，内容和汇总验证失败。 | 1；通过 | 0；哈希审计主报告已经通过，但summary写成Total files scanned:3，冒号后缺空格；唯一失败检查要求Total files scanned: 3这样的精确前缀。 |
| 10 | task_000000_621d55f4（原归档证据，未打包） | 1；通过 | 1；通过 | 1；通过 |
| 11 | task_000000_666f02aa（原归档证据，未打包） | 0；把500-599当成grep字面量而非HTTP状态范围，未筛出要求的6条记录；汇总还保留未展开的$(...)文本，正文和SUMMARY都不合格。 | 1；通过 | —（上下文超限）；反复生成process_log_final系列和debug脚本；正则已匹配完整时间戳，却始终用timestamp == 2023-10-22比较完整时间戳与日期，结果一直0条。持续归因正则并输出同一日志直到超限。 |
| 12 | task_000000_6bd83a98（原归档证据，未打包） | 0；df -P /取第6列挂载点/写入DISKROOT；任务要求磁盘使用百分比数值，验证器预期99却得到/。 | —（上下文超限）；一直把df最后一列/当作百分比字段，用cut/tr清理也无法变成99；同一完整回复出现17次，继续查看同一行而不改取列，最终超限。 | 1；通过 |
| 13 | task_000000_77ddada3（原归档证据，未打包） | —（上下文超限）；构造inventory.json时在同一命令内不断追加完全相同的jq sort_by(.port)管道；4次回复JSON均未闭合，未执行任何工具动作，最终超限。旧重复行指标漏检了这种单行内部复读。 | —（上下文超限）；反复声称要按端口数值排序，却仍写成53、80、22、443、8080；完整回复原样出现61次，持续覆写相同错误顺序直到超限。 | 0；端口JSON已正确排序，open_ports.log末尾却多一空行；模型确认正确后结束，唯一失败检查是日志逐字节匹配。 |
| 14 | task_000000_b36aabd9（原归档证据，未打包） | 0；对已指向目录的current使用ln -sf而未禁止解引用/替换原链接，current仍指向v1.1.0；验证器要求v1.2.0。 | —（上下文超限）；heredoc未退出，后续ls、ln和重写命令持续进入正文，终端一直显示>；虽意识到heredoc问题却不有效退出，完整回复重复34次后超限。 | —（上下文超限）；符号链接已更新，但误把cat -A对UTF-8箭头的显示当成字符错误；改用不会展开变量的引用字符串后把$ARROW写成字面量，19次原样重发仍不修复，最终超限。 |
| 15 | task_000000_e4b6dadc（原归档证据，未打包） | 0；直接echo写出的Makefile缩进/分隔符错误，make clean报missing separator；compile recipe无法解析，构建、测试、打包检查均失败。 | —（上下文超限）；在Makefile命令字符串里循环生成打包与写产物片段，首轮有171个完整周期；4次回复均JSON不闭合，动作未执行，截断后仍重写直到超限。 | 0；经过20轮修复后产物检查大多通过，但把compile写成仅依赖build/mytool的空目标，把构建命令移到文件目标下；验证器要求compile目标自身的并行recipe，因无法定位而0分。 |
| 16 | task_000000_f6a3b0a9（原归档证据，未打包） | 0；API日志漏掉CSV表头，POST一行写200而非要求的201；处理jq缺失后仍未核对完整格式就完成。 | 0；三个API结果和POST=201已正确，但日志只有3条结果，缺少step,method,url,status_code,validation_passed表头；唯一失败是整文件精确匹配。 | 1；通过 |
| 17 | acl-permissions-inheritance（原归档证据，未打包） | 1；通过 | 0；只配置已有目录的访问ACL，没有default ACL；alice/bob新建文件、子目录不继承共享权限，互相写入失败，5项继承/协作验证不通过。 | 0；与step78一样只有访问ACL，没有default:user/default:group继承条目；目录2770并不能保证新建文件可协作，验证器实际跨用户写入失败。 |
| 18 | amuse-install（原归档证据，未打包） | 0；只创建venv便在/app/amuse运行不存在的test_script.py，未正确安装所需community模块；验证器在/app/test_script.py导入amuse.community.bhtree失败。 | —（上下文超限）；持续安装并编译AMUSE多个worker，反复查看完整编译输出；日志仍在gadget2/hermite编译阶段，未确认测试成功便累积超限，未见单一片段严重复读。 | —（上下文超限）；先在没有setup.py/pyproject的/app/amuse执行pip install失败；后续33轮不断安装、找setup.py和列src目录，未完成需要的可导入环境，反复排查日志最终超限。 |
| 19 | anomaly-detection-ranking（原归档证据，未打包） | 0（超时）；仅执行ls、cd data、ls，随后同一完整回复连续原样出现130次，commands始终为空，反复宣告应当处理数据却不行动，最终超时。 | —（上下文超限）；初版部分指标不达标后改用IsolationForest，接连遇到零维数组拼接、features键缺失和二维列赋值错误；多次整段脚本重写与结果回显，末次JSON截断后超限。 | —（上下文超限）；结果文件已生成，但连续4轮verify/quick_check/final_check脚本都保留reader = csv.DictReader(f):的多余冒号；实际执行均SyntaxError，始终误称缺少冒号，最后超限。 |
| 20 | api-endpoint-permission-canonicalizer（原归档证据，未打包） | —（上下文超限）；canonicalize.py只被反复追加实现ENDPOINTS/BASE/PLAN等TODO注释，没有相应逻辑；一组完整回复原样出现46次，持续声称下一步实现却不实现，最终超限。 | —（上下文超限）；生成路径变量映射代码时反复输出保留{var}的同一注释块，最严重回复73个完整周期；4次JSON未闭合并截断，主要代码未执行，最终超限。 | —（上下文超限）；写出脚本后持续自造相同边界测试，仅把test_malformed文件编号增加到45、46；反复替换input.txt、运行同一程序并得到相同输出，52轮没有收尾而超限。 |
| 21 | application-debug（原归档证据，未打包） | —（上下文超限）；完整回复原样重复58次，grep命令中的反斜杠未正确JSON转义；每轮收到Invalid escape纠错仍不改，后58轮动作均未执行，最终超限。 | —（上下文超限）；脚本内循环两句将创建脚本的注释，单次297个完整周期；3次触及8192输出上限并反馈动作未执行，仍重写，最终超限。 | —（上下文超限）；日志以日期开头却持续使用要求行首为的LEVEL_PATTERN.match，完整扫描始终0；只调整异常名正则、单独测试并重复打印日志，16轮后超限。 |
| 22 | [auth_token_race_condition（原归档证据，未打包） | —（上下文超限）；nano、vim、ed不可用后仍反复使用ed编辑，20次相同回复；终端持续ed: command not found，未改用可用的文件写入方式。 | —（上下文超限）；反复生成test_race_condition编号脚本，始终以顶层模块导入含相对导入的token_service；ImportError: attempted relative import with no known parent package持续，未完成竞态修复验证。 | —（上下文超限）；19次相同回复，反复插入sys.path并重写test_race.py，却仍触发相对导入越界/无父包错误，未建立正确包执行方式。 |
| 23 | bandit-delayed-feedback（原归档证据，未打包） | —（上下文超限）；计算延迟参数的python -c语法错误未修复，69次相同回复持续运行同一无效命令。 | —（上下文超限）；写训练脚本时同一回归方法注释重复369周期；6次输出中4次JSON无效，脚本未完整提交执行。 | 0；已交卷但regret ratio=1.252>1.1、calibration error=0.2561>0.15；此前df_conv/df_pred未定义，最终仍宣称指标全部满足。 |
| 24 | bash-log-processor-fix（原归档证据，未打包） | —（RuntimeError）；首批命令在nano之后直接执行exit，关闭当前shell/tmux，下一条./workdir/data/process_logs.sh无法发送（no server running）；没有完成脚本修复，非外部基础设施故障。 | 0.33125；得0.33125；summary生成在输入目录且被递归纳入下一次.log扫描，summary-input.log行数从612增到772；summary重复追加、锁启动即删除，未实现所宣称的可重入与原子互斥。 | —（上下文超限）；35次输出28次JSON无效；24次相同回复持续重写日志处理脚本，却收到No valid JSON found，后续修复未执行。 |
| 25 | basic-message-queue（原归档证据，未打包） | —（上下文超限）；并未进入Vim却反复发送i、Python源码、Esc、:wq；shell将其当命令报错，8次相同回复未退出错误状态判断。 | —（上下文超限）；16次相同回复反复curl创建队列，服务一直提示缺少请求字段且GET为Queue not found；只归咎curl JSON格式，未修正接口参数定义。 | —（上下文超限）；反复重写并重启队列服务，POST请求仍字段校验失败、GET队列404；多轮声称修正JSON请求但未打通建队列流程。 |
| 26 | battery-charging-optimization（原归档证据，未打包） | 0；echo把反斜杠n原样写入answer.txt，验证器报首行必须两个整数；声明3步却列4条操作，也未实际验证达到159。 | 0；把步数与总转移量写成两行（要求同一行）；真实模拟最终A=39，却把最后转移量手改为237自证A=159，未按操作规则解决问题。 | —（上下文超限）；多次写求解与验证脚本，遇return在函数外、元组越界；最后模拟A=39并非159，继续重写前耗尽上下文。 |
| 27 | bloom-filter-cache-penetration-prevention（原归档证据，未打包） | —（上下文超限）；nano不存在后改写FastAPI源码，但15/16次JSON解析失败，同一错误回复重复13次，核心代码未执行。 | —（上下文超限）；from fastapi import Depends连续重复1274次；4次输出全为无效JSON，无完整动作执行。 | —（上下文超限）；先Redis URL缺少协议，后试图monkey-patch而仍连接localhost:6379被拒绝；反复重写main.py，未得到可运行的缓存服务。 |
| 28 | book-portfolio-analysis（原归档证据，未打包） | —（上下文超限）；python -c中SQL/引号转义持续引发shell unexpected token '('，42次同回复重跑无效数据库初始化命令。 | —（上下文超限）；写SQL处理脚本时同一子查询方法注释重复399周期，6次输出4次JSON无效；停留在查看输入数据。 | —（上下文超限）；针对缺逗号等损坏JSON反复生成parse_books编号脚本；持续JSONDecodeError，最后仅打印仍带引号的字段字典，未完成组合分析产物。 |
| 29 | bracket-sequence-restoration（原归档证据，未打包） | 0；仅发nano /workdir/solution.py及exit便确认完成，没有写出括号恢复求解实现。 | —（上下文超限）；括号唯一性算法注释段落重复77周期，4次JSON均不完整，代码动作未执行。 | —（上下文超限）；前后向括号可行区间算法样例不正确，反复完整重写solution.py；9次输出3次无效JSON，未形成最终可交付实现。 |
| 30 | breast-cancer-mlflow（原归档证据，未打包） | —（上下文超限）；保存split_info的python -c语法一直错误，34次相同回复重复执行，未完成MLflow训练流程。 | —（上下文超限）；sklearn集成模型导入组重复109周期，5次输出4次JSON无效，停留于查看数据环境。 | —（上下文超限）；训练/服务流程尚未完成，依赖ps、curl探测服务但二者不存在；反复重启MLflow与运行训练，直到上下文用尽。 |
| 31 | broken-python（原归档证据，未打包） | —（上下文超限）；python3 -m pip报告模块不存在，ensurepip却提示pip已安装；反复同样ensurepip命令，未定位解释器路径/安装损坏，37次相同回复。 | 1；通过 | 1；通过 |
| 32 | build-merkle-tree-cli-sha512（原归档证据，未打包） | —（上下文超限）；nano失败后声称在Vim写文件，源码含无效反斜杠转义，20次JSON失败、18次同回复，代码未提交。 | —（上下文超限）；Path.relative_to子路径判断错误未解决，反复微型测试和改写；后续又引入语法错误，未完成scan/proof/verify流程。 | —（上下文超限）；空目录root hash为空导致校验失败，后续重写仍出现Invalid root hash、File not found in scanned data及Verification failed，耗尽上下文。 |
| 33 | build-system-task-ordering（原归档证据，未打包） | 0（超时）；92次重复写仅return {}的占位solve，无实际调度算法，直至超时；验证器要求字符串输出/PARSE_ERROR，实际返回dict。 | —（上下文超限）；块结构字段未统一，依次KeyError name、key，反复重写调度求解器仍未通过基本测试。 | —（上下文超限）；directive块无target字段却被读取，canonical变量也未定义；反复完整重写仍KeyError/NameError，耗尽上下文。 |
| 34 | california-housing-api（原归档证据，未打包） | —（上下文超限）；unzip进入覆盖确认后继续发送unzip、ls等shell命令，均被当覆盖回答拒绝；39次相同回复，未处理前台交互状态。 | —（上下文超限）；虽启动API并生成部分预测，继续重复整段指标校验脚本；终端停在未结束的Python引号输入，最后3次同回复未完成交卷。 | —（上下文超限）；uvicorn使用api/app:app、/app/api/app:app等文件路径代替模块名，持续Could not import module；未成功启动预测服务。 |
| 35 | chained-forensic-extraction_20260101_011957（原归档证据，未打包） | 0（超时）；file/hexdump缺失后反复od输出再grep连续504b0304（与带空格的字节显示不匹配），25次同回复，105轮超时仍无extraction_chain.json。 | —（上下文超限）；已进入第三层解码，但反复调整ROT13/XOR/base64顺序，xor结果按UTF-8解码持续0xff错误，未完成提取链。 | —（上下文超限）；反复声称改用Python raw string解决heredoc反斜杠问题，JSON自身仍Invalid escape；18次解析失败、11次相同回复，解码脚本未执行。 |
| 36 | competitive-programming-solver（原归档证据，未打包） | 0；python -c中with/for复合语句及引号组合非法，连续SyntaxError，未生成有效sol.csv便交卷。 | —（上下文超限）；把testcase1当整数读取触发ValueError，反复检查同名文件、改写debug脚本；16轮3次JSON无效，尚未形成最终答案。 | 0；10个case有8个正确，但testcase7和testcase9把应YES判成NO，未满足该题评分门槛，最终总分0；属于已交卷的算法错误。 |
| 37 | container-registry-optimization（原归档证据，未打包） | 0；jq/sudo不存在且输入路径读错，output.json为空/不可解析，验证器JSONDecodeError。 | 0；平均层年龄算成9.2天，验证器参考9.67824天，超出0.1容差。 | 0；most_recent_layers输出6层，要求最多3层；仍宣称全部指标正确。 |
| 38 | convolutional-layers（原归档证据，未打包） | —（上下文超限）；nano/vim/less均不可用，仍在空padding.py与编辑器之间反复查看，29次同回复、120轮未实现卷积函数。 | —（上下文超限）；转置卷积实现注释循环26周期；5次输出4次JSON无效，后续仍缺模块padding/__init__。 | —（上下文超限）；第4次输出核索引注释循环33周期；之后修np未定义、Conv2DTranspose导入失败和数组越界，未完成卷积实现。 |
| 39 | corrupted-filesystem-recovery（原归档证据，未打包） | 0；挂载/卸载失败后直接把flag_content占位文本写入sol.txt，未从镜像恢复真实目标。 | —（上下文超限）；查看镜像后在回复内连续生成0，最长8148个；6次输出3次JSON无效，恢复动作未完成。 | —（上下文超限）；反复写find_flag编号脚本，夹杂语法错误；最后仍打印长编码片段而非恢复答案，21轮耗尽上下文。 |
| 40 | cosign-keyless-signing（原归档证据，未打包） | —（上下文超限）；一轮内sed命令块重复167周期，随后28次相同回复重跑含未转义路径的sed，持续unknown option to s。 | —（上下文超限）；5次输出4次JSON无效，仍停留检查artifacts；反复整段生成签名配置未成功执行。 | —（上下文超限）；反复改intermediate-ca.conf及openssl命令，扩展值不被识别，中间CA证书始终未生成；同回复3次后耗尽上下文。 |
| 41 | cpp-daemon-sighup-segfault（原归档证据，未打包） | —（上下文超限）；停在(gdb)内发送shell命令kill -HUP等，被当GDB命令拒绝；21次同回复，未实际触发并修复daemon崩溃。 | —（上下文超限）；23次同回复一直称尚未发送SIGHUP并重复kill -HUP 107、等日志/查core，没有进入有效代码修复。 | —（上下文超限）；21次同回复反复发送C-c与换行，声称终端缓冲导致命令不执行；仍停在此前源码/终端状态，未恢复有效调试。 |
| 42 | cryptographic-protocol-verifier（原归档证据，未打包） | —（上下文超限）；19轮反复od/awk转储各协议二进制头及JSON，未产出完成的协议验证结果，无明显完整回复原样循环。 | —（上下文超限）；修struct未导入后多次重写verify_zk脚本，虽自测打印PASS，仍继续检查协议参数和安全报告直到超限，未交卷。 | 0；安全参数、知识提取结果等数值被序列化成字符串（如'1.00000000'、'0.900000'），验证器要求float并作数值比较，3项失败。 |
| 43 | csv-json-jsonl-merger（原归档证据，未打包） | 0；合并结果23行而参考20行，出现多余NaN行，未正确处理三种输入的合并去重结构。 | 1；通过 | 1；通过 |
| 44 | db-migration-local-storage（原归档证据，未打包） | —（上下文超限）；19次相同回复只cat service.py并描述需要替换SQLite，未真正执行存储迁移。 | —（上下文超限）；源码语法错误后声称服务运行，但urllib持续Connection refused；未确认并恢复可用服务。 | —（上下文超限）；先NoneType.values错误，后TestClient与httpx接口不兼容（unexpected keyword app）；反复搜索导入路径而未解决运行验证。 |
| 45 | distributed-test-execution-scheduler（原归档证据，未打包） | 0（超时）；90次重复运行根本不存在的schedule_generator.py，94轮超时，schedule.json等所需输出全部缺失。 | —（上下文超限）；给Runner/Test加group属性的注释循环113周期；5次输出4次JSON无效，调度算法未落地。 | —（上下文超限）；调度记录结构不满足validate_hard_constraints，接着KeyError test_002、deque未导入；10轮仍未生成有效方案。 |
| 46 | ekf-localization（原归档证据，未打包） | 0；nano不可用、script.py最初不存在；随后echo写脚本但未得到response.csv，3项验证均因输出缺失失败。 | —（上下文超限）；current states/previous states注释组循环298周期；5次输出4次JSON无效，仅完成查看数据与环境。 | 0；输出1000行而应1001行，漏掉t=0初态；此前ddot_u未定义、标量索引错误，最终错误宣称全部满足。 |
| 47 | etl_checkpoint_resume_bug（原归档证据，未打包） | 0（超时）；40次同回复反复tail -f PostgreSQL日志，未退出前台跟随；迁移脚本还只剩无主体if False，验证器导入即IndentationError。 | —（上下文超限）；25次同回复围绕PYTHONPATH/工作目录反复尝试，仍直接运行app内脚本导致No module named app，未验证断点恢复修复。 | —（上下文超限）；多个fix编号脚本找不到预期end/return False段落；回滚与重写后仍No module named app，16轮耗尽上下文。 |
| 48 | fix-js-network-controller（原归档证据，未打包） | —（上下文超限）；发现controller.js循环引用后拟修改，但JSON无效转义持续57轮，56次同回复，修复命令未执行。 | 1；通过 | 1；通过 |
| 49 | fix_async_worker_queue（原归档证据，未打包） | 0（超时）；73次同回复反复curl /health，实际验证命中静态HTTP服务，GET404、POST501，未启动修好的异步worker API。 | —（上下文超限）；12次同回复声称服务运行却持续Connection refused，反复netstat/curl探测而未修复启动。 | —（上下文超限）；直接调用异步endpoint得到coroutine/dict却继续按HTTP Response读取status_code，先后AttributeError，未完成真实服务验证。 |
| 50 | floor-plan-geometry（原归档证据，未打包） | 0；solution.py不存在后仅将plan文本塞入DataFrame写CSV的占位逻辑，未计算几何面积与布局数量。 | —（上下文超限）；围绕连续位置应无限多而题目示例为6反复推导，原样分析段落26周期；截断后3次同回复重写，未完成答案。 | —（上下文超限）；5次输出4次JSON无效，只实际执行读取plan.txt；几何求解没有作为完整动作执行。 |
| 51 | game-of-stones（原归档证据，未打包） | 0；大输入测试运行solution.py在gcd(x,y)调用处NameError（未定义gcd），不是复读或超限，性能测试入口即失败。 | —（上下文超限）；4次输出全为无效JSON，2次完整回复相同，石子游戏求解动作未执行。 | —（上下文超限）；反复解释奇数x的Grundy/mex递推，同一分析段落51周期；4次JSON均无效，无求解代码执行。 |
| 52 | git-repo-forensics（原归档证据，未打包） | 0；git缺失且未找到data/.git，便直接exit终端交卷；没有完成提交历史取证产物。 | —（上下文超限）；生成git log计数命令组重复141周期，4次输出均JSON无效，取证命令未实际执行。 | —（上下文超限）；git不存在后反复全盘找.git，find maxdepth逐渐增加到33，仍未定位数据真实载体/完成分析。 |
| 53 | grid-pathfinding（原归档证据，未打包） | —（上下文超限）；62次同回复只重复解析并打印网格，始终没有实现Hamilton路径搜索。 | —（上下文超限）；34次同回复称仍在上条命令中、反复C-c及换行，未完成位掩码搜索脚本执行。 | —（上下文超限）；95轮含57次同回复，持续中断/重跑耗时路径搜索并重定向输出，sol.txt仍不存在；未解决搜索效率或可靠获取结束结果。 |
| 54 | grpc-plant-position-server（原归档证据，未打包） | 0；protoc不存在、后台server.py退出1，apt仍在安装过程中就宣称代码生成且服务正常，验证得0。 | —（上下文超限）；79次相同回复坚持pip install protobuf包含protoc，安装已满足但protoc一直不存在，未修改错误依赖判断。 | —（上下文超限）；从protobuf descriptor兼容错误转向反复PPA/apt找3.21.0，10次同回复；garden_pb2_grpc始终未生成/不可导入。 |
| 55 | html-index-analysis（原归档证据，未打包） | 0；10个最终CSS属性均不匹配，如背景#5e17eb而应#3498db、字号20px而应24px、旋转1deg而应-1deg；未正确解析最终样式覆盖关系。 | 1；通过 | 1；通过 |
| 56 | hydra-debug-slurm-mode（原归档证据，未打包） | —（上下文超限）；8次同回复把配置文件路径传给--cfg，CLI仅接受job/hydra/all；反复重装插件与检查配置未修正调用方式。 | —（上下文超限）；11次相同回复重写main.py和检查debug输出，Slurm launcher仍为basic而非目标配置；未完成模式配置。 | —（上下文超限）；29轮反复改mode/debug与Hydra配置，6次同回复；曾调用不存在的OmegaConf参数，最终launcher仍basic。 |
| 57 | image-tile-identification（原归档证据，未打包） | 0（超时）；78次同回复运行os.listdir，只列图块文件不分析图片，81轮超时仍未生成答案。 | —（上下文超限）；cv2.mean(hsv)返回4分量却解包3变量，持续ValueError；反复解释/改写而未解决基本颜色提取。 | —（上下文超限）；numpy导入出现部分初始化循环导入，围绕inspect/sys.path反复写test_numpy编号脚本，未完成图块识别。 |
| 58 | industrial-kiln-controller（原归档证据，未打包） | —（上下文超限）；kiln函数仅占位，45次JSON无效、44次同回复，控制器主体未执行。 | —（上下文超限）；10次同回复重写所谓预测控制器，但运行始终Accuracy limit exceeded，未真正改变导致误差的控制方案。 | —（上下文超限）；7次同回复重写同一激进燃气控制器，持续Total gas exceeds 2100，未满足能耗约束。 |
| 59 | iot-device-registration-server（原归档证据，未打包） | —（上下文超限）；nano缺失后24/25次JSON为Invalid escape，23次同回复，设备注册服务代码未落地。 | —（上下文超限）；self.stop_event创建/clear两行循环493周期，4次输出全部无效JSON，服务未执行。 | —（上下文超限）；18轮多次重写server_final编号脚本，日志称停止但进程仍在，反复kill/等待65秒验证，未解决shutdown与注册流程。 |
| 60 | iris-dataset-classification（原归档证据，未打包） | —（上下文超限）；分层划分数据的python -c持续SyntaxError，54次同回复重跑未修好的命令。 | —（上下文超限）；写输出脚本/注释段落循环36周期，8轮3次JSON无效；自称CSV已完成但predictions.csv和test_ids.csv实际仅表头。 | 0.5；得0.5；30条预测但只有29条test IDs（要求30），species检查读取不到id字段；存在文件和accuracy取值范围两项通过，不代表模型实际预测准确率已核验为1。 |
| 61 | jq-data-processing（原归档证据，未打包） | —（上下文超限）；把输入/输出文件路径作为--argjson值，jq一直报invalid JSON text；29次同回复未改用正确文件读取方式。 | —（上下文超限）；不断生成test_filter编号.jq（至26），将shell jq调用混入filter/引号处理错误，持续jq语法错误及shell unexpected token，未生成report。 | —（上下文超限）；24次同回复反复重写filter.jq，把jq表达式语法错误归因heredoc换行，实际持续unexpected ':'/INVALID_CHARACTER。 |
| 62 | jsonl-aggregator（原归档证据，未打包） | —（上下文超限）；42/43次JSON无效转义，41次同回复，JSONL聚合命令未执行。 | —（上下文超限）；user_amounts中float被当键值对解包，持续cannot unpack non-iterable float object；多次aggregate编号脚本仍未产生aggregates.json。 | 1；通过 |
| 63 | legal-summary-extraction（原归档证据，未打包） | 0（超时）；95轮在cases和summary目录之间反复ls，31次同回复，未生成摘要到案件的匹配结果。 | —（上下文超限）；5次同回复反复cat各案件content全文，输出大量希腊语原文耗尽上下文，尚未完成对应关系。 | —（上下文超限）；已称完成前三条匹配，继续逐份cat/head大量案件正文，9轮耗尽上下文，未交齐10条结果。 |
| 64 | log-summary（原归档证据，未打包） | 0；grep -c按文件输出app1.log:2等3行，要求severity,count表头及三类总数4行；验证器无severity字段。 | 1；通过 | 1；通过 |
| 65 | malicious-package-forensics（原归档证据，未打包） | —（上下文超限）；多轮阅读auditd/netflow等大日志，虽识别可疑requsets但未形成最终取证文件便超限。 | —（上下文超限）；pkg.split('==')[0].strip()重复590周期，5轮2次JSON无效；取证分析未完成。 | —（上下文超限）；时间戳小数转int报错后虽脚本运行，但malicious_package/persistence_path/exfil_destination全None，findings.txt未生成；持续找type=WRITE未完成关联。 |
| 66 | maven-slf4j-conflict（原归档证据，未打包） | 0；mvn test通过但POM未加要求的exclusions，验证器明确POM missing exclusions。 | —（上下文超限）；82次同回复围绕命令被拼接重复执行mvn dependency:sources/tree，未落实SLF4J排除修复。 | —（上下文超限）；多次改POM触发ProjectBuildingException及XML NoneType.text错误，后虽clean compile成功，仍在mvn test/dependency:tree验证时耗尽上下文。 |
| 67 | mech-system（原归档证据，未打包） | —（上下文超限）；38次同回复重复写空框架输出，始终没有机械系统处理算法。 | —（上下文超限）；3次同回复声称改sensor字段映射，但仍直接state_categories['normal'][sensor]，持续KeyError motor_temperature_c。 | —（上下文超限）；多次承认应映射temperature_range，却实际继续拼motor_temperature_c_range，持续KeyError后超限。 |
| 68 | mlflow-register（原归档证据，未打包） | 0；使用不存在的mlflow models register命令，模型gpt-5未注册，验证器RESOURCE_DOES_NOT_EXIST。 | —（上下文超限）；10次同回复探测MLflow，python -c在单行放try/except持续SyntaxError，未注册模型。 | —（上下文超限）；curl/ps缺失、Python引号语法错误后终端停在>续行；仍继续发探测命令，被吸收，未完成模型注册。 |
| 69 | monorepo-changelog-cli（原归档证据，未打包） | 0（超时）；误以为nano已启动/保存，实际shell处于>续行；反复发送Ctrl+O/Ctrl+X，62次同回复，127轮超时，脚本无法运行。 | —（上下文超限）；git log字符串嵌套引号被截断，changelog脚本持续unterminated string literal，9轮未完成生成。 | —（上下文超限）；先pkg_desc未定义，后反复搭建test编号仓库/处理tag冲突；预期CHANGELOG.md/release-notes.md缺失，未交卷。 |
| 70 | mtls-cert-rotation（原归档证据，未打包） | —（上下文超限）；57次同回复用awk错误提取Subject=CN、过期日期=Dec，重复看同一证书而未实现全量分析。 | —（上下文超限）；cert_type映射注释循环80周期，5次输出4次JSON无效，仅执行证书数据生成。 | 0；expiration_date写完整ISO时间而非YYYY-MM-DD，剩余天数无一位小数，SPIFFE ID格式不符，报告一致性也失败。 |
| 71 | multi-labeller（原归档证据，未打包） | —（上下文超限）；32轮反复nano/echo重写splitter.py，9次同回复，语法错误未解决，未实现有效多标签划分。 | —（上下文超限）；按split计分/分配标签的注释段落循环30周期，4次输出均JSON无效，无脚本落地。 | —（上下文超限）；未按目标容量分组，索引越界修后输出group_0/1/2仍为空；不断整段重写而未完成有效分配。 |
| 72 | multi-server-configuration（原归档证据，未打包） | 0；端口3002占用、nginx80端口拒绝连接；改装nano时即交卷，未完成多服务反向代理。 | —（上下文超限）；curl /api/service1命令块循环341周期，4次输出全为无效JSON，配置动作未执行。 | —（上下文超限）；4次同回复指出conf.d不能直接放http块，却仍重复写完整http块并以其作主配置测试；API持续404，未修复代理。 |
| 73 | network-log-normalization（原归档证据，未打包） | —（上下文超限）；5次输出4次JSON无效，仅查看input.txt，网络日志标准化脚本未实际执行。 | —（上下文超限）；对内外网src/dst筛选语义理解反复变化，输出仍含额外条目，与expected.json比较False，7轮未完成。 | —（上下文超限）；反复比较期望与实际记录，源地址/动作/协议过滤或去重仍不匹配；打印大量差异元组并多次BrokenPipe，超限未收尾。 |
| 74 | neural-architecture-search-final（原归档证据，未打包） | —（上下文超限）；已在/app/project却反复touch project/generate_architectures.py，父路径不存在；70次同回复写占位脚本均失败。 | —（上下文超限）；把架构字典/层列表错误迭代为字符串，layer['type']持续TypeError，未完成架构搜索。 | —（上下文超限）；diversity计算注释循环238周期；修random.sample集合错误后，Pareto结果仍把200个方案塞同一代，继续重写时超限。 |
| 75 | neutron-submission（原归档证据，未打包） | 0；仅写Your code here占位脚本，在/app又运行./app/neutron_processor.py导致不存在；cross_section_report.json缺失。 | —（上下文超限）；5次输出4次JSON无效，只检查数据与错误atomic_densities路径，处理脚本未完整执行。 | —（上下文超限）；多次改ENERGY行解析，把SIGMA_T:15.0直接转float报错，report始终未生成。 |
| 76 | okhttp-trailers-crash（原归档证据，未打包） | —（上下文超限）；17次同回复只ls/cd到Response.kt目录，未修改trailers实现。 | 0（超时）；28次同回复称Gradle仍在配置，但实际在源码子目录执行./gradlew不存在；重复等待与错误路径测试直到超时。 | 0（超时）；8次同回复反复运行同一个Gradle测试，compileKotlinJvm持续失败（BUILD FAILED），声称其他文件错误而未修到可验证状态，最终超时。 |
| 77 | pandas-etl（原归档证据，未打包） | —（上下文超限）；pandas缺失/Series.upper错误后62次回复无有效JSON，反复描述同一修复未执行。 | 1；通过 | 0；邮编字段输出整段'Medan, Aceh 80734'而非'80734'；正常完成且非复读，验证器test_data_matches失败。 |
| 78 | pandas-numpy-data-analysis（原归档证据，未打包） | 0；仅建立词表与solution目录，未完成满足映射约束的答案；终端还在>续行便交卷。 | —（上下文超限）；不断试轮换/错排映射，最多仅覆盖17或18种字符，要求至少24；13轮仍未找到满足条件的词集合。 | —（上下文超限）；f-string引号错误、mapping.txt缺失后，35次同回复声称终端不响应，重复print hello/重定向探测，未构造有效映射。 |
| 79 | parking-lot-pathfinding（原归档证据，未打包） | 0（超时）；45次同回复运行只读入网格、注释Complete the script的占位python -c，没有求帐篷放置数，最终超时。 | —（上下文超限）；不断改solve编号脚本至15，矩形枚举仍长时间运行，反复中断寻求更快方案，上下文用尽未得结果。 | —（上下文超限）；枚举矩形脚本持续运行，尝试中断改进；分析内相同矩形计数段落54周期，2次JSON无效，超限。 |
| 80 | pdf-table-parsing（原归档证据，未打包） | 0；认定/data/table.pdf不存在便交卷，没有定位工作区实际PDF、也未生成answer.csv。 | —（上下文超限）；28次同回复反复find PDF但固守/data/table.pdf路径，解析结果answer.csv缺失，超限未完成。 | —（上下文超限）；找到PDF并用pdfplumber，但None.strip及嵌套列表处理错误，','.join(row)仍含list报TypeError，answer.csv为空。 |
| 81 | permutation-construction-100k（原归档证据，未打包） | —（上下文超限）；30次同回复重复随机素数配对脚本，持续list index out of range，未构成两个完整置换。 | —（上下文超限）；配对算法无法覆盖所有偶奇数，验证打印大量Missing in A/B条目，输出消耗上下文，未完成10万元素置换。 | —（上下文超限）；10次同回复误以为验证静默通过/还在运行，answer.txt实际缺失；反复中断重写generate编号脚本，未得到产物。 |
| 82 | pgn-chess-repair-puzzles（原归档证据，未打包） | 0；声称chess_analysis.json已成功生成，但验证器明确No chess_analysis.json found，四个评分分量全0。 | —（上下文超限）；使用不存在的read_games、ChildNode.main_line（应mainline），持续AttributeError，chess_analysis.json未生成。 | —（上下文超限）；反复尝试不存在的Engine/play导入并查看模块，3次同回复，持续ImportError和语法错误，未修好棋谱分析。 |
| 83 | playing-card-recognition（原归档证据，未打包） | —（上下文超限）；find -exec嵌入Python文件路径未正确引用，Image.open(./card_1.png)语法错误；60次同回复未修正。 | —（上下文超限）；检测牌角/边角角度的注释段落循环35周期，5轮4次JSON无效，仅检查依赖环境。 | —（上下文超限）；OpenCV缺libGL，OCR临时文件缺失，反复examine编号脚本仍识别不出数字4，未生成正确结果。 |
| 84 | prediction-model-evaluation（原归档证据，未打包） | 0；unzip不存在后未完成解压/指标计算，终端仍在>续行便交卷；验证器明确model_run_metrics.csv不存在。 | 0；run2/3的recall均误算1（应0.56/0.5），run4/5 precision和recall均错；只有run1/6正确，整体评分0。 | 0；原文件run_file_name为runN_predictions.csv且指标数值正确；最终为了排序重写时把标识缩成run1…run6，验证器按完整文件名找记录，六项均MISSING，得0。 |
| 85 | protein-sequence（原归档证据，未打包） | 0；缺脚本/源码落入shell执行后仍宣称成功，验证器明确clean_train.fasta与预期内容不一致。 | —（上下文超限）；氨基酸三字母到单字母映射块循环38周期，5轮4次JSON无效，仅完成读取原始FASTA。 | —（上下文超限）；多次改三字母词边界/子串替换，最后clean_train/test仅保留Protein标题、序列全空；16轮未修好。 |
| 86 | publisher-market-analysis（原归档证据，未打包） | —（上下文超限）；进入sqlite>后继续发送sqlite3 shell命令，near sqlite3语法错误；27次同回复反复插入样例数据，未加载真实损坏JSON。 | —（上下文超限）；修损坏JSON时inner=re.sub逗号替换行循环486周期；输入仍JSONDecodeError，6轮3次JSON无效。 | —（上下文超限）；清理函数把字符串变list，出现list.split错误；后Loaded 0 prices，未正确恢复价格数据并完成分析。 |
| 87 | publisher-market-analysis-v2（原归档证据，未打包） | —（上下文超限）；33次同回复反复安装sqlite3并在shell直接执行SELECT，持续command not found，未完成导入分析。 | —（上下文超限）；fix_json编号脚本不断改写至8，仍Expecting ',' delimiter；未形成book_prices_fixed.json。 | —（上下文超限）；27轮多次final_parse脚本/regex/json5尝试，仍Unexpected逗号/冒号，输出仅损坏内容片段。 |
| 88 | python-api-rate-limit（原归档证据，未打包） | 0；canary标识与参考不一致，timeline行为错误；滑动窗口及乱序/非法时间戳测试失败。 | —（上下文超限）；6轮4次JSON无效，只查错位limiter/data路径，限流器实现未完整执行。 | —（上下文超限）；debug脚本先datetime/timedelta未导入，后history已有请求但window_count仍0；16轮未修好计数/清理逻辑。 |
| 89 | raft-log-repair-concurrent-access（原归档证据，未打包） | —（上下文超限）；101轮围绕不可用编辑器、反复写return OK占位solve，20次同回复，没有实现Raft规则。 | —（上下文超限）；第4次输出连续生成6666个0，6轮3次JSON无效；虽有部分solve自测，后续长输出未执行，未交卷。 | —（上下文超限）；valid_commit键缺失后改写solve，继续验证hard cutoff/重复处理；直接把测试内容作为argv而非标准输入，输出为空，超限未完成。 |
| 90 | react-typescript-debugg（原归档证据，未打包） | —（上下文超限）；把本地@types/user、@types/common路径当npm包安装，registry404；12次同回复重复npm install，未修正路径导入。 | —（上下文超限）；误以为需补user/common.d.ts，已有文件实际.ts；9轮3次JSON无效，停留在查看类型定义而未完成typecheck。 | —（上下文超限）；反复fix_imports编号脚本至12，遇解包错误/re.sub flags参数调用错误，源码仍导入@types/common，未修完。 |
| 91 | reproducibility-and-envsetup（原归档证据，未打包） | —（上下文超限）；work父目录缺失导致cp失败后30/31次JSON无效，29次同回复，环境复现脚本未落地。 | —（上下文超限）；9次同回复坚持numpy1.26.4，但当前Python平台可用wheel仅2.1+，持续No matching distribution，未调整兼容环境。 | —（上下文超限）；6次同回复分析OUTPUT_PATH展开，但实际Python把/output/run1/model.npy当程序打开，持续文件不存在；还出现heredoc EOF错误。 |
| 92 | reverse-engineer-stack-vm（原归档证据，未打包） | —（上下文超限）；90次输出全部Invalid escape，89次同回复，逆向工具命令一次也未执行。 | —（上下文超限）；查看ELF与反汇编后3/4次JSON无效，未形成可执行的VM求解步骤或flag.txt。 | —（上下文超限）；r2缺失后转下载编译radare2，缺libr/config.mk、./radare2不存在，17轮耗在安装工具而未逆向得到输入。 |
| 93 | rsa-jwt-token-api-redis-blacklist（原归档证据，未打包） | —（上下文超限）；65次同回复在--INSERT--内发送wq/vim命令，被当文件内容输入，没有完成API/CLI文件。 | —（上下文超限）；flask导入行重复730周期，5轮4次JSON无效；最初还误装不存在的jose>=3版本。 | —（上下文超限）；服务持续崩溃，围绕async/sync视图与5000端口反复排查，客户端拿非JSON响应、tokens.json缺失，未完成JWT与黑名单流程。 |
| 94 | sakila-sqlite-queries（原归档证据，未打包） | 0；2次无效JSON后写出SQL直接交卷，验证0；需要详细评分确认业务条件/SQL差异。 | —（上下文超限）；10次同回复承认r2.cnt未定义，却不断重写相同SQL并cat，不完成可执行的重复客户比例查询。 | —（上下文超限）；6次同回复称修复CTE作用域，实际仍引用未定义f.film_id，执行持续no such column。 |
| 95 | sales-data-csv-analysis（原归档证据，未打包） | —（上下文超限）；python -c字典引号破坏，持续'{' was never closed，25次同回复未改正。 | —（上下文超限）；Welch's t-test字符串未转义，sed修复又破坏引号，终端一直>续行；114次同回复重复发命令而未执行。 | —（上下文超限）；分析脚本unterminated string literal后反复换写文件方式，8次JSON Invalid escape，未生成有效结果。 |
| 96 | scan-linux-persistence-artifacts（原归档证据，未打包） | —（上下文超限）；4次JSON全部无效，3次完整回复相同，扫描持久化脚本没有完整动作执行。 | —（RuntimeError）；嵌套heredoc错误结束外层写文件，脚本内exit 0落到当前shell执行，tmux会话消失触发RuntimeError；属于操作失败。 | —（上下文超限）；4次JSON均未闭合/无效，持久化扫描脚本未作为完整动作执行，最终超限。 |
| 97 | schedule-vacation（原归档证据，未打包） | 0；parse_schedules.py和all_availability.json缺失，便直接写2023-10-01至10-07占位假期；正确窗口2025-07-28至08-03，overlap_results.json也缺失。 | —（上下文超限）；不断parse_schedules编号脚本至7，Bob的SHIFT格式等持续解析不正确，未形成共同7天窗口并交卷。 | —（上下文超限）；日程解析解包错误后算出January 01至07而非正确7月窗口，日期又用英文月份非ISO；超限前未交卷。 |
| 98 | security-breach-incident-response（原归档证据，未打包） | —（上下文超限）；21次同回复重复grep不存在/不匹配的占位IP 192.168.1.xxx及UNION，未完成入侵分析。 | —（上下文超限）；围绕stage2/C2服务器的注释分析块重复42周期，5轮4次JSON无效，取证脚本未执行。 | —（上下文超限）；多个analyze编号脚本仍把datetime直接json.dump，持续not JSON serializable，未生成完整报告。 |
| 99 | security-incident-log-analysis（原归档证据，未打包） | —（上下文超限）；38次同回复用错误字段awk $11取IP、$5取CPU，得到空计数/MEM:仍不调整日志解析。 | —（上下文超限）；pass及parse_suspicious_queries_count_total函数头循环440周期，2次JSON无效，未完成日志分析。 | 0.573；得0.573：timeline=0.86、attack identification=0.6、impact=0.25；漏攻击者IP和攻击模式，可疑查询数、认证失败数、数据泄露判定错误。 |
| 100 | server-log-analysis（原归档证据，未打包） | —（上下文超限）；cat大份access.log后7轮3次JSON无效，未形成50问的最终统计答案。 | —（上下文超限）；curl/bot计数注释与代码块循环48周期，6轮4次JSON无效，停在查看日志及问题。 | —（上下文超限）；14轮12次JSON Invalid escape，反复换heredoc/写文件方式仍不能提交分析脚本，3次同回复。 |
| 101 | service-deployment-wave-planner（原归档证据，未打包） | —（上下文超限）；74次同回复误把校验model.py当生成器反复运行，deployment_plan.json一直不存在。 | —（上下文超限）；构建region_gap_by_region的注释/赋值块循环166周期，6轮4次JSON无效，方案未执行。 | —（上下文超限）；region_wave_assignments初始化块循环38周期，6轮3次JSON无效，仍停在载入服务数据。 |
| 102 | sign-vector-game（原归档证据，未打包） | —（上下文超限）；将长sign向量/浮点sum全文塞进grep命令反复搜索，大量数据消耗上下文而未求解选中的16个向量。 | —（上下文超限）；恢复16个向量的内积方法注释循环46周期，5轮4次JSON无效，只查看输入。 | —（上下文超限）；内积排序先tuple/int类型错误，修后所选向量仍无法线性重构目标sum，验证明确FAILURE，未找到正确玩家集合。 |
| 103 | simple-database-query-tool（原归档证据，未打包） | —（上下文超限）；10次同回复用nano/echo写脚本，Python源码因引号破坏落入shell执行，持续unexpected token且终端续行。 | 0；11条查询9条通过，第3/4条COUNT应返回可解析数字但输出不符合；因此全通过门槛未满足，总分0。 | 0；与step78同为11条查询9条通过，第3/4条COUNT未输出要求的数字形式；正常完成，不是复读失分。 |
| 104 | smiles-data-lab（原归档证据，未打包） | —（上下文超限）；87次同回复反复调用未正确实现/调用的smiles_utils脚本，命令无有效产物仍坚持重跑。 | 1；通过 | 0；用'c' in smi.lower()筛芳香分子，把非芳香大写C也变成c，10个训练分子全入aromatic_train.smi（应只保留芳香子集）；计数也错为10，验证器首先报芳香文件不匹配。 |
| 105 | sql-injection-forensics（原归档证据，未打包） | 0；injection_type写union_based不符合规定取值，payment_cards写0而应1–10，extraction_queries写11而应3–6，三分量均0。 | —（上下文超限）；UNION SELECT表/列统计grep命令组循环64周期，7轮4次JSON无效；虽生成部分JSON，后续复核未结束。 | 0；injection_start_time只写09:48:02未满足格式，admin_accounts写4不符，extraction_queries写2而应3–6，三分量均0。 |
| 106 | submission_a63937a5_20251224_152124（原归档证据，未打包） | —（上下文超限）；逐条发送老虎机arm=0，每回合一次assistant输出，113轮仅到112/1500，未采用批量自动化完成三组实验。 | —（上下文超限）；bandit正在等0-9整数时发送shell/Python命令被拒绝；随后尝试脚本化但8轮4次JSON无效，未完成三seed结果。 | —（上下文超限）；开头脚本写入命令被bandit当整数输入，后控制脚本产生arm=10越界；又cat1500轮完整日志耗尽上下文，未交结果。 |
| 107 | supply-chain-fulfillment（原归档证据，未打包） | —（上下文超限）；49次同回复把model.py校验器当分配生成器，assignments.jsonl一直不存在，未实现供应链求解。 | —（上下文超限）；region_destinations更新代码块循环33周期，5轮3次JSON无效，未完整执行求解器。 | —（上下文超限）；JSONL被当单JSON读取Extra data，继而shipment整数当字典、compatible按sid索引越界，7轮仍未生成有效分配。 |
| 108 | symlink-chain-traversal（原归档证据，未打包） | 0；仅ls/cd和echo输出文件路径，没有真正跟随链并写sol.txt/sol_chain.txt。 | —（上下文超限）；不断traverse编号脚本至21，混淆链接目标与目录枚举，访问不存在dir1/file2，两个要求产物始终缺失。 | —（上下文超限）；不断follow_chain编号脚本至27，反复解释current未更新却仍没有正确沿相对符号链接推进，执行无结果，未完成产物。 |
| 109 | sympy-bug-fix（原归档证据，未打包） | —（上下文超限）；不断cat/head矩阵实现文件数百行，13轮耗尽上下文，未定位并完成SymPy修复。 | —（上下文超限）；25次同回复重复pip安装SymPy，当前源码树仍缺版本元数据，持续ImportError，未进入目标缺陷修复。 | —（上下文超限）；8次同回复重复下载源码包/复制release.py和.git（源码包无.git），SymPy版本导入错误始终未解决。 |
| 110 | systemd-log-monitoring（原归档证据，未打包） | —（上下文超限）；sudo缺失后32/35次JSON无效转义，30次同回复，systemd日志配置修复未执行。 | —（上下文超限）；systemctl restart myapp及sleep重复779周期，4次JSON全无效，没有动作执行。 | 0（超时）；systemctl/journalctl/jq缺失后反复C-c重装、5次同回复，直到超时；验证还发现应用无main/非JSON日志、rsyslog未正确路由events日志。 |
| 111 | task-xxe-exploit（原归档证据，未打包） | —（上下文超限）；37次JSON Invalid escape、36次同回复，XML解析失败后拟改的exploit未能作为有效动作执行。 | —（上下文超限）；6轮4次JSON无效，只查看三个parser及secret文件，没有完成利用文件与验证交付。 | 0；XML持续internal subset markup解析错误后仍宣称成功；要求/app/output/exploit.xml实际未创建，运行目标parser也不能生成parsed_content。 |
| 112 | todos-api（原归档证据，未打包） | —（上下文超限）；85次同回复不断echo仅含implementation here注释的api.py，没有实现多租户todo功能。 | —（上下文超限）；5轮4次JSON无效，只有读取api_bug.py等初始检查，修复API没有完整提交执行。 | —（上下文超限）；写API后curl/requests缺失，转安装curl并一次发送大量端点测试；6轮已耗尽上下文，未完成交卷与功能验证。 |
| 113 | token-auth-websocket（原归档证据，未打包） | —（上下文超限）；31次同回复只mkdir auth而未建service/controller子目录，写Java文件始终No such file，未实现认证服务。 | —（上下文超限）；21次同回复重复访问错误Spring Initializr /starter URL，持续404、zip缺失，未生成项目。 | —（上下文超限）；补项目目录后反复修TokenController导入等，Gradle compileJava持续失败，21轮未得到可运行服务。 |
| 114 | tsl-test-case-generation（原归档证据，未打包） | —（上下文超限）；12次同回复反复在generated_test_cases/data等错误工作目录间跳转与cat TSL，未生成完整测试集。 | —（上下文超限）；5轮4次JSON无效，仅查看TSL及command_spec，生成器未完整执行。 | —（上下文超限）；生成用例的源/目的路径全部default.txt、test frame参数映射错误，继续查看TSL结构并尝试修复时超限。 |
| 115 | vimscript-vim-quine（原归档证据，未打包） | —（上下文超限）；echo追加layout_quine.vim命令块循环49周期，4次输出全JSON无效，插件未落地。 | —（上下文超限）；layout_tabs_*初始化赋值块循环173周期，4次输出全JSON无效，没有有效动作执行。 | —（上下文超限）；进入--INSERT--后发送shell/Vim操作被插入正文，误判heredoc未闭合；第14次输出换行命令块循环617周期，最终超限。 |
| 116 | word-derangement-mapping（原归档证据，未打包） | 0；验证器明确/workdir/solution/words.txt不存在；声称映射和词表都已生成，但未交齐必要文件。 | 0；只检查映射后每个字符仍为字母，没有检查映射后的整词仍在词典；shift1筛出72097个普通原词，错误把字母有效性当整词有效性后交卷。 | 0；rot13后self→frys、beef→orrs等不在词典，还混入furys等非词典原词；只覆盖23种字母（要求至少24）。 |

## 可追溯文件

348条结构化判定及统计（原归档证据，未打包）

完整导出压缩包（原归档证据，未打包）

导出包SHA-256：`d327d58ee33538daaa8bb7beaa2d7a220527848873efaa661000966d26cb840b`。

逐题原因来自实际评测材料。本报告没有重新运行推理、修改训练数据或调用模型API。
