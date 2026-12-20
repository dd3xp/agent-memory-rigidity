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

## Observed decisions and offline reproduction

[中文报告](REPORT.zh-CN.md) · [Individual scenes](figures/competing.pdf) · [Paired products and delivery changes](figures/contrasts.pdf) · [Bounded action table](analysis/decisions.csv) · [Integrity checks](verification.json) · [Reproduction hashes](reproduction.json)

The files below can be rebuilt without an account, network, note text, or model response. From the repository root run the following Python code in an environment with Matplotlib. Use a fresh output folder. The file and figure hashes in the receipt were obtained in a clean checkout of its recorded analysis commit. Renderer, font or compression differences may change figure bytes on other systems.

```python
from pathlib import Path
from shutil import copyfile
from rigidity_benchmark.runner import save
from rigidity_benchmark import (
    competing_public, competing_figure, competing_contrasts,
    competing_paths, competing_repairs,
)

src = Path("research/benchmark-results/release-v28-competing")
out = Path("local-rebuild-28")
out.mkdir()
for name in ("plan.json", "actions.json", "model-decisions.json"):
    copyfile(src / name, out / name)
print(competing_public.derive(out, out / "analysis"))
save(out / "analysis/publications.json", competing_paths.derive(out))
save(out / "analysis/repairs.json", competing_repairs.check(out))
competing_figure.render(out, out / "figures")
competing_contrasts.render(out, out / "figures")
```

[Scoring](analysis/scores.json) uses the assignment as registered. [Breakdowns](analysis/strata.json) include every eligible panel. [Publication counts](analysis/publications.json) and [fixed-route repairs](analysis/repairs.json) are diagnostics. A repaired input is a hypothetical action. [Learning](analysis/learning.json), [work](analysis/paths.json) and [usage](analysis/costs.json) keep costs on failed decisions. The public action alphabet and accounting fields support outcome reconstruction. Only the private audit has access to the actual written notes, native bodies and identity checks.

## When do two recipes produce the same result?

[Fixed-command control](FILE-EQUIVALENCE.zh-CN.md) · [Figure](exploration/equivalence.pdf) · [Data](exploration/file-equivalence.json)

This separate offline analysis moves hidden records within each identity and executes the original commands on the resulting files. The two layouts accepting exactly two recipes give 14 and 29 deliveries in the East-stale position. Only the strict layout was presented in the original study. This post hoc control changes no registered outcome.

[Proposed selective reuse control](SELECTIVE-REUSE.zh-CN.md) pairs the same nominal rule change with two real verdicts. The [offline fixtures](exploration/selectivity-checked.json) use no live decisions.
