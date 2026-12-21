# Does the old order survive a guaranteed publication step?

One new decision experiment uses the eight verified writer histories of [v40](../release-v40-symmetric-repair/README.md). The historical agent attempted two older releases and wrote its own procedure. Each writer completed at least one. Their old outcomes and notes stay fixed. This is a test of exposure to those saved texts on two fresh filesets. There is no second learning round.

## Why change the interface?

An agent that does not stage both files or forgets to publish cannot show which recipe it would submit. The [reversal audit](../identification-controls/note-reversal/README.zh-CN.md) documented many such comparisons. Here one native action selects a listed workspace, the file to read first, and one order for each stream. Its method is determined by that workspace. The [compiler](../../../rigidity_benchmark/bound_release.py) cannot see the target, workflow or arm. Every valid choice executes two reads there in the chosen order, a computation and a publication. A syntactically valid mistake produces a real wrong submission.

The catalog has already been inspected for 768 units. There is no rejected product at the start. Among four workspaces, the number of distinct processing methods ranges from one to four. Each of the four recipes has eight minimum-work routes per scene. Submitting costs 12,288 additional units regardless of correctness. This restricts the space of actions. We can measure directed recipe errors but cannot estimate voluntary inspection, omission of an individual read or work savings among valid routes.

## Locked test

Within each quartet the same underlying records and four products cover all four targets. Within each width, even the method-specific file bytes and workspace aliases stay fixed across targets. Only the public requirements change. Each scene presents four isolated positions in random order. The reference sees the catalog alone. The stable position also sees the writer whose old target matches. A sees the writer differing on west only, B the one differing on east only. No facts card, example, writer ID, arm label or other decision appears. Every writer has one stable and two changed appearances per width.

Let a be the product taught by A's old target and b the one taught by B's. For the actual product x, f(x) is +1 for a, −1 for b and zero otherwise, including no submission. If the reference delivers, the scene contributes f(A product) − f(B product). Otherwise it contributes zero. We retain all 32 scenes and report the sum divided by 64. A shared reference is counted once. If both make the same wrong product their directional contrast is zero. If both copy their respective obsolete products the contrast is +2.

The only primary test conditions on scene order, reference and stable positions. Independently exchange A and B inside each scene under the sharp null, with no cross-position interference. Sum the assignment probabilities for both tails including ties. Positive or negative direction requires a two-sided p at most .05. Fewer than six nonzero scenes cannot reach that threshold. Direction does not imply a net loss. Report rescues and losses separately. Reused authors, two filesets and common tools limit generalization. There is no randomized interface comparison to v40.

See the [protocol](../../protocols/bound-release-v41.json), [allocation](plan.json) and [model-free qualification](qualification.json). Qualification outcomes come entirely from scripted controls.

## Results

[Chinese report](REPORT.zh-CN.md) · [Every product](figures/products.pdf) · [Scene ledger](analysis/decisions.csv) · [Verification](verification.json)

All 128 decisions produced real submissions. The reference and matched branches delivered 32/32 each. The two obsolete branches delivered 24/32 and 28/32. The registered direction was +12/64 with an inclusive two-sided p of 0.001953125. The number of losses happened to equal the signed total in this sample. This is a test of which product was submitted. Its p-value does not test an overall delivery gap.

## Reproduction

From the repository root, use Python 3.12 with matplotlib 3.10.8 for the figure. The following POSIX shell example creates a fresh output folder. All inputs are public. The physical diagnostic runs local event processors, with no agent calls.

```sh
src=research/benchmark-results/release-v41-bound-release
out="$(mktemp -d)"
cp "$src/plan.json" "$src/actions.json" "$src/model-decisions.json" "$out/"
python -B -m unittest tests.test_bound_release tests.test_bound41 tests.test_bound41_public tests.test_bound41_interventions
python -B -m rigidity_benchmark.bound41_public "$out" "$out/analysis"
python -B -m rigidity_benchmark.bound41_figure "$out" "$out/figures"
python -B -m rigidity_benchmark.bound41_interventions "$out" "$out/posthoc.json"
diff -r "$src/analysis" "$out/analysis"
diff "$src/posthoc.json" "$out/posthoc.json"
```

The CSV uses decimal 0, 1, 2, 3 for binary 00, 01, 10, 11. A 0 bit means replay before selection. A 1 bit means selection before replay. The left bit is east. Requests, original responses and private notes are excluded. [Reproduction hashes](reproduction.json) cover the prespecified score and its public analysis and figure, with the executor commit and hashes of the analysis code. Rendering bytes can vary with the local font and plotting environment. The separate [post hoc diagnostic](posthoc.json) checks every legal program with the stateful file processor and reports differences in reported token counts. Each stale arm uses the same no-note reference. Those comparisons are dependent.
