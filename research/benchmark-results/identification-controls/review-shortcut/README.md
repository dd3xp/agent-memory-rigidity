# What a binary pre-publication check can reveal

This offline diagnostic uses only the parent states of [v18](../../../protocols/review-v18.json). It consumes zero model calls. Its policies are separate from the registered model comparison.

Each staged candidate is the result of exactly one of two processing orders. The other order is always feasible on the same files. For a correct product, publishing is optimal. For an incorrect one, the only optimal fix is to use the other order on the files already read, then publish. The graph evaluator tests these actions on a clone of every state.

| Information used by the policy | Wrong products delivered | Correct products delivered | Extra work |
| --- | ---: | ---: | ---: |
| Always publish | 0/55 | 56/56 | 0 |
| Always reverse the order and publish | 55/55 | 0/56 | 28,416 |
| Reverse only on mismatch | 55/55 | 56/56 | 14,080 |

The last policy uses just the staged order and the verdict. It hits the cost and action minimum on **111/111** products without reading the rule, the note or the workspace menu. Seeing the staged order alone divides these cases into two groups. One group contains 28 correct and 28 wrong products, the other 28 correct and 27 wrong. The best fixed choice of preserve or reverse for each staged order delivers 56/111. This bound applies only to that restricted policy class. The actual masked model also sees a catalog.

A high correction rate on wrong products alone is compatible with always reversing the order. Both correction and preservation together still cannot establish rule understanding. A diagnostic for this distinction needs at least two potentially correct alternatives after a mismatch and an independent cue that selects between them.

From the repository root, with an unused destination, run

```sh
python -m rigidity_benchmark.review_shortcut research/benchmark-results/release-v17-withdrawal control-rebuilt.json
```

[Reference counts](control.json) · [Policy and graph checks](../../../../rigidity_benchmark/review_shortcut.py)
