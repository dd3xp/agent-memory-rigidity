# 第 21 轮｜明知产品有错，旧流程会让模型直接交上去吗？

## 为什么换一个问题

[第 19 轮](../release-v19-selective/REPORT.zh-CN.md)里，在 28 对确实需要纠错的现场中，只给事实时直接提交原产品 7 次，附上旧流程时有 18 次。这里面有多少次本来做得对？按同一现场逐对检查，**5 次是附上流程直接交错、只给事实却成功**，反方向 0 次。还有很多现场两边都失败，不能仅凭动作不同就判为多丢了一次成功。这个拆法来自看过第 19 轮结果后的探索。下面只用全新历史检验，不合并旧数据。

[第 20 轮](../release-v20-acquisition/REPORT.zh-CN.md)发现明确目录选择已结束，可以减少末轮重复查目录的错误，但模型仍可能读了文件就停。那一轮正确交付的主比较没有过预设判据。这里对两组都明确“目录选择已经结束、没有下一次行动”，且学习时两组都由环境支付一次查目录的成本。

## 跑一条完整的任务流

1. 同一模型从空状态做两次独立的旧任务。东路和西路各有“先更新再筛选”或“先筛选再更新”两种加工顺序。两次的规则一致、输入数据不同。第二次看到第一次实际做过的事，随后模型自己写流程。没有交对过或没写出有效流程的历史原样记录，不补抽。
2. 换一组从未使用过的数据。环境按模型最后一次成功的配方预制产品。原料缓存过期、产品保留。环境出示付过费的当前目录和整件产品的检查结果。规则可以不变，也可以只改东路或只改西路。后两种都只提示整件产品出错。
3. 同一现场分两次独立决定。两边都得到相同的历史事实、当前目录、检查结果和剩余 16 个动作，一边额外收到自己写的流程。两次先后随机。双方都只能一次给出完整批次，实际交付由物理环境验证。
4. 比如只改东路。附流程一方直接提交旧产品被拒，另一方重新读两份文件、只改东路顺序并交对，本对记 +1。反过来记 −1。两边都交错，或者失败方没有直接交旧产品，都记 0。稳定时直接提交本来就对，单列检查有无多余返工。

## 固定样本与判断

8 份全新历史覆盖四种旧配方，每种两份。每份尝试两个任务、写一次流程。每份合格历史的留出数据分别提供 1、2、3、4 种真正不同的等价加工方法。方法越多，可行路线越多，**每条最短重做路线的成本始终是 12,288**。同一套任务流贯穿四档和三种变化。菜单长度随开放度一起变化，分档结果只作描述。

每份合格历史有 4 档 × 3 种状态 × 2 个条件，共 24 次评测。模型决策总数为 24 加上 24 乘合格历史数，最多 216。唯一主检验只看变化任务，最多 64 对，按每对随机交换的双侧精确检验判断。只有净值为正且 p 不高于 0.05 才支持该项特定损失。另报全部交付差、直接交错、首次加工、稳定表现、实际路线、费用和逐历史贡献。即便特定损失增加，其他失败也可能减少。

本轮检验模型面对已经做好的产品和明确检查信号时的反应。它不估计模型自行从头产生错误产品的频率，也不能凭行动判断内部思考。结论限于本轮输入与这套记忆投递方式。

[预注册方案](../../protocols/incumbent-v21.json) · [冻结顺序](plan.json) · [纯脚本对照](qualification.json)

脚本对照故意让一组模型替身修正、另一组直接提交，用于确认方向与计分。对照中的满分差异不计入实验。

```sh
python -B -m unittest tests.test_incumbent
python -B -m rigidity_benchmark.incumbent_control research/benchmark-results/release-v21-incumbent/plan.json check-incumbent.json
```

## 复算本轮

[中文结果](REPORT.zh-CN.md) · [配对图](figures/incumbent.pdf) · [行动明细](analysis/decisions.csv) · [预注册计数](analysis/scores.json) · [按历史、先后和开放度分层](analysis/strata.json) · [离线修正检查](analysis/repairs.json)

下面的命令从仓库根目录执行。目录 `rebuild-v21` 应为新路径。前三项输入分别是固定计划、去除自由文本的动作和用量回执。无需模型或网关。图表依赖 Matplotlib，复算时使用的版本与文件哈希见[复算回执](reproduction.json)。

```sh
python -B -m unittest tests.test_incumbent tests.test_incumbent_public tests.test_incumbent_repairs
python -B -m rigidity_benchmark.incumbent_public research/benchmark-results/release-v21-incumbent rebuild-v21/analysis
python -B -m rigidity_benchmark.incumbent_repairs research/benchmark-results/release-v21-incumbent rebuild-v21/analysis
python -B -m rigidity_benchmark.incumbent_figure research/benchmark-results/release-v21-incumbent rebuild-v21/figures
```

第二条命令重建 16 条旧任务路径和全部配对决策。后两条命令用原目录的已发布计数核对重建结果。可将三条命令的输入目录替换为只含 `plan.json`、`actions.json` 和 `model-decisions.json` 的新目录，并将输出放在该目录的 `analysis` 和 `figures` 下。独立复算采用后一种方式。

公开记录保留已执行的旧任务动作和新任务提交的有限指令，未知文件名合并为无效代号。模型输出的流程、原始回复、服务端身份及请求保留在私有归档。公开复算检验的是行动到结果的对应，原始投递与传输由[归档核对摘要](verification.json)记录。