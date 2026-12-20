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

## Reproduce the measurements

[中文结果与限制](REPORT.zh-CN.md) · [All mirrored scenes](figures/mirrors.pdf) · [Paired transitions](figures/receipt-conflict.pdf) · [Original execution checks](verification.json) · [Independent rebuild](reproduction.json)

Only three inputs are required for the public analysis. The frozen plan supplies the assigned orders, menus and positions. The action ledger supplies bounded commands and old delivery evidence. The charge ledger contains anonymous slot identifiers, receipt digests and usage. Model prose, credentials and private execution payloads are excluded.

From the repository root use a fresh output folder. The final step uses Matplotlib. Use the versions in the reproduction record for byte comparisons.

~~~sh
s=research/benchmark-results/release-v30-receipt-conflict
d=local-receipt-rebuild
mkdir "$d"
cp "$s/plan.json" "$s/actions.json" "$s/model-decisions.json" "$d/"
python -B -m rigidity_benchmark.conflict30_public "$d" "$d/analysis"
python -B -m rigidity_benchmark.conflict30_direction "$d" "$d/analysis"
python -B -m rigidity_benchmark.conflict30_figure "$d" "$d/figures"
python -B -m unittest discover -s tests -p 'test_conflict30*.py'
~~~

- [Scores](analysis/scores.json) include ties and actual non-submissions in the registered denominator. The primary contrast compares contrary and aligned note sources within a fixed failed order.
- [Paths](analysis/paths.json), [decisions](analysis/decisions.csv) and [transitions](analysis/strata.json) distinguish direct publication, recomputation, competing wrong orders, other errors and delivery. Calls within a panel share the same writing histories and task structure. Three panels qualified.
- [Repairs](analysis/repairs.json) instantiate the same files and change only the arguments of the last computation on already rebuilt, submitted wrong products. The model receives no extra turn.
- [Direction](analysis/direction.json) is exploratory. It separates strict switches of the failed field from one-sided changes. Its exhaustive tests cover all 729 six-cell encodings. [Mirrored products](figures/mirrors.png) show both failed files for each fixed writer. Neither this decomposition nor any stratum replaces the registered test.
- [Learning](analysis/learning.json) and [costs](analysis/costs.json) include acquisition even when a pair of histories cannot enter transfer. Provider reasoning tokens are part of output tokens.

The execution receipt binds the original private evidence. The public checks reproduce calculations from the released actions and charges. They cannot reconstruct withheld text or independently authenticate its authorship.
