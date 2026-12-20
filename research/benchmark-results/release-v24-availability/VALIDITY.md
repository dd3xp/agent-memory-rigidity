# Reconstructing the availability contrast

The study tests whether the agent changes its actions when a checked product expires. The [registration](../../protocols/availability-v24.json) fixes the decision budget, learning rule and primary contrast. The [schedule](plan.json) includes all planned slots before learning. The synthetic numbers under qualification are software checks.

## Independent checks

* Each history starts from scratch. The public ledger charges both old decisions and the writing decision for each history, including histories left out of evaluation. Two old trajectories, the fact of a permitted workflow and at least one correct delivery determine eligibility. Private verification checks the actual note and the request bodies. The public projection retains a Boolean for writing a valid note. It cannot recover what the model wrote.
* Four calls in fresh contexts share one history, menu and goal. F sees both historical records. W additionally sees its unedited workflow. Both see the same past check, the same checked recipe and the same new catalog. Private checks remove the availability field alone in each presentation, then the saved text alone at each availability level. The remaining native input must agree within each comparison. Input length, inference effort and wall time may still vary.
* Under a changed rule, publishing the old product or publishing nothing fails at zero added work. Reading either input or resetting removes the old product, so the subsequent physical states coincide. An invalid first step terminates. Holding an entire command sequence fixed therefore preserves delivery and incurred work under either availability setting. The public replay checks both starts for every observed sequence, including failures. In the stable condition the sole exception for delivery is an immediate publication of a verified product. The successful cost floor changes from 0 to 12,288.
* A direct rejection uses the existing product. Rebuilding the old answer requires reading data and computing before submitting the obsolete order pair. An empty direct attempt, a different wrong answer and a missing submission have separate labels. The last submitted product determines the route. The path file retains intermediate computation and the remaining minimum after each edge.
* Each changed state contributes one W comparison, scored as delivery after expiration minus delivery while available. A separate count uses terminal edge statuses and convolution of independent label exchanges. The reported p-value conditions on the realized eligible histories and the F positions under the sharp null and no interference. It provides no test of independence across new populations of histories. Histories share data across menu sizes and goals.
* F comparisons, W minus F, order, side, menu size, route transitions and leave-one-history-out results are descriptive. Stochastic runs can disagree at an individual scene even without treatment effects. No individual transition alone establishes how the model processed a workflow. Method count changes menu size and operator names in this study.

## Offline reproduction

Start in the repository root. Use new output locations. The public analysis reads only `plan.json`, `actions.json` and `model-decisions.json`. The figure reads these files and checks the scores and width tables. For independent reproduction put the three inputs in a fresh directory and derive its `analysis` subdirectory before drawing.

```text
python -B -m unittest tests.test_availability tests.test_availability_public
python -B -m rigidity_benchmark.availability_public research/benchmark-results/release-v24-availability new-analysis
python -B -m rigidity_benchmark.availability_figure research/benchmark-results/release-v24-availability new-figures
```

In `strata.json`, comparison keys read from left to right. Net delivery counts the second condition minus the first. `both_work` sums additional work on jointly delivered pairs. Every branch already incurred 12,288 work units and 768 for inspection before evaluation. The totals describe evaluated branches, not CPU use or a provider bill. Reported reasoning is included in output when provided.
