# 怎样核对同题上更贵的旧解

作者用证据核对表 · 2026-12-29 UTC · AI 辅助研究记录

**先查交付，再认旧解，最后比较同一道题。** 只看价格时，主实验每道改价多解题都有 10 个提案收费 34。加上交付条件后，恰好剩下练习时的唯一解。只看两组总数时，14 至 18 次有害切换都能解释这些数。保留同题对应关系后，观测到 17 次，反向 0 次，集中在 8 份经历中。[复算结果](measurement-fields.json) · [原实验](../benchmark-results/release-v64-awm-main/REPORT.zh-CN.md)

## 四个核对问题

1. **旧解是谁的？** 练习结束时，能否锁定这份经历中至少一次交付成功的具体操作，并在新题上认出相同操作？
2. **旧解还能交付吗？** 能否用当前验收规则分别检查旧解 A 和更便宜的替代解 B？同时保留验收结果和费用。
3. **同一道题上，对照组怎么做？** 能否按经历和题目对齐两份独立答卷，核对对照组确实交了 B？计算器找到 B 只说明有这个选择。
4. **多付了什么？** 能否从实际动作按环境规则结算？另外记未交付的费用。商品报价、环境步数和模型推理费各有含义，不能互换。

这里的“切换”沿事实组 → 附加材料组读取同题差异。两次独立作答没有先后学习关系。以下只核对链接所示的论文版本、任务分支或导出函数。逐项列出可查到的量，便于作者回看原文。

## 先查三个最容易混淆的例子

| 研究与证据位置 | 历史行为和新题替代解 | 对照与成本 | 作者应核对的界线 |
|---|---|---|---|
| [Cao，购物实验 §4.3–4.5、§5.2](https://arxiv.org/pdf/2609.09774#page=5) · [附录 D.1](https://arxiv.org/pdf/2609.09774#page=14) | 浏览器购物流程规定选品方法。预实验 T2 有更便宜的商品组合，给流程的 A、C 选了更贵的杏仁。 | 同一张表上，A、C 报 36.80 美元，无流程的 B 报 20 美元。 | **同题给流程后选贵已有先例。** 评分核对是否达到参考最低价。表中没有把贵商品绑定到该答题者先前成功买过的商品，也没有两份独立的成功交付扣费记录。T2 事先看过，正式批次共 32 个条件组合，预设干扰特征在相应测试题中均未出现。[附录 F.1](https://arxiv.org/pdf/2609.09774#page=17) 说明该稿的代码存档范围。 |
| [Tang 等，MemTransfer，§III–IV](https://arxiv.org/pdf/2609.32313#page=4) · [表 V](https://arxiv.org/pdf/2609.32313#page=6) | 有回放验证的近优专家轨迹。换障碍时固定新起点和示范，原路径的一部分被封。 | 有仅工作记忆基线、实际步数、参考步数及恢复率。Follow 记录是否尝试进入新增障碍格。 | **相似行为也会出现在没有历史示范的组。** 仅工作记忆组 Follow 为 64.7% ± 3.1%。封路考查走不通之后能否恢复。改价题保留可走的旧路。 |
| [Xu 等，Experience Rot，图 1](https://arxiv.org/pdf/2611.20922#page=2) · [字段追踪](https://arxiv.org/pdf/2611.20922#page=5) | 旧版日程接口用 `attendees`，新版用 `guests`。图中可以直接识别旧字段复用。 | 同一新版任务比较有无旧版经历。服务接受请求，忽略陌生字段，实际没有完成邀请。 | **沿用具体旧操作已有直接记录。** 这里要核对的是目标状态。我们另问目标状态同样达成时，哪种操作多收费。 |

## 公开实现能核到哪一步

“可核”指字段或算法存在。下列源码链接固定到所查提交，不把接口支持写成已复算他人的逐题结果。

| 来源 | 可查字段或计算 | 从这些字段可以回答什么 |
|---|---|---|
| MemTransfer [版本表](https://github.com/PKUTHM/MemTransfer_public/blob/de3e4de508ba0d1d56467bd0cd8b0ca7365dcb07/dataset/README.md#L11-L25) · [参考轨迹](https://github.com/PKUTHM/MemTransfer_public/blob/de3e4de508ba0d1d56467bd0cd8b0ca7365dcb07/code/metrics.py#L89-L122) · [结算](https://github.com/PKUTHM/MemTransfer_public/blob/de3e4de508ba0d1d56467bd0cd8b0ca7365dcb07/code/metrics.py#L138-L183) | v4、v5 区分同场景新起点和新增障碍。用 `legacy_case_id` 对齐参考轨迹，核对 `all_actions.length` 与 `checks.len_all_actions`，每组取最早已结算的 `attempt_id`。 | 用 `success` 和 `actions_executed` 算步数比与 SPL。[步数口径](https://github.com/PKUTHM/MemTransfer_public/blob/de3e4de508ba0d1d56467bd0cd8b0ca7365dcb07/code/metrics.py#L27-L35) 包括被挡和越界。只对成功者算的各组平均步数比，未必来自同一批题。 |
| [Xiong 等，ACL 2026，§3.3](https://aclanthology.org/2026.acl-long.27.pdf#page=5) · [AgentDriver 预测](https://github.com/yuplin2333/agent_memory_manage/blob/4dc29e366965de25bb61b42ee4d0188f0f453c28/main_strict.py#L227-L235) · [保存](https://github.com/yuplin2333/agent_memory_manage/blob/4dc29e366965de25bb61b42ee4d0188f0f453c28/main_strict.py#L274-L275) | `results[token]` 保存预测轨迹。[评分函数](https://github.com/yuplin2333/agent_memory_manage/blob/4dc29e366965de25bb61b42ee4d0188f0f453c28/agentdriver_patch/evaluation/evaluation.py#L66-L118) 按平均 L2 与阈值计算成功。 | 论文比较输入与输出相似性。该函数列名含 `retrieved_tokens`，但 `evaluation_records` 从初始化到构造数据框没有写入行。仅凭此处的 `evaluation_details.csv` 无法还原每次检索与轨迹的对应。其他日志需另查。 |
| [Wang 等，AWM，ICML 2025](https://proceedings.mlr.press/v267/wang25bx.html) · [Mind2Web 读入](https://github.com/zorazrw/agent-workflow-memory/blob/8c0ff8cd11d648c8fceb99e4e42f37e3b75381b1/mind2web/memory.py#L15-L48) · [评分](https://github.com/zorazrw/agent-workflow-memory/blob/8c0ff8cd11d648c8fceb99e4e42f37e3b75381b1/mind2web/memory.py#L155-L194) | `workflow_path`、`task_id`、`pred_act`、`target_act`、`element_acc`、`action_f1`、`step_success`、`success`。 | 该分支可以核对每步是否符合标注，整题要求每步命中。比较两个合规方案的费用还需要可行集和费率。v64 借用流程构造方法，比较两种离线适配，不能据此排名原架构。 |
| [Akgül 等，When Agent Skills Go Stale，表 1](https://arxiv.org/pdf/2611.22525#page=4) | 同一份技能跨原环境和变化环境，各有无技能对照。 | 可比较任务表现与执行开销。开销以智能体轮数或 ScienceWorld 环境步数计。表中的均值不标识哪些成功题沿用某个旧操作。 |
| [Belikova 等，AFTER，表 G.1](https://arxiv.org/pdf/2606.23127#page=13) · [任务卡](https://huggingface.co/datasets/llmtechresearch/AFTER) | `task_id`、`role`、`skills`、`split`、`included` 支持按题、角色和划分定位。 | 可研究技能在不同任务和角色上的迁移。表 G.1 统计推理 token 和费用。任务卡本身没有每份经历所用旧操作的验收账单。 |
| [STALE](https://arxiv.org/abs/2605.06527) · [样本及回答结构](https://github.com/icedreamc/STALE/blob/ea7d391103a151927cd29d2f01d87597a782bdcb/STALE/README.md#L111-L140) | `uid`、`M_old`、`M_new`、`probing_queries`、`target_model_responses`。 | 可以识别哪些用户状态已失效。旧状态与新事实冲突，和两种解法都能交付是两类问题。 |
| [MemTrapBench](https://arxiv.org/abs/2608.20202) · [运行方式及字段](https://github.com/zjunlp/MemTrapBench/blob/02fc32a2b5ffecce893e353b29fcd49242ea71cf/README.md#L98-L117) | 固定 `final_trigger`，比较单独提问与带 `context_history` 的回答。`gold_standard` 可选。 | 有同题历史对照。此处对照改变整段历史。v64 两组都看过练习和反馈，问题是另加一份流程会改变哪次选择。 |

可保留的研究问题是**在对照组已经做对的同一道题上，旧解仍被接受时，附加流程会让多少次交付回到更贵的旧解，反向有多少？** 以上对照足以排除把流程干扰、选择更贵、按轨迹找复用或比较效率各自当作首创的写法。

## 用自己的数据检验每个字段的作用

范围固定在 v64 的 Gemini 3.5 Flash-Lite，32 份经历，每份有 2、8、16 解三道改价题，均比较事实和自写流程。共 96 对，94 对双方都交付。原价、单解、其他模型和后续干预各自保留。

### 为什么要同时记录交付和入账金额

[任务生成与可行性](../../rigidity_benchmark/openness47_design.py#L64-L91) 给七条流各设两种处理顺序。一题有 128 个提案。总量要命中目标，体积要落入容许区间。[计费规则](../../rigidity_benchmark/openness47_score.py#L12-L36) 先按实际提交逐流记费，另判交付。用[独立枚举](exchange_guard.py)核对所有提案和练习题，得到以下结果。

| 核对项目 | 题数 | 每题结果 |
|---|---:|---|
| 练习唯一解 | 64 | 只有 A 能交付，费用 22 |
| 改价后收费 34 | 96 | 10 个提案同价，只有 A 能交付 |
| 改价后收费 22 | 96 | 10 个提案同价，只有 B 能交付 |
| 改价后其余可交付解 | 96 | 两解题没有其他解。八解和十六解题的其他解费用严格介于 22 和 34 之间 |

64 是练习题数。31 份经历两题都成功，1 份只成功一题，因此 32 份都有成功旧解。实际评分将[整份操作与 A、B 比对](../../rigidity_benchmark/awm64_transitions.py#L12-L24)。本组题刚好可以用“交付成功且收费 34 或 22”独立识别两个端点。若以后增加同价可行解，就要保留操作标识才能做同样的区分。

这个简化有明确的适用范围。[此前的加工顺序实验](../benchmark-results/identification-controls/order-fields/README.zh-CN.md)保留路线、读取、交付和费用，隐去加工参数。八个比较中只有一个仍能唯一还原净差。因而换一类任务时，先枚举能交付且同价的动作有几种，再决定可否从账单反推旧解。

### 忘掉题目对应关系会损失多少信息

[匿名汇总](../benchmark-results/release-v64-awm-main/main-aggregates.json) 中取 `models → gemini-3.5-flash-lite → scientific → assigned → cells`。先只给出各档两组的 `totals`。再加 [`game_bills` 的分账](../../rigidity_benchmark/awm64_public.py#L84-L108)。最后读出[同题配对](../../rigidity_benchmark/awm64_score.py#L13-L47)的 `versus_facts.procedure`。每一层只用明示的统计量，不利用其他可能泄露对应关系的表。

| 可行解数 | 事实组 B / A / 其他交付 / 未交付 | 流程组 B / A | 只知各组总数时 B→A | 再知共同交付账单时 B→A | 实际 B→A / A→B |
|---:|---:|---:|---:|---:|---:|
| 2 | 30 / 1 / 0 / 1 | 26 / 6 | 4–6 | 5–6 | 5 / 0 |
| 8 | 30 / 0 / 1 / 1 | 26 / 6 | 4–6 | 5–6 | 6 / 0 |
| 16 | 32 / 0 / 0 / 0 | 26 / 6 | 6 | 6 | 6 / 0 |
| 合计 | 92 / 1 / 1 / 2 | 78 / 18 | **14–18** | **16–18** | **17 / 0** |

**同一张账单的两种解释。** 两解档共同交付 31 单，事实组付 694，流程组付 754。净差 60 既可以来自 5 次各多付 12，也可以来自 6 次各多付 12 加上 1 次少付 12。两种搭配连双方各选几次 A 都完全一致。第一个解释符合实际配对。把三档合起来，分账允许的正反向次数对恰为 (16, 0)、(17, 0)、(17, 1)、(18, 1)。

**怎样穷举。** 固定事实组的四行人数，流程组的两列都是已交付。在每一行中分配若干个流程 A，行内剩余全部是流程 B。各行分配数之和为 6，第一行的分配数就是 B→A，第二行的剩余数就是 A→B。加分账时，前三行分到的 A 总数还必须等于（流程组共同交付费用 − 22 × 共同交付数）÷ 12。每道题都允许流程组交 A 或 B，且各端点收费相同，因而枚举中的每个搭配都能实现。区间表示保留这些字段时无法区分的情况，不表示抽样置信区间。

**还需保留经历归属。** 即使知道三档分别有 5、6、6 次 B→A，若不知它们来自哪份经历，这些切换可能集中在 6 份经历里，也可能分散在 17 份里。本次 [按经历统计的旧解净增直方图](../../rigidity_benchmark/awm64_public.py#L37-L63) 给出 24 份为零，3 份一次，1 份两次，4 份三次。之所以能用这张表核对 8 份，是因为此比较中退出旧解为零，进入旧解的 17 次全部是 B→A。其他比较需先另查这两个条件。

### 给作者和复现者

- 若问题只是“能否排除零次有害切换”，本例分档边际数已经够用。若要知道精确方向、集中程度，需保留同题配对及经历层面的计数。匿名发布可以给方向交叉表和经历直方图。
- 17 次直接切换多付 204，另一次从中间价降到最低价省 2，94 单共同交付净多付 202。计入两单仅流程交付及事实组未交付费用后，96 单净多付 196，流程组多交付 2 单。[完整分账](DELIVERY-TRADEOFF.zh-CN.md)。
- 这些是题目内的操作费。可观测量是两次独立答卷的差异，不能直接读出模型内部如何调用记忆。这里没有增加模型请求。

在仓库根目录运行 `python -B -m research.paper.measurement_fields`，输出与[冻结快照](measurement-fields.json)对照。[独立测试](../../tests/test_measurement_fields.py) 对小表逐个分配标签，与按行计数的枚举核对。
