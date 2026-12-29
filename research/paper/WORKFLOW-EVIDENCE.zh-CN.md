# 旧流程何时让智能体多花钱？

**先看同一道题的两份答卷。** 两次练习都只有一套合格操作 A。新订单有七项操作，每项二选一，智能体一次提交全部选择。原价下 A 花 22，B 花 34。改价后 A 仍能交付，却要花 34，B 只需 22。只给练习事实时模型交付 B，附上其自写流程时交付 A，记一次有害切换。反方向单计。两张答卷由独立会话生成，所谓切换是配对差异。两次都交 A 算沿用，不算切换。被拒时保留费用，不计作交付。

以下是作者核数入口。计费单位均来自任务环境。未特别标注时，模型为 Gemini 3.5 Flash-Lite。所有分析沿用已发布的匿名汇总。AI 辅助研究记录供核查数据使用，作者须独立判断并撰写投稿正文。

## 五个问题，五次核对

| 要判断什么 | 先核对的数 | 如何解释 |
|---|---|---|
| 旧流程会让选择变贵吗 | [主实验](../benchmark-results/release-v64-awm-main/REPORT.zh-CN.md)中，96 道改价多解题有 **17 次 B → A，0 次 A → B**。另有 1 道两边都交 A | [同一份经历](SHARED-HISTORY.zh-CN.md)贡献三档。17 次集中在 8/32 份经历，4 份三档都有。只看自写组的 18 次 A 会多算一次 |
| 交付率能看见损失吗 | [账单](DELIVERY-TRADEOFF.zh-CN.md)显示只给事实交付 94/96，自写交付 96/96。最低价交付却从 92 降至 78 | 共同交付的 94 道中，17 道各多付 12，另 1 道省 2，净多付 202。把另外两题和拒绝费计入，整组多付 196。每漏一单另损失 98 时两者打平 |
| 换一种记忆材料会怎样 | [离线 AWM 适配](../benchmark-results/release-v64-awm-main/README.zh-CN.md)的模型归纳、规则示范均为 **0/96 次 A**，各漏交 3、4 单 | 四组都看到相同练习事实。比较的是给定材料后的决策。完整示范、只取动作、空材料分属不同对照，后两项见下文 |
| 旧线索影响哪一步 | [流名与提交字段分开改变](CUE-EVIDENCE.zh-CN.md)后，29 个起点中 17 个满足严格比较，9 个仅改流名能转廉，1 个仅改字段能转廉 | 这 9 个起点来自 5 份经历。区分流名与字段的六项预定检验均未通过，这里是事后比较。[单换流名](NAME-TRADEOFF.zh-CN.md)还会让原价下 6 份吃亏 |
| 以后可以怎么改 | [独立新经历](../benchmark-results/release-v69-rollup-order/REPORT.zh-CN.md)中，移动副本把改价低价交付从 **27/36 提到 35/36**。9 改善、1 变差、26 持平 | [预定检验](../benchmark-results/identification-controls/rollup-order/design-v69.zh-CN.md)双侧 p = 0.021484375。[平衡排程复核](ORDER-RANDOMIZATION.zh-CN.md)仍用同 36 份。在[能省去流程的 18 份](PLACEMENT-CHOICE.zh-CN.md)上，同位置有无流程均为两价都低 18/18 |

两处 **94** 也有不同含义。上表按改价时双方都交付来筛。若改按原价时双方都最低价来筛，恰好也剩 94 道，其中 16 道在改价时发生有害切换。

两处 **98** 要分开。主实验是每漏一单的假设损失分界。新经历干预把一组改价实付从 902 降到 804，实际共省 98，其中共同交付少花 84，另 14 来自一单被拒改为低价交付。两批不能抵扣。

**零次贵旧解还能漏掉什么？** [两价同题核对](BOTH-PRICES.zh-CN.md)要求同一订单原价与改价都最低价交付。3.5 的 AWM 模型归纳只看改价是 93 道，事实组 92 道。两价都低则是 90 对 91。若只看原价双方都已最低的 92 道，两边各 89 道。3.1 的规则示范在两价都低的口径下比事实多 2 道，同题获益 4 道、受损 2 道。两处失联保留未知。

## 哪些是同一批经历

- **主实验 v64。** [方案](../protocols/awm-main-v64.json)固定 32 份经历，每份 1、2、8、16 解各一题，各测原价和改价，四种材料。96 来自改价的三个多解档。另看[单解题交付](FORCED-DELIVERY.zh-CN.md)及[被拒账单](FORCED-REJECTIONS.zh-CN.md)。单解时没有可替代的合法方案。
- **沿用 3.5 的 32 份经历。** [换名与行序](../benchmark-results/release-v65-rollup-relabel/REPORT.zh-CN.md)、[流名与字段](../benchmark-results/release-v66-rollup-keys/REPORT.zh-CN.md)、[标签](../benchmark-results/release-v67-rollup-scope/REPORT.zh-CN.md)、[重复展示订单](../benchmark-results/release-v68-rollup-context/REPORT.zh-CN.md)检验不同解释。[同输入重答](RETEST-DISAGREEMENT.zh-CN.md)中仍有分歧。四次变化不能当成四批独立经历。
- **其他批次。** [v47 与 v64](CROSS-ROUND.zh-CN.md)复用同一题单，重新积累经历。另一次[同反馈、不同流程](NOTE-DISAGREEMENT.zh-CN.md)的 16 解额外分歧集中在 10 组里的 1 组。v69 换新经历和新题，只测两解。36 份全有自写，按对照分为空材料和示范动作各 18 份，不能跨层配对。
- **3.1 的三时段合并结果。** 查[后续合并表](../benchmark-results/release-v64-awm-main/MAIN31.zh-CN.md)。改价多解的自写组在收到的 95 份中有 0 次 A，另 1 份未知。全实验另一次未知在原价的归纳材料。两款模型分别积累经历，模型、作者和材料一起改变。不能把 3.5 的频率推广给 3.1。

## 用可行解图复查解释

1. [识别动作](OBSERVABILITY.zh-CN.md)需要交付状态、实际选择和当前题的合法方案。改价端点价各对应十种候选，验收后各剩一种。[其他报价](PRICE-RANK.zh-CN.md)下旧解可以处在中间价位。
2. [一步交换图](TRANSFER-CHECKS.zh-CN.md)上，从旧解连续降价到最优，2、8、16 解分别有 0、22、32 道可达，各档均为 32 道。实际沿用 A 各为 6/32，有害切换则为 5、6、6。可达性发生了变化，沿用率没有递增。模型一次性提交，图上的换边是可行修正。
3. 做构造对照时按问题选图。[报价排名](SPARE-QUOTE.zh-CN.md)、[交换距离](DISTANCE-CONTROLS.zh-CN.md)、[换名保留哪些解](NAME-GEOMETRY.zh-CN.md)各自固定不同条件。[换名筛题](NAME-SELECTION.zh-CN.md)会排除全部 10 道八解不可达题，不能用筛后的结果代替整档。

## 决策时能看到什么

事前只有题型分布和损失假设时查[固定材料](MEMORY-CHOICE.zh-CN.md)。见题后有输入特征时查[按题选择](SELECTIVE-MEMORY.zh-CN.md)。已经交过一单后查[触发撤回](BILL-WARNING.zh-CN.md)、[跨轮核对](BILL-TRANSFER.zh-CN.md)和[混合单解](MIXED-WARNING.zh-CN.md)。这些规则在已收答卷上核账。触发撤回的那单已经付款，不能再算作节省。

[主表复算](../benchmark-results/release-v64-awm-main/reproduction.zh-CN.md) · [新样本频数](../benchmark-results/release-v69-rollup-order/summary.json) · [跨表核对](../../tests/test_workflow_evidence.py) · [早期研究索引](EVIDENCE-GUIDE.zh-CN.md) · [作者核对单](AUTHOR-CHECKLIST.zh-CN.md) · [早期数值包](NUMERICAL-REVIEW.zh-CN.md)

在仓库根运行 `python -B -m unittest discover -s tests -p test_workflow_evidence.py`。程序只读公开快照，检查计数单位、费用分账、跨档重合和分层汇总。各项分析的来源、方法和复算命令见对应报告。
