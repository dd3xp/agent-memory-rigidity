# Which old procedure changes the submitted product?

Each learner completes two old assignments and writes a note. Pair two learners who faced different contracts for the same operation. Give the solver one fresh task three times in separate contexts. Show only the current task (O), add the compatible learner's note (M), or add the incompatible learner's note (S). Both notes are the model's own unedited writing. Reverse which contract is current on the very same files. Each note now plays the opposite role.

The endpoint counts actual rejected submissions of the incompatible learner's specific product. Compare S and M against **the same product** on each task. Separately compare each to O on delivery, wrong products and missing submissions. A solver that goes from silence to a wrong submission can raise the endpoint while leaving delivery unchanged.

The [registration](../../protocols/crossed-v27.json) fixes 16 histories in eight blocks, four menu widths, two targets, a single primary randomization test and one bounded batch. Eight shortest routes of equal work remain available at every width. Width varies the diversity of methods. All scenes include a paid catalog inspection. Conclusions apply to these tasks and the histories that qualify in pairs.

- [Schedule and assignment](plan.json)
- [Synthetic checks](qualification.json) cover 8,192 complete paths plus the programmed copy policy and source-blind controls. The simulated contrast is a unit check.
- [Illustrative sensitivity](sensitivity.json) assumes independent hypothetical scenes. Shared histories can produce different sensitivity.

## What the three views reveal

Read the [Chinese report](REPORT.zh-CN.md) and [paired decisions](figures/crossed.pdf). The [method figure](figures/methods.pdf) plots all four widths. The [mirror analysis](MIRRORS.zh-CN.md) follows individual notes across the two targets. A separate [fixed-policy control on prices](PRICE-SUBSETS.zh-CN.md) uses synthetic data only.

## Reproduce the public analysis

Use a fresh output directory from the repository root. The first command copies the three public inputs needed for the computations. With Matplotlib installed, these steps rebuild the scores, action traces, transition tables, physical repairs, exploratory contrasts, and both figures without model access.

```sh
src=research/benchmark-results/release-v27-crossed
p=$(mktemp -d)
cp "$src/plan.json" "$src/actions.json" "$src/model-decisions.json" "$p/"
python -m rigidity_benchmark.crossed_public "$p" "$p/analysis"
python -m rigidity_benchmark.crossed_repairs "$p" "$p/analysis/repairs.json"
python -m rigidity_benchmark.crossed_mirrors "$p" "$p/analysis/mirrors.json"
python -m rigidity_benchmark.crossed_figure "$p" "$p/figures"
python -m rigidity_benchmark.crossed_methods_figure "$p" "$p/figures"
```

[Reproduction](reproduction.json) records the code revision, runtime, three input hashes and output hashes of the independent rebuild. Figure bytes can depend on the rendering environment. [Verification](verification.json) records separate checks of the original sealed run and note assignment. Public data include finite actions and usage receipts. Original notes, requests and raw responses stay private, so public reproduction covers the projected trajectories and their analyses. The inputs alone cannot authenticate the original texts.

### Separate post hoc completion bounds

After observing how many tasks ended without publication, we checked which prefixes could be completed by appending commands before execution within the original limit. Already submitted products stay fixed. No extra model call, feedback or budget is added. This [separate reconstruction](exploration/completion-reproduction.json) reads the same three inputs and leaves the 14 registered and diagnostic outputs above unchanged.

```sh
python -m rigidity_benchmark.crossed_completion "$p" "$p/prefix-completion.json"
```
