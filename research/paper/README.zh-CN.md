# 论文进度与证据边界

[英文工作稿](manuscript.md) · [相关工作核对](related-work.md) · [文献库](references.bib) · [当前预登记](../protocols/priced-rollup-v44.json) · [解空间对照](../benchmark-results/identification-controls/rollup-tolerance/README.zh-CN.md)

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

## 投稿前的工作顺序

1. 已完成[配对账本实验](../benchmark-results/release-v43-nested-rollup/REPORT.zh-CN.md)，公开逐对选择、独立枚举、成本和反例。两次干净复算通过。
2. 已按作者和任务列出分层结果，并将验收贡献与选择贡献拆开。目标改变后的 48 对都没有复现旧解。当前证据不足以确认开放度转折点。
3. 依据新结果冻结一次独立验证的主问题和停止规则。若有效作者少或发生率太低，先定位观测瓶颈。若有方向性证据，优先换新作者和留出任务检查复现。不得通过补选作者或替换失败任务扩大支持。
4. 补齐相关工作、图表、实验总表、研究限制与匿名复现包。用一份不含私有文本的干净副本复算主表。正文区分随机分配的条件比较、事后分析和新任务验证。
5. 做交叉核对和独立阅读，检查每项结论对应的任务范围、分母和原始材料。论文按测量方法和已观测到的适用边界收束。只有证据支持时才报告开放度转折点。

工作稿包含早期结果和方法推导，相关工作已核对首批 8 篇来源，仍需独立验证、全面核对引用与匿名排版。这里的版本号标识实验设计迭代，不能作为独立重复次数。

## 下一项验证

[成本反转对照](../benchmark-results/identification-controls/price-reversal/README.zh-CN.md)已通过 192 个离线条件的验算。新题保持旧解可用。在有替代方案的三档中，调价后换方案都恰好能省 12 个单位。定价实验已按[预登记](../protocols/priced-rollup-v44.json)启动。结果须等本轮完整封存并通过离线复算后汇报。
