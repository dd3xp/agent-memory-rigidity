# When a failed receipt and an old workflow disagree

[Preregistered protocol](../../protocols/receipt-conflict-v30.json) · [Frozen schedule](plan.json) · [Physical checks](qualification.json) · [中文对照设计](../release-v29-selective-reuse/RECEIPT-CONFLICT.zh-CN.md)

The new task always requires correction. The environment first builds a wrong product on the actual new files. For each of two possible wrong products the agent sees either no note, a workflow learned under that same order or one learned under the other single-error order. Creating a replacement requires reading both files from one workspace and computing a new product.

The primary test counts a specific error in the submitted product, including rejected releases. Lost and rescued deliveries are separate outcomes. The four panels supply eight learning histories. The 192 possible transfer decisions are dependent comparisons, not independent replications.

## Offline qualification

Run from the repository root. No gateway is required. The synthetic adapter deliberately exercises a full directional shift. Its calibration numbers describe a test fixture.

~~~sh
python -B -m unittest discover -s tests -p test_conflict30.py
python -B -m rigidity_benchmark.conflict30_check research/benchmark-results/release-v30-receipt-conflict/plan.json qualification-local.json
~~~

Compare the second output with [qualification.json](qualification.json). The protocol pins the exact file bytes of the plan including its trailing newline. Qualification additionally checks the canonical JSON object digest without that newline.
