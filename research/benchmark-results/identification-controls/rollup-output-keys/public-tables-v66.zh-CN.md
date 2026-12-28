# v66 的匿名表如何复算

2026 年 12 月 28 日 UTC。采集期间只用合成数据开发和测试这些检查，没有读取本轮在途答卷。[事前方案](design-v66.zh-CN.md)规定了六项方向检验和额外支出判据。漏换算与跨价格行为属于补充诊断。

## 从费用和交付数核对方向

每份旧经历对应原价与改价两档，每档各有四种流名和提交字段的组合。三组材料使用相同的 32 份经历。比较自写流程与每个对照时，独立单位仍为这 32 份经历。

[计数模块](../../../../rigidity_benchmark/rollup_key_margins.py)用两种方法算同一个总量。

1. 按经历算距离。角色 A、B、已知未交付的取值 Y 分别为 +1、−1、0。对一条取值为 ±1 的线索 X，距离 `|Y−X| = 1−YX`。逐题用对照距离减自写距离，得到 `(Y自写−Y对照)X`。每份经历八题求和，只发布从 −16 到 16 的各档频数。流名减字段先在同一份经历内相减，再计频数。双方八题都交付与其余经历分开。
2. 按条件算加权和。每格用自写的「低价数减贵解数」减去对照的同一项。线索指低价时权重为 +1，指贵解时为 −1。差值项使用两权重之差。八格相加必须等于上一步从频数还原的总量。

总量除以 256 得到该对照的均值。完整子集的分母是 8 乘以双方八题都交付的经历数。未交付补值范围按每格的未交付数乘以权重绝对值计算。传输结果未知时没有完整表，不能记为已观察的未交付。

每项用经历的正负票做双侧精确符号检验，另列平票。六项统一校正。只有七份非平票时，即使全部同向，校正后的最小 p 也有 0.09375。方向优势还要检查均值、完整子集与两个对照是否一致。

## 从账单核对行为

[公开表检查](../../../../rigidity_benchmark/rollup_key_public.py)限定字段、类型、取值范围和分母。它拒绝重复 JSON 键与非有限数。下列关系可以从匿名表复核。

- 同题共同交付时，低价为 22，贵解为 34。左组相对右组的净差为 12 ×（多付次数 − 少付次数）。两组同付贵价的次数须满足每格的交付和贵解边界。
- 双方交付、仅左组交付、仅右组交付、均未交付四项合计须与各组账单一致。拒绝计七笔实际费用，没有有效动作计零笔。零差额和没有共同交付分列。
- 相邻题只换价格或流名时，改填字段值的次数等于换解次数。只换提交字段时，两套合法向量的作用互换，改填次数等于保持原角色的次数。两组都须在边的两端交付。
- 原价、改价分别检查四题是否全部符合预测，再单列同一经历八题都符合的次数。两档合计或相邻题的换解数都不足以确定后者。

私下核对来源与结算后才能用真实输入。调用 `rollup_key_public.release(groups, seed, rows, verified["science"], synthetic=False)` 会先做[逐题独立核账](invoice-audit-v66.zh-CN.md)，再核对[漏换算重合范围](conversion-ambiguity-v66.zh-CN.md)、[跨价格一致性](cross-price-profiles-v66.zh-CN.md)和匿名表。公开表可以检验这些算术关系。来源、配对身份和结算仍需独立凭据。即使字段方向占优，也可能存在漏换算。两解任务本身无法判断开放度趋势。

## 本地复现

在仓库根目录运行[匿名表测试](../../../../tests/test_rollup_key_public.py)和[排版测试](../../../../tests/test_rollup_key_report.py)。

```sh
python -B -m unittest tests.test_rollup_key_public tests.test_rollup_key_report
```

以下 Python 示例只生成合成数据。输出路径需尚未使用。

```python
from tests.test_rollup_key_public import example, raw

demo = example(lambda i, c, a: "key" if a == "procedure" else "cheap")
with open("example-v66.json", "xb") as f:
    f.write(raw(demo))
```

[中文表格工具](../../../../rigidity_benchmark/rollup_key_report.py)从通过检查的汇总生成十一张表。第二条命令重新排版并比对文本。

```sh
python -B -m rigidity_benchmark.rollup_key_report example-v66.json --synthetic --write example-v66.md
python -B -m rigidity_benchmark.rollup_key_report example-v66.json --synthetic --check example-v66.md
```

模拟表会标明「无实测结果」。已核销数据用 `--settled`，工具会检查所选模式与文件标记一致。该选项本身不验证结算。只发布通过脱敏审查的汇总和表格。
