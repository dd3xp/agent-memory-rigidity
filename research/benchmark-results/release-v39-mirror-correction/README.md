# One rejected file with two possible repairs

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
