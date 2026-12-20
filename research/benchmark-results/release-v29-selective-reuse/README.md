# Selective reuse after an observed change

[Registered protocol](../../protocols/selective-reuse-v29.json) · [Allocation](plan.json) · [Offline qualification](qualification.json)

The same recorded change may or may not invalidate a staged product. We hold the current rule and the number of acceptable recipes fixed across paired files. For each learned history we compare old facts alone with the same facts and the model's original procedure.

Each primary comparison contains four independent contexts. Both decisions in one memory condition must succeed at minimum further cost. A policy that always publishes or always recomputes scores zero. A policy that trusts the actual check and correctly rebuilds when necessary can score one.

This design measures selective action after reliable feedback. It does not measure spontaneous inspection or identify the content of internal memory. There is one registered endpoint with up to 32 paired comparisons nested in eight learning histories. Stable and double changes are descriptive controls. Method count varies with file representation. The number of shortest rebuild routes remains fixed.

## Check the design offline

Use Python 3.12 in the repository root and choose a new output path.

```sh
python -B -m unittest tests.test_selective_reuse_control tests.test_reuse29
python -B -m rigidity_benchmark.reuse29_check research/benchmark-results/release-v29-selective-reuse/plan.json local-check-29.json
```

The scripted comparison in the qualification file is a test fixture. It contains no provider decisions. Original notes, prompts, replies, transport records and credentials remain private.

## Reproduce the observed paths

[Chinese report](REPORT.zh-CN.md) · [Paired outcomes](figures/selective-reuse.pdf) · [Decision table](analysis/decisions.csv) · [Finite actions](actions.json) · [Request counts](analysis/costs.json)

The registered comparison uses one memory-order draw for both checks in each quartet. A positive difference means more joint successes with facts alone. The chart shows both decisions per condition at each method count. A dash would indicate missing enrollment. Treatment order, world order, rule, changed side, history and time splits are descriptive.

Run from the repository root on Python 3.12 with Matplotlib installed. Choose an empty output directory. These commands require no provider or private execution files.

```sh
python -B -m unittest tests.test_reuse29_public tests.test_reuse29_interventions
python -B -m rigidity_benchmark.reuse29_public research/benchmark-results/release-v29-selective-reuse local-v29/analysis
python -B -m rigidity_benchmark.reuse29_interventions research/benchmark-results/release-v29-selective-reuse local-v29/analysis/substitutions.json
python -B -m rigidity_benchmark.reuse29_figure research/benchmark-results/release-v29-selective-reuse local-v29/figures
```

The first analysis command reads plan.json, actions.json and model-decisions.json. The figure additionally checks the published scores and strata against a fresh reconstruction. [Reproduction record](reproduction.json) lists the input and output hashes from an isolated rebuild. Font and plotting library versions can affect rendered bytes.

[Secondary file checks](analysis/substitutions.json) evaluate two deterministic changes to submitted commands. One publishes an already verified result immediately. The other applies the current catalog orders at the last computation before publication. Both preserve refusals, invalid batches, missing submissions and early rejections. This is an offline diagnostic. It does not replace a model outcome or identify how a model would respond to a different prompt.

[Verification](verification.json) summarizes private checks of the original execution, arm masking, response identity, attempt ledger and file paths. Public data permit independent scoring of the released actions. They exclude provider text and learned procedures, so their provenance cannot be independently re-established from the public export alone.
