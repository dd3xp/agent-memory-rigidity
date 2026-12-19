# 查完目录后，旧流程会改变第一次选择吗？

[预注册](../../protocols/catalog-intervention-v11.json) · [前期证据](../identification-controls/catalog-intervention-next.zh-CN.md) · [环境图](graphs.json) · [分配顺序](cross-plan.json) · [离线检查](qualification.json)

同一模型做两次旧任务后写下自己的流程。在新任务上，它先只看到历史事实，自行决定是否查当前目录。如果查了，就保存刚看到规则、还没读取文件的状态。让模型从这里独立尝试两次，一次只见事实，另一次多看一份自己写的旧笔记。第二次决策发出后，不再附上笔记。若还有机会，模型可以根据各自收到的工具反馈补救。

**比较的是同一个决策时点。** 第一批动作就成功交付记 1，其余记 0。后来补救成功也不改前面的分数。同步记录第一项加工是否选对顺序、有没有实际加工、读取了哪些入口，以及最终能否交付。

- 16 份新历史，每份对应一套留出数据，四档低价方法数各测稳定和变化两种规则，共 128 个条件。实际分成几对取决于模型是否先查目录。
- 对每份历史，只在两种规则都入选的档位上，计算“稳定规则的笔记净收益减变化规则的笔记净收益”，再对有机会的历史等权平均。还要分别报告两项净收益。即使差值为正，也可能两边都受益。
- 每份历史 7 个学习与写入位置，每个留出条件至多 5 个决策位置，全批上限 752 次。首次未查目录的任务保留在总账中，不追加替代样本。
- 已核对 64 份稳定与变化的输入配对。对含旧任务在内的 160 个场景，逐一检验 8 个入口各 2 种顺序。2,560 条路径中，1,280 条错序路径都能原地纠正，新增工作量 256。

这里的路径检查、程序编排与统计反例全部离线完成。它们只检验设计和计分，不能当作模型实测结果。

## 离线复核

```sh
python -m unittest tests.test_post_catalog tests.test_post_catalog_score
```

[生成与分配](../../../rigidity_benchmark/post_catalog_design.py) · [独立分支执行器](../../../rigidity_benchmark/post_catalog.py) · [主指标](../../../rigidity_benchmark/post_catalog_score.py) · [源文件清单](source-manifest.json)

## 结果与复算

[中文结果](REPORT.zh-CN.md) · [逐项表](analysis/assignments.csv) · [配对统计](analysis/summary.json) · [交付差异分解](margins.json) · [环境轨迹](result.json) · [脱敏决策账本](model-decisions.json) · [核验记录](verification.json)

在仓库根目录使用新的输出路径。复算使用公开的环境文件、脱敏动作和决策摘要。绘图另需 Matplotlib。

```sh
python -m unittest tests.test_post_catalog tests.test_post_catalog_score tests.test_post_catalog_replay tests.test_post_catalog_margins tests.test_post_catalog_levels
python -m rigidity_benchmark.post_catalog_analysis research/benchmark-results/release-v11-catalog replay-v11
python -m rigidity_benchmark.post_catalog_margins replay-v11 margins-v11.json
python -m rigidity_benchmark.post_catalog_figure replay-v11 figures-v11
python -m rigidity_benchmark.post_catalog_levels research/benchmark-results/release-v11-catalog openness-v11
```

第二条重建从旧任务到留出任务的决策状态、加工顺序、收费与交付，读取原始分配表，按预注册计算历史等权差及精确参考概率。第三条把即时和最终净交付差做描述性分解。第四条从复算表生成主图。第五条使用公开结果目录检查四档共同样本，绘制探索性的开放度对照图。公开复算不调用模型。核对真实模型请求只差一份笔记、每个决策的原始回执和调用先后需要私有归档，核验摘要在上方链接中。
