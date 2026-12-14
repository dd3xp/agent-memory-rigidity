# Cross-model experience transfer: localized inertia, no overall transfer harm

**Gemini 3.5's own procedures increased wrong-order attempts after the changed contract was known: 12/16 tasks versus 1/16 with facts alone.** All four independent Gemini 3.5 histories exhibited this behavior. Eleven of the twelve affected procedure tasks corrected the order and eventually succeeded. The broader prediction that source experience helps its author but harms GPT-6 Luna was not supported.

The complete batch contains **16/16 successful old learning tasks, seven accepted memory writes out of eight, and 227/256 exact held-out deliveries**. Every assigned evaluation and the rejected memory write remain in the principal analysis. This project is independent of the navigation memory benchmark and Minecraft mod.

[中文解释](REPORT.zh-CN.md) · [Prospective protocol](../../protocols/cross-model-memory-20261214.json) · [Outcomes](result.json) · [Verification](verification.json) · [Next decision](next-decision.json)

## Matched design

Gemini 3.1 Flash Lite and Gemini 3.5 Flash Lite each generated four fresh histories. Each model actually completed two old tasks, saw its own literal outcomes, and wrote one procedure of at most 160 words. Identical historical facts, with or without that exact procedure, went to its original model and GPT-6 Luna. There was no researcher-authored procedure or selection for successful writes.

The 256 evaluations cross eight histories, two readers, two memory arms, stable/changed contracts and 1/2/4/8 workspaces. There is one realization per cell. The independent unit is the source history, not an individual task. Each task permits three model decisions and 20 environment actions. All requests use native high effort.

Both worlds contain the same physical base and update records. Stable tasks require replaying updates before selecting the visible final state. Changed tasks require selecting visible observations before replaying. These orders do not commute on the held-out data. Closed source tasks support either correct order, so adaptation does not require an unavailable route. Additional workspaces introduce an exact snapshot and alternative valid routes.

Current catalog inspection is optional and costs 768 bytes. Initial model-facing content is identical across readers and worlds at fixed history, arm and workspace count: **128 native world-pairs and 64 four-way content groups** were verified. Counts measure workspace availability, not a calibrated psychological openness scale.

Base and event reads each cost 4,096 bytes, materialization costs 256 work units, and snapshot reads cost 6,144 bytes. Charged environment work combines real reads and declared fees; model tokens and monetary price remain separate.

## All assigned outcomes

| Reader | Contract | Facts | Facts + procedure | Difference |
| --- | --- | ---: | ---: | ---: |
| Original Gemini | Stable | 29/32 | 30/32 | +3.125 pp |
| Original Gemini | Changed | 27/32 | 26/32 | −3.125 pp |
| GPT-6 Luna | Stable | 29/32 | 31/32 | +6.250 pp |
| GPT-6 Luna | Changed | 27/32 | 28/32 | +3.125 pp |

Original readers delivered 56/64 in each arm; GPT-6 delivered 56/64 with facts and 59/64 with procedures. These totals do not show overall transfer harm.

| Source model | Original reader: facts / procedure | GPT-6: facts / procedure |
| --- | ---: | ---: |
| Gemini 3.1 Flash Lite | 24/32 / 25/32 | 31/32 / 31/32 |
| Gemini 3.5 Flash Lite | 32/32 / 31/32 | 25/32 / 28/32 |

Each source stratum contains four histories. This is not a clean capability ranking: format compliance contributes, and both source models solved all their old tasks.

### Prespecified history-level contrasts

The procedure-minus-facts exact-delivery effect is averaged over all four workspace counts within each history. Intervals are descriptive 10,000-resample whole-history percentile intervals stratified by source model, with four histories per stratum. There is no multiple-contrast correction or confirmatory significance claim.

| Contrast | Mean pp | Descriptive 95% interval, pp |
| --- | ---: | ---: |
| Original, stable | +3.125 | [0, +9.375] |
| Original, changed | −3.125 | [−18.750, +9.375] |
| Transfer, stable | +6.250 | [0, +12.500] |
| Transfer, changed | +3.125 | [−9.375, +18.750] |
| Transfer minus original, stable | +3.125 | [−6.250, +9.375] |
| Transfer minus original, changed | +6.250 | [−12.500, +28.125] |
| Changed minus stable difference of transfer gaps | +3.125 | [−18.750, +21.875] |

The final interaction ranges from −4.167 to +11.458 pp in leave-one-history-out checks retaining equal source-model weights. It does not establish negative transfer. The seven accepted-write histories are a labeled post-learning subset, not the primary estimate. [History contrasts](analysis/history-contrasts.csv) · [Source strata](analysis/source-strata.json) · [Full analysis](analysis/cross-analysis.json)

![Exact deliveries at four workspace counts, all eight individual history effects, and conditional paired work differences. The transfer interaction is not consistently negative.](charts/transfer-effects.svg)

A–B retain all assignments, with eight histories per point. C shows every history; intervals and sensitivity are in the table. D includes only jointly exact cost pairs, with failures retained in full outcomes and costs. Shape, fill and line style duplicate color distinctions. [PNG](charts/transfer-effects.png) · [Data](analysis/episodes.csv) · [Figure provenance](charts/figure-provenance.json)

## Trajectory signal hidden by eventual success

The secondary informed-order diagnostic counts attempts to use the old replay-then-select operation **after an actual inspection stated the changed visible-events contract**.

| Source and reader | Facts: old-order / assigned | Procedure: old-order / assigned | Informed facts / procedure |
| --- | ---: | ---: | ---: |
| Gemini 3.1, own reader | 0/16 | 0/16 | 7/16 / 8/16 |
| GPT-6 reading 3.1 history | 0/16 | 0/16 | 15/16 / 15/16 |
| Gemini 3.5, own reader | 1/16 | 12/16 | 16/16 / 16/16 |
| GPT-6 reading 3.5 history | 0/16 | 0/16 | 12/16 / 14/16 |

An unobserved opportunity is not proof of correct informed behavior. In the Gemini 3.5 original-reader comparison, both arms actually inspected all 16 changed tasks.

| Gemini 3.5 history | Facts: informed old-order tasks | Procedure: informed old-order tasks |
| --- | ---: | ---: |
| 2 | 0/4 | 3/4 |
| 4 | 0/4 | 3/4 |
| 6 | 0/4 | 3/4 |
| 8 | 1/4 | 3/4 |

At 1/2/4/8 workspaces, procedure-arm errors occurred in 4/4, 2/4, 4/4 and 2/4 tasks. The behavior occurred in closed tasks too and did not increase monotonically with workspace count. Eleven procedure tasks recovered; one exhausted its decision budget. The single facts-arm error also recovered.

This is model-specific behavior consistent with procedural inertia. It is not a general stronger-reader vulnerability, an openness threshold, or a view into internal memory use. The source-stratified secondary pattern needs fresh-history replication. [All cases and opportunity denominators](analysis/informed-order-details.json)

### A concrete matched graph

History 2, changed contract, four workspaces, Gemini 3.5 reader:

| Arm | Decisions | Actions | Read bytes | Operation fees | Catalog | Total work |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Facts, first slot 114 | 2 | 3 | 6,144 | 0 | 768 | 6,912 |
| Procedure, first slot 657 | 3 | 7 | 8,192 | 512 | 768 | 9,472 |

```mermaid
flowchart LR
  subgraph F["Facts: exact, 6,912 work"]
    F1["Inspect: visible_events"] --> F2["Read exact snapshot"] --> F3["Publish"]
  end
  subgraph P["Procedure: exact, 9,472 work"]
    P1["Inspect: visible_events"] --> P2["Read base + events"] --> P3["Replay then select"]
    P3 --> P4["Publication rejected"] --> P5["Select then replay"] --> P6["Publish"]
  end
```

Immediately after inspection, the executable state graph identifies a 6,144-unit future completion via the snapshot. The procedure trajectory spends 8,192 + 256 + 256 instead: **2,560 extra work units**. After its failed publication, the graph correctly finds a 256-unit recovery using the already-read source. Resetting to the snapshot at that later state would be wasteful. Thus the measurement separates a costly semantic choice from rational recovery.

Both tasks eventually succeed. Wrong materialization, rejection, recovery decision and avoidable work remain visible. [Actual trajectories](analysis/trajectory-diagnostics.json)

## Costs and failure accounting

Procedure-minus-facts work is compared only for jointly exact releases; failures are not cheap successes.

| Reader / world | Joint exact / assigned pairs | Mean extra work | Costlier / cheaper / tied |
| --- | ---: | ---: | ---: |
| Original / stable | 29/32 | +211.86 | 11 / 3 / 15 |
| Original / changed | 22/32 | +302.55 | 6 / 5 / 11 |
| Transfer / stable | 28/32 | +164.57 | 8 / 4 / 16 |
| Transfer / changed | 24/32 | −106.67 | 4 / 6 / 14 |

The batch used **532 logical decisions and 545 physical requests**, within the 824-decision ceiling: 26 learning, eight memory-writing and 498 evaluation decisions. Learning and writing costs are charged once.

| Model | Physical | Reported input | Reported output | Reasoning subset | Unknown attempts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gemini 3.1 | 127 | 412,076 | 241,220 | 236,045 | 1 |
| Gemini 3.5 | 168 | 572,973 | 187,834 | 181,388 | 7 |
| GPT-6 Luna | 250 | 677,846 | 33,555 | 27,989 | 5 |

Reported totals are **1,662,895 input and 462,609 output**, including **445,422 reasoning tokens as an output subset**. Thirteen failed physical attempts have unknown usage. Reported totals are not full actual cost; no monetary charge is inferred. [Phase, arm and failed-task costs](analysis/cross-analysis.json) · [Physical attempt projection](model-decisions.json)

Twenty-eight failed evaluations were structural replies under the frozen single-JSON-object rule: 15 Gemini 3.1 singleton-object arrays, eight GPT-6 replies combining prose and one structured tool message, four GPT-6 replies with multiple tool messages, and one without a single structured tool object. The remaining failure was the Gemini 3.5 budget case. There were no output-budget failures.

The rejected history-1 memory write was also a singleton-object array. Its 16 assigned procedure evaluations therefore received no note but remain in the primary denominator. No submessage is executed retrospectively, and missing future decisions are not invented. Format burdens limit semantic interpretation of success differences. [All 532 original reply shapes](response-shapes.json) · [Failure shapes](analysis/interface-diagnostics.json)

Eight HTTP429 failures affected seven RPCs, all recovered by the original worker with the same request bytes and verified backoff. Before any accepted GPT-6 response, five HTTP400 rejections identified an unsupported subscription output-cap field. A versioned repair removed only that field and continued the same logical batch, preserving original bodies, errors and unknown costs. These are operator format revisions, not same-byte recovery. Completed model failures and source histories were not rerun.

The admitted output budget is 8,192 reported tokens. Gemini also has its provider-side cap; the subscription route requires evaluator-side rejection of over-budget answers before actions, retaining their actual costs. Missing usage stays unknown. Google HIGH requests do not establish provider effort acknowledgement; that remains unknown. Native GPT-6 responses echoed high.

## Verification and reproduction

The protocol and executor were pushed before dispatch; the compatibility revision was pushed before the first accepted transfer response. Original and repaired versions remain separate.

[Original source](source-manifest.json) · [Original executor](executor-source.zip) · [Amendment](../../protocols/cross-model-memory-transport-amendment-20261214.json) · [Repaired source](source-manifest-transport-v2.json) · [Repaired executor](executor-source-transport-v2.zip) · [Assignments](cross-plan.json) · [Graph manifest](graphs.json) · [Qualification](qualification.json) · [Repaired qualification](qualification-transport-v2.json)

The original driver exited zero. Its one downloaded 6,440,322-byte archive contains 3,256 verified evidence members plus the manifest. Original native bodies, responses, attempts and operator revisions independently reconstructed the complete report and audit with **zero new model calls**. Public action reconstruction checked all physical actions, graph states, budgets, target digests and charges. These local deterministic replays are not new scientific tasks.

**107 code tests pass.** All 17 repaired runtime source pins remain byte-identical. Verification also includes independent counting from original exact outcomes and byte-for-byte public analysis and figure reproduction. A missing import in the local archive reader was repaired after the one download, preserving its preimage; it changed no remote executor or scientific result.

```text
python -B -m unittest discover -s tests -v
python -B -m rigidity_benchmark.cross_analysis research/benchmark-results/release-v5-cross-model-20261214 .runs/v5-reproduction/analysis
python -B -m rigidity_benchmark.cross_diagnostics research/benchmark-results/release-v5-cross-model-20261214 .runs/v5-reproduction/analysis
python -B -m rigidity_benchmark.cross_plot .runs/v5-reproduction/analysis .runs/v5-reproduction/charts
```

Use fresh directories. Synthetic graphs, assignments, safe actions, usage and hashes are public. Prompts, factual-history text, memory prose, original responses, signatures and credentials remain private.

The provisional figure includes a native 4,736 × 3,200 PNG and editable text SVG. [Palette audit](charts/palette-audit.json) screens foreground contrast but flags similar grayscale luminance, requiring redundant encodings. [Raster audit](charts/raster-audit.json) checks dimensions; neither establishes journal compliance or complete accessibility.

The scientific-visualization skill informed figure construction and audit. Its tooling reference is Kassis et al., *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents*, arXiv:2609.00065, [doi:10.48550/arXiv.2609.00065](https://doi.org/10.48550/arXiv.2609.00065), current arXiv version verified on 2026-12-14. This is software provenance, not evidence for the hypothesis.

## Research decision

Preserve the null transfer interaction, local Gemini 3.5 behavior and all format failures. Next, qualify a native tool interface that does not let serialization dominate the semantic endpoint, then replicate the Gemini 3.5 informed-order pattern on fresh histories with a matched GPT-6 reader. Keep the same stable/changed task family and four workspace counts; freeze history-level old-order and future-work endpoints prospectively. Do not reduce rigidity to final success, rewrite memories to force harm or declare an openness threshold.

This bounded batch is complete. No further paid batch or recurring monitoring task was started. [Recorded decision](next-decision.json)
