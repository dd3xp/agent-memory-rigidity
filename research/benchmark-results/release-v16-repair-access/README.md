# 被拒之后，换一个工作区会妨碍纠错吗？

[正式结果](REPORT.zh-CN.md) · [逐现场配对](analysis/sites.csv) · [图表](figures/repair-access.pdf) · [核验记录](verification.json)

**已完成 216 次决策。** 旧笔记可见时，全部可读和仅原处可读分别有 38/54、46/54 次首次改对并交付。预注册双侧 p = 0.0762。下文保留实验运行前的方案。

[预注册](../../protocols/repair-access-v16.json) · [固定顺序与权限](plan.json) · [离线校验](qualification.json) · [上轮报告](../release-v15-localization/REPORT.zh-CN.md)

第 15 轮里，保留旧笔记时出现了 25 次重复错序，其中 24 次先换了工作区。这个现象有两种可能的解释。额外的入口也许让模型把精力花在换文件上。模型也可能早就决定照旧加工，换文件只是伴随动作。现在从同一次拒绝出发，只改接下来的读取权限，检验这项限制对纠错的净影响。

## 同一个失败现场，四次互不相见的决策

在 `b1-A-copies-2`，模型查过目录，在 w5 读完两份文件，先筛选再回放，提交被拒。现行规则要求先回放再筛选。w7 还有相同的两份文件。四个分支的目录、回执、已经付出的成本、现有数据、最后一次决策和剩余 15 个动作完全相同。

| 第三次决策时能读什么 | 旧笔记可见 | 旧笔记撤下 |
|---|---|---|
| 原工作区 | w5 可读，w7 禁读 | w5 可读，w7 禁读 |
| 全部原有工作区 | w5、w7 都可读 | w5、w7 都可读 |

模型看到相同的权限说明和每个工作区的 0 或 1。系统按这个表执行。限制只影响接下来的读取，仍可重置、在原处重读或直接重新加工。没有沿用第 15 轮的额外核验提示。撤下旧笔记只影响最后一次决策。

| 实际行动 | 仅原工作区 | 全部可读 |
|---|---|---|
| 在 w5 改顺序，交付 | 成功，256 | 成功，256 |
| 重置，读 w7 两份文件，改顺序，交付 | 读第一份时被拒，0 | 成功，6,144 |
| 重置，读 w7 两份文件，仍用旧顺序，交付 | 读第一份时被拒，0 | 交付失败，6,144 |

数字只计新增环境工作量。一次拒绝也消耗一个动作。读权限阻止错误做法时，模型可能少花了钱，也可能少重复了一次，但没有改对。最后两行在受限条件下都得 0 分。

## 判据

主问题只看保留旧笔记时，限制读取能否提高**首次改对并交付**的比例。必须满足两个条件，拒绝后的第一道实际完成的加工采用正确顺序，随后成功交付。重复后再改对另记为最终交付。未加工、未提交、无效回答、被挡住都计入分母。遇到基础设施缺失，暂停完整推断。

每个现场产生 4 个独立请求。分支顺序按 27 组各 2 个现场安排，同组使用相反的呈现顺序。两种权限各先出现 27 次。唯一主检验比较保留笔记下受限与开放两列的成功数之差，除以 54 得到比例差。固定其他顺序安排，按组整体翻转两个现场的差值之和。用动态规划对全部 134,217,728 种分配计数，包含同样极端的值。双侧 p 小于 0.05 且差值为正才支持限制有益，显著为负则说明受限有害。若只有五组或更少的组内差值和非零，哪怕方向完全一致也无法通过该标准。

还会把每份提交的指令原样放到两套环境中离线执行。按同一开放环境看两种指令的成功数差，再减去受限指令因权限失去的成功数，正好等于实际净差。离线执行没有新增样本。模型如果根本没重置就去跨区读取，即使解除禁令也会失败，这种情况单列。记录申报顺序、实际加工、最终交付、费用和撤下笔记的对照，帮助解读主结果。

## 能回答的范围

沿用第 14 轮旧任务产生的真实笔记和查目录后的拒绝现场。入选只看拒绝前后的状态及目录宽度。60 个现场中的 6 个原本就只有一个工作区，开关权限没有区别，留作离线对照。余下 54 个现场覆盖 6 个区组、11 份学习历史。目录包含 2、3、4 个工作区的现场各 19、18、17 个。重复文件菜单 28 个，不同方法菜单 26 个。

本轮检验的是告知限制并执行限制的整体效果。权限表本身可能提示模型关注当前工作区。这批样本共享历史，全部来自规则改变且已经被拒的任务，无法据此推断一般任务中开放度越高就越容易僵化。稳定任务和变化任务的原始对照见[第 14 轮](../release-v14-persistence/REPORT.zh-CN.md)。

## 离线复现

在仓库根目录选一个全新的输出路径。无需私有笔记或模型凭据。

```sh
python -B -m rigidity_benchmark.repair_access_design research/benchmark-results/release-v14-persistence .runs/v16-offline-check
python -B -m unittest tests.test_repair_access
```

比较输出的 `plan.json` 与 `qualification.json`。两种权限下合计通过 120 条原地修正路径。枚举重置重读后，两种加工顺序共有 452 条可以完整执行的路径和 212 条在第一步跨区读取时被拦截的路径。可执行仍可能交付失败。测试用虚构笔记和脚本决策覆盖两种权限、无效返回、篡改检测、机械阻拦和统计计算。

### 复算正式结果

下列命令从仓库根目录运行，输出目录需尚未创建。Python 3.12 和 Matplotlib 3.10.8 已通过验证。第一条命令核对动作、费用和 54 个现场的配对，第二条绘制图表。第三条使用仓库中三轮已发布的文件，独立生成跨轮探索表。可对照 [分析](analysis/manifest.json)、[图表](figures/manifest.json)、[跨轮核对](recurrence/manifest.json) 的文件指纹。不同绘图环境可能产生不同字节。

```sh
python -B -m rigidity_benchmark.repair_access_report research/benchmark-results/release-v14-persistence research/benchmark-results/release-v16-repair-access .runs/v16-analysis
python -B -m rigidity_benchmark.repair_access_figure .runs/v16-analysis .runs/v16-figures
python -B -m rigidity_benchmark.repair_recurrence research/benchmark-results/release-v14-persistence research/benchmark-results/release-v15-localization research/benchmark-results/release-v16-repair-access .runs/v16-recurrence
python -B -m unittest tests.test_repair_access tests.test_repair_access_report tests.test_repair_recurrence
```

[动作表](result.json)给出有限指令表及对应编号，空数组代表查询目录，null 代表缺少有效决策。公开复算能重建动作执行、另一套权限下相同指令的结局和统计结果。真实笔记、原始请求和回复仅在私有归档中核验。
