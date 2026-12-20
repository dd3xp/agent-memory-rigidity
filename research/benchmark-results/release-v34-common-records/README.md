# When a historical workflow redirects a lost delivery

A prospective test on new learning jobs and held-out files. Each of four independently generated panels has four workflow authors. All four positions in the same scene see the same eight actual old job records. One receives only those records. The others also get a workflow from a compatible author or one of two differently incompatible authors.

A wrong product alone does not tell us how it arose. Credit the primary directional contrast only when the records-only run delivers. Swapping two equally stale sources tests whether the lost deliveries follow the supplied source. One-sided default errors cancel, and both gains and losses remain visible. The [protocol](../../protocols/common-records-v34.json) specifies the sampling, failure and interpretation rules. The [earlier retrospective control](../identification-controls/order-fields/competing-loss.zh-CN.md) motivated this design and contributes no observations to the new test.

[Schedule](plan.json) · [Offline controls](qualification.json) · [Tests](../../../tests/test_common34.py)

```sh
python -m unittest tests.test_common34
python -m rigidity_benchmark.common34_check research/benchmark-results/release-v34-common-records/plan.json qualification-local.json
```

The qualification contains simulated outcomes from a copying fixture and a sensitivity calculation. Neither is an observed model effect.
