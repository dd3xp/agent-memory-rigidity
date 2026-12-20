# When a failed product comes with its recipe

[Protocol](../../protocols/receipt-visibility-v31.json) · [Schedule](plan.json) · [Offline checks](qualification.json) · [中文设计与反例](../release-v30-receipt-conflict/RECEIPT-VISIBILITY.zh-CN.md)

Every agent sees a real mismatch, the current contract and the same remaining budget. The failed product stays available. A coin determines which of two isolated decisions sees its two order arguments. In the other decision those arguments are withheld in both the state and the last computation receipt.

Within each file set, two target orders exchange roles. Each author has worked on one order and written a workflow. The exact same note is compatible with one target and stale for the other. Each target has three pairs of decisions, with no note, compatible history or stale history. Four workspaces and eight minimum-cost corrections remain available at all four levels of method diversity.

The primary endpoint is the difference in actual regeneration and publication of the failed order, shown minus withheld, **in the no-note pairs**. Direct submission of the original file is recorded separately. A reduction in regeneration can reflect displacement to another mistake. The [synthetic examples](../release-v30-receipt-conflict/exploration/receipt-visibility-examples.json) show why we must also count gained and lost deliveries. History contrasts, actual work and changes by width are secondary. No earlier cohort is pooled.

## Observed decisions

[Chinese report](REPORT.zh-CN.md) · [Delivery and repetition](figures/visibility.pdf) · [All paired orders](figures/orders.pdf) · [One row per decision](analysis/decisions.csv)

With Gemini 3.5 Flash-Lite and no note, the agent regenerated and published the rejected order in 16 of 32 decisions with the arguments shown and 1 of 32 with them withheld. The prespecified contrast was +46.875 percentage points (16 versus 1 discordances, two-sided exact paired randomization p = 0.00027466). Delivery rose from 10 to 23 after hiding, with 17 gains and 4 losses. The intervention includes both wording and information.

With arguments withheld, delivery was 30/32 with compatible histories, 23/32 without notes and 16/32 with stale histories. In four of 32 writer–file pairings the identical note helped with its original goal and hurt with its reversed goal, each relative to its own no-note control. Those contrasts are descriptive. The stale history and the rejected product share an order in this design. Method diversity did not produce a monotone penalty.

## Reproduction

From the repository root, with Python 3.12.9 and Matplotlib 3.10.8, use a fresh output directory. These commands make no provider requests.

```sh
python -m rigidity_benchmark.visibility31_public research/benchmark-results/release-v31-receipt-visibility reproduced-v31/analysis
python -m rigidity_benchmark.visibility31_figure research/benchmark-results/release-v31-receipt-visibility reproduced-v31/figures
```

The first command requires just [the schedule](plan.json), [bounded actions](actions.json) and [the charge ledger](model-decisions.json). It rebuilds old and new paths, checks enrollment, decodes submitted arguments, independently counts signed discordances and enumerates four final argument choices on each wrong rebuilt submission. The second checks the published analysis against those inputs before plotting. [A clean rebuild](reproduction.json) matched the hashes of all thirteen outputs in the recorded environment. The figure hashes can vary across font and rendering environments.

- [Scores](analysis/scores.json) preserve the registered comparison and assignment positions. [Transitions](analysis/strata.json) distinguish gains, losses and changes from one error to another. In the same-author gain table the row is the delivery change with a compatible note, the column the change with that note after the requirement changes. Each uses its own no-note control.
- [Mirrored orders](analysis/mirrors.json) hold the files and writer fixed and list the two target directions in schedule order, independent of call order. [Paths](analysis/paths.json) and [repairs](analysis/repairs.json) separate execution from feasible corrections. A successful alternative supplied by the evaluator does not change the agent's score.
- [Learning](analysis/learning.json) covers both attempts per author. [Costs](analysis/costs.json) include acquisition. Reasoning tokens are part of output. [Verification](verification.json) records the private checks against the original provider receipts. The public files exclude narrative histories, raw responses, credentials and private notes. Coupling and delivery of original text require the private archive to verify.
