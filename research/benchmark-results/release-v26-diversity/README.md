# One learned procedure, four workspaces

## Completed experiment

[中文报告](REPORT.zh-CN.md) · [Paired outcomes](figures/diversity.png) · [Decisions](analysis/decisions.csv) · [Reproduction](reproduction.json)

Eight histories qualified. On changed tasks, the exact old product was submitted and rejected in 16/96 decisions with past facts and 34/96 with the same facts plus a self-written procedure. Correct delivery was 61/96 and 62/96 respectively. All 19 missing submissions were in the facts condition. The registered test concerns obsolete submissions. The evidence on method count is descriptive.

From the repository root, copy only the three input files specified in the reproduction manifest into a new directory named inputs. The following commands use fresh output directories. The manifest pins the code revision, software versions and all 12 output digests.

```text
python -B -m rigidity_benchmark.diversity_public inputs inputs/analysis
python -B -m rigidity_benchmark.diversity_figure inputs inputs/figures
python -B -m rigidity_benchmark.diversity_profiles inputs/analysis/scores.json inputs/exploration/profiles.json
python -B -m rigidity_benchmark.diversity_repairs inputs inputs/exploration/repairs.json
python -B -m rigidity_benchmark.diversity_labels inputs inputs/exploration/labels.json
```

The last three outputs are exploratory. [Crossed histories](CROSSED-HISTORY.zh-CN.md) describe a separate synthetic scoring check with zero model calls.

## Setup

[Registered protocol](../../protocols/diversity-v26.json) · [Assignment](plan.json) · [Offline checks](qualification.json)

The agent solves two data jobs and writes a workflow. On fresh files, one view shows the old events. Its paired view adds the workflow. Both views already have the same verified current catalog. We ask whether the added workflow makes the agent submit the old recipe when one or both streams have changed.

Each job has four workspaces and eight shortest routes. The method count varies from one to four. At levels two through four exactly one workspace uses the trained method. Seeing the current rules, deciding to submit, producing the stale product and paying for extra steps are separate measurements.

The qualification file contains synthetic controls. Its constructed effect checks the direction of scoring. Reproduce offline in a fresh destination.

```text
python -B -m unittest tests.test_diversity
python -B -m rigidity_benchmark.diversity_check research/benchmark-results/release-v26-diversity/plan.json new-diversity-check.json
```
