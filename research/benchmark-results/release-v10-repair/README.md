# 拒绝反馈后的纠错实验

同一份任务先只给历史事实。模型自己选入口、加工和提交。若提交被拒，而且只需原地改顺序就能交付，先保存这个状态，再从这里独立做两次最后决策。两次看到的内容只差一份模型自己写的旧操作笔记。

[预注册](../../protocols/repair-v10.json) · [任务图](graphs.json) · [顺序分配](cross-plan.json) · [上轮 62 个现场的离线检验](../identification-controls/repair-forks.zh-CN.md)

16 份新历史各有 2 个旧任务与 8 个留出条件，稳定和变化共用相同输入，覆盖 4 档低价方法数。不开人工故障，拒绝机会不足时不补抽。主要观察规则改变后，模型能否在下一次真正加工时放下刚被拒绝的旧顺序。换入口、有没有实际加工、最终交付和额外费用分别统计。

## 结果与离线复算

[中文报告](REPORT.zh-CN.md) · [逐项结果](analysis/assignments.csv) · [环境轨迹](result.json) · [主指标与交叉表](analysis/summary.json) · [核验清单](verification.json)

以下命令在仓库根目录执行，输出位置应为新目录或新文件。它们不会向模型发送请求。绘图另需 Matplotlib，已发布版本使用 3.10.8。

```sh
python -m rigidity_benchmark.repair_analysis research/benchmark-results/release-v10-repair replay-v10
python -m rigidity_benchmark.repair_figure replay-v10 replay-v10-figures
python -m rigidity_benchmark.repair_policy research/benchmark-results/release-v10-repair alternate-v10.json
python -m rigidity_benchmark.catalog_opportunity research/benchmark-results/release-v10-repair/result.json catalog-v10.json
```

第一条命令从任务图、顺序表、脱敏决策与动作重建状态，核对费用和入选规则后重新生成三份统计文件。公开数据能复算交付和错误，模型所见私有笔记是否逐字相同需用原始私有请求核对。第三条是只靠可见反馈交换顺序的环境模拟。第四条仅用前两次决策盘点下轮候选干预时点。
