# Does a completion checklist help an agent submit?

[Protocol](../../protocols/checklist-v37.json) · [Assignment](plan.json) · [Offline checks](qualification.json)

Reuse all 16 Gemini 3.5 Flash-Lite authors from v34, with fresh evaluation inputs.
Each has a stable goal and a goal reversing both stream orders. Within either goal,
four isolated decisions see the same two complementary examples and paid catalog.
F lacks the workflow and O includes the author's own workflow. The suffix 1 adds
a three-step checklist, while 0 leaves it empty. No order arguments are supplied
by the checklist.

The registered outcome is submission of any materialized product, comparing
F1 with F0 over all 32 scenes. Delivery, copying the old product, paired losses
and method diversity are separate descriptive outcomes. There are 16 reused
authors across four panels and no new learning episodes. The qualification
file contains only synthetic controls.

[Results in Chinese](REPORT.zh-CN.md) · [Figure (PDF)](figures/checklist.pdf) · [Observed paths](analysis/paths.json) · [Paired effects](analysis/strata.json) · [Costs](analysis/costs.json)

## Reproduction

Run with Python 3.12 from the repository root. The output directory should be new.
Only the last command needs Matplotlib. Figures are pinned to the version in
[the reproduction record](reproduction.json).

```sh
python -m unittest tests.test_plan_scaffold tests.test_checklist37 tests.test_checklist37_public tests.test_checklist37_edits
python -m rigidity_benchmark.checklist37_public research/benchmark-results/release-v37-checklist out37/analysis
python -m rigidity_benchmark.checklist37_edits research/benchmark-results/release-v37-checklist out37/analysis/edits.json
python -m rigidity_benchmark.checklist37_figure research/benchmark-results/release-v37-checklist out37/figures
```

The public reconstruction needs only [the plan](plan.json), [finite decisions](actions.json)
and [cost receipts](model-decisions.json). The scoring code checks the unique submitted
product against the goal. A second procedure reads executed edges and convolves
the 32 signed swaps to reproduce the exact tail count. Each output file is
created once. In a clean checkout the scripts regenerate the five primary
outputs, the exploratory edit table and the three figure files.

[Route edits](analysis/edits.json) are exploratory. For discordant delivery
pairs, try the successful final order in the failing plan, then the failing
order in the successful plan. If no terminal order can be read, leave this
diagnosis unknown. In a separate control try inserting one legal read at
each position, holding every original command fixed. An exact one-read match
requires an observed successful partner identical to the edited batch.
None of these edits changes a recorded outcome.

The [private verification summary](verification.json) covers the protected original
workflow, input bindings, actual provider receipts and a replay from the original
archive. Only the action vocabulary, numerical cost fields and integrity
digests are public. A reader can recompute all scores and diagnostics without
the original language data. The release cannot independently prove what
a model inferred or authenticate the private text from those fields.
[Source pins](source-manifest.json) and [offline checks](execution-qualification.json)
identify the execution version.
