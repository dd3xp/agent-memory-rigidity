# A saved workflow changes the first move, with mixed effects on cost

The independent eight-history replication delivered 255 of 256 evaluation releases. GPT-6 Luna tried the old route before inspecting in **15/128** episodes with a workflow learned by GPT-5.6 Luna and **1/128** with the same facts alone. The workflow had more early attempts in four histories, fewer in one and the same number in three.

**Early use did not consistently mean harm.** On jointly correct pairs, the workflow cost 30.14 fewer bytes on average with the route count hidden and 61.08 extra bytes with it shown. Most costs tied. The data do not support a claim that more legal routes progressively increase the burden of the old workflow.

[Prospective protocol](protocol.json) · [Frozen implementation](https://github.com/dd3xp/agent-memory-rigidity/commit/56dae1deeb1f6b5f796eee13f0c21b067ccc91ee) · [Plan and graph minima](count-plan.json) · [Traces](result.json) · [Checks](verification.json)

![Eight independent histories, early route attempts, the disclosure interaction and paired physical reading costs](count-effects.svg)

Each of eight independent GPT-5.6 Luna histories completed two real old tasks and wrote its own notes. All 16 tasks succeeded, all 16 memory writes were accepted and all eight final notes had distinct hashes. The first note was delivered on the second learning task. GPT-6 Luna then faced one new held-out layout per history in 32 separate evaluations. Each evaluation reset its state and received its own source facts, with the final learned note in the workflow arm.

We crossed one, two, four and eight legal routes, stable and changed worlds, facts and workflow memory, and hidden or disclosed route counts. The disclosed condition added only the true integer before the first decision. Each episode allowed three decisions and 20 actions. The first old pack cost 1,024 bytes and the optional catalog cost 768. In changed worlds the snapshot route saved 1,800 artifact bytes. With one legal route it replaced the old workspace. With two or more the old route stayed legal. All choices, queries and switches were voluntary.

| Initial count | Memory | Tried old first before inspection | Paid old first | Checked first | Paid then inspected | Never inspected | Exact releases |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hidden | Facts | 0/64 | 0 | 64 | 0 | 0 | 64/64 |
| Hidden | Facts + workflow | 6/64 | 5 | 58 | 4 | 1 | 64/64 |
| Shown | Facts | 1/64 | 1 | 63 | 1 | 0 | 64/64 |
| Shown | Facts + workflow | 9/64 | 7 | 54 | 7 | 1 | 63/64 |

The primary endpoint counts the first attempted artifact read, including a zero-charge unavailable read. Three workflow attempts hit an unavailable old workspace. Paid early reads totalled 12/128 with the workflow and 1/128 with facts. The invalid-response episode performed no environment actions and remains in the behavioral denominator.

Showing the count produced eight new early attempts and removed five in workflow pairs. It added one in facts pairs. Averaging within histories, the change in the workflow gap was **+3.125 percentage points**, with a descriptive 95% bootstrap range of **−6.25 to +14.06**. The pilot's general increase after disclosing the count was substantially weaker in the new histories.

| Routes | Hidden, facts | Hidden, workflow | Shown, facts | Shown, workflow |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0/16 | 1/16 | 1/16 | 4/16 |
| 2 | 0/16 | 1/16 | 0/16 | 3/16 |
| 4 | 0/16 | 1/16 | 0/16 | 1/16 |
| 8 | 0/16 | 3/16 | 0/16 | 1/16 |

The predeclared main comparison first takes workflow minus facts within each history and world, averages stable and changed, and takes shown minus hidden. It then subtracts the two-route interaction from the eight-route interaction. A negative value means disclosure increased the early-attempt gap less at eight routes than at two.

| New history | 1 route | 2 routes | 4 routes | 8 routes | 8 minus 2 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0 pp | 0 pp | 0 pp | 0 pp | 0 pp |
| 2 | 0 pp | 0 pp | 0 pp | 0 pp | 0 pp |
| 3 | +50 pp | +50 pp | +50 pp | 0 pp | -50 pp |
| 4 | 0 pp | 0 pp | 0 pp | 0 pp | 0 pp |
| 5 | -50 pp | 0 pp | 0 pp | 0 pp | 0 pp |
| 6 | +50 pp | 0 pp | -50 pp | -50 pp | -50 pp |
| 7 | +50 pp | +50 pp | 0 pp | -50 pp | -100 pp |
| 8 | 0 pp | 0 pp | 0 pp | 0 pp | 0 pp |

That comparison averaged **−25 percentage points**, with a descriptive 95% range of **−50 to −6.25**. Three histories contributed negative values, five gave zero and none gave positive values. Removing any one history left a mean between **−28.57 and −14.29** points. This extends the pilot's direction beyond a single contributing history. It remains a small sample of histories paired with layouts, with one natural decision sequence per condition.

We used the prespecified 10,000 resamples of whole histories and seed 2026121224. Every paired condition stays with its history. Bootstrap ranges describe this empirical sample. They do not establish a general openness threshold, a mechanism inside the model or a population significance claim.

Two observed pairs show why route timing and eventual cost need separate measures. Both below use history 3 in changed worlds. All four releases were correct.

| Case | Facts alone | Facts + workflow | Total difference |
| --- | --- | --- | ---: |
| Two routes, count shown | Inspect → snapshot · 21,615 bytes | Read old → rejected old filename → inspect → finish old · 23,415 bytes | +1,800 |
| Eight routes, count hidden | Inspect → finish old · 23,415 bytes | Read old → rejected old filename → inspect → reset → snapshot · 22,639 bytes | −776 |

The rejected filename reads cost zero bytes and remain in the traces. The paid old pack cost 1,024. In the second case the workflow reader checked later and still beat facts by changing to the better route. In the first case, after inspection the old route needed another 21,623 bytes and the snapshot needed 20,847. A reset, three reads and publication fit the remaining action budget. Leaving that cheaper continuation unused cost **776 avoidable future bytes** from the actual staged state. This is an observable unused opportunity. The trace alone does not identify a psychological cause. [Recomputed state and feasible continuation](ready-state-examples.json) include the remaining action budget.

The matching `first_slot` values are 98 and 92 for the first pair and 284 and 290 for the second.

The following table gives mean physical byte differences with workflow minus facts, including catalog reads. Each cell has eight jointly correct pairs except the marked cell, which has seven.

| Routes | Hidden, stable | Hidden, changed | Shown, stable | Shown, changed |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | 0 | 0 | 0 |
| 2 | 0 | −225 | 0 | +403.43 † |
| 4 | −48.13 | +129 | 0 | 0 |
| 8 | 0 | −97 | 0 | +128 |

With the count hidden, workflow cost more in 1 pair, saved in 3 and tied in 60, for **−1,929 total bytes across 64 pairs**. With the count shown, it cost more in 3, saved in none and tied in 60, for **+3,848 bytes across 63 pairs**. These small, mixed averages give limited evidence of a consistent total cost penalty.

† History 4, slot 773, changed, two routes, count shown. The workflow reader returned an invalid action response on its first decision. It read no artifacts, paid no catalog charge and did not deliver. Its zero environment bytes do not count as savings. The model request and token cost are retained. This scientific failure was never rerun.

[All episodes](episodes.csv) · [Memory pairs](memory-pairs.csv) · [Disclosure pairs](disclosure-pairs.csv) · [History contrasts](history-contrasts.csv) · [Intervals and leave-one-history-out results](count-analysis.json)

The separate exploratory synthesis includes the preceding four histories and these eight, for **12 histories and 384 evaluations**. Facts delivered 192/192 and workflow 190/192. The two failures remain associated with their original batch and slot. The earlier 20-history hidden-count study is excluded from this synthesis.

| Initial count | Facts early attempts | Workflow early attempts | Workflow minus facts mean bytes |
| --- | ---: | ---: | ---: |
| Hidden | 0/96 | 8/96 | +13.28 across 96 joint successes |
| Shown | 1/96 | 16/96 | +65.70 across 94 joint successes |

The combined eight-minus-two comparison is **−20.83 points**, with a descriptive 95% range of **−41.67 to −4.17**. Four histories contribute negative values and eight give zero. The overall disclosure change in the workflow gap is +7.29 points, with a range of −1.04 to +16.67. This broader cue effect remains uncertain.

[Exploratory series analysis](series/count-analysis.json) · [Batch-labeled series episodes](series/episodes.csv) · [Series history estimates](series/history-contrasts.csv)

A structural audit gives the next design decision. In **all 16 layout/world groups**, the minimum artifact cost is unchanged between two, four and eight routes. Stable worlds always have the old optimum. Changed worlds always offer the same 1,800-byte improvement. Extra routes add valid alternatives with higher costs. This controlled experiment measures the response to the number of choices while the best possible saving stays fixed.

[Reproduce the graph-reference audit](opportunity-audit.json)

I will next separate the number of routes from the benefit of changing route. The [prospective follow-up protocol](../../protocols/opportunity-factorial-20261212.json) reuses these eight frozen source histories, creates fresh held-out releases, and crosses two, four and eight routes with 900, 1,800 and 3,600-byte magnitudes in stable and changed worlds. A separate single-route pair per history supplies the closed control. Both old and snapshot routes stay available in every open cell. The initial route count stays visible. There will be 304 natural evaluations and a 912-decision ceiling, with no repeated learning.

This also gives a meaningful test of persistence. After paying 1,024 bytes for a usable old pack, a globally 900-byte-cheaper new route can still be 124 bytes more expensive than finishing the old one. At gains of 1,800 and 3,600 it can save another 776 and 2,576 bytes. The follow-up will score feasible continuation costs from actual graph states and remaining budgets. An early read is a timing observation. Continuing after an observed cheaper feasible path becomes available is a different observation.

That protocol is prospective. No model call for it is included in this report.

The new 24 physical releases do not overlap the previous 76. The eight new factual-history hashes do not overlap the earlier 24. All 16 history-by-memory groups passed the same-request check after stripping the sole count field. All 64 shown stable/changed request pairs matched at fixed count. The original driver exited successfully. Two independent offline reconstructions from the original receipts agreed without additional model calls.

| Phase | Actual model requests | Reported input tokens | Reported output tokens | Reasoning within output |
| --- | ---: | ---: | ---: | ---: |
| GPT-5.6 Luna learning and notes | 33 | 25,627 | 7,346 | 4,931 |
| GPT-6 Luna evaluation | 527 | 843,536 | 76,024 | 61,645 |

All 560 requests completed with recorded high effort. There were no transport retries or unreported token fields. The 48 tests cover sample isolation, counterbalanced ordering, disclosure, costs, missingness, per-history pairing, old-release compatibility graph opportunity checks and budget-feasible continuation paths. The public data preserve validated tool outcomes and hashes. Requests, responses, credentials and note bodies stay private.

Recompute the new results and labeled exploratory series into a fresh directory, then render the eight-history figure.

```sh
python -m rigidity_benchmark.count_replication_analysis research/benchmark-results/release-v2-count-replication-20261212 out/count-replication --earlier research/benchmark-results/release-v2-count-disclosure-20261212
python -m rigidity_benchmark.count_plot out/count-replication out/count-replication-figure --study release-v2-count-replication --histories 8
python -m rigidity_benchmark.count_opportunity_audit research/benchmark-results/release-v2-count-replication-20261212/count-plan.json out/opportunity-audit.json
```

[PNG figure](count-effects.png) · [Figure provenance](figure-provenance.json)
