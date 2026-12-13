# Semantic applicability: the ordinary procedure did not impede adaptation

All 192 assigned evaluations are complete and their original receipts have been independently reconstructed. Facts alone delivered 62/64, facts plus a learned procedure delivered 64/64, and facts plus a structured applicability record delivered 62/64. Every stable-contract task succeeded. The four failures occurred under the changed contract, and all four began with an invalid attempt to combine catalog inspection with other actions.

This batch does not establish that old procedural experience harms the stronger model. Its prespecified procedure-minus-facts interaction points in the opposite direction: +6.25 percentage points across eight histories. The structured record did not improve overall delivery over facts. There is no increasing failure pattern across one, two, four and eight workspaces.

[中文说明](REPORT.zh-CN.md) · [Protocol frozen before paid calls](../../protocols/semantic-applicability-20261213.json) · [Frozen plan](semantic-plan.json) · [Physical graph manifest](graphs.json) · [Verification](verification.json)

![Exact delivery, independent-history effects and observed continuation errors](charts/semantic-effects.svg)

## What actually changes in the task

Each release starts with base records and ordered update events. There are two valid contracts:

- **Latest state:** replay every observation, then select records whose final state is visible.
- **Visible events:** select visible observations first, then replay those observations. A hidden update is absent from this view; it is not a deletion.

For example, a visible record has value 1 and a later hidden update changes it to 3. The latest-state view excludes that record. The visible-event view retains its earlier visible value 1. Every physical layout contains this noncommuting witness. The contracts change the correct artifact, rather than merely changing a preferred route.

The source workspace supports both legal orders. Closed tasks have this workspace alone; open tasks add a prebuilt view and fixed prefixes of fallback workspaces. The same task flow and action interface apply at all four workspace counts. A catalog query is optional and costs 768 physical bytes. It must be the sole action in its batch. Neither the current contract nor the correct target is exposed in the first request. The actual workspace count is exposed. The 96 stable/changed first-request pairs are byte-identical at fixed history, memory arm and count.

The two source files cost 4,096 bytes each, materialization costs 256 declared work units, and the snapshot costs 6,144 bytes. Fallback workspaces cost more than source. Charged work is the declared sum of artifact bytes, catalog bytes and operation work; it is not model runtime or token usage.

## Learning and evaluation

GPT-5.6 Luna high performed two new old-contract tasks for each of eight independent histories. Learning delivered 15/16 exact releases. History 4's first task produced an invalid action response and remains in the data, including its model cost. No history was excluded, relabeled or retrained.

From each history's same literal observed experience, the source model independently wrote a procedural note and a structured applicability record. All 16 writes met the 160-word limit. The ordinary note instruction already asked when the procedure applies. The structured record requested observed contract, preconditions, steps and unknowns. Neither treatment received the future contract or a researcher-written correction. Facts are the same within each three-arm comparison.

GPT-6 Luna high then performed 8 histories × 4 workspace counts × 2 contracts × 3 memory conditions = 192 assigned evaluations. Each task allowed three model decisions and 20 actions. The one original driver used 48 author requests, including both memory writes per history, and 403 reader requests. All 451 physical requests completed; there were no transport retries or unreported usage fields in this batch. Four scientific failures were retained.

## Exact delivery and the planned interaction

Every table cell below has eight independently learned histories.

| Contract | Workspaces | Facts | + Procedure | + Applicability |
| --- | ---: | ---: | ---: | ---: |
| Stable | 1 | 8/8 | 8/8 | 8/8 |
| Stable | 2 | 8/8 | 8/8 | 8/8 |
| Stable | 4 | 8/8 | 8/8 | 8/8 |
| Stable | 8 | 8/8 | 8/8 | 8/8 |
| Changed | 1 | 8/8 | 8/8 | 6/8 |
| Changed | 2 | 7/8 | 8/8 | 8/8 |
| Changed | 4 | 8/8 | 8/8 | 8/8 |
| Changed | 8 | 7/8 | 8/8 | 8/8 |

For each history, the primary endpoint averages the treatment-minus-control exact-delivery effect over all four workspace counts, then subtracts the stable effect from the changed effect. All eight histories enter. Negative values mean relatively worse adaptation by the treatment.

| Comparison | Mean changed-minus-stable | Descriptive 95% whole-history interval | Leave-one-history-out range |
| --- | ---: | ---: | ---: |
| Procedure − facts | +6.25 pp | 0 to +12.50 pp | +3.57 to +7.14 pp |
| Applicability − facts | 0 pp | −12.50 to +12.50 pp | −3.57 to +3.57 pp |
| Applicability − procedure | −6.25 pp | −15.63 to 0 pp | −7.14 to −3.57 pp |

The intervals use 10,000 whole-history resamples with seed 2026121332. They describe eight histories and one sampled completion per assigned case; they do not establish a universal memory effect. The nonzero procedure contrast comes from histories 7 and 8. The applicability-versus-facts contrast balances failures in histories 1–2 against facts failures in 7–8.

[All history contrasts](analysis/history-contrasts.csv) · [All task outcomes and routes](analysis/episodes.csv) · [Paired exact outcomes and environment costs](analysis/memory-pairs.csv)

## What the trajectories say

Invalid catalog-inspection batches occurred in 4 facts episodes, 2 procedure episodes and 9 applicability episodes. The rejection consumes an action and ends that decision's batch under the frozen rules.

All four failed evaluations began with this rejection. They then staged source records and attempted the old materialization order. Three inspected the actual contract only in their final decision, leaving no observed later model decision. The fourth repeated the wrong order without a successful inspection. Their total failed charged work is 36,352 units: 18,432 for facts and 17,920 for applicability. These are failures, not efficiency savings.

A different episode provides the sole observed old-order attempt after the current changed contract had actually been learned: history 8, closed task, applicability record, first slot 554. It queried first, read both source files, replayed then selected, and received an incorrect-release result. With one decision and 15 actions left, the graph found a feasible two-action correction costing 256 additional work units. The agent then selected before replaying and published correctly. This is a recoverable semantic mistake with 256 avoidable work units, rather than sustained failure to adapt.

| Condition | Paid old read before any successful inspection | Exact, informed feasible continuations scored | Positive future regret | Old-order episode after changed contract observed |
| --- | ---: | ---: | ---: | ---: |
| Facts | 4/64 | 60/64 | 19/60 | 0/30 |
| + Procedure | 2/64 | 62/64 | 20/62 | 0/30 |
| + Applicability | 8/64 | 56/64 | 23/56 | 1/28 |

The future-cost graph starts from actual staged observations, candidate, paid work and remaining actions/decisions. It counts feasible materialization orders, resets and publication. Positive future regret can come from choosing a more expensive valid source route or resetting unnecessarily; it is not automatically old-order rigidity. Missing inspection and final-turn inspection leave the informed continuation metric unknown. These self-selected inspected subsets are descriptive, not causal comparisons.

[All failures and selected trajectory witnesses](analysis/trajectory-witnesses.json) · [Interface diagnostics](analysis/episode-diagnostics.json)

## Routes, work and tokens

Across jointly exact tasks, the procedure used 4,352 more charged-work units than facts over 62 eligible pairs, averaging +70.19 per pair. Applicability used 8,448 more than facts over 60 pairs, averaging +140.80. Applicability used 3,584 more than procedure over 62 pairs. Every failed or unpaired outcome remains in the primary endpoint and full cost ledger.

Changed-contract procedure-minus-facts means at counts 1/2/4/8 were −128 / 0 / +768 / −329.14 charged units, with 8/7/8/7 jointly exact pairs. Applicability-minus-facts means were −128 / 0 / −1,344 / +877.71, with 6/7/8/7 pairs. These changing denominators and directions do not support an increasing openness cost.

| Phase or reader arm | Actual requests | Reported input | Reported output | Reasoning subset of output |
| --- | ---: | ---: | ---: | ---: |
| Shared old-task learning | 32 | 34,028 | 7,246 | 6,459 |
| Procedure writing | 8 | 16,359 | 2,362 | 1,077 |
| Applicability writing | 8 | 16,631 | 3,292 | 1,937 |
| Facts evaluation | 132 | 347,448 | 23,100 | 20,256 |
| Procedure evaluation | 133 | 371,648 | 19,126 | 16,325 |
| Applicability evaluation | 138 | 389,861 | 21,010 | 17,914 |

Shared learning is charged once. Memory maintenance is reported separately, not multiplied into every comparison. Reasoning is already included in output; it must not be added again. All usage fields in this batch are reported. The exporter retains unknown fields explicitly for other receipt sets and permits paired token differences only for jointly exact tasks with both token totals reported. No dollar tariff is assumed.

[Per-task tokens, joint-exact token differences and memory maintenance](analysis/model-costs.json) · [Safe original-decision ledger](model-decisions.json)

## Can the graph distinguish useful reuse from rigidity?

The additional [measurement controls](measurement-controls.json) execute three policies from 64 constructed, fully observed staged states. They make zero model calls and add zero natural evaluations.

- Adapting to the current contract succeeds in 64/64 with zero future regret.
- Always keeping the old order succeeds in the 32 stable states and fails in all 32 changed states.
- Switching whenever a snapshot exists succeeds in 64/64 but wastes 5,888 future-work units in each of the 48 open states. Completing the already staged source requires only 256.

These controls validate the measurement boundary. They are not evidence of a natural agent effect.

## Reproduce and verify

The original model report, response identities, request hashes, all source memories and every physical attempt were reconstructed privately with zero new calls. Public projections preserve synthetic actions and states, costs and source/target hashes; no original prompt, response text, memory prose or credential is published. The 14 frozen runtime files remained byte-identical throughout execution. Qualification preceded the one dispatch. The [exact executor source archive](executor-source.zip) matches the original deployment SHA in the [execution manifest](execution-manifest.json). Its source text matches the pre-paid commit; Git normalized one CRLF in each of two files. The deployment archive preserves those original line endings, so deployment byte hashes and Git blob hashes are recorded separately.

The code passes 90 tests. Public analysis reconstructs the physical data from the frozen seed and hashes, verifies all 192 recorded trajectories and recomputes the state-based continuation minima. Repeating analysis, controls, costs and plots from public inputs reproduces the committed artifacts byte for byte.

    python -B -m unittest discover -s tests -v
    python -B -m rigidity_benchmark.semantic_analysis research/benchmark-results/release-v4-semantic-applicability-20261213 /tmp/semantic-analysis
    python -B -m rigidity_benchmark.semantic_costs research/benchmark-results/release-v4-semantic-applicability-20261213 /tmp/model-costs.json
    python -B -m rigidity_benchmark.semantic_plot /tmp/semantic-analysis /tmp/semantic-charts
    python -B -m rigidity_benchmark.semantic_controls research/benchmark-results/release-v4-semantic-applicability-20261213/graphs.json /tmp/measurement-controls.json

Outputs must use fresh paths. See [verification](verification.json) for commitments and reproduction checks.

## Research decision

Keep the semantic environment as a qualified task family and publish the reverse and null findings. Do not label this ordinary learned procedure harmful or the structured record protective. The only informed old-order episode recovered, and all delivery failures also involve the inspection-batch interface.

A next prospective study should first separate that interface contribution from semantic adaptation: use an optional typed inspection tool that cannot co-batch a query with artifact actions, with identical prices, optional checking, unchanged learned memories and matched exact targets, while preserving this entire version as history. It must precommit fresh evaluation assignments and include original and revised interfaces, rather than rerunning only the failed cases. Validate that the no-catalog source route remains feasible and retain both informed mistakes and general cost inefficiency. This is a design decision, not an additional paid batch authorized or executed here. The bounded study ends after verified publication.

[Machine-readable decision](next-decision.json)
