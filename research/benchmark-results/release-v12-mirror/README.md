# 把学过的规则反过来，错误也会反过来吗？

[预注册与决策预算](../../protocols/mirror-intervention-v12.json) · [第 11 轮发现](../release-v11-catalog/REPORT.zh-CN.md) · [为什么需要反向对照](../identification-controls/catalog-mirror.zh-CN.md)

上一轮所有旧任务都教 A。笔记出现后，模型在当前要求 B 时更容易选 A。这里有两种解释。模型可能在重复过去成功的操作，也可能本来就更容易按 A 加工，多一份笔记进一步放大了这种偏好。

这次每个区组用两份旧文件分别教 A、B。每一方自己完成两次任务，依据自己的真实结果写笔记，随后处理同一份新文件。A 是先回放更新再筛选，B 是先筛选可见事件再回放。下表第一位为过去分配的规则，第二位为新任务的要求。

| 学习经历 | 当前要求 A | 当前要求 B |
|---|---|---|
| 两次按 A 学习 | AA，稳定 | AB，变化 |
| 两次按 B 学习 | BA，变化 | BB，稳定 |

**最能区分解释的是按列比较。** 例如两边都要求 A，文件、价目和反馈相同。若只在学过 B 的那一边看到笔记后更容易错用 B，这才提供了反向证据。旧任务本身也可能失败，所以要保留训练失败、没写成笔记、没有查阅目录和没有加工的记录。

## 任务与判据

- 8 个独立区组，16 份独立获取的经历，每个区组有四档并列低价方法数。合计 32 次旧任务、16 次笔记写入机会与 128 个留出条件。每条路径最多 20 个动作、3 次决策，整批上限 752 次决策。
- 仍由模型自己决定是否查目录。所有首轮决策都已锁定之后才比较笔记。查完的同一状态分别作两次独立决策，先后顺序预先随机确定。一边只见事实，一边多见自己的笔记。第三次决策两边都不再附笔记。
- 只在四格都有主动查阅机会时做主比较。每格计算即时交付率的笔记收益 D。每个区组内先对配齐的档位取平均，再给区组等权。主指标为 **[(D_AA − D_BA) + (D_BB − D_AB)] / 2**。也报告两个括号、四个原值及缺失数。没有配齐的区组时主指标未定义。
- 要说损失双向跟随旧经历，要求两个括号都为正，且 AB、BA 的即时收益都为负。还要另查两种变化方向是否都增加错序，增幅是否都高于当前规则相同的稳定对照，以及正确转错误的次数是否都多于错误转正确的次数。只有拖延差异时不能声称模型重复了旧顺序。
- **开放度的次要检验**来自上一轮的事后发现。这次在运行前固定为档 3、4 的平均最终收益减去档 1、2 的平均最终收益。只用四档都齐的区组，AB、BA 分别报告。负差表示高档的收益较低。只有低档为正、高档为负，才称样本内出现从获益到受损的转换。

## 如何复核这份设计

[冻结输入](graphs.json) · [顺序及预算](cross-plan.json) · [实际路径检查](qualification.json) · [离线执行检查](execution-qualification.json) · [源文件清单](source-manifest.json) · [统计实现](../../../rigidity_benchmark/mirror_score.py)

在仓库根目录执行以下命令。它们只运行脚本对照和真实环境的规则检查，不发模型请求。输出文件请使用新路径。

```sh
python -m unittest tests.test_mirror
python -m rigidity_benchmark.mirror_qualification research/benchmark-results/release-v12-mirror mirror-check.json
```

脚本检验了所有 160 个环境各 8 个入口的两种加工顺序。2,560 条路径中的 1,280 次错序均可额外花费 256 在原地纠正。固定使用 A 的脚本和随经历走的脚本在单向训练下无法区分，双向安排能把它们分开。这些数字只描述实验设计。

## 本轮结果与公开复算

[中文报告](REPORT.zh-CN.md) · [主图](figures/mirror.pdf) · [逐项记录](analysis/assignments.csv) · [统计](analysis/summary.json) · [分时交付与加工切换](margins.json) · [完整分配下的策略](inspection-policy.json) · [环境轨迹](result.json) · [决策账本](model-decisions.json) · [核验](verification.json)

以下命令从仓库根目录执行。请给输出指定新路径。复算只用公开动作、环境和决策摘要。绘图需要 Matplotlib。复核原始请求间的字节差异、时间与笔记归属还需要未公开的私有归档。

```sh
python -m unittest tests.test_mirror tests.test_mirror_replay tests.test_mirror_margins tests.test_inspection_policy
python -m rigidity_benchmark.mirror_analysis research/benchmark-results/release-v12-mirror mirror-replay
python -m rigidity_benchmark.mirror_margins mirror-replay mirror-margins.json
python -m rigidity_benchmark.inspection_policy mirror-replay mirror-policy.json
python -m rigidity_benchmark.mirror_figure mirror-replay mirror-figures
```

旧引擎里的 `world` 字段只标识当前物理合同。用 `learned` 和 `current` 两个字段判断规则是否发生变化。稳定格为 AA 和 BB。按需展示策略与分时交付的描述性拆分为补充分析，不改变预注册主指标或四档共同样本。
