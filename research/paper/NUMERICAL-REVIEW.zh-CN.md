# 汇总数据复算包

2026 年 12 月 26 日。内部方法说明。AI 辅助编写了程序和测试，作者仍需独立核查。没有制作论文正文、摘要或实验图。

只需 Python 3.11 或更新版本的标准库。复算不会请求模型、读取凭据或写入原实验目录。

## 选哪些文件

[指标表](../benchmark-results/identification-controls/opposed-workflows/endpoints.csv)的 14 行来自 13 轮研究。第 35 轮有主、次两行。各行的比较单位、方向和权重各有定义，不能合成总分。

| 目标 | 最少输入 | 可复算的行 |
| --- | --- | --- |
| 先核对主表 | 基础包或扩展包，任选一个 | 9 行，含第 2 轮描述值和第 45 轮中断结果 |
| 再核对换边与纠错 | 上一行加[换边包](../benchmark-results/identification-controls/stale-sides/README.zh-CN.md) | 再加第 34、35、36 轮的 4 行 |
| 离线核对全表 | 上一行加[第 10 轮计数程序](feedback_counts.py) | 14 行，无需公开汇总 |
| 单独检查费用改动的范围 | [费用包](../benchmark-results/identification-controls/ledger-edits/README.zh-CN.md) | 只检查价格和路线条件，不增加指标 |

从可信的独立副本取得 [review_files.py](review_files.py)。它先核对所有输入的长度和 SHA-256，再从内存读数，不解压或执行包内代码。扩展包和基础包有 34 个文件逐字节相同，说明与清单分别维护。两个包一起给也只计一份。第 10 轮汇总在四个包之外，完整仓库与原始汇总均需单独评估身份暴露风险，勿直接附入盲审材料。

## 只带四个文件复算全表

在空目录放两份核对过的程序和两个原包。程序分别为 [review_files.py](review_files.py) 和 [feedback_counts.py](feedback_counts.py)。用基础包和换边包时，逐条执行

```sh
python -I -B review_files.py --basic numerical-review.zip --side side-review.zip
python -I -B feedback_counts.py
```

第一条输出 13 行，第二条只输出第 10 轮的指标行和分母说明。合计 14 行。若改用扩展包，第一条的 `--basic numerical-review.zip` 改成 `--tariff numerical-tariff-review.zip`。不要同时加入 `--feedback`，否则第 10 轮会重复。无需下载仓库或打开第五个文件。

执行前审阅两份程序，向独立可信来源核对以下原始字节。传输时保持 LF 换行。第一份程序在读取表格前核对 ZIP，两个程序都不执行压缩包内的代码。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| review_files.py | 7936 | `e1ceeb36e3057e9b8e0b01fd3a316a00861bee02dec64b6596b6cd147024bdd7` |
| feedback_counts.py | 3218 | `6db337f4a17b2429288d5218ee64c448b05fe4d378028960be72adfd20ea8bed` |

第二份程序内只有复算需要的计数。环境稳定时 64 次分配中没有合格机会，效应无定义。变化时 64 次分配中有 28 对满足真实拒绝条件，涉及 16 份旧经验。指标看拒绝后第一个实际操作是否又走旧流程，即使随后纠正并交付也记为重复。没有实际操作按原方案计 0，不能把它解释成主动纠正。

28 对中 27 对在这个指标上相同。唯一的差异来自一份有两次合格机会的旧经验，只有给出旧流程的一方重复了旧操作。程序只保存按合格次数分组的正负差异总数，不列经验编号或分配表。由于经验等权，此差异的贡献为 (1/2) ÷ 16 = 1/32。直接按配对平均为 1/28。固定合格条件，独立翻转每对差异的符号，两个可能结果的绝对值都等于观测值，双侧 p = 2/2 = 1。这个结果无法证明两种条件等效。

四文件方案能复算计数对应的统计量。复核者无法凭它检查每次拒绝、原始分配或模型实际收到的内容。作者须另查来源与访问权限。文件名、代码、数值和摘要仍可能被检索到，传输摘要也无法认证来源。盲审前需由作者审查分享渠道、文件元数据和可识别信息。不要把本说明页、公开仓库链接或原始汇总一起转发。

## 作者从原始汇总交叉检查

在仓库根目录按后文方法生成基础包或扩展包。另两个包可用以下命令写到新路径。已有相同版本时直接使用。

```sh
python -B -m research.paper.side_bundle --out side-review.zip
python -B -m research.paper.ledger_bundle --out ledger-review.zip
```

以下作者用命令分别复算 13 行和 14 行。第二条直接读取[第 10 轮公开汇总](../benchmark-results/release-v10-repair/analysis/summary.json)，可与独立计数程序核对。同时检查费用包版本，可以省略 `--ledger` 及其路径。

```sh
python -I -B research/paper/review_files.py --basic numerical-review.zip --side side-review.zip
python -I -B research/paper/review_files.py --tariff numerical-tariff-review.zip --side side-review.zip --ledger ledger-review.zip --feedback research/benchmark-results/release-v10-repair/analysis/summary.json
```

随后将每个核对过的 ZIP 解压至各自的空目录，审阅代码后分别执行 `python -I -B verify.py`。四个包的受检表格被修改或移除时都会报错。换边包和费用包的内部检查会放过额外文件，故须先核对整包。换边包有 8 项测试，费用包检查三张表的算术。费用包传给跨包程序时只查整包字节。

## 为什么有些行能从汇总还原

- 第 36 轮中，两侧都交付且答案不同的每对至少有一个错误。恰有 2 对分歧和 2 个同方向的单侧错误，其他错误为零。故每对分歧各消耗一个错误。仅 1 对的无笔记对照成功，按原规则计入方向，得到 −1/64。第 34 轮为 0。若错误数超出分歧数、方向混杂或有双侧错误，程序会拒绝据此推断。
- 第 35 轮按 `records.csv` 的原始位置计算，主项 13/32，次项 5/32，双侧概率各为 1/4096 和 1/16。分歧场景不单独作分母。
- 第 10 轮的[来源校验](../../tests/test_feedback_counts.py)先核对公开汇总的文件摘要，再检查各经验净差的绝对值之和是否等于非零配对数。若同一份经验内存在正负抵消，程序会拒绝从净差推断权重。每个非零配对的整数权重为 12 除以该份经验的合格次数，最后除以 12 和合格经验总数。

独立读数用于交叉检查[仓库复算](claim_review.py)。原始输入是否相同、答案怎样形成以及执行次序仍要对照留存记录。复算通过无法证明模型内部如何使用记忆。

## 给复核者

把 `numerical-review.zip` 解压到空目录。先检查 `HOWTO.txt`、`verify.py` 和待运行文件。在该目录执行

```sh
python -I -B verify.py
```

这会检查清单、复算结果并运行包内测试。基础版有 36 个文件，26 项测试。缺失文件、额外文件或内容变化都会让检查停止。清单只核对包内一致性。另行保存整个 ZIP 的摘要用于传输核对。

| 复核问题 | 从哪里读 | 检查方法 |
| --- | --- | --- |
| 旧经验是否改变了交付结果 | [交付表](../benchmark-results/identification-controls/evidence-units/delivery.csv) | 用两边都成功、仅一边成功、两边都失败四格还原净变化。过期分支共享参照。 |
| 历史复用会怎样影响解释 | [证据单位](../benchmark-results/identification-controls/evidence-units/README.zh-CN.md) | 按场景净差枚举符号分配。按旧经验与目标的边际次数计算重合上下界。再对照删组范围。 |
| 缺失决策的影响有多大 | [未完成配对](author-data/partial.csv) | 分宽度计算缺少两边的配对可能产生的差异，再从合并的选择表独立枚举。原定 18 对，观察到 16 对，旧解净计数范围 +4 至 +8。 |
| 交付相同是否有代价差异 | [账单对照](../benchmark-results/release-v46-history-exchange/comparisons.csv) | 从八个汇总单元重建动作、计价、配对和检验结果。区分昂贵历史对便宜历史、昂贵历史对空白两行。 |
| 开放度和价格方向是否分开 | [分档分析](../benchmark-results/identification-controls/price-ladders/README.zh-CN.md) | 核对共同样本、可用样本和宽度转换。将改价与原价条件分层列出。 |

跨表核对仍保留未按预期变化的结果。第 44 轮改价后多解的 18 对里 8 次贵解，多付 96。第 45 轮已观察的 16 对中有 6 次贵解，另 1 次选中间价，故多付 **78**。若两个缺失配对都交付，总价差可在 +54 到 +102 之间。第 46 轮 36 组三方比较中多付 **84**，7 次贵解都在原价层，改价层 0 次。这三组不能加成一个效应。计价单位属于任务内部。假设设计的敏感性表不含新模型行为。

## 给构建者

从干净的仓库根目录执行

```sh
python -B -m research.paper.unit_sources
python -B -m research.paper.aggregate_review
python -B -m research.paper.numerical_bundle --out numerical-review.zip
```

[第一步](unit_sources.py)从仓库原有公开计划、作答分类和汇总重新核查来源。它只在仓库中运行。[第二步](aggregate_review.py)完全从汇总表复算，可在包内运行。[第三步](numerical_bundle.py)只读列明的程序、合成测试和匿名统计表，替换三个发布目录名，固定换行和 ZIP 元数据。默认仅计算摘要，指定新文件才保存，已有文件不会被覆盖。[打包测试](../../tests/test_numerical_bundle.py)检查重复构建、空目录执行、额外文件和内容损坏。

基础版 130082 字节，SHA-256 为 `622f678c76edd4780eac36e38f78da899e63fa6a6e7a465b642f38c9926a8f06`。通过断网空目录复算。该摘要适用于这一版的清单和代码，后续构建有更改时应另存核验结果。

## 带配对检查的扩展包

运行下列命令另存扩展版，可保留原基础包。

```sh
python -B -m research.paper.numerical_bundle --tariffs --out numerical-tariff-review.zip
```

扩展版共 45 个文件，30 项独立运行的测试，179220 字节。SHA-256 为 `ddcbc2fc67947e2d53748a45815e9923cae2f3467122a4d35ef874226801d98a`。解压到新的空目录后使用相同的 `python -I -B verify.py` 命令。

- [边际信息能确定的范围](tariff_support.py)仅由先前三组的公开统计推导。试点既有总数允许 0、1 或 2 次同题反转。留出组原价下没有获益空间，这一点不需要私人连接即可核实。
- [带配对关系的五张表](../benchmark-results/identification-controls/tariff-roles/README.zh-CN.md)是额外的汇总输入。包内的[检查程序](tariff_checks.py)核对算术、相容性、缺失与共享参照。它不能从总数推断哪两次实际反转。
- 代码和汇总计数由 AI 辅助分析产生。复核者应对照[作者核对单](AUTHOR-CHECKLIST.zh-CN.md)判断是否可以使用。扩展包沿用基础版的排除规则，没有附带历史标识或逐题行动。

## 核对范围

包中没有逐条回答、流程原文、作者标识、调用日志、仓库地址、论文文本或图片。它能证明匿名计数和输出表在所给算法下一致。来源是否相同、每个动作怎样执行、私有历史如何分组仍须保管者对照原始记录核实。外部人员无法从此包单独验证这些事实。重复运行同一份数据也不能证明新旧模型间普遍存在同样的差异。

公开过的代码或数字仍可能被搜索匹配。提交前需由作者独立审查材料、匿名风险及披露要求。此包没有自动提交到任何会议系统。
