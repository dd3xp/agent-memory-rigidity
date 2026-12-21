# Which wrong repair follows a self-written workflow?

[中文报告](REPORT.zh-CN.md) · [All decisions](figures/repairs.pdf) · [Submission sensitivity](../identification-controls/submission-selection/README.zh-CN.md)

After a real rejection, the two competing workflows yielded 12 products
matching the assigned author's old target and none matching its rival in 64
decisions (two-sided exact p = 0.0009765625). Only one scene switched fully.
The shared no-workflow decision failed there too. The expired workflows
rescued ten deliveries and lost six against the shared reference.

A genuine check rejects a file on both sorting fields. Two previously learned
workflows each fix one field and leave a different one wrong. Within a scene,
the four decisions receive the same files, receipts, current specification,
workspaces, action allowance and checklist. Only access to a workflow varies.

| Branch | Prior workflow | Outcome of copying its recipe |
| --- | --- | --- |
| off | none | reference decision |
| matched | both fields current | correct |
| A | East current | West wrong |
| B | West current | East wrong |

The two competing authors swap roles when both target bits flip on the same
files. A fixed default therefore has zero directional score if used on both
branches. A partial correction on only one branch can still score one point.
Report those separately from a full crossover. Count lost deliveries against
the shared off decision and show rescues as well.

The [registration](../../protocols/symmetric-repair-v40.json) fixes all
assignments, the sole exact test, eligibility and the send cap. The
[offline controls](qualification.json) exercise the scorer with scripted
actions. Their positive signal is synthetic. See the [design checks](../identification-controls/symmetric-repair/)
and [fixed schedule](plan.json).

## Reproduction

Use Python 3.12 from the repository root, with matplotlib 3.10.8 and its
dependencies for the figure. The example uses a POSIX shell. These commands
use only the frozen public inputs and locally generated files.

```sh
src=research/benchmark-results/release-v40-symmetric-repair
out="$(mktemp -d)"
cp "$src/plan.json" "$src/actions.json" "$src/model-decisions.json" "$out/"
python -B -m unittest tests.test_symmetric40 tests.test_symmetric40_public tests.test_symmetric40_pairs
python -B -m rigidity_benchmark.symmetric40_public "$out" "$out/analysis"
python -B -m rigidity_benchmark.symmetric40_pairs "$out" "$out/analysis/mirrors.json"
python -B -m rigidity_benchmark.symmetric40_figure "$out" "$out/figures"
diff -r "$src/analysis" "$out/analysis"
```

[Finite actions](actions.json), [numeric ledger](model-decisions.json) and
[assignment](plan.json) are sufficient to rebuild the decision tables,
the file witnesses and the signed comparison. The pair and figure commands
check the reconstructed tables. Rendering bytes can vary across platforms. The
[verification receipt](verification.json) attests to private request checks
and the [reproduction manifest](reproduction.json) binds two clean offline
reconstructions. This public release cannot validate private note wording
or independently authenticate the provider.
