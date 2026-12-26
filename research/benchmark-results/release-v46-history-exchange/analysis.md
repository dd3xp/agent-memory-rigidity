# Interpreting the third arm

[Registration](../../protocols/history-exchange-v46.json) · [Group projection](../../../rigidity_benchmark/price46_aggregate.py) · [Independent count check](../../paper/exchange_counts.py) · [Counterexamples](../../../tests/test_exchange_counts.py)

The following examples are synthetic. They fix how to read a gap before collecting the final comparison.

On one job with at least two solutions, let H denote exposure to a workflow acquired when the currently expensive solution was the sole valid answer. L denotes the other history. O denotes the invoice alone. On the next invoice H and L may exchange authors, as current prices change. Each history is identified by the solution accepted during acquisition, regardless of what its text says.

Let h, l and o be indicators that the decision in each arm yielded the exact expensive plan. The registered sum of h − l separates into two parts on the same jobs.

> Sum(h − l) = Sum(h − o) + Sum(o − l).

| Illustrative policy | H | L | O | H minus L | H minus O | O minus L |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Expensive history adds a costly choice | 1 | 0 | 0 | +1 | +1 | 0 |
| Cheap history prevents a costly choice | 1 | 0 | 1 | +1 | 0 | +1 |
| All arms select a salient costly plan | 1 | 1 | 1 | 0 | 0 | 0 |

In the first two rows the registered test sees exactly the same result. The third arm tells which history differs from the unassisted decision. Both contrasts use the same off observation. They cannot be treated as two independent repetitions.

A non-hit can be a cheaper choice, an intermediate plan, a rejected submission or no valid tool call. Only a joint delivery permits a comparison of delivered prices. The analysis separately records each pair's denominator, the common three-way denominator, all actual charges, accepted regret and the numbers of rescues and losses. For example, if H delivers at 34 and O fails, H adds a costly hit **and** a delivery. We record one rescue. This pair supplies no observed price difference among jointly delivered jobs.

When only A is feasible, the target indicator changes to the exact infeasible B. A cost of 34 can be optimal and therefore carry zero regret. Single-solution results never enter the primary sum.

## Reproduction boundary

The private verifier reconstructs assignments and task outcomes, then passes only verified decisions to the projection. The public counter needs eight anonymous cells, each grouping all eligible writer pairs under one tariff regime and one width. It reconstructs the conditional sign test, both off contrasts, delivery and price denominators and checks crossover margins. Block-direction totals and the leave-one-block-out range receive consistency checks. Recovering individual block effects, messages or model outputs from these totals is outside its scope.

A missing scene makes the complete-data procedure stop. Partial comparisons instead require compatible bounds. Failed delivery with a terminal record stays observed. A whole block excluded by the fixed acquisition rule never enters the held-out denominator.
