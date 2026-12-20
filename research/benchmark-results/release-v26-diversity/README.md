# One learned procedure, four workspaces

[Registered protocol](../../protocols/diversity-v26.json) · [Assignment](plan.json) · [Offline checks](qualification.json)

The agent solves two data jobs and writes a workflow. On fresh files, one view shows the old events. Its paired view adds the workflow. Both views already have the same verified current catalog. We ask whether the added workflow makes the agent submit the old recipe when one or both streams have changed.

Each job has four workspaces and eight shortest routes. The method count varies from one to four. At levels two through four exactly one workspace uses the trained method. Seeing the current rules, deciding to submit, producing the stale product and paying for extra steps are separate measurements.

The qualification file contains synthetic controls. Its constructed effect checks the direction of scoring. Reproduce offline in a fresh destination.

```text
python -B -m unittest tests.test_diversity
python -B -m rigidity_benchmark.diversity_check research/benchmark-results/release-v26-diversity/plan.json new-diversity-check.json
```
