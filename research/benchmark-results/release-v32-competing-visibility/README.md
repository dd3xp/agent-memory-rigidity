# When a rejected action competes with a learned procedure

[Prospective protocol](../../protocols/competing-visibility-v32.json) · [Allocation](plan.json) · [File and graph checks](qualification.json) · [中文设计与反例](../release-v31-receipt-visibility/COMPETING-VISIBILITY.zh-CN.md)

Today the two streams require order 00. The environment processes them as 10 and obtains a real mismatch. One author previously learned 00, another learned 01. The displayed wrong answer I and the stale source J fail on different fields. The same files then support the reverse goal 01 with a real mismatch on 11. The two authors trade roles. Other panels rotate the affected stream and preserve this geometry across four levels of method diversity.

Each eligible directed goal has two blocks. Each block contains three isolated decisions using no note, the compatible author's note and the stale author's note, in the same randomized order. A single coin per goal assigns the failed arguments to one block. The other sees the same failure without its two arguments. All participants retain the current rule and can submit or repair the product.

Within each block count a rebuilt and published J under the stale note minus the same event with no note. Compare that difference when the arguments are hidden versus shown. A shift can come from either control behavior or note behavior, even with no change in delivery. The primary randomization test swaps entire blocks. The analysis must retain both directions of route and delivery changes.

The qualification files contain synthetic decisions for software checks. The fixed roster allows up to 24 learning and writing decisions and 192 transfer decisions, subject to 232 physical sends in total. An ineligible panel receives no replacements.

## Result

Gemini 3.5 Flash-Lite completed 216 provider requests. All four panels qualified. Each block used three separate decisions on the same directed goal. With the failed arguments hidden, no note and a compatible note each produced 29 deliveries out of 32. The stale note produced 12. In 12 of 18 paired losses relative to no note, the product actually published matched the stale author's training target. One decision went the other way.

The **registered display contrast** was +4/32. Stale minus no-note publications of J rose from 10/32 to 14/32 when the failed arguments were hidden. A whole-block two-sided randomization test gave p = 0.34375. Only one stale decision switched from rebuilding I to rebuilding J. These data leave the proposed amplification uncertain. The descriptive losses do not establish how the model used its note.

[中文报告](REPORT.zh-CN.md) · [Decisions](analysis/decisions.csv) · [Matched transitions](analysis/strata.json) · [Fixed-path corrections](analysis/repairs.json) · [Display comparison](figures/visibility.pdf) · [Mirrored goals](figures/orders.pdf)

## Offline reproduction

From the repository root, use a fresh output directory for each command. The renderer takes this release as input and checks its saved tables before drawing.

```sh
python -m rigidity_benchmark.compvis32_public research/benchmark-results/release-v32-competing-visibility reproduced-v32/analysis
python -m rigidity_benchmark.compvis32_figure research/benchmark-results/release-v32-competing-visibility reproduced-v32/figures
```

[Reproduction hashes](reproduction.json) cover the three public inputs and thirteen derived outputs. [Verification](verification.json) records the separate checks against the sealed originals. The release excludes private histories, native payloads and provider responses.

[Exploratory two-author comparison and factual controls](../identification-controls/author-orders/README.md)
