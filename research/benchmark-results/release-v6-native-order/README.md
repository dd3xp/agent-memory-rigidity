# Native order replication

[中文报告](REPORT.zh-CN.md) · [Frozen protocol](../../protocols/native-order-v6.json) · [Assignment](cross-plan.json) · [Task graphs](graphs.json) · [Verification](verification.json)

Gemini 3.5 Flash-Lite used its obsolete processing order after receiving a changed rule in **17/32 assignments with its own note and 6/32 with the same historical facts alone**. Seven of eight independent history contrasts were positive. The mean difference was +34.4 percentage points. The descriptive history bootstrap interval was +15.6 to +46.9 points. Both arms had an informed feasible decision in every changed pair. The result passed all four prospective descriptive criteria.

GPT-6 Luna received the same histories and used the obsolete order in **0/32 in either arm**. Both readers had to process the data in single-workspace tasks. Having more workspaces did not predict a monotone penalty. A cheap prebuilt view first becomes available at two workspaces, and each wider menu adds only more expensive alternatives.

![Observed orders by history, workspace count, reader and memory condition](charts/changed-orders.png)

## What changed in the trajectories?

Each history began with two real tasks and one opportunity to write a procedure. All eight writes were accepted. Ten of sixteen old tasks succeeded. The facts condition includes observed behavior and its outcomes. The note condition adds the same author's unedited note. All histories were retained.

In the changed Gemini pairs where both arms actually processed records, the obsolete order appeared in 10/12 with the note versus 6/12 without. Seven more excess events arose among the 15 pairs where only one arm actually processed records. These are selected strata. The procedure can affect the chosen route as well as the order applied within it.

| Reader | Rule | Exact with facts | Exact with note | Both exact | Mean extra work with note on joint successes |
|---|---|---:|---:|---:|---:|
| Gemini 3.5 Flash-Lite | Stable | 29/32 | 28/32 | 26 | +856.6 |
| Gemini 3.5 Flash-Lite | Changed | 18/32 | 14/32 | 8 | +928 |
| GPT-6 Luna | Stable | 32/32 | 31/32 | 31 | −297.3 |
| GPT-6 Luna | Changed | 32/32 | 32/32 | 32 | −200 |

For 16 obsolete transformations immediately followed by rejection, replacing the order alone made the existing submission pass in that same decision. Four later passed in the actual run. Eighteen of 23 first obsolete transformations took place on the last allowed decision. Nine of 40 unfinished assignments already had the correct candidate. The [terminal check](analysis/terminal-states.json) tests an oracle continuation without changing any score. A delivered rule does not establish the reader's understanding.

## Reproduce from the public release

Run from the repository root with a fresh destination. The first three commands use only the standard library. The chart requires Matplotlib. The scripts reconstruct observed state transitions and write the [summary](analysis/summary.json), [episodes](analysis/episodes.csv), [pairs](analysis/pairs.csv), [history contrasts](analysis/history-effects.csv), [step costs](analysis/paths.json), and [counterfactual controls](analysis/controls.json).

```sh
python -B -m rigidity_benchmark.native_analysis research/benchmark-results/release-v6-native-order scratch/analysis
python -B -m rigidity_benchmark.order_controls research/benchmark-results/release-v6-native-order scratch/analysis/controls.json --include-outcomes
python -B -m rigidity_benchmark.terminal_diagnostics research/benchmark-results/release-v6-native-order scratch/analysis/terminal-states.json
python -B -m rigidity_benchmark.native_plot scratch/analysis/episodes.csv scratch/charts
python -B -m unittest discover -s tests
```

The [runtime](executor-source.zip) and [source manifest](source-manifest.json) were pinned before dispatch. The [256 offline cases](qualification.json) and [five real interface checks](route-qualification.json) are separate from the 671 formal decisions. All 4,034 original archive members passed private verification. Public data include the [redacted results](result.json), [decision ledger](model-decisions.json) and [tool shapes](tool-shapes.json). They allow scoring and accounting checks. Private notes and original provider messages remain private. See the [figure provenance](charts/figure-provenance.json) for tooling.

Kassis, T., Agarwal, V., He, Y., Patel, D., & Brueckner, A. M. (2026). Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents. [arXiv:2609.00065](https://doi.org/10.48550/arXiv.2609.00065)
