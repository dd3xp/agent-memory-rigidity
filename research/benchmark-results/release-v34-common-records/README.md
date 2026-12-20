# When a historical workflow redirects a lost delivery

[完整中文报告](REPORT.zh-CN.md) · [Decision grid](figures/workflow-grid.pdf) · [All decisions](analysis/decisions.csv)

The records-only control delivered on all 32 scenes. Of 64 exposures to one-sided obsolete workflows, 63 delivered and one failed on its first read. Neither direction produced a wrong submission. The observed contrast was zero with no informative swaps. Every eligible bank contained at least one successful example of each possible target.

[Demonstration coverage and indistinguishable routes](demonstrations/README.zh-CN.md) · [Offline controls on the observed files](demonstrations/controls.json)

A prospective test on new learning jobs and held-out files. Each of four independently generated panels has four workflow authors. All four positions in the same scene see the same eight actual old job records. One receives only those records. The others also get a workflow from a compatible author or one of two differently incompatible authors.

A wrong product alone does not tell us how it arose. Credit the primary directional contrast only when the records-only run delivers. Swapping two equally stale sources tests whether the lost deliveries follow the supplied source. One-sided default errors cancel, and both gains and losses remain visible. The [protocol](../../protocols/common-records-v34.json) specifies the sampling, failure and interpretation rules. The [earlier retrospective control](../identification-controls/order-fields/competing-loss.zh-CN.md) motivated this design and contributes no observations to the new test.

[Schedule](plan.json) · [Offline controls](qualification.json) · [Tests](../../../tests/test_common34.py)

```sh
python -m unittest tests.test_common34
python -m rigidity_benchmark.common34_check research/benchmark-results/release-v34-common-records/plan.json qualification-local.json
```

The qualification contains simulated outcomes from a copying fixture and a sensitivity calculation. Neither is an observed model effect.

## Reproduce the result without model access

The public actions include **all** learning jobs and all transfer positions that passed the panel-level gate. The ledger contains attempts, statuses, hashes and reported usage. The [verification receipt](verification.json) describes the separate private check of the individual requests, raw decisions and archive. An outside reader can recompute the behavior from the finite actions. The private text, hidden reasoning and provider authenticity cannot be reconstructed from these files.

From the repository root in a fresh output directory, with Python 3.12 and Matplotlib installed, run the following commands. Only the plot requires Matplotlib.

```sh
python -m unittest tests.test_common34 tests.test_common34_public tests.test_common34_gates tests.test_common34_mirrors
python -m rigidity_benchmark.common34_public research/benchmark-results/release-v34-common-records rebuilt/analysis
python -m rigidity_benchmark.common34_repairs research/benchmark-results/release-v34-common-records rebuilt/analysis/repairs.json
python -m rigidity_benchmark.common34_gates research/benchmark-results/release-v34-common-records rebuilt/analysis/gates.json
python -m rigidity_benchmark.common34_mirrors research/benchmark-results/release-v34-common-records rebuilt/analysis/mirrors.json
python -m rigidity_benchmark.common34_figure research/benchmark-results/release-v34-common-records rebuilt/figures
```

The plot checks the archived scores and strata against a reconstruction from the three inputs. [Isolated reproduction](reproduction.json) lists exact hashes for a clean extraction that used only [the plan](plan.json), [the finite actions](actions.json) and [the numeric ledger](model-decisions.json). Font and plotting versions can change image bytes. The [read-prefix diagnostic](analysis/gates.json) inserts two reads into fixed command lists offline and never changes the [registered scores](analysis/scores.json).
