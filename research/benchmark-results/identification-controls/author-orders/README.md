# Two writers on the same two goals

[中文分析](REPORT.zh-CN.md) · [Earlier cohort](../../release-v31-receipt-visibility/README.md) · [Competing orders](../../release-v32-competing-visibility/README.md)

A written workflow that succeeds on one goal and fails on another need not reproduce its author's earlier product. A writer that produces the same answer twice could also be following a fixed default. To distinguish these events, use both target directions as rows, the two independent histories as columns, and the order of the final rebuilt submission as the entry. Each display and cohort stays separate. All missing entries remain in the denominator.

These are **exploratory diagnostics**. Neither cohort was randomized against the other. Each of the two released studies retains its own allocation, scope and primary endpoint. In particular, the rejected order equals the stale source in v31 and differs from it on both arguments in v32.

## Reproduce without models

Run at the repository root with a fresh destination. Public actions suffice for the two grids and source counts.

```sh
python -m rigidity_benchmark.paired_author_orders research/benchmark-results/release-v31-receipt-visibility reproduced/v31.json
python -m rigidity_benchmark.paired_author_orders research/benchmark-results/release-v32-competing-visibility reproduced/v32.json
python -m rigidity_benchmark.history_order_audit research/benchmark-results/release-v32-competing-visibility reproduced/public-origin-v32.json
```

[Independent reconstruction](verification.json) records the public input and output digests. To reproduce the last table in the Chinese report, run the following from the directory with the two reconstructed files.

```python
import json
from pathlib import Path

for file in ("v31.json", "v32.json"):
    roster = json.loads(Path(file).read_text(encoding="utf8"))["records"]
    for display, scenes in roster.items():
        for orders in ((0, 3), (1, 2)):
            pairs = [(r, j, y) for r in scenes
                     for j, y in enumerate(r["goals"]) if y in orders]
            fixed = [(r, j) for r, j, y in pairs
                     if all(row[j] == y for row in r["grid"])]
            writers = {r["writers"][j] for r, j in fixed}
            print(file, display, orders, len(fixed), len(pairs), len(writers))
```

[Private-text aggregate](origin-v32.json) adds only counts. Its lexical indicators cannot be recovered from the public actions. The [public subset](public-origin-v32.json) is independently reproducible. The offline factual-control check constructed new inputs locally and made no model calls. No task bodies, workflows, wire payloads or raw responses are included.

## Proposed follow-up and counterexamples

[Design note](NEXT.zh-CN.md) · [Synthetic margins and sensitivity](factual-control.json)

No new provider outcomes are included. Three synthetic samples have identical old-target contrasts and factual controls, but lose eight deliveries, break even or gain eight. The code checks all 36 elementary transitions and 561 configurations of the paired signs. A single marginal contrast cannot establish net harm. Reproduce the examples with a fresh output path.

```sh
python -m unittest discover -s tests -p test_factual_note_margins.py
python -m rigidity_benchmark.factual_note_margins reproduced/factual-control.json
```
