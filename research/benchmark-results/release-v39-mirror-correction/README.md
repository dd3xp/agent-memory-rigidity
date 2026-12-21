# One rejected file with two possible repairs

[中文报告](REPORT.zh-CN.md) · [All 96 terminal states](figures/repairs.pdf) · [Costs](analysis/costs.json)

Gemini 3.5 Flash-Lite submitted the stale writer's original order in 3/32
decisions with that workflow and 0/32 without it. Each change replaced
one error with another. The predeclared two-sided test gave p = 0.25.
Each match was order 00 under target 11 and came from one of two writers.
The 4 successful no-workflow cases all failed with the stale workflow,
but none of those failures matched the stale writer's order. Five other
cases improved. Only two control pairs allowed a full benefit-to-harm
reversal for the same author and neither exhibited it.

The visual uses W for the order complementary to the target. Within
each pair of columns, both target fields flip. The product already
rejected by the environment differs from either target in one field.

The [preregistered comparison](../../protocols/mirror-correction-v39.json) asks
whether a self-written workflow can redirect a repair toward the old goal.
A direct republication of the rejected product cannot match that goal.
The opposite workflow and the current answer are both one edit from the
visible failure. [Worked example and negative controls](../identification-controls/mirror-correction/README.zh-CN.md).

The [allocation](plan.json) covers eight new histories, with two old tasks
and a note per author. For each eligible panel, four method counts cross
two mirrored goals and three workflow conditions. Only the two slots
without the current workflow are swapped for the primary comparison.
The checklist is common to all conditions. The [file and graph checks](qualification.json)
use synthetic decisions exclusively. Their counts are not model outcomes.

## Offline fixture

Run from the repository root with Python on a clean checkout.

```sh
python -m unittest discover -s tests -p test_mirror39.py
python -m rigidity_benchmark.mirror39_check research/benchmark-results/release-v39-mirror-correction/plan.json qualification.local.json
```

Compare parsed JSON with the checked-in qualification. The public tree excludes
model replies, authored workflow text, credentials and live launch machinery.

## Rebuild from public decisions

Use an empty output folder. The graph, file witnesses and statistical
reconstruction use the standard library. Plotting needs matplotlib.
The commands below are for a POSIX shell at the repository root.

```sh
src=research/benchmark-results/release-v39-mirror-correction
out="$(mktemp -d)"
cp "$src/plan.json" "$src/actions.json" "$src/model-decisions.json" "$out/"
python -B -m rigidity_benchmark.mirror39_public "$out" "$out/analysis"
MPLBACKEND=Agg python -B -m rigidity_benchmark.mirror39_figure "$out" "$out/figures"
diff -r "$src/analysis" "$out/analysis"
python -B -m unittest tests.test_mirror39_public tests.test_mirror39 tests.test_mirror_correction
```

[Reproduction](reproduction.json) records the analysis revision and hashes.
Two isolated checkouts reproduced the ten analytical and graphical files.
Rendering bytes may differ on other platforms. [Verification](verification.json)
records the separate private audit of the archived files, bound notes, transmissions,
responses and actual tool parser. Public reproduction starts with the finite
commands and per-attempt usage. The raw provider responses and authored text
are excluded.
