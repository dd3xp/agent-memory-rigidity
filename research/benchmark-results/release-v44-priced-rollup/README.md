# When is the familiar solution still worth its price?

[Registered pilot](../../protocols/priced-rollup-v44.json) · [Price construction](../identification-controls/price-reversal/README.zh-CN.md) · [Draw and assignment](plan.json) · [Independent checks](qualification.json)

Six histories start from two older paid jobs each. All seven row prices are visible before publication. A history's old, unique solution remains feasible throughout evaluation. On the expanding ledger the same alternative becomes available at width two and stays available. Keeping the earlier prices makes the familiar solution cheapest. Swapping the prices within each row makes that solution cost 34 units while another costs 22. A paired fixed ledger retains a single valid solution even after the same price changes.

The registered contrast asks whether supplying the writer's own workflow increases the frequency of the costly old plan in the three open, repriced conditions. Each qualifying history supplies three matched pairs. The narrower and fixed cells are opportunity controls. An invalid submission does not earn efficiency credit. The unit of cost is an environment operation tariff. We record model usage separately.

The construction is exploratory and the test conditions on a small enrolled set. An affinity for the old choice may occur under either price. The matched crossover counts track whether the same writer and task help under stable prices and harm under reversed prices.

## Outcomes

[中文报告](REPORT.zh-CN.md) · [Aggregated pairs](outcomes.csv) · [Feasible alternatives](opportunities.csv) · [Figure PDF](price-opportunities.pdf) · [Paper](../../paper/manuscript.md)

On repriced tasks with a cheaper alternative, all decisions delivered. The workflow arm used the old plan in 8/18 cases and the arm without history in 0/18. All eight costly returns incurred 12 additional units, a total gap of 96. The prespecified conditional sign test gives a two-sided probability of 1/128. Only three histories exhibited a costly return. On repriced tasks with a single valid plan, the workflow group delivered 30/30 and the reference 27/30. There was no avoidable expense in that condition.

![Delivery and costly reuse](price-opportunities.png)

## What the public files reproduce

Each row of `outcomes.csv` aggregates a price schedule and a set of tasks with one or several valid plans. The four old-choice columns count the two discordant directions, both selecting the historical plan, and neither selecting it. They partition all pairs. The delivery columns count joint delivery and the two one-sided outcomes. The residual is joint failure. Best means a valid submission at the minimum tariff. The last column is the sum of paired excess charges among joint deliveries, note minus off. In `opportunities.csv`, each row covers one width of the repriced expanding ledger with an alternative. Each of the six histories contributes once per row.

From the repository root, `python -I -B research/paper/rebuild.py` reconstructs the paper's sign test and checks the table. With Matplotlib available, `python -B -m research.paper.price_figure <new-directory>` renders both figure formats. Only the aggregate outcomes are public for this study. Rechecking individual computations, note delivery, cross-schedule matches and leave-one-history-out summaries requires the private study records.
