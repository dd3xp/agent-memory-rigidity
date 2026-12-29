# 论文进度与证据边界

[主线四问与离线复算](WORKFLOW-EVIDENCE.zh-CN.md) · [3.5 主实验](../benchmark-results/release-v64-awm-main/REPORT.zh-CN.md) · [新经历验证](../benchmark-results/release-v69-rollup-order/REPORT.zh-CN.md) · [省去流程的同题对照](PLACEMENT-CHOICE.zh-CN.md)

下方保留早期研究的索引和复算方法。

[13 项研究的结论、分母和反例](EVIDENCE-GUIDE.zh-CN.md) · [同一路径上的加工参数](../benchmark-results/identification-controls/opposed-workflows/README.zh-CN.md)

[作者核对单与数值表](AUTHOR-CHECKLIST.zh-CN.md) · [AI 生成的内部研究记录](manuscript.md) · [相关工作核对](related-work.md) · [文献库](references.bib) · [定价试点](../protocols/priced-rollup-v44.json) · [独立复现预登记](../protocols/price-replication-v45.json) · [解空间对照](../benchmark-results/identification-controls/rollup-tolerance/README.zh-CN.md)

## 主问题

给定同一个新任务，加入智能体自己写下的旧流程，会让它更频繁地交出某个可以提前预测的过期方案吗？我们把“丢分”和“重复旧解”分别计数。判断额外工作时，还需看当时能看到的信息以及当时仍能节省的成本。

## 现在可以交给读者核查的内容

| 证据 | 可以回答 | 仍需保留的限制 |
| --- | --- | --- |
| [真实读取成本](../benchmark-results/release-v2-commitment-cost-20261209/paired-outcomes.csv) | 先投入后检查是否更常见，何时改道仍然划算 | 从特定状态出发的后续决定不能代替自然发生率 |
| [两份旧经验指向不同错误](../benchmark-results/release-v28-competing/REPORT.zh-CN.md) | 交错时更像哪份旧经验 | 部分现象集中在一个目标 |
| [固定发布动作](../benchmark-results/release-v41-bound-release/REPORT.zh-CN.md) | 读文件和提交都由执行器完成时，旧方案是否仍出现 | 此时无法研究自愿读目录的成本 |
| [拆开新旧任务的顺序](../benchmark-results/release-v42-third-contract/REPORT.zh-CN.md) | 同分能否掩盖得失，错误能否归到旧方案 | 只有一组作者入选，解释尚不确定 |
| [隐藏轨迹中的处理顺序](../benchmark-results/identification-controls/order-fields/README.zh-CN.md) | 哪些结论在少记一个字段后仍可恢复 | 属于事后重建，不能合并为一个效应量 |
| [旧流程改价](../benchmark-results/release-v44-priced-rollup/REPORT.zh-CN.md) | 都完成且步数相同时，旧流程是否让人付出可避免的成本 | 六份历史重复使用，不能把三个宽度当独立复现 |
| [同题替换两份旧流程](../benchmark-results/release-v46-history-exchange/REPORT.zh-CN.md) | 交付和操作数相同，换一份旧经验会不会多花钱 | 7 次额外贵解都在报价未变时出现。涨价分层没有复现前两轮的差异。 |
| [同一份经验跨档匹配](../benchmark-results/identification-controls/price-ladders/README.zh-CN.md) | 分档总数能否说明有多少份经验出过问题 | 第 44 轮 8 次贵解集中于 3 份经验。第 45 轮从 3 解到 4 解时 3 份变贵、1 份变便宜。 |
| [固定容差，独立放开三种方案](../benchmark-results/identification-controls/menu-switches/README.zh-CN.md) | 能否只增加一种替代方案，同时保持原可行解和价格 | 离线枚举已通过。位置对照适用于两档，没有模型行为结果。 |
| [源历史和测试记录去重](../benchmark-results/identification-controls/evidence-units/README.zh-CN.md) | 交出同样多的旧成品，交付后果是否相同 | 共用 8 份旧流程的两轮各有 12/64 次交出旧成品。相对无流程净成功分别为 +4/64、−12/64。 |
| [同一份流程会既帮忙又拖累吗](../benchmark-results/identification-controls/validity-roles/README.zh-CN.md) | 在同一份历史上能否同时看到救回和明确的旧解损失 | 自行修复时 8 份中有 1 份。环境代为提交时，无流程组全对，没有救回机会。 |
| [同一份旧流程调价前后的表现](../benchmark-results/identification-controls/tariff-roles/README.zh-CN.md) | 先有利再受损的两次对照能否固定到同一道新题 | 试点有两例。留出组按经验合并可见 1 至 2 例，固定新题后始终为 0。原价多解的无流程组已最省。 |
| [旧流程从哪来、什么时候还能换路](../benchmark-results/identification-controls/acquisition-roles/README.zh-CN.md) | 模型看到了便宜路线吗，去掉旧流程就会改选吗 | 两次查过目录后都能各省 776 字节。相同输入复测换路一次，仅事实对照两次都没换。 |

## 独立复现到了哪一步

[本轮研究决定](../benchmark-results/identification-controls/replication-decision/README.zh-CN.md)为保留不完整记录，不追加同规模的改价实验。原设计检验是否更常选旧解，未对多付金额做同一检验。六份旧经验下，四组假设计算均未达到本次设定的支出条件。

[新样本报告](../benchmark-results/release-v45-price-replication/REPORT.zh-CN.md) · [分档图](../benchmark-results/release-v45-price-replication/replication.pdf)

六份新经验全部入选。批次达到预设发送上限，完成 175/192 次新决策。改价多解的 16 对有效观测都交付成功，给旧流程后选昂贵旧解 6 次，无历史 0 次。尚缺 2 对，无论结果怎么补，净差仍在 +4 到 +8 之间。检验是否达到原判据会受缺失项影响，保留为未完成研究。试点里唯一解条件下挽回交付的现象，在这次改价的 27 对完整观察里没有再出现。

## 记录粒度为什么重要

[遮掉单题价格的离线检验](../benchmark-results/identification-controls/price-visibility/README.zh-CN.md)给出一个反例。即使知道两组总价分别为 492 和 396，也能构造出一次昂贵旧解都没选的合法账单。给定每题的实际价格和成功状态，本题中 34 的价格唯一标记旧解。这说明保存哪些字段要看任务结构。

## 论文当前的证据

旧流程能带来两种方向相反的变化。一方面，它能减少交付失败。另一方面，一条有效的旧路线可能有更便宜的替代方案。在本次定价试验里，只看完成率会把后者全部漏掉。工作稿按任务分别报告交付差、旧解的来源和从当前状态可避免的成本，不跨任务相加。尚未找到普适的开放度阈值。

## 离线核对

按[复算说明](NUMERICAL-REVIEW.zh-CN.md)先核对文件。一个核心包加换边包可复算 13 行，再用[第 10 轮计数程序](feedback_counts.py)可独立核对余下 1 行。两份程序和两个原包即可复算全部 14 行，作者仍需查验来源和匿名性。另见[目录覆盖及统计限制](../benchmark-results/identification-controls/release-scope/README.zh-CN.md)。下方保留早期版本的复现步骤。

1. 在仓库根目录运行 `python -I -B research/paper/rebuild.py`，复算[统计索引](evidence-index.json)，并核对正文中的读取成本表、试点定价表和未完成复现表。
2. 运行 `python -B -m research.paper.capsule paper-tables.zip` 创建新文件。解压后运行 `python -I -B verify.py`。复算只需 Python 标准库。验证器还会从试点的可行价格逐题重建每个可达总价和旧解数量，并核对反例的所有整数范围。[清单](capsule-receipt.json)记录了本次构建的摘要。
3. 数据粒度随实验而变。定价试点含四行主汇总，复现另含按价格、账单和宽度分层的统计与操作费用表。两批单独复算。包里没有逐次定价决策、私有经验和原始回复，无法独立复核文字投递、单份历史和逐项交叉结果。

## 阅读版

用 `python -B -m research.paper.reading_copy review.pdf` 将工作稿排成带书签和引文链接的 PDF。目标文件需尚未创建。排版依赖 ReportLab、Pillow 和 Matplotlib 随附的字体。此稿用于核读内容，尚未套用会议模板。数学符号、分页和表格针对当前稿件设置，修改正文后应再次检查。

## 作者核查

先查看[作者核对单](AUTHOR-CHECKLIST.zh-CN.md)。英文研究记录和以往的阅读版只供内部核对，不能用作投稿初稿或改写底本。请从已核实的原始数据和空白模板开始独立写作。

1. 确认每个统计量的分母、复用过的历史和缺失范围。版本号只代表开发顺序，不能当作独立重复次数。
2. 对照[三组分配方案](../benchmark-results/release-v46-history-exchange/README.zh-CN.md)，将昂贵旧解与便宜旧解的直接比较，同它们各自与空白组的比较分开。该方案不并入前两轮定价结果。
3. 阅读原始文献，复查作者信息、匿名要求和辅助工具记录，安排独立复算与通读。
