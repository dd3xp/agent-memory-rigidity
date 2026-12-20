# Which error follows the available procedure?

[Prior rationale](../release-v27-crossed/COMPETING-SOURCES.zh-CN.md) · [Prospective protocol](../../protocols/competing-v28.json) · [Locked allocation](plan.json) · [Offline checks](qualification.json)

A target requires two processing orders. One history disagrees with today's East order, another with today's West order. Both are equally outdated in the number of changed orders. Each scene also has a compatible history, a two-stream mismatch and a no-history reference. Each position is a fresh context with the same inspected catalog, files and costs.

The primary comparison swaps the two single-mismatch procedures. It asks whether the *identity* of a real rejected product follows the history. The sign can change even when both positions fail and cost the same. Actual delivery gains and losses have their own paired counts against the no-history reference.

Four panels of four writers have a maximum of 32 scenes. The full budget is 48 learning decisions and 160 transfer decisions, with at most 224 physical sends. Failure of any writer to qualify excludes its entire panel from transfer. Preserve all learning costs. No replacement panel.

The initial 4,096 path checks, 625 target-only policies and 208 scripted decisions use no model calls. The scripted endpoint is a positive control only. Check the plan and offline qualification locally with Python 3.12 from the repository root.

```sh
python -B -m unittest tests.test_competing_notes
python -B -m rigidity_benchmark.competing_check research/benchmark-results/release-v28-competing/plan.json local-check.json
```
