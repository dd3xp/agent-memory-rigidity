# Independent replication of the priced-ledger comparison

[Protocol](../../protocols/price-replication-v45.json) · [New task bank](../identification-controls/price-replication/README.zh-CN.md) · [Assignment](plan.json) · [Numerical checks](qualification.json) · [Original pilot](../release-v44-priced-rollup/README.md)

The protocol reserved one replication on six new task blocks. The writer solves two earlier tasks and composes a workflow before the paired test. The target is the increase in old-plan selection when repricing makes that still-valid plan cost 12 extra units. Holding the task fixed, a fair coin assigns the stored workflow to one decision position per pair. The comparison position receives no history. Repeated widths share an author.

The replication is evaluated separately from the pilot. Its criterion requires a positive net difference and a two-sided exact probability at most 0.05. The cost comparison also requires joint delivery. Each of the single-plan controls remains in the delivery analysis. No outcome triggers replacement or extension.

## Incomplete replication

[中文报告](REPORT.zh-CN.md) · [Observed counts and bounds](replication.pdf) · [Working manuscript](../../paper/manuscript.md)

All six new workflows qualified. Transient errors consumed the retry allowance within the fixed budget. We observed 175 of 192 evaluation decisions across 87 complete pairs and one additional arm. There was no replacement or extension.

In 16 of the 18 planned primary pairs we observed both decisions. Both arms delivered every observed job in seven operations. With the workflow, six submissions cost 34, one cost 28 and nine cost 22. Without history all 16 cost 22. Reuse of the old plan accounts for 72 of the 78 additional units. Two pairs lack both arms. The net number of old returns can range from +4 to +8 over all 18 pairs. The total joint cost difference can range from +54 to +102. These are completion bounds. Some compatible full tables would meet the decision rule and others would miss it. We make no confirmatory claim.

The pilot's three delivery rescues under repricing with a unique valid plan did not recur among the 27 complete follow-up pairs in that condition. The largest observed difference occurred at four valid plans. This descriptive result does not establish an openness threshold.

## How to read the files

The [16 exposure cells and primary choice matrix](stopped-groups.json) distinguish observed failures from a missing decision. The [operation ledger](execution-counts.csv) has one row per price schedule, ledger, width and arm. `n` counts observed decisions. `absent` is an observed decision without an executable action. `rejected` counts submissions with seven charged operations and a wrong product. `price` includes rejected submissions, while `delivered_excess` sums regret only on delivered jobs. One valid plan at a price of 34 has no excess.

Run `python -I -B research/paper/rebuild.py` from the project root to reconcile the two files and compute the [completion bounds](../../paper/evidence-index.json). The verification checks group totals, the choice matrix and the manuscript tables. The [algorithm and worked example](../identification-controls/partial-pairs/README.zh-CN.md) distinguish a range over complete tables from a sampling interval. To regenerate the [figure](replication.pdf), run `python -B -m research.paper.interrupted_figure new-figure` with Matplotlib installed.

The initial qualification and synthetic checks concern the executable protocol. Their counts do not describe observed behavior. Per-history actions, notes, service receipts and transport costs are excluded from the release.
