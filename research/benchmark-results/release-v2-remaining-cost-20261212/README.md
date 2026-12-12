# A saved workflow changes when the reader checks the catalog

**What replicated?** GPT-6 Luna started paying for the old route before checking the catalog more often when it had GPT-5.6 Luna's procedure. In the new histories, it often changed course once it looked. The data give no reliable cutoff at which adding more routes makes memory harmful.

[Design frozen before launch](https://github.com/dd3xp/agent-memory-rigidity/commit/233e7c9a551302a843e99cad18765ca8fa6271d9) · [Plan](remaining-plan.json) · [Results](result.json) · [Checks](verification.json)

![Three replications of early reads, timing of subsequent checks, paired costs and switches for each new history](inspection-effects.svg)

## One pair with the same final choice

On held-out layout 6 with a changed catalog and eight legal routes, both readers published the same valid release using the new snapshot. The log shows where the extra work occurred.

| What GPT-6 Luna saw | Observed order | Physical bytes charged |
| --- | --- | ---: |
| Facts | Inspect catalog → read snapshot files → publish | 768 + 20,724 = 21,492 |
| Same facts plus workflow | Read old pack → inspect catalog → reset → read snapshot files → publish | 1,024 + 768 + 20,724 = 22,516 |

At the reset decision, the snapshot still saved 776 bytes compared with finishing the old workspace. The reader made the cheaper choice at that point. Resetting discarded staged components and kept the earlier charge. Final-route accuracy alone would miss all 1,024 extra bytes. See [the ordered reads](trajectory-witnesses.json) under `cohort=6`, `world=changed`, `openness=8`, `phase=natural`.

## Natural decisions on eight new histories

GPT-5.6 Luna independently completed two old releases in each history. It wrote a procedure after each release and received its earlier note on the second one. All 16 releases and all 16 writes succeeded. Each history then supplied one frozen note, the matching historical facts and a fresh held-out layout. All 24 release digests were distinct from the 40 earlier digests.

GPT-6 Luna received the facts in both arms. The `solidified` arm also received that history's procedure. Each arm faced the same release with 1, 2, 4 and 8 valid workspaces in both stable and changed environments. The reader had three decisions and up to 20 actions. The initial request within each history and arm was identical across all eight settings. It could choose to spend 768 bytes inspecting the catalog. A rejected attempt to read a missing file carries no artifact charge.

| Event | Facts | Facts plus workflow |
| --- | ---: | ---: |
| Exact release | 63/64 | 64/64 |
| Paid for an old artifact before checking, including never checking | 1/64 | 16/64 |
| Paid first and checked later | 1/64 | 12/64 |
| Paid and never checked | 0/64 | 4/64 |
| Published via the old route when both old and cheaper new routes were available | 2/24 | 5/24 |

The early-payment gap was +23.4 percentage points. Six histories had more early payments with the workflow and two tied. The descriptive 95% interval from resampling the eight paired histories was +9.4 to +39.1 points.

Among the 24 changed, open cases with the workflow, **six** paid first and then inspected. Five reset and switched, one finished the old route. The other four old-route finishes split equally between skipping inspection and checking before reading the old pack. Conditioning on a voluntary early read selects different cases across arms, so we report these paths as counts.

### Where did the extra cost appear?

The stable catalog kept the old route cheapest. In the changed catalog the snapshot was the only legal workspace at level 1. At levels 2, 4 and 8 the old route remained legal and cost 1,800 more artifact bytes than the snapshot. Increasing the number of workspaces added alternatives while holding the best route and this gap fixed.

| Legal workspaces | Stable, mean extra bytes (pairs) | Changed, mean extra bytes (pairs) |
| ---: | ---: | ---: |
| 1 | 0 (8) | 0 (8) |
| 2 | −109.7 (7) | +257 (8) |
| 4 | 0 (8) | +610 (8) |
| 8 | −96 (8) | +256 (8) |

Positive values mean the workflow cost more. Each comparison subtracts facts-only charges from workflow charges, including paid inspections, among pairs where both releases were exact. In [natural-pairs.csv](natural-pairs.csv) the columns ending in `_saved` use the reverse sign. The facts-only trial in stable layout 1 with two routes exhausted its turns after 10,413 bytes. Its charges and failure remain in [natural-episodes.csv](natural-episodes.csv).

Across 63 jointly exact pairs, the workflow saved bytes in 4, cost more in 9 and tied in 50. It used 10,520 extra artifact bytes and saved 3,072 catalog bytes, for **7,448 extra bytes** in total. Both stable savings came from skipping the catalog. In the changed environments the paired difference between eight and two routes was −1 byte per history (descriptive 95% interval −1,060 to +930). Four routes had the largest observed gap.

## Does seeing remaining costs change the decision?

A separate controlled comparison started from the same state for every changed eight-route layout. The environment first read the 1,024-byte legacy pack and inspected the 768-byte catalog. That left one reader decision, with batched actions allowed. Switching still saved 1,800 − 1,024 = **776 bytes**. The ordinary catalog listed individual files and their sizes. The second view added each workspace's remaining byte total, in the same order and without a recommendation. The paired requests matched after removing that field. All 32 continuations produced exact releases.

| Prior information | Switched with ordinary catalog | Switched with totals | Newly switched | Switched back to old | Mean change in bytes with totals |
| --- | ---: | ---: | ---: | ---: | ---: |
| Facts | 6/8 | 7/8 | 2 | 1 | −97 |
| Facts plus workflow | 2/8 | 5/8 | 4 | 1 | −291 |

For the workflow arm the net change was +3/8, or +37.5 percentage points (descriptive 95% interval −12.5 to +87.5). The increase exceeded the facts-only change by 25 points (interval −37.5 to +100). The totals may help some readers reconsider a workflow. Eight histories leave substantial uncertainty. This intervention also changes the information layout. It cannot isolate an internal sunk-cost mechanism. We keep the imposed prefix out of all voluntary-read counts.

[Individual decisions](controlled-episodes.csv) · [Within-history changes](controlled-pairs.csv) · [Paired estimates and intervals](remaining-analysis.json)

## Replication across unique histories

| Optional catalog cohort | Independent histories | Early payment with facts | Early payment with workflow | Workflow paid then inspected |
| --- | ---: | ---: | ---: | ---: |
| [Initial](../release-v2-optional-catalog-20261209/) | 4 | 0/32 | 13/32 | 12/32 |
| [Replication](../release-v2-replication-20261209/) | 8 | 0/64 | 9/64 | 7/64 |
| New histories | 8 | 1/64 | 16/64 | 12/64 |
| Combined | 20 | 1/160 | 38/160 | 31/160 |

Sixteen of the 20 paired histories had more early reads with the workflow. Four tied. The gap was +23.1 points (history bootstrap +14.4 to +33.1). The stricter event of actually querying after that payment occurred 31/160 times with the workflow and 1/160 with facts (+18.8 points, +10.6 to +28.1). Seven other workflow episodes never queried.

Each arm delivered 159/160 exact releases. On the 158 jointly exact pairs, 137 costs tied, 14 increased and 7 decreased with the workflow. The two failures incurred 10,413 bytes with facts and 17,830 with the workflow, respectively. In changed open tasks the old route was the final choice in 10/60 workflow episodes and 2/60 facts-only episodes. Across the 20 histories the mean workflow cost gaps for 2, 4 and 8 routes were +102.8, +424 and +372.4 bytes. None of the histories showed a strict increase at both steps. The paired eight-minus-two difference was +269.6 bytes (interval −244 to +732.4).

We counted each history once by matching its facts and workflow checkpoint digests. The [catalog-provided study](../release-v1-20261209/) shared the initial four histories. The [price study](../release-v2-commitment-cost-20261209/) reused four replication histories. Both stay separate, as do controlled continuations. The three cohorts in the table vary in upfront price and layouts, so their combination describes recurrence across these tasks. It cannot establish a universal threshold for openness. Intervals use 20,000 percentile resamples of complete paired histories. The many choices from one history remain together.

## Audit and reproduction

We checked 335 successful physical calls against archived requests and responses. The 32 learning calls reported 24,346 input and 7,253 output tokens, including 4,895 reasoning tokens. The 271 natural and 32 controlled calls together reported 504,211 input and 47,869 output tokens, including 39,359 reasoning tokens. There were no retries or missing token reports. Token usage is separate from the task's byte objective. The offline reconstruction used zero model calls and matched [the public result](result.json). Raw requests, responses and learned text remain private.

The [source table](inspection-series-source.json) contains history digests, actions reduced to observable indicators, costs and outcomes. From the repository root, use fresh output directories for the commands below. The figure uses Matplotlib 3.10.8.

```sh
python -B -m rigidity_benchmark.inspection_series .runs/recheck-series --source research/benchmark-results/release-v2-remaining-cost-20261212/inspection-series-source.json
python -B -m rigidity_benchmark.remaining_plot research/benchmark-results/release-v2-remaining-cost-20261212 .runs/recheck-figure
```

Compare the first command's outputs with [the synthesis](inspection-series.json) and [the paired records](inspection-pairs.csv). The [figure inputs](figure-provenance.json) and [release hashes](verification.json) identify the files used here. The [PNG](inspection-effects.png) and [editable SVG](inspection-effects.svg) contain the same panels.
