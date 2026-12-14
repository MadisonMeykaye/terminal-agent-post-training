# 05-preference-data

## 5  为什么定SFT＋DPO，偏好数据如何构造

### 5.1 从真实rollout纠错到合成负例

最初考虑抽1,000—1,200道Endless，用step78真实推理收集超限失控，保留现场前缀，再由teacher接手生成正确续写。这能得到针对性对照，但每题需要构建、推理、恢复现场和验证正例，成本高。也查过公开成功/失败轨迹和同题配对。最终选择复用公开轨迹作为正例、按真实失控形态注入负例，减少teacher重新解题与工具回放。

候选池先两轮各抽2,000条NVIDIA，形成995＋973＝1,968条候选（easy1,711、medium257）。第二轮排除918、待复核109，验证集隔离命中35；结束问题883，包括无有效提交688、末回复不可解析82、缺确认57、末命令无反馈56，原因可重叠。候选并非全部经官方任务测试认证；后续逐条正例质量审阅承担再次筛选。为扩量再抽250条，最终补80候选到2,048来源池。

### 5.2 正例审核和负例设计步骤

先审正例：伪造输入/依赖、危险删除、运行时破坏、大范围机械重复、重复空白、无效循环、明显错误完成声明、基础设施失败等有实证的问题排除；保留合理探索、非零退出后恢复、任务要求模拟。正例保持原始轨迹，不新增teacher“纠正成功”的假反馈。

负例构造十步：确定子类→选事件范围→选原样/变体/语义/混合形式→确定代码/注释/命令/推导等主体→提取最小循环单位→定义始终不变的错误核心→决定变体变化→确定单轮次数或跨轮跨度/连续性→确定JSON和工具执行终态→控制重复占比。内容来自当前任务自身的代码、计算与真实反馈，不用“我又回到起点”“我将不修复再跑”的统一套话。

真实模式指导试作：第一批20条留17对，14对在代码/命令字符串内复读、3对在分析；第二批17对由13条具体推导循环和4条跨轮错误修复组成，改掉随机拼接自我推翻模板。跨轮反馈是原始报错片段回放，不是重新运行的工具结果；该合成属性在lineage中保留。

### 5.3 子类、数量与长度控制

| 子类 | 原配额 | 最终接受 |
| --- | --- | --- |
| exact_code | 64 | 64 |
| exact_comment | 64 | 64 |
| exact_command | 64 | 64 |
| exact_digit_character | 64 | 64 |
| exact_analysis | 64 | 64 |
| exact_formula | 64 | 64 |
| variant_script_environment_id | 64 | 64 |
| variant_identifier | 64 | 64 |
| variant_growing_function_name | 64 | 62 |
| variant_growing_command_parameters | 64 | 64 |
| variant_local_code | 64 | 64 |
| variant_analysis_wording | 64 | 64 |
| semantic_math_constraints | 128 | 124 |
| semantic_algorithm_reversal | 128 | 127 |
| semantic_diagnosis_repair | 128 | 128 |
| semantic_verification_check | 128 | 128 |
| mixed_exact_variant | 128 | 128 |
| mixed_semantic_to_exact | 128 | 126 |
| mixed_intra_cross | 128 | 122 |
| mixed_alternating_phases | 128 | 125 |
| long_code_implementation | 64 | 63 |
| long_data_expansion | 64 | 62 |
| long_structured_cases_config | 64 | 64 |
| long_progressive_analysis | 64 | 61 |

总配额2,048，最终接受2,024；主批次模型记录为qwen3.8-flash，导入32对既有样本，其余API构造。主运行日志记录7,337次请求、按标价折合约146.30元；该数字含重试，不能除以2,024后当作单次成功调用价。预算限制、输出不完整、过严检测误判与本地修复曾影响吞吐；后期先本地救回再调用API，候选耗尽即停。

实际偏好计分token是loss mask为1、进入chosen/rejected log-prob比较的assistant token。正负计分数严格相等；完整上下文可以不同，不把工具反馈算进偏好计分长度。负例在同一事故位置失控，按正例监督预算裁切/补足；跨轮结构可以不同，但保留来源与构造记录。等长主要控制sum log-prob对计分长度的直接混杂，不意味着上下文、轮数、工具数量完全一致。

原计划曾增强正例：同现场短重复3次→纠正反馈→修改并完成，再补负例token。Qwen-max试作成本与质量不理想，最终用户决定取消正例重构，保持原样，只生成负例。正文采用最终实际数据，不把早期增强方案写进已执行训练。

### 5.4 为什么不是纯DPO

此前DPO观察到rejected隐式reward持续降低，chosen不升或也降低。DPO优化正负相对reference的差距，降低负例同样能改善偏好目标，不保证正例绝对概率提高。step78尚未完成一轮基础SFT，希望同时继续强化成功轨迹，于是采用DPO＋chosen SFT：前者抑制失控分支，后者对正例提供直接负对数似然。不是断言纯DPO一定无效，而是损失目标更贴合当前双重需求。

联合目标L=L_DPO＋0.2L_SFT，beta0.1。1:1曾讨论，最后降低SFT系数到0.2，保留偏好修复为主要目标。系数是结合目标与TRL已有组合损失能力选择的工程起点，未做系数网格搜索；不能以两个loss数值大小直接推断两者梯度贡献。全参保持用户要求与基础能力继续更新需求，未做LoRA/全参效果消融。

证据：跨chat构造讨论；dpo-positive候选清单；flash manifest/final-summary；skill-used.md；TRL联合loss配置与mixed-loss-cpu.json。
