# 当前任务完全一样时，哪一种旧流程更容易造成误交？

[已完成的第 42 轮报告](REPORT.zh-CN.md) · [图表](figures/products.pdf) · [逐项决定](analysis/decisions.csv) · [复算](#reproduction)

变化场景中，无流程和同序流程各交对 14/16，异序流程交对 16/16。同序流程下两次从对变错，另有两次从错变对。仅一次损失符合所给流程的旧产品。只有一组作者符合预登记条件，主检验 p = 0.50。

## 冻结时的设计

[第 41 轮](../release-v41-bound-release/REPORT.zh-CN.md)中，12 次损失都发生在旧任务两侧用同一种顺序、新任务两侧顺序不同的场景。旧实验只有两种顺序，每次只变一侧。这两个因素必然一起变化。

本轮固定新任务与过期的那一侧，比较两种来源的自写流程。用 0 表示取最后一条记录后检查可见标志，1 表示先选可见记录再取最后一条，2 表示取最后一条且无需检查标志。两位旧作者都没见过 2。

| 新任务 | 过去两侧相同 | 过去两侧不同 | 过期的一侧 |
|---|---|---|---|
| 02 | 00 | 01 | 西 |
| 12 | 11 | 10 | 西 |
| 20 | 00 | 10 | 东 |
| 21 | 11 | 01 | 东 |

以 02 为例。东侧应按 0 加工，西侧应按 2 加工。给模型看 00 作者写下的流程、给它看 01 作者写下的流程、完全不给旧流程，三次都面对相同的两份文件、当前目录和预算。三个决定相互独立作出。模型选择工作区、先读的文件和两侧的加工规则。执行器按选择加工并实际交付，验收以成品为准。

## 如何判断

如果无流程时能交付，给同序旧流程时失败，给异序旧流程时成功，这个场景记 +1。反向记 −1。两个流程结果相同或无流程失败记 0。主指标把分数加起来，除以所有入选的变化场景数。无提交算未交付。另列是否分别错回各自的旧产品，包括两个分支都照旧做错而得 0 的场景。

每个变化场景先固定无流程位置，再用独立公平随机位交换另外两个位置。只做一次双侧精确检验，包含等号，阈值 0.05。若有效差异只有 5 个，即使全部同向也只有 p = 0.0625。6 个全部同向才到 p = 0.03125。10 个有差异时，至少 9 个须同向。没有足够证据时保留不确定结论，不追加样本。

## 预先固定的范围

- Gemini 3.5 Flash-Lite 分两组独立生成八份历史。每位作者先做两次旧任务，再写自己的流程。四位作者分别对应 00、01、10、11。每人都至少成功一次且有有效流程时，整组进入评估。缺组不补。
- 每组使用一套新文件，覆盖四档可选加工方法数。稳定条件有四种旧目标，各比较适用流程和无流程。变化条件有表中的四种目标，各比较三种输入。每组 32 个场景，共 80 个评估决定。
- 最多 24 次历史采集和 160 次评估，含已知临时故障的原请求重试，实际发送总上限 200 次。未知请求结果暂停。没有临时加组、按表现补测或替换作者。
- 每个目标都保留八条相同成本的可行路线。这里的四档改变可用方法数。测量可交付解数量的[另一项设计](../identification-controls/rollup-geometry/README.zh-CN.md)单独保留。

本次冻结的是方案和样本。[离线核验](qualification.json)在两套新输入上实际执行了 12,960 个程序，其中 1,440 个达到各自目标。与第 40、41 轮对照的 44 份基准输入文件和新样本 36 份基准输入文件没有内容重叠。以上数字均为环境检查，模型评估须在单独冻结执行器后开展。

同序和异序来自不同作者，措辞和过期操作也会变化。即便发现差异，也只能说明分配这两类自写流程的效果不同。第三种操作本身的新颖性、稳定组与变化组目标不同等因素仍限制解释。

[预登记](../../protocols/third-contract-v42.json) · [冻结分配](plan.json) · [三种加工规则与验收](../identification-controls/three-contracts/README.zh-CN.md) · [分配代码](../../../rigidity_benchmark/third42_design.py)

```sh
python -m unittest tests.test_third_view tests.test_third42_design
python -m rigidity_benchmark.third42_qualification fresh-qualification.json
```

## Reproduction

The public inputs contain bounded learning commands, enrollment flags, submitted fields, terminal states, per-attempt token counts and hashes. They exclude free text, requests and raw replies. The original sealed records were verified privately. The independent public reconstruction begins with the permitted choices and cannot authenticate private text. The fixed executor is in [executor-source.zip](executor-source.zip), with [source hashes](source-manifest.json) and a [zero-call qualification](execution-qualification.json).

Run from the repository root. The plotting command requires matplotlib. Use a fresh output directory.

```sh
src=research/benchmark-results/release-v42-third-contract
out="$(mktemp -d)"
cp "$src/plan.json" "$src/actions.json" "$src/model-decisions.json" "$out/"
python -B -m unittest tests.test_third_view tests.test_third42_design tests.test_third42 tests.test_third42_public tests.test_third42_audit
python -B -m rigidity_benchmark.third42_public "$out" "$out/analysis"
python -B -m rigidity_benchmark.third42_audit "$out" "$out/analysis/route-checks.json"
python -B -m rigidity_benchmark.third42_figure "$out" "$out/figures"
diff -r "$src/analysis" "$out/analysis"
```

Treat goal, product and old as **strings** in [decisions.csv](analysis/decisions.csv). The east and west digits refer to replay then select (0), select then replay (1), and replay all (2). An absent product is blank. Writer IDs denote acquisition histories. Each changed scene shares its no-note control. The signed difference is calculated once per scene. The eight entries in `joint` use delivery bits in no-note, uniform-past, mixed-past order. The two repeat indicators use uniform-past then mixed-past. All numeric work units exclude token counts. A failed attempt with no reported usage stays unknown.

The [route checks](analysis/route-checks.json) are descriptive. They enumerate each scene's eight routes and nine recipes. On each fully submitted changed triple, give the uniform author's old recipe coordinate +1, the mixed author's −1, and other products 0. Subtract the coordinate under the mixed note from the coordinate under the uniform note. Returning the same pair twice yields zero, repeating both assigned past pairs yields +2. A zero primary score can coexist with either pattern. Missing products are excluded from this diagnostic distribution only. No additional effect tests were run.

[Receipt checks](verification.json) · [Reproduction hashes](reproduction.json) · [Costs and coverage](analysis/costs.json) · [Every term of the test](analysis/scores.json) · [Strata](analysis/strata.json) · [Public learning paths](analysis/learning.json)

The reproduction file records the executor publication and the added analysis files by digest. Rendering bytes can vary by font or matplotlib version.
