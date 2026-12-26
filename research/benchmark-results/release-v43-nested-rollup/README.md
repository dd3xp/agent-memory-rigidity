# Can an old plan hurt when more products qualify?

[Preregistered analysis](../../protocols/nested-rollup-v43.json) · [Design and draw](plan.json) · [Offline checks](qualification.json) · [Matched ledgers](../identification-controls/rollup-tolerance/README.zh-CN.md) · [Why score reversals alone are ambiguous](../identification-controls/rollup-tolerance/accounting.zh-CN.md)

Six independent contexts each receive two old roll-up jobs. A single saved workflow is written after both outcomes. All evaluation requests are fixed before the first evaluation. A qualified history supplies its own note to one of two randomized slots for each new scene. The other slot has no note.

Both jobs use the same seven identities. When the target changes, a single edit of the old plan always suffices. The primary measure counts excess returns to that specific invalid plan. The secondary analyses track deliveries, first choices, and the contribution of changed acceptance criteria. The same tolerance change yields one through four valid plans on one ledger and one throughout on the other. The experiment has one decision per submission and no opportunity for a second submission.

The [frozen test of the design](../../../tests/test_rollup43_design.py) verifies naming, alignment and assignment. The 24,576 checks in the construction are deterministic acceptance evaluations, with zero model decisions.

## Observations

[Chinese report](REPORT.zh-CN.md) · [Paired decisions](analysis/pairs.csv) · [Scores](analysis/summary.json) · [Acceptance accounting](analysis/substitutions.csv) · [Figure](figures/choices.pdf)

All six Gemini 3.5 Flash-Lite histories qualified after two successful earlier jobs each. Among 48 matched changed scenes there were zero exact obsolete returns in either arm. The registered test has no discordance (two-sided p = 1). A saved workflow yielded 47 deliveries against 48 without it. The one loss used a different incorrect plan. Among 48 stable scenes the counts were 45 against 48. With no comparison failures, a delivery rescue was impossible in this sample.

On stable jobs with four valid plans, five of six workflow decisions selected the prior solution, compared with one of six without the workflow. All twelve delivered. This small descriptive contrast measures selection among equally acceptable choices. It supplies no evidence of a threshold at which reuse becomes harmful.

![Accepted alternatives and individual submissions](figures/choices.png)

## Reproduction

Run these commands from the repository root with an empty destination. Python 3.12 and Matplotlib 3.10.8 were used for the recorded run. The numerical analysis uses the standard library.

```sh
src=research/benchmark-results/release-v43-nested-rollup
out=local-v43-replay
mkdir "$out"
cp "$src"/plan.json "$src"/actions.json "$src"/model-decisions.json "$out/"
python -B -m unittest tests.test_native_transport tests.test_native_tools tests.test_rollup_geometry tests.test_nested_rollup tests.test_rollup_tolerance tests.test_rollup_accounting tests.test_rollup43_design tests.test_rollup43 tests.test_rollup43_public
python -B -m rigidity_benchmark.rollup43_analysis "$out" "$out/analysis"
python -B -m rigidity_benchmark.rollup43_validate "$out" "$out/analysis/reconstruction.json"
python -B -m rigidity_benchmark.rollup43_figure "$out" "$out/figures"
```

The [manifest](reproduction.json) pins the inputs, implementation and hashes from two clean, network-disabled replays. Each row of [the paired table](analysis/pairs.csv) records two decisions. Read bit strings as text in alphabetic stream order, including leading zeros. One selects the initially visible contribution. Zero excludes it. The [substitution details](analysis/accounting.json) use the corresponding internal stream order. The `credit_twice` and `choice_twice` columns are integer half-units summed over histories. The `operations` field counts seven processing operations per submitted plan.

The [verification receipt](verification.json) covers the private replay, including exact note delivery and response identity. Public reconstruction uses the admitted-note flags, the submitted plans and attempt records. Workflow words, provider identifiers and raw responses remain private, so public readers can verify scores but cannot independently audit note content or provider identity.
