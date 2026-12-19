# 被拒之后一直看着同一份旧笔记，还能改对吗？

[第 13 轮](../release-v13-source/REPORT.zh-CN.md)发现，旧笔记过时后，模型 64 次中有 63 次先用错顺序。在 61 次可以原地修好的真实拒绝中，有 60 次最后交付成功。但在最后一次决策，模型既收到了反馈，也看不到旧笔记了。为了分清这两件事，本轮在同一个拒绝现场多做一次独立对照。

## 具体怎么测

1. **先自己做旧任务。** 每个区组独立积累两份经历。A 先回放更新再筛选，B 先筛选再回放。每份经历都来自两次旧任务和一份模型自己写的笔记。失败也保留。
2. **换新文件。** 模型先自主决定查目录还是直接动手。同一区组两种规则、七种菜单在此时发给模型的内容逐字节相同，这次决定只做一次。没查就按事先指定的一个任务继续，不换新样本。主动查阅时，由各自环境返回真实目录。
3. **比较初次加工。** 在同一份当前目录下，分别不给历史、给仍适用的笔记、给已过时的笔记。三次独立决策顺序随机。每份笔记在一种规则下仍有用，在另一种规则下已过时。比较错序、未加工、即时交付和代价。
4. **对真实错误做配对。** 如果给过时笔记的分支确实加工错了、紧接着提交并被拒，而且还能原地纠正，就从这个状态分出两条独立路线。一条继续展示相同旧笔记，一条撤掉它。两边的反馈、工具、文件和剩余预算一致，先后顺序随机。两边都看不到对方的尝试。

例如，要求先筛选再回放时，模型用同一组文件按相反顺序加工。提交被拒，文件仍在手上。再做一次加工并提交只要 256 个工作单位。它可以纠正顺序，可以换条路线再犯同一个错，也可能根本不再加工。这三种行为会分别记录。

## 怎样判定

主指标是同一批可补救的拒绝现场中，**保留旧笔记时的重复错序率减去撤掉笔记时的重复错序率**。以拒绝后第一次真正产出候选内容的加工为准。没加工不算重复，必须另列。不会把同一条路径多次错误当成多个独立现场。没有合格现场时主指标未定义。

若重复增加，还要确认撤掉笔记时能改对、保留笔记时又犯错的例子多于反向例子。单独看是否交付、走哪条路和花多少。若首次错序很多但拒绝后两边都能改对，结论就限于首次选择受旧经验影响，不能说它拒绝纠错。

## 开放度作为第二个问题

有些任务看起来有四条路，其实是同一个方法的四个入口。这里在同一个任务流程里分开改变这两件事。

| 档位 | 不同方法 | 复制入口的对照 |
|---|---|---|
| 1 | 只有原方法 | 共用左边的观测 |
| 2 | 两种可行方法 | 两个入口，都是原方法 |
| 3 | 三种可行方法 | 三个入口，都是原方法 |
| 4 | 四种可行方法 | 四个入口，都是原方法 |

封闭指只有一种可行的加工方法，依然需要按现行规则决定处理顺序。所有可行路线最低费用相同。原入口数据、目标、可用位置和费用在同档两列之间匹配。不同方法需要不同输入结构，所以方法语义与目录文字仍可能影响结果。

按稳定或变化、当前 A 或 B 分别报告各档相对无历史的即时交付率差。先比较高两档与低两档，再减去复制入口时出现的变化。只有真正增加方法时，两个规则方向都从低档正收益转为高档负收益，并且都比复制入口降得更多，才描述为观察到转折。拒绝后才选进来的子样本不能用来回答这个问题。

## 事前检查

六个新区组、十二份待积累的经验、二十四个旧任务和八十四个新环境。上限是 84 次学习及写入、6 次盲态选择、252 次初次处理决策、252 次常规末轮和最多 84 次额外配对决策，合计 **678 次**。未触发的分支不调用。所有尝试和失败成本单列。执行模型为 Gemini 3.5 Flash-Lite。

离线检查覆盖 3,648 条候选路径，456 条直接正确，456 条错序后可以原地修正，2,736 条的算子不适用。888 个未开放文件位置全部不能读取。36 个目标内容指纹与第 4 至 13 轮公开目标均无重合。这些是环境检查，模型结果另行报告。

[预注册](../../protocols/persistence-v14.json) · [环境](graphs.json) · [顺序与预算](cross-plan.json) · [检查回执](qualification.json) · [实验设计](../../../rigidity_benchmark/persistence_design.py) · [配对及统计](../../../rigidity_benchmark/persistence_recovery.py)

```sh
python -m unittest tests.test_persistence
```

## 结果与公开复算

[实测结果](REPORT.zh-CN.md) · [方法与判定](METHOD.zh-CN.md) · [图表 PDF](figures/persistence.pdf) · [核验回执](verification.json) · [全部场景](analysis/assignments.csv) · [所有纠错对](analysis/recovery.csv) · [统计](analysis/summary.json)

从仓库根目录运行以下命令，输出目录请使用新名称。复算模型行为只需已发布的数据和 Python 标准库。绘图还需要 Matplotlib。复算不会调用模型。

```sh
python -m unittest tests.test_persistence tests.test_persistence_trial tests.test_persistence_analysis tests.test_persistence_cost tests.test_persistence_policy tests.test_persistence_routes
python -m rigidity_benchmark.persistence_analysis research/benchmark-results/release-v14-persistence v14-check
python -m rigidity_benchmark.persistence_witness research/benchmark-results/release-v14-persistence v14-check/witnesses.json
python -m rigidity_benchmark.persistence_cost research/benchmark-results/release-v14-persistence v14-check/costs.json
python -m rigidity_benchmark.persistence_policy research/benchmark-results/release-v14-persistence v14-check/policies.json
python -m rigidity_benchmark.persistence_routes research/benchmark-results/release-v14-persistence v14-check/routes.json
python -m rigidity_benchmark.persistence_figure v14-check v14-check/figures
```

`v14-check` 下的三张主表对应 [analysis](analysis/summary.json) 目录。四个补充分析分别对应[换路与错序](routes.json)、[局部修正](witnesses.json)、[工作量](costs.json)和[规则标签策略](policies.json)。图表的版本与指纹见[绘图清单](figures/manifest.json)。

[冻结执行器](executor-source.zip)与[版本清单](source-manifest.json)在正式请求之前发布。服务器的凭据和原始记录不包含在该压缩包里。使用[决策账本](model-decisions.json)和[脱敏轨迹](result.json)即可复核公开结果。
