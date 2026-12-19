# Matched-route pilot

[中文报告](REPORT.zh-CN.md) · [Verified outputs](verification.json) · [Paired outcomes](analysis/pairs.csv) · [Paths](analysis/paths.json) · [Full summary](analysis/summary.json)

**Completed.** Four fresh histories yielded 128 assigned evaluations and 84 correct deliveries. All 371 formal requests and 2,234 archive members were checked. Neither prespecified criterion for persistent or attenuated harm passed.

Among the 12 changed-rule pairs requiring processing at widths 2, 4 and 8, Gemini 3.5 Flash-Lite used the obsolete order 9 times with facts alone and 4 times with the additional procedure. Both arms processed data in 11 pairs (8 versus 4 obsolete orders). Deliveries rose from 1 to 7, while aggregate work rose from 103,680 to 106,496 units. No pair succeeded in both arms, so the paired cost of two successful deliveries is undefined. With a ready view available, obsolete orders changed from 4 to 3. The opportunity to bypass processing did not establish the cause of the reversal.

A [post hoc check](analysis/prefix-v7.json) aligns 9 of those 12 pairs on identical physical state, receipt, reads, feedback and cost before the final decision. Obsolete orders fell from 7 to 2 and submission attempts increased from 4 to 8. Selection into that state can depend on the memory condition. See the [earlier matched subset](analysis/prefix-v6.json) and [diagnostic checks](posthoc-verification.json). The original verification covers the primary analysis before the extra diagnostics.

The [last-decision branch check](../terminal-edits/) separately tests changing the operation order, appending a submission, or doing both within the existing action budget. These are offline alternatives to the observed ending.

## Reproduce from the repository root

Use a fresh output directory. These commands run offline.

```sh
python -B -m rigidity_benchmark.matched_analysis research/benchmark-results/release-v7-matched-route scratch/matched
python -B -m rigidity_benchmark.prefix_diagnostics research/benchmark-results/release-v6-native-order scratch/matched/prefix-v6.json
python -B -m rigidity_benchmark.prefix_diagnostics research/benchmark-results/release-v7-matched-route scratch/matched/prefix-v7.json
python -B -m unittest discover -s tests
```

## Original prospective design

[Decision rules](../../protocols/matched-route-v7.json) · [Schedule](cross-plan.json) · [Physical graphs](graphs.json) · [Offline checks](qualification.json)

This prospective follow-up tests whether the old-order difference persists when the cheapest route requires active processing. Four new Gemini 3.5 histories each face the same held-out records with and without their own procedure. Stable and changed tasks share the same initial request within each pair.

With two, four or eight workspaces, the identically named desk either supplies a view for 6,144 units, or supplies raw observations for 5,888 followed by a 256-unit ordering choice. The cheapest complete work is identical. The extra action and data content vary together. With one workspace both Gemini and GPT-6 Luna must process the source. This anchor is run once per reader, arm, world and history.

The formal ceiling is 412 decisions including learning, recording experience and the 128 assigned evaluations. All 19 source files shared with the [v6 native route checks](../release-v6-native-order/route-qualification.json) match their original bytes. The two additions implement and test this assignment. No extra paid probe. Scripted qualifications are separate from all natural outcomes.
