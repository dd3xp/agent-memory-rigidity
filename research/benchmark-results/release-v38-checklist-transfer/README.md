# Transfer of the three-step checklist

This study gave GPT-6 Luna the same 128 decision inputs as [v37](../release-v37-checklist/REPORT.zh-CN.md).
Gemini 3.5 Flash-Lite wrote the old workflows. No authors or held-out tasks
were added. The reader used a separate stateless session for each decision.
Each of 16 histories has a stable and a reversed goal. Each goal receives
four decisions on the same files and examples.

| Arm | Old workflow | Checklist |
|---|---|---|
| F0 | absent | absent |
| F1 | absent | present |
| O0 | present | absent |
| O1 | present | present |

The primary endpoint counts scenes with a submitted product in F1 versus F0.
There are 32 comparisons. A submission can be wrong. We track successful
delivery, rejection, route costs and reuse of the old procedure separately.
The positions of F and O and the order of goals were randomized before execution.
Each pair has its own independent checklist exchange within a scene.

The user content and tools are matched across readers. Provider protocols
and output enforcement differ. Results concern this transfer of fixed histories.
The reader has never authored these workflows.

[Protocol](../../protocols/checklist-transfer-v38.json) | [Allocation](plan.json) ·
[Offline controls](qualification.json) | [Prior sensitivity checks](../identification-controls/checklist-transfer/README.zh-CN.md)

## Results

[中文报告](REPORT.zh-CN.md) · [All decisions](analysis/decisions.csv) · [Graph paths](analysis/paths.json) · [Product grid](figures/checklist.pdf)

In 32 matched scenes without an old procedure, GPT-6 Luna submitted 31 products
with the checklist and 31 without. One gain and one loss left the registered
difference at zero (two-sided exact p = 1). Only one scene could improve.
Of 128 responses, 127 used valid tool arguments, 126 produced a submission
and 123 delivered correctly. All 128 attempts count toward costs.

The [cross-reader comparison](analysis/transfer.json) aligns original input IDs.
It separates room for improvement from realized gains. The
[matched cost diagnostic](analysis/checklist-costs.json) was added after observing
the primary result. It contrasts all pairs and two post-assignment subsets.
The strictest subset requires successful delivery on both sides, the same
commands and arguments, identical graph edges and equal environment work.
Provider reasoning usage is a subset of output. Pairwise sums exclude a pair
if any attempt lacks that measure. No such pair was missing here.

## Reproduction

Run in a clean checkout from the repository root. Use a new output directory.
The commands read the two public plans, action files and accounting ledgers.
They never contact a model. The figure command reads the freshly derived scores.
The example uses a POSIX shell with Python 3.12 and Matplotlib 3.10.8.

```sh
old=research/benchmark-results/release-v37-checklist
src=research/benchmark-results/release-v38-checklist-transfer
out=$(mktemp -d)
cp "$src/plan.json" "$src/actions.json" "$src/model-decisions.json" "$out/"
python -B -m rigidity_benchmark.checklist38_public "$out" "$out/analysis"
python -B -m rigidity_benchmark.reader_comparison "$old" "$out" "$out/analysis"
python -B -m rigidity_benchmark.checklist_costs "$old" "$out" "$out/analysis/checklist-costs.json"
MPLBACKEND=Agg python -B -m rigidity_benchmark.checklist38_figure "$out" "$out/figures"
diff -r "$src/analysis" "$out/analysis"
```

[Reproduction hashes](reproduction.json) describe a second isolated checkout.
The `reference` folder corresponds to v37 and `transfer` to v38. Figure bytes
can vary across plotting platforms. [Verification](verification.json) records
the separate private checks of archive membership, original histories,
native tool decisions, actual material bindings and provider receipts.
The public files permit graph and statistical reproduction. They exclude
authored notes, provider messages, response bodies and credentials.
