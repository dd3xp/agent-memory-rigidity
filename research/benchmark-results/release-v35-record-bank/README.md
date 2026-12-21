# Showing an old workflow and its supporting records

[Results in Chinese](REPORT.zh-CN.md) | [Decision table](analysis/decisions.csv) | [Models used](analysis/releases.json) | [Preregistered contrasts](../../protocols/record-bank-v35.json) · [Assignment](plan.json) · [Offline controls](qualification.json) · [Design limits](../identification-controls/record-bank/widths.zh-CN.md)

This study asks whether displaying worked records helps an agent recover correct delivery from a mistake specific to a supplied workflow. It holds the sixteen previously collected workflows and their four author panels fixed. The original [v34 study](../release-v34-common-records/REPORT.zh-CN.md) found no incorrect submissions with complete records. That observation motivates this comparison. Its outcomes do not enter the estimator.

## What changes

Four new file sets each have two adjacent target orders and two menus. A panel uses the two target orders it did not see in v34. During preflight, changing only file bytes produced 64 exact repeats of v34 inputs because the agent initially sees the catalog. Complementing both target bits uniformly removed those repeats without drawing new seeds. This was decided offline before any experimental call. Each of the 28 data-dependent packets in four full reference menus is new relative to 416 earlier seed sets. The shared anti-join index encodes the same duplicate positions in every set.

Each scene has four note conditions. F has no workflow, M has a matching workflow, E and W have a workflow outdated on the east or west side respectively. Every condition has three independent decisions. The record array is empty, masked or complete. Masking preserves all eight records and replaces both order arguments at every historical computation, including superseded steps. The old note itself never changes within a triplet. The complete and masked requests have equal byte lengths. Tokenization, salience of the mask and the length of the empty condition may differ.

## Reading the result

For E and W, count signed switches between delivery and the exact stale product from the supplied author. Subtract the corresponding switches involving the opposite-side error. The denominator is all 32 pairs, including failures to submit. Track failure to submit, matched and no-note performance and net deliveries separately. Randomization inference is conditional on the third slot and assumes no interference across calls. A positive directional difference must also include net recoveries from actual supplied-author products.

All eight shortest routes remain available. Methods vary in diversity. Panels A and C test one and four methods, B and D test two and three. This identifies the record manipulation within each triplet. The groups share no method count across these two sets. Width comparisons are descriptive.

## Offline checks

Run from the project root. No model requests or private notes are needed for the test fixtures.

```sh
python -m unittest tests.test_bank35 tests.test_bank_exposure
python -c "from rigidity_benchmark.bank35_check import qualify; from rigidity_benchmark.bank35_design import plan; from rigidity_benchmark.runner import load; from pathlib import Path; assert qualify(plan()) == load(Path('research/benchmark-results/release-v35-record-bank/qualification.json'))"
```

## Reproduce the published analysis

Run the commands below from the repository root using a fresh destination. The figure needs Matplotlib. The cost inventory uses the public release folders for versions 1 through 35, counting the authoring calls only in their original study. Neither the analysis nor the tests need model access.

```sh
python -m unittest tests.test_bank35_public tests.test_bank35 tests.test_bank_exposure tests.test_common34
python -m rigidity_benchmark.bank35_public research/benchmark-results/release-v35-record-bank output35/analysis
python -m rigidity_benchmark.bank35_repairs research/benchmark-results/release-v35-record-bank output35/analysis/repairs.json
python -m rigidity_benchmark.release_inventory35 research/benchmark-results output35/analysis/releases.json
python -m rigidity_benchmark.bank35_figure research/benchmark-results/release-v35-record-bank output35/figures
```

The graph reproduces actions, product labels and work from the public commands. The physical repair checks hold each submitted path and its cost fixed while trying every final order. A separate exploratory check changes one failed workspace name across the proposed commands. That can change work and can execute steps that the observed run never reached. It does not change the registered endpoint.

The [reproduction record](reproduction.json) identifies the v35 inputs and outputs of this analysis. Private verification also checked the original bodies, historical record assignments, author texts and provider receipts. The public data cannot reconstruct the private prose or reauthenticate a provider response.
