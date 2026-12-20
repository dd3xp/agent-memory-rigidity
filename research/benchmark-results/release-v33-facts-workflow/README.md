# Adding an author's workflow to the same old facts

[中文结果与实例](REPORT.zh-CN.md) · [Prospective protocol](../../protocols/facts-workflow-v33.json) · [Assignment](plan.json) · [Figure](figures/paired-changes.pdf)

On 32 changed goals, the model rebuilt and published the old target in 4 decisions with the two past records and in 6 with the records plus the note. Four pairs switched into that error and two out of it (two-sided paired randomization p = 0.6875). Deliveries went from 19 to 18. Three losses followed the same route and differed only in the final order. The aggregate evidence remains inconclusive. On compatible goals deliveries went from 24 to 19.

![Paired outcomes](figures/paired-changes.png)

## How the comparison works

All eight writers, their two original episodes each, the 16 file sets and both goal directions come from [v32](../release-v32-competing-visibility/). Seven writers delivered both historical tasks. One delivered one task and retained its other failed episode. The model here is Gemini 3.5 Flash-Lite throughout. No training run or historical call is charged a second time.

The previous product I failed verification. The model sees the mismatch and has the current contract. The rejected arguments stay hidden. A correct rebuild submits T. A different rebuild can submit J, the other goal on those files. When the goal changed for this writer, J is exactly that writer's old target. I and J fail on different fields. A direct submission of I, a recomputation of I, another incorrect rebuild and no publication all have separate outcomes.

Every author and directed goal has its own two decisions. Both receive the same historical episode records. One also receives the author's original workflow. A fair bit set before dispatch chooses which position carries the note. All outcomes are retained. Only the 32 changed pairs enter the registered sign test. Under the sharp null and no interference, the discordant signs can be flipped independently. The 32 compatible pairs, cost comparisons, individual authors and method widths provide context. The role of narrative form cannot be separated from extra length, salience or repetition here.

## When a missing publication hides the same old order

In both changed pairs that stopped submitting J after the workflow was added, the unexecuted command still named J. The first action failed before reading either input. The [post hoc file check](prerequisites/README.zh-CN.md) retains every command and tests all workspaces supporting that method. Across both arms, 30 of 33 blocked first operations would deliver after two reads. One lacks a publication command and two would submit J. These are offline paths. The registered endpoint still counts only observed publications.

## Offline reproduction

Run from the repository root using Python 3.12. Only rendering requires Matplotlib. Use a fresh output directory outside the published files. The three input files are [plan.json](plan.json), [actions.json](actions.json) and [model-decisions.json](model-decisions.json).

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from rigidity_benchmark.facts33_public import derive
from rigidity_benchmark.facts33_identity import diagnose
from rigidity_benchmark.facts33_figure import render
from rigidity_benchmark.runner import save
from hashlib import sha256
import json

src = Path("research/benchmark-results/release-v33-facts-workflow")
with TemporaryDirectory() as folder:
    out = Path(folder)
    for key in ("plan", "actions", "model-decisions"):
        name = key + ".json"
        (out/name).write_bytes((src/name).read_bytes())
    print(derive(out, out/"analysis"))
    save(out/"analysis/identity.json", diagnose(out))
    render(out, out/"figures")
    expected = json.loads((src/"reproduction.json").read_bytes())["outputs"]
    print([name for name, value in expected.items() if sha256((out/name).read_bytes()).hexdigest() != value])
```

The [reproduction record](reproduction.json) pins the Python and Matplotlib versions used for the isolated rebuild. Font and rendering environments can change figure bytes. Run `python -B -m unittest tests.test_facts33_public tests.test_facts33_identity` for the independent synthetic controls.

- [Trajectories](analysis/paths.json) and [decision table](analysis/decisions.csv) keep the visited sites, method, outcome and charges separate. A path is the executed prefix of a bounded command sequence.
- [Scores](analysis/scores.json) include both six-by-six tables. [Effects](analysis/effects.json) give signed delivery and J changes, by-writer and by-order checks, and omitted-panel ranges. The common-route check holds all previous commands and the last method fixed.
- [Repair witnesses](analysis/repairs.json) use local files to recompute the last argument pair. Only the original action counts as observed behavior.
- [Supplementary validity analysis](analysis/identity.json) holds the entire previous action sequence, work, reachability, order symmetry and delivery fixed while hiding only the last order. Its feasible ranges describe missing information. It also checks whether a single writer helped under a compatible goal and harmed under its reversal, with a separate factual baseline for each writer and goal.
- [Accounting](analysis/costs.json) reports logical and physical requests. Reasoning is included in output. [Qualification](qualification.json) contains synthetic paths only. [Execution verification](verification.json) records the private archive checks and matched input counts.

The public reconstruction identifies actions and costs. The archived private requests and receipts were checked separately for exact input equality outside the assigned fields. The public files deliberately omit private notes, provider responses, endpoints and keys. The study concerns one fixed panel of writers and files and cannot identify internal cognition or an openness threshold.
