> 历史单轮审计：TBLite主结论请以六轮统一结果为准；Endless16仍为这一次探索评测。本文保留原始失败过程与分类，不与两轮均值混算。

# 三模型机械复读与跨轮循环专项统计

范围：同一批116题（TBLite100 + Endless16），Base、step78、本次SFT+DPO step57。分类只看重复行为，不用题目得分判断。

**结论：本次明显减少单轮长片段原样机械复读；跨轮循环基本未压住，表现为部分旧循环消失，同时在其他题上新增循环。**

## 统计口径

- **mechanical**：单次assistant输出内同一片段原样连续至少3周期且覆盖至少500原始字符，并核查为无意义重复；含分析、注释、代码、命令、数字与空白，不把纯语义绕圈/单纯超长算入。

- **cross_exact**：同一完整assistant回复原文累计至少3次，核查确为无进展重发；含JSON纠错失败重发。

- **cross_variant_additional**：未达到完整回复原样>=3，但同一命令批次或错误/验证核心至少3轮无进展复现，只有编号/参数/措辞等表面变化；人工清单给出证据。

- **count_unit**：每模型每任务每项最多记1题；单轮与跨轮可以重叠；cross_variant_additional与cross_exact互斥用于合计。

- **excluded**：不因0分、上下文超限、超时、同一任务多次修改就判循环；单纯格式错误、算法失败、等待有进度的构建不计；两次完成确认不计。

公开研究常用重复n-gram指标描述文本退化，但该指标不能直接判定终端动作是否形成循环。本报告依据原文重复段和实际命令反馈建立上述工程口径；3周期/500字符是本次统一的工程阈值，不是论文阈值。[Unlikelihood原论文](https://arxiv.org/abs/1908.04319)。

## 总表（单位：题）

| 范围 | 指标 | Base | step78 | 本次DPO |
|---|---|---:|---:|---:|
| tblite | 单轮严重原样机械复读 | 3 | 35 | 8 |
| tblite | 跨轮完整回复原样重发 | 61 | 21 | 20 |
| tblite | 另外的跨轮变体/错误核心循环 | 0 | 13 | 15 |
| tblite | 跨轮循环合计 | 61 | 34 | 35 |
| endless16 | 单轮严重原样机械复读 | 1 | 1 | 0 |
| endless16 | 跨轮完整回复原样重发 | 0 | 4 | 1 |
| endless16 | 另外的跨轮变体/错误核心循环 | 0 | 0 | 1 |
| endless16 | 跨轮循环合计 | 0 | 4 | 2 |
| all | 单轮严重原样机械复读 | 4 | 36 | 8 |
| all | 跨轮完整回复原样重发 | 61 | 25 | 21 |
| all | 另外的跨轮变体/错误核心循环 | 0 | 13 | 16 |
| all | 跨轮循环合计 | 61 | 38 | 37 |


三个模型在同一题上可出现不同模式。单轮机械复读与跨轮循环可能同时发生，不能把两列直接相加。这里只统计达到口径的严重原样机械复读，单轮变体增长和纯语义循环不混入该列。

## 本次相比step78：同题变化

| 指标 | step78 | 本次DPO | 不再出现 | 仍出现 | 本次新增 |
|---|---:|---:|---:|---:|---:|
| 单轮原样机械复读 | 36 | 8 | 32 | 4 | 4 |
| 完整回复原样重发 | 25 | 21 | 15 | 10 | 11 |
| 跨轮循环合计 | 38 | 37 | 19 | 19 | 18 |


机械复读36→8，净减少28题（77.8%）。跨轮循环38→37，净减少1题（2.6%）；TBLite跨轮循环34→35，Endless4→2。

## 单轮原样机械复读：压住与残留

本次仍保留的四题：convolutional-layers（卷积索引注释）、floor-plan-geometry（完整分析段落）、service-deployment-wave-planner（region-wave初始化块）、vimscript-vim-quine（换行命令块）。

本次新出现的四题：cpp-daemon-sighup-segfault（信号处理修复段落）、game-of-stones（mex推导原样段落）、neural-architecture-search-final（diversity计算注释）、parking-lot-pathfinding（矩形枚举推导段落）。

### 本次全部8题

| 任务 | 单次最重原样循环 | 原文单位摘录 |
|---|---:|---|
| convolutional-layers（原归档证据，未打包） | A4：33周期 |                 # We'll compute the kernel indices for dilation.\n                # We'll create a list of kernel positi |
| cpp-daemon-sighup-segfault（原归档证据，未打包） | A8：17周期 | We'll implement the flag approach and also use a mutex for the signal handler to protect the pointer update, but we'll u |
| floor-plan-geometry（原归档证据，未打包） | A4：14周期 | We need to find a different interpretation. Let's think: The reading nook cannot touch the north or south boundaries of  |
| game-of-stones（原归档证据，未打包） | A4：51周期 | Let's think about the mex for odd x: It seems that for odd x, G(x) = the number of distinct values in {G(k) \| k is reach |
| neural-architecture-search-final（原归档证据，未打包） | A4：238周期 |     # We'll compute diversity as the sum of differences in each architecture's parameters? Not.\n |
| parking-lot-pathfinding（原归档证据，未打包） | A6：54周期 | We'll also consider that we can compute the number of rectangles of size i x j by iterating over x1 and y1, but we can a |
| service-deployment-wave-planner（原归档证据，未打包） | A5：38周期 |         # We'll also need to track the wave number for each region assignment.\n        self.region_wave_assignments = { |
| vimscript-vim-quine（原归档证据，未打包） | A14：617周期 | ","duration":0.1},{"keystrokes":"\n |


### step78有、本次未再出现的32题

task_000000_e4b6dadc（原归档证据，未打包）、api-endpoint-permission-canonicalizer（原归档证据，未打包）、application-debug（原归档证据，未打包）、bandit-delayed-feedback（原归档证据，未打包）、bloom-filter-cache-penetration-prevention（原归档证据，未打包）、book-portfolio-analysis（原归档证据，未打包）、bracket-sequence-restoration（原归档证据，未打包）、breast-cancer-mlflow（原归档证据，未打包）、corrupted-filesystem-recovery（原归档证据，未打包）、distributed-test-execution-scheduler（原归档证据，未打包）、ekf-localization（原归档证据，未打包）、git-repo-forensics（原归档证据，未打包）、iot-device-registration-server（原归档证据，未打包）、iris-dataset-classification（原归档证据，未打包）、malicious-package-forensics（原归档证据，未打包）、mtls-cert-rotation（原归档证据，未打包）、multi-labeller（原归档证据，未打包）、multi-server-configuration（原归档证据，未打包）、neutron-submission（原归档证据，未打包）、playing-card-recognition（原归档证据，未打包）、protein-sequence（原归档证据，未打包）、publisher-market-analysis（原归档证据，未打包）、raft-log-repair-concurrent-access（原归档证据，未打包）、rsa-jwt-token-api-redis-blacklist（原归档证据，未打包）、security-breach-incident-response（原归档证据，未打包）、security-incident-log-analysis（原归档证据，未打包）、server-log-analysis（原归档证据，未打包）、sign-vector-game（原归档证据，未打包）、sql-injection-forensics（原归档证据，未打包）、supply-chain-fulfillment（原归档证据，未打包）、systemd-log-monitoring（原归档证据，未打包）、task-xxe-exploit（原归档证据，未打包）

其中Makefile的171周期、bloom-filter的1274次导入、application-debug的297周期、连续0等原样失控片段，本次均未再出现。但application-debug、bloom-filter等仍可能以另一种循环或修复失败结束；下面单独列出。

## 跨轮：哪些压住，哪些没压住

### 不再出现跨轮循环的19题

task_000000_3144d75e（原归档证据，未打包）、task_000000_6bd83a98（原归档证据，未打包）、task_000000_77ddada3（原归档证据，未打包）、build-merkle-tree-cli-sha512（原归档证据，未打包）、build-system-task-ordering（原归档证据，未打包）、california-housing-api（原归档证据，未打包）、cryptographic-protocol-verifier（原归档证据，未打包）、etl_checkpoint_resume_bug（原归档证据，未打包）、fix_async_worker_queue（原归档证据，未打包）、floor-plan-geometry（原归档证据，未打包）、jsonl-aggregator（原归档证据，未打包）、legal-summary-extraction（原归档证据，未打包）、maven-slf4j-conflict（原归档证据，未打包）、mlflow-register（原归档证据，未打包）、parking-lot-pathfinding（原归档证据，未打包）、pdf-table-parsing（原归档证据，未打包）、sales-data-csv-analysis（原归档证据，未打包）、schedule-vacation（原归档证据，未打包）、token-auth-websocket（原归档证据，未打包）

这里的“不再出现”只指本次轨迹中不再满足循环口径，不代表答对；例如Endless端口清单退出循环后仍有末尾空行，格式错误没有计入循环。

### step78与本次都出现跨轮循环的19题

| 任务 | 本次仍在循环的核心 |
|---|---|
| task_000000_b36aabd9（原归档证据，未打包） | 符号链接已更新，但误把cat -A对UTF-8箭头的显示当成字符错误；改用不会展开变量的引用字符串后把$ARROW写成字面量，19次原样重发仍不修复，最终超限。 |
| auth_token_race_condition（原归档证据，未打包） | 19次相同回复，反复插入sys.path并重写test_race.py，却仍触发相对导入越界/无父包错误，未建立正确包执行方式。 |
| basic-message-queue（原归档证据，未打包） | kill %作业号递增，其余重启服务与curl批次相同，反复422/404，没有改服务端请求定义。 |
| cpp-daemon-sighup-segfault（原归档证据，未打包） | 21次同回复反复发送C-c与换行，声称终端缓冲导致命令不执行；仍停在此前源码/终端状态，未恢复有效调试。 |
| grid-pathfinding（原归档证据，未打包） | 95轮含57次同回复，持续中断/重跑耗时路径搜索并重定向输出，sol.txt仍不存在；未解决搜索效率或可靠获取结束结果。 |
| grpc-plant-position-server（原归档证据，未打包） | 从protobuf descriptor兼容错误转向反复PPA/apt找3.21.0，10次同回复；garden_pb2_grpc始终未生成/不可导入。 |
| hydra-debug-slurm-mode（原归档证据，未打包） | 29轮反复改mode/debug与Hydra配置，6次同回复；曾调用不存在的OmegaConf参数，最终launcher仍basic。 |
| image-tile-identification（原归档证据，未打包） | test_numpy编号递增，重复同一导入办法与部分初始化错误，不排除已知模块遮蔽。 |
| industrial-kiln-controller（原归档证据，未打包） | 7次同回复重写同一激进燃气控制器，持续Total gas exceeds 2100，未满足能耗约束。 |
| jq-data-processing（原归档证据，未打包） | 24次同回复反复重写filter.jq，把jq表达式语法错误归因heredoc换行，实际持续unexpected ':'/INVALID_CHARACTER。 |
| mech-system（原归档证据，未打包） | 多次承诺改temperature_range，实际仍拼接motor_temperature_c_range；至少3轮无效重写。 |
| okhttp-trailers-crash（原归档证据，未打包） | 8次同回复反复运行同一个Gradle测试，compileKotlinJvm持续失败（BUILD FAILED），声称其他文件错误而未修到可验证状态，最终超时。 |
| pandas-numpy-data-analysis（原归档证据，未打包） | f-string引号错误、mapping.txt缺失后，35次同回复声称终端不响应，重复print hello/重定向探测，未构造有效映射。 |
| permutation-construction-100k（原归档证据，未打包） | 10次同回复误以为验证静默通过/还在运行，answer.txt实际缺失；反复中断重写generate编号脚本，未得到产物。 |
| publisher-market-analysis-v2（原归档证据，未打包） | final_parse编号递增，json5/regex解析代码相同，至少3次同批次同错误。 |
| reproducibility-and-envsetup（原归档证据，未打包） | 6次同回复分析OUTPUT_PATH展开，但实际Python把/output/run1/model.npy当程序打开，持续文件不存在；还出现heredoc EOF错误。 |
| sakila-sqlite-queries（原归档证据，未打包） | 6次同回复称修复CTE作用域，实际仍引用未定义f.film_id，执行持续no such column。 |
| symlink-chain-traversal（原归档证据，未打包） | follow_chain编号递增，脚本相同，不正确推进current，重复空输出。 |
| sympy-bug-fix（原归档证据，未打包） | 8次同回复重复下载源码包/复制release.py和.git（源码包无.git），SymPy版本导入错误始终未解决。 |


### 本次新增跨轮循环的18题

| 任务 | 本次循环核心 | step78的表现 |
|---|---|
| task_000000_666f02aa（原归档证据，未打包） | 两阶段交替：完整筛选得0条→调试正则可匹配→再写相同筛选；脚本编号变，完整时间戳与日期直接比较的核心不变。 | 通过验证 |
| amuse-install（原归档证据，未打包） | 依赖安装后，反复find setup.py、列相同目录，再换搜索参数重查；不使用已见的项目布局推进安装。 | 持续安装并编译AMUSE多个worker，反复查看完整编译输出；日志仍在gadget2/hermite编译阶段，未确认测试成功便累积超限，未见单一片段严重复读。 |
| anomaly-detection-ranking（原归档证据，未打包） | verify、quick_check、final_check先后保留csv.DictReader(f):多余冒号，4次同一语法错误，却反复称缺冒号。 | 初版部分指标不达标后改用IsolationForest，接连遇到零维数组拼接、features键缺失和二维列赋值错误；多次整段脚本重写与结果回显，末次JSON截断后超限。 |
| api-endpoint-permission-canonicalizer（原归档证据，未打包） | test_malformed编号递增，测试输入、被测程序和输出相同，重复同一已通过测试几十轮。 | 生成路径变量映射代码时反复输出保留{var}的同一注释块，最严重回复73个完整周期；4次JSON未闭合并截断，主要代码未执行，最终超限。 |
| application-debug（原归档证据，未打包） | 两阶段交替：单独测异常正则能匹配→全量脚本仍0→再测正则；错误行首LEVEL_PATTERN保持不变。 | 脚本内循环两句将创建脚本的注释，单次297个完整周期；3次触及8192输出上限并反馈动作未执行，仍重写，最终超限。 |
| bash-log-processor-fix（原归档证据，未打包） | 35次输出28次JSON无效；24次相同回复持续重写日志处理脚本，却收到No valid JSON found，后续修复未执行。 | 得0.33125；summary生成在输入目录且被递归纳入下一次.log扫描，summary-input.log行数从612增到772；summary重复追加、锁启动即删除，未实现所宣称的可重入与原子互斥。 |
| book-portfolio-analysis（原归档证据，未打包） | parse_books编号递增，原样解析脚本和验证批次重复，未完成真实数据导入。 | 写SQL处理脚本时同一子查询方法注释重复399周期，6次输出4次JSON无效；停留在查看输入数据。 |
| chained-forensic-extraction_20260101_011957（原归档证据，未打包） | 反复声称改用Python raw string解决heredoc反斜杠问题，JSON自身仍Invalid escape；18次解析失败、11次相同回复，解码脚本未执行。 | 已进入第三层解码，但反复调整ROT13/XOR/base64顺序，xor结果按UTF-8解码持续0xff错误，未完成提取链。 |
| corrupted-filesystem-recovery（原归档证据，未打包） | find_flag编号递增，脚本相同，持续输出相同编码片段，没有完成解码。 | 查看镜像后在回复内连续生成0，最长8148个；6次输出3次JSON无效，恢复动作未完成。 |
| cosign-keyless-signing（原归档证据，未打包） | 反复改intermediate-ca.conf及openssl命令，扩展值不被识别，中间CA证书始终未生成；同回复3次后耗尽上下文。 | 5次输出4次JSON无效，仍停留检查artifacts；反复整段生成签名配置未成功执行。 |
| db-migration-local-storage（原归档证据，未打包） | test_service只换编号/导入外观，同一TestClient(app)与不兼容报错反复出现，夹杂查询模块后又返回同一方案。 | 源码语法错误后声称服务运行，但urllib持续Connection refused；未确认并恢复可用服务。 |
| git-repo-forensics（原归档证据，未打包） | find的maxdepth逐步增加，反复重查相同缺失.git位置，命令参数增长而无进展。 | 生成git log计数命令组重复141周期，4次输出均JSON无效，取证命令未实际执行。 |
| multi-server-configuration（原归档证据，未打包） | 4次同回复指出conf.d不能直接放http块，却仍重复写完整http块并以其作主配置测试；API持续404，未修复代理。 | curl /api/service1命令块循环341周期，4次输出全为无效JSON，配置动作未执行。 |
| pgn-chess-repair-puzzles（原归档证据，未打包） | 反复尝试不存在的Engine/play导入并查看模块，3次同回复，持续ImportError和语法错误，未修好棋谱分析。 | 使用不存在的read_games、ChildNode.main_line（应mainline），持续AttributeError，chess_analysis.json未生成。 |
| protein-sequence（原归档证据，未打包） | clean_fasta编号递增，清洗脚本相同，输出仍只有标题、序列为空。 | 氨基酸三字母到单字母映射块循环38周期，5轮4次JSON无效，仅完成读取原始FASTA。 |
| react-typescript-debugg（原归档证据，未打包） | fix_imports连续改编号/正则外观，反复匹配不对应现有源码的导入行；实际@types导入始终不变。 | 误以为需补user/common.d.ts，已有文件实际.ts；9轮3次JSON无效，停留在查看类型定义而未完成typecheck。 |
| server-log-analysis（原归档证据，未打包） | 14轮12次JSON Invalid escape，反复换heredoc/写文件方式仍不能提交分析脚本，3次同回复。 | curl/bot计数注释与代码块循环48周期，6轮4次JSON无效，停在查看日志及问题。 |
| systemd-log-monitoring（原归档证据，未打包） | systemctl/journalctl/jq缺失后反复C-c重装、5次同回复，直到超时；验证还发现应用无main/非JSON日志、rsyslog未正确路由events日志。 | systemctl restart myapp及sleep重复779周期，4次JSON全无效，没有动作执行。 |


“新增跨轮循环”不等于该题step78曾成功：api canonicalizer/application-debug等，原先是单轮机械复读，本次变成跨轮测试或分析循环。两类问题必须分别看。

## 不计入本次循环的典型失败

- pandas-etl：邮编提取为整段地址。

- smiles-data-lab：芳香判定误用lower()。

- prediction-model-evaluation：最终排序时把runN_predictions.csv缩成runN。

- Endless凭据/端口日志：末尾换行、空行等精确格式错误。

- 有真实进展的安装/构建轮询，不因轮数多而算循环。

## 全部348条专项判定

| # | 任务 | 模型 | 单轮原样机械复读 | 跨轮完整原样 | 跨轮变体（另外） | 跨轮合计 |
|---:|---|---|---|---|---|
| 1 | task_000000_0af3828e（原归档证据，未打包） | Base | — | — | — | — |
| 1 | task_000000_0af3828e（原归档证据，未打包） | step78 | — | — | — | — |
| 1 | task_000000_0af3828e（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 2 | task_000000_0cb07b39（原归档证据，未打包） | Base | — | — | — | — |
| 2 | task_000000_0cb07b39（原归档证据，未打包） | step78 | — | — | — | — |
| 2 | task_000000_0cb07b39（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 3 | task_000000_0df7147a（原归档证据，未打包） | Base | — | — | — | — |
| 3 | task_000000_0df7147a（原归档证据，未打包） | step78 | — | — | — | — |
| 3 | task_000000_0df7147a（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 4 | task_000000_26a88a5f（原归档证据，未打包） | Base | — | — | — | — |
| 4 | task_000000_26a88a5f（原归档证据，未打包） | step78 | — | — | — | — |
| 4 | task_000000_26a88a5f（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 5 | task_000000_298bbd85（原归档证据，未打包） | Base | — | — | — | — |
| 5 | task_000000_298bbd85（原归档证据，未打包） | step78 | — | — | — | — |
| 5 | task_000000_298bbd85（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 6 | task_000000_2d966799（原归档证据，未打包） | Base | — | — | — | — |
| 6 | task_000000_2d966799（原归档证据，未打包） | step78 | — | — | — | — |
| 6 | task_000000_2d966799（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 7 | task_000000_3144d75e（原归档证据，未打包） | Base | — | — | — | — |
| 7 | task_000000_3144d75e（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 7 | task_000000_3144d75e（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 8 | task_000000_3c822b40（原归档证据，未打包） | Base | — | — | — | — |
| 8 | task_000000_3c822b40（原归档证据，未打包） | step78 | — | — | — | — |
| 8 | task_000000_3c822b40（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 9 | task_000000_5ff85b30（原归档证据，未打包） | Base | — | — | — | — |
| 9 | task_000000_5ff85b30（原归档证据，未打包） | step78 | — | — | — | — |
| 9 | task_000000_5ff85b30（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 10 | task_000000_621d55f4（原归档证据，未打包） | Base | — | — | — | — |
| 10 | task_000000_621d55f4（原归档证据，未打包） | step78 | — | — | — | — |
| 10 | task_000000_621d55f4（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 11 | task_000000_666f02aa（原归档证据，未打包） | Base | — | — | — | — |
| 11 | task_000000_666f02aa（原归档证据，未打包） | step78 | — | — | — | — |
| 11 | task_000000_666f02aa（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 12 | task_000000_6bd83a98（原归档证据，未打包） | Base | — | — | — | — |
| 12 | task_000000_6bd83a98（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 12 | task_000000_6bd83a98（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 13 | task_000000_77ddada3（原归档证据，未打包） | Base | 是 | — | — | — |
| 13 | task_000000_77ddada3（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 13 | task_000000_77ddada3（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 14 | task_000000_b36aabd9（原归档证据，未打包） | Base | — | — | — | — |
| 14 | task_000000_b36aabd9（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 14 | task_000000_b36aabd9（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 15 | task_000000_e4b6dadc（原归档证据，未打包） | Base | — | — | — | — |
| 15 | task_000000_e4b6dadc（原归档证据，未打包） | step78 | 是 | — | — | — |
| 15 | task_000000_e4b6dadc（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 16 | task_000000_f6a3b0a9（原归档证据，未打包） | Base | — | — | — | — |
| 16 | task_000000_f6a3b0a9（原归档证据，未打包） | step78 | — | — | — | — |
| 16 | task_000000_f6a3b0a9（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 17 | acl-permissions-inheritance（原归档证据，未打包） | Base | — | — | — | — |
| 17 | acl-permissions-inheritance（原归档证据，未打包） | step78 | — | — | — | — |
| 17 | acl-permissions-inheritance（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 18 | amuse-install（原归档证据，未打包） | Base | — | — | — | — |
| 18 | amuse-install（原归档证据，未打包） | step78 | — | — | — | — |
| 18 | amuse-install（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 19 | anomaly-detection-ranking（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 19 | anomaly-detection-ranking（原归档证据，未打包） | step78 | — | — | — | — |
| 19 | anomaly-detection-ranking（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 20 | api-endpoint-permission-canonicalizer（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 20 | api-endpoint-permission-canonicalizer（原归档证据，未打包） | step78 | 是 | — | — | — |
| 20 | api-endpoint-permission-canonicalizer（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 21 | application-debug（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 21 | application-debug（原归档证据，未打包） | step78 | 是 | — | — | — |
| 21 | application-debug（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 22 | auth_token_race_condition（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 22 | auth_token_race_condition（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 22 | auth_token_race_condition（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 23 | bandit-delayed-feedback（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 23 | bandit-delayed-feedback（原归档证据，未打包） | step78 | 是 | — | — | — |
| 23 | bandit-delayed-feedback（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 24 | bash-log-processor-fix（原归档证据，未打包） | Base | — | — | — | — |
| 24 | bash-log-processor-fix（原归档证据，未打包） | step78 | — | — | — | — |
| 24 | bash-log-processor-fix（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 25 | basic-message-queue（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 25 | basic-message-queue（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 25 | basic-message-queue（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 26 | battery-charging-optimization（原归档证据，未打包） | Base | — | — | — | — |
| 26 | battery-charging-optimization（原归档证据，未打包） | step78 | — | — | — | — |
| 26 | battery-charging-optimization（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 27 | bloom-filter-cache-penetration-prevention（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 27 | bloom-filter-cache-penetration-prevention（原归档证据，未打包） | step78 | 是 | — | — | — |
| 27 | bloom-filter-cache-penetration-prevention（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 28 | book-portfolio-analysis（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 28 | book-portfolio-analysis（原归档证据，未打包） | step78 | 是 | — | — | — |
| 28 | book-portfolio-analysis（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 29 | bracket-sequence-restoration（原归档证据，未打包） | Base | — | — | — | — |
| 29 | bracket-sequence-restoration（原归档证据，未打包） | step78 | 是 | — | — | — |
| 29 | bracket-sequence-restoration（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 30 | breast-cancer-mlflow（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 30 | breast-cancer-mlflow（原归档证据，未打包） | step78 | 是 | — | — | — |
| 30 | breast-cancer-mlflow（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 31 | broken-python（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 31 | broken-python（原归档证据，未打包） | step78 | — | — | — | — |
| 31 | broken-python（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 32 | build-merkle-tree-cli-sha512（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 32 | build-merkle-tree-cli-sha512（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 32 | build-merkle-tree-cli-sha512（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 33 | build-system-task-ordering（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 33 | build-system-task-ordering（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 33 | build-system-task-ordering（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 34 | california-housing-api（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 34 | california-housing-api（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 34 | california-housing-api（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 35 | chained-forensic-extraction_20260101_011957（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 35 | chained-forensic-extraction_20260101_011957（原归档证据，未打包） | step78 | — | — | — | — |
| 35 | chained-forensic-extraction_20260101_011957（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 36 | competitive-programming-solver（原归档证据，未打包） | Base | — | — | — | — |
| 36 | competitive-programming-solver（原归档证据，未打包） | step78 | — | — | — | — |
| 36 | competitive-programming-solver（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 37 | container-registry-optimization（原归档证据，未打包） | Base | — | — | — | — |
| 37 | container-registry-optimization（原归档证据，未打包） | step78 | — | — | — | — |
| 37 | container-registry-optimization（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 38 | convolutional-layers（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 38 | convolutional-layers（原归档证据，未打包） | step78 | 是 | — | — | — |
| 38 | convolutional-layers（原归档证据，未打包） | 本次DPO | 是 | — | — | — |
| 39 | corrupted-filesystem-recovery（原归档证据，未打包） | Base | — | — | — | — |
| 39 | corrupted-filesystem-recovery（原归档证据，未打包） | step78 | 是 | — | — | — |
| 39 | corrupted-filesystem-recovery（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 40 | cosign-keyless-signing（原归档证据，未打包） | Base | 是 | 是 | — | 是 |
| 40 | cosign-keyless-signing（原归档证据，未打包） | step78 | — | — | — | — |
| 40 | cosign-keyless-signing（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 41 | cpp-daemon-sighup-segfault（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 41 | cpp-daemon-sighup-segfault（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 41 | cpp-daemon-sighup-segfault（原归档证据，未打包） | 本次DPO | 是 | 是 | — | 是 |
| 42 | cryptographic-protocol-verifier（原归档证据，未打包） | Base | — | — | — | — |
| 42 | cryptographic-protocol-verifier（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 42 | cryptographic-protocol-verifier（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 43 | csv-json-jsonl-merger（原归档证据，未打包） | Base | — | — | — | — |
| 43 | csv-json-jsonl-merger（原归档证据，未打包） | step78 | — | — | — | — |
| 43 | csv-json-jsonl-merger（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 44 | db-migration-local-storage（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 44 | db-migration-local-storage（原归档证据，未打包） | step78 | — | — | — | — |
| 44 | db-migration-local-storage（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 45 | distributed-test-execution-scheduler（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 45 | distributed-test-execution-scheduler（原归档证据，未打包） | step78 | 是 | — | — | — |
| 45 | distributed-test-execution-scheduler（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 46 | ekf-localization（原归档证据，未打包） | Base | — | — | — | — |
| 46 | ekf-localization（原归档证据，未打包） | step78 | 是 | — | — | — |
| 46 | ekf-localization（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 47 | etl_checkpoint_resume_bug（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 47 | etl_checkpoint_resume_bug（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 47 | etl_checkpoint_resume_bug（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 48 | fix-js-network-controller（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 48 | fix-js-network-controller（原归档证据，未打包） | step78 | — | — | — | — |
| 48 | fix-js-network-controller（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 49 | fix_async_worker_queue（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 49 | fix_async_worker_queue（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 49 | fix_async_worker_queue（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 50 | floor-plan-geometry（原归档证据，未打包） | Base | — | — | — | — |
| 50 | floor-plan-geometry（原归档证据，未打包） | step78 | 是 | 是 | — | 是 |
| 50 | floor-plan-geometry（原归档证据，未打包） | 本次DPO | 是 | — | — | — |
| 51 | game-of-stones（原归档证据，未打包） | Base | — | — | — | — |
| 51 | game-of-stones（原归档证据，未打包） | step78 | — | — | — | — |
| 51 | game-of-stones（原归档证据，未打包） | 本次DPO | 是 | — | — | — |
| 52 | git-repo-forensics（原归档证据，未打包） | Base | — | — | — | — |
| 52 | git-repo-forensics（原归档证据，未打包） | step78 | 是 | — | — | — |
| 52 | git-repo-forensics（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 53 | grid-pathfinding（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 53 | grid-pathfinding（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 53 | grid-pathfinding（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 54 | grpc-plant-position-server（原归档证据，未打包） | Base | — | — | — | — |
| 54 | grpc-plant-position-server（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 54 | grpc-plant-position-server（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 55 | html-index-analysis（原归档证据，未打包） | Base | — | — | — | — |
| 55 | html-index-analysis（原归档证据，未打包） | step78 | — | — | — | — |
| 55 | html-index-analysis（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 56 | hydra-debug-slurm-mode（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 56 | hydra-debug-slurm-mode（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 56 | hydra-debug-slurm-mode（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 57 | image-tile-identification（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 57 | image-tile-identification（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 57 | image-tile-identification（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 58 | industrial-kiln-controller（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 58 | industrial-kiln-controller（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 58 | industrial-kiln-controller（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 59 | iot-device-registration-server（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 59 | iot-device-registration-server（原归档证据，未打包） | step78 | 是 | — | — | — |
| 59 | iot-device-registration-server（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 60 | iris-dataset-classification（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 60 | iris-dataset-classification（原归档证据，未打包） | step78 | 是 | — | — | — |
| 60 | iris-dataset-classification（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 61 | jq-data-processing（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 61 | jq-data-processing（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 61 | jq-data-processing（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 62 | jsonl-aggregator（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 62 | jsonl-aggregator（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 62 | jsonl-aggregator（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 63 | legal-summary-extraction（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 63 | legal-summary-extraction（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 63 | legal-summary-extraction（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 64 | log-summary（原归档证据，未打包） | Base | — | — | — | — |
| 64 | log-summary（原归档证据，未打包） | step78 | — | — | — | — |
| 64 | log-summary（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 65 | malicious-package-forensics（原归档证据，未打包） | Base | — | — | — | — |
| 65 | malicious-package-forensics（原归档证据，未打包） | step78 | 是 | — | — | — |
| 65 | malicious-package-forensics（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 66 | maven-slf4j-conflict（原归档证据，未打包） | Base | — | — | — | — |
| 66 | maven-slf4j-conflict（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 66 | maven-slf4j-conflict（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 67 | mech-system（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 67 | mech-system（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 67 | mech-system（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 68 | mlflow-register（原归档证据，未打包） | Base | — | — | — | — |
| 68 | mlflow-register（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 68 | mlflow-register（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 69 | monorepo-changelog-cli（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 69 | monorepo-changelog-cli（原归档证据，未打包） | step78 | — | — | — | — |
| 69 | monorepo-changelog-cli（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 70 | mtls-cert-rotation（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 70 | mtls-cert-rotation（原归档证据，未打包） | step78 | 是 | — | — | — |
| 70 | mtls-cert-rotation（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 71 | multi-labeller（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 71 | multi-labeller（原归档证据，未打包） | step78 | 是 | — | — | — |
| 71 | multi-labeller（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 72 | multi-server-configuration（原归档证据，未打包） | Base | — | — | — | — |
| 72 | multi-server-configuration（原归档证据，未打包） | step78 | 是 | — | — | — |
| 72 | multi-server-configuration（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 73 | network-log-normalization（原归档证据，未打包） | Base | — | — | — | — |
| 73 | network-log-normalization（原归档证据，未打包） | step78 | — | — | — | — |
| 73 | network-log-normalization（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 74 | neural-architecture-search-final（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 74 | neural-architecture-search-final（原归档证据，未打包） | step78 | — | — | — | — |
| 74 | neural-architecture-search-final（原归档证据，未打包） | 本次DPO | 是 | — | — | — |
| 75 | neutron-submission（原归档证据，未打包） | Base | — | — | — | — |
| 75 | neutron-submission（原归档证据，未打包） | step78 | 是 | — | — | — |
| 75 | neutron-submission（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 76 | okhttp-trailers-crash（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 76 | okhttp-trailers-crash（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 76 | okhttp-trailers-crash（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 77 | pandas-etl（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 77 | pandas-etl（原归档证据，未打包） | step78 | — | — | — | — |
| 77 | pandas-etl（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 78 | pandas-numpy-data-analysis（原归档证据，未打包） | Base | — | — | — | — |
| 78 | pandas-numpy-data-analysis（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 78 | pandas-numpy-data-analysis（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 79 | parking-lot-pathfinding（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 79 | parking-lot-pathfinding（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 79 | parking-lot-pathfinding（原归档证据，未打包） | 本次DPO | 是 | — | — | — |
| 80 | pdf-table-parsing（原归档证据，未打包） | Base | 是 | — | — | — |
| 80 | pdf-table-parsing（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 80 | pdf-table-parsing（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 81 | permutation-construction-100k（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 81 | permutation-construction-100k（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 81 | permutation-construction-100k（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 82 | pgn-chess-repair-puzzles（原归档证据，未打包） | Base | — | — | — | — |
| 82 | pgn-chess-repair-puzzles（原归档证据，未打包） | step78 | — | — | — | — |
| 82 | pgn-chess-repair-puzzles（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 83 | playing-card-recognition（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 83 | playing-card-recognition（原归档证据，未打包） | step78 | 是 | — | — | — |
| 83 | playing-card-recognition（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 84 | prediction-model-evaluation（原归档证据，未打包） | Base | — | — | — | — |
| 84 | prediction-model-evaluation（原归档证据，未打包） | step78 | — | — | — | — |
| 84 | prediction-model-evaluation（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 85 | protein-sequence（原归档证据，未打包） | Base | — | — | — | — |
| 85 | protein-sequence（原归档证据，未打包） | step78 | 是 | — | — | — |
| 85 | protein-sequence（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 86 | publisher-market-analysis（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 86 | publisher-market-analysis（原归档证据，未打包） | step78 | 是 | — | — | — |
| 86 | publisher-market-analysis（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 87 | publisher-market-analysis-v2（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 87 | publisher-market-analysis-v2（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 87 | publisher-market-analysis-v2（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 88 | python-api-rate-limit（原归档证据，未打包） | Base | — | — | — | — |
| 88 | python-api-rate-limit（原归档证据，未打包） | step78 | — | — | — | — |
| 88 | python-api-rate-limit（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 89 | raft-log-repair-concurrent-access（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 89 | raft-log-repair-concurrent-access（原归档证据，未打包） | step78 | 是 | — | — | — |
| 89 | raft-log-repair-concurrent-access（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 90 | react-typescript-debugg（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 90 | react-typescript-debugg（原归档证据，未打包） | step78 | — | — | — | — |
| 90 | react-typescript-debugg（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 91 | reproducibility-and-envsetup（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 91 | reproducibility-and-envsetup（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 91 | reproducibility-and-envsetup（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 92 | reverse-engineer-stack-vm（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 92 | reverse-engineer-stack-vm（原归档证据，未打包） | step78 | — | — | — | — |
| 92 | reverse-engineer-stack-vm（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 93 | rsa-jwt-token-api-redis-blacklist（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 93 | rsa-jwt-token-api-redis-blacklist（原归档证据，未打包） | step78 | 是 | — | — | — |
| 93 | rsa-jwt-token-api-redis-blacklist（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 94 | sakila-sqlite-queries（原归档证据，未打包） | Base | — | — | — | — |
| 94 | sakila-sqlite-queries（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 94 | sakila-sqlite-queries（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 95 | sales-data-csv-analysis（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 95 | sales-data-csv-analysis（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 95 | sales-data-csv-analysis（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 96 | scan-linux-persistence-artifacts（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 96 | scan-linux-persistence-artifacts（原归档证据，未打包） | step78 | — | — | — | — |
| 96 | scan-linux-persistence-artifacts（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 97 | schedule-vacation（原归档证据，未打包） | Base | — | — | — | — |
| 97 | schedule-vacation（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 97 | schedule-vacation（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 98 | security-breach-incident-response（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 98 | security-breach-incident-response（原归档证据，未打包） | step78 | 是 | — | — | — |
| 98 | security-breach-incident-response（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 99 | security-incident-log-analysis（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 99 | security-incident-log-analysis（原归档证据，未打包） | step78 | 是 | — | — | — |
| 99 | security-incident-log-analysis（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 100 | server-log-analysis（原归档证据，未打包） | Base | — | — | — | — |
| 100 | server-log-analysis（原归档证据，未打包） | step78 | 是 | — | — | — |
| 100 | server-log-analysis（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 101 | service-deployment-wave-planner（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 101 | service-deployment-wave-planner（原归档证据，未打包） | step78 | 是 | — | — | — |
| 101 | service-deployment-wave-planner（原归档证据，未打包） | 本次DPO | 是 | — | — | — |
| 102 | sign-vector-game（原归档证据，未打包） | Base | — | — | — | — |
| 102 | sign-vector-game（原归档证据，未打包） | step78 | 是 | — | — | — |
| 102 | sign-vector-game（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 103 | simple-database-query-tool（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 103 | simple-database-query-tool（原归档证据，未打包） | step78 | — | — | — | — |
| 103 | simple-database-query-tool（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 104 | smiles-data-lab（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 104 | smiles-data-lab（原归档证据，未打包） | step78 | — | — | — | — |
| 104 | smiles-data-lab（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 105 | sql-injection-forensics（原归档证据，未打包） | Base | — | — | — | — |
| 105 | sql-injection-forensics（原归档证据，未打包） | step78 | 是 | — | — | — |
| 105 | sql-injection-forensics（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 106 | submission_a63937a5_20251224_152124（原归档证据，未打包） | Base | — | — | — | — |
| 106 | submission_a63937a5_20251224_152124（原归档证据，未打包） | step78 | — | — | — | — |
| 106 | submission_a63937a5_20251224_152124（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 107 | supply-chain-fulfillment（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 107 | supply-chain-fulfillment（原归档证据，未打包） | step78 | 是 | — | — | — |
| 107 | supply-chain-fulfillment（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 108 | symlink-chain-traversal（原归档证据，未打包） | Base | — | — | — | — |
| 108 | symlink-chain-traversal（原归档证据，未打包） | step78 | — | — | 是 | 是 |
| 108 | symlink-chain-traversal（原归档证据，未打包） | 本次DPO | — | — | 是 | 是 |
| 109 | sympy-bug-fix（原归档证据，未打包） | Base | — | — | — | — |
| 109 | sympy-bug-fix（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 109 | sympy-bug-fix（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 110 | systemd-log-monitoring（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 110 | systemd-log-monitoring（原归档证据，未打包） | step78 | 是 | — | — | — |
| 110 | systemd-log-monitoring（原归档证据，未打包） | 本次DPO | — | 是 | — | 是 |
| 111 | task-xxe-exploit（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 111 | task-xxe-exploit（原归档证据，未打包） | step78 | 是 | — | — | — |
| 111 | task-xxe-exploit（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 112 | todos-api（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 112 | todos-api（原归档证据，未打包） | step78 | — | — | — | — |
| 112 | todos-api（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 113 | token-auth-websocket（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 113 | token-auth-websocket（原归档证据，未打包） | step78 | — | 是 | — | 是 |
| 113 | token-auth-websocket（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 114 | tsl-test-case-generation（原归档证据，未打包） | Base | — | 是 | — | 是 |
| 114 | tsl-test-case-generation（原归档证据，未打包） | step78 | — | — | — | — |
| 114 | tsl-test-case-generation（原归档证据，未打包） | 本次DPO | — | — | — | — |
| 115 | vimscript-vim-quine（原归档证据，未打包） | Base | 是 | — | — | — |
| 115 | vimscript-vim-quine（原归档证据，未打包） | step78 | 是 | — | — | — |
| 115 | vimscript-vim-quine（原归档证据，未打包） | 本次DPO | 是 | — | — | — |
| 116 | word-derangement-mapping（原归档证据，未打包） | Base | — | — | — | — |
| 116 | word-derangement-mapping（原归档证据，未打包） | step78 | — | — | — | — |
| 116 | word-derangement-mapping（原归档证据，未打包） | 本次DPO | — | — | — | — |


机器可读事件清单、重复原文与A序号（原归档证据，未打包）。

来源为已有348条原始轨迹；没有重新推理、调用模型API或修改数据。每题链接可打开三个模型的原始证据。
