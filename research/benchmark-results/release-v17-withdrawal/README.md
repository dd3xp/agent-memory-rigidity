# 提交被拒后，何时该撤下旧笔记？

[预注册方案](../../protocols/withdrawal-v17.json) · [任务图](graphs.json) · [决策顺序](cross-plan.json) · [离线检查](qualification.json)

[第 14 轮的全任务核算](../identification-controls/withdrawal-policy/README.md)中，规则变化时，提交被明确拒绝后才撤下笔记，比持续展示多交付 9/84 项。但有 15 项只加工、还没提交，当时没有采集继续展示笔记的决策。第 17 轮在新数据上补齐这类分支，用全部分配的任务评估四种策略。

## 让模型先自己学

Gemini 3.5 Flash-Lite 分别经历 8 段独立的学习过程。每次先做两次旧数据发布，再根据自己的操作与结果写一份最多 160 词的笔记。4 次学规则 A，4 次学规则 B。两条规则对同一条记录的处理顺序不同。例如一条记录先可见、后隐藏，A 先更新再筛选，最终舍弃它。B 先筛选再更新，会留下那条可见记录。

每段经历对应一份留出数据。用这份数据各做 7 个规则稳定任务和 7 个规则变化任务。每种规则都提供 1、2、3、4 种等价可行方法。再做 2、3、4 个入口都通向同一种方法的对照，用来区分“方法多”和“入口多”。单入口只计一次。每种规则关系共 56 项，独立学习经历只有 8 段。

## 只从模型能看到的反馈决定何时撤下

开场不展示笔记。每个区组 14 个环境的开场输入逐字节相同。模型只做一次开场决定，环境各自执行该动作，返回各自的反馈。如果它主动查了目录，且有合格的自写笔记，就从同一个状态分出两条路径。否则四种策略共用实际走完的无笔记路径，仍计入总分。

| 策略 | 第 2 次决策 | 提交被明确拒绝后 | 其他仍未结束的情况 |
|---|---|---|---|
| 不展示 | 无 | 无 | 无 |
| 只展示一次 | 有 | 无 | 无 |
| 拒绝后撤下 | 有 | 无 | 有 |
| 持续展示 | 有 | 有 | 有 |

拒绝只认环境对提交返回的 `incorrect_release`。例如模型加工完就停了，即使评估器知道顺序错了，策略也不能提前撤下笔记。第 2 次决策后，所有仍可继续的有笔记路径都会分别做一次有笔记、一次无笔记的独立决策。输入除笔记外完全相同，先后顺序预先随机分配。无笔记对照也有一次独立收尾机会。已结束的路径不再追加请求。

## 怎样判定收益

**主比较是 56 项规则变化任务中，拒绝后撤下比持续展示多交付多少项。** 例如有 12 项触发撤下，其中 5 项因此交付、2 项反而丢失，其余相同，那么净收益为 3/56。这个例子只解释分母。真实数据还会分开报告触发次数、剩余预算够不够改正、实际改对、重犯、没再加工和最终交付。

两种策略在未触发时共用同一条路径。只在结果不同的触发对上翻转符号，计算一次双侧精确随机化检验。净增为正且 p < 0.05 才算得到改善的支持。解释限于当前任务和既定状态，依赖配对顺序可交换、请求互不影响。其余比较只报告描述结果。

“拒绝后撤下”和“只展示一次”的差异来自**未被明确拒绝、仍有机会继续**的分支。逐项记录真实读取字节、目录和加工费用，并分别对照规则稳定时的收益、变化时的损失。缺笔记、没查目录、先前没学会或最终没交付都留在分母里。传输结果不明时暂停核算。

## 复现与边界

本轮使用 24 组新记录和 32 个不同的目标结果。与第 4 至 14 轮已发布任务图相比，记录种子、目标和含记录数据的文件均无重合。沿用了第 14 轮的任务结构和行位置索引。这里只检验换数据与自写经历后的表现，不能据此断言能迁移到其他工作流。

每条路径最多 3 次决策、20 个环境动作。整批最多 624 次逻辑决策，含学习与写笔记 56 次、开场 8 次、后续至多 560 次。失败的物理请求另记。以下命令仅复现任务图和模拟测试，不请求模型。

```sh
python -B -m rigidity_benchmark.withdrawal_design research/benchmark-results .runs/reproduce-v17
python -B -m unittest tests.test_withdrawal_trial
```

[构造任务](../../../rigidity_benchmark/withdrawal_design.py) · [执行分支](../../../rigidity_benchmark/withdrawal_trial.py) · [计分规则](../../../rigidity_benchmark/withdrawal_policy.py)

## 封存结果与动作复算

[中文报告](REPORT.zh-CN.md) · [八段经历逐项结果](audit/paths.csv) · [核验记录](verification.json) · [可行修复路径](exploratory/repairs.json)

从仓库根目录执行，输出目录请使用新名称。前三个命令只用 Python 标准库，最后一个需要 Matplotlib。下列脚本不会请求模型。

```sh
python -B -m rigidity_benchmark.withdrawal_paths research/benchmark-results/release-v17-withdrawal .runs/recheck17/analysis
python -B -m rigidity_benchmark.withdrawal_audit research/benchmark-results/release-v17-withdrawal .runs/recheck17/audit
python -B -m rigidity_benchmark.withdrawal_witness research/benchmark-results/release-v17-withdrawal .runs/recheck17/exploratory/repairs.json
python -B -m rigidity_benchmark.withdrawal_figure research/benchmark-results/release-v17-withdrawal .runs/recheck17/figures
```

第一条从公开环境动作重建分支并重算策略。第二条直接从回执中的读取字节、加工、提交核算轨迹，用递推法重算主检验。最后两条分别核查图上的最短纠错路径并制图。第二和第四条默认读取发布目录内的派生文件。独立复现时也可以把 `graphs.json`、`cross-plan.json`、`result.json` 和 `model-decisions.json` 放到新目录，以这个目录同时作为四条命令的输入和各输出子目录的父目录，按顺序重建。发布前已在断网临时副本中这样生成 9 个文件并核对其 SHA-256。

公开资料包含命令、环境状态、计数与摘要。原请求、原回复和笔记只在私有归档中核验。仅凭公开散列不能恢复或独立验证未公开正文。图中的 H1 至 H8 按注册顺序排列，A、B 是旧任务规则，1 至 4 是方法数或副本入口数。
