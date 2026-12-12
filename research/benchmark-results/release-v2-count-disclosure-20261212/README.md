# What changes when the agent knows how many routes exist?

With GPT-5.6 Luna's saved workflow, GPT-6 Luna tried the old route before checking the catalog in **7/32** tasks when it saw the route count and **2/32** when the count was hidden. With the same facts alone it checked first in **64/64** tasks. Three of the five additional early attempts occurred when just one route was legal.

**The evidence for a trend across open tasks is weak.** Only one of four independent histories contributed to the planned comparison of eight routes with two. The clearest distinction in these traces is between skipping a useful check in a changed environment and saving an unnecessary check in a stable one.

[Pre-run commit](https://github.com/dd3xp/agent-memory-rigidity/commit/53d171bbcd29507ae548547df503b1b73131c95b) · [Protocol](protocol.json) · [Schedule and graph minima](count-plan.json) · [Sanitized traces](result.json) · [Verification](verification.json)

![Early attempts by history and world, the change in the workflow gap, and paired differences in physical bytes](count-effects.svg)

## What the agent had to decide

The agent had to publish the exact eight-component release while reading as few bytes as possible. A route is a workspace that provides a complete solution. The catalog costs 768 bytes to inspect. The first pack on the old route costs 1,024 bytes. The agent could read files immediately, inspect the catalog at any time, switch workspaces after resetting its staged components, or finish without inspecting.

Each of four independent GPT-5.6 Luna histories began with two old releases. The model completed all eight, wrote a note after each, and received its first note on the second release in all four histories. We froze the four final notes. For each history, GPT-6 Luna faced one fresh release layout in 32 separate episodes with state reset between episodes.

- **Memory** · Both arms saw the same historical facts. The workflow arm also received the final learned note.
- **Information** · The shown condition added only `initial_legal_workspace_count` before the first decision. The reader retained this observation on later turns. The field gave no route names, prices, advice or signal identifying the world.
- **World** · In stable releases the old route (`wide`) was cheapest. In changed releases `snapshot` cost 1,800 fewer artifact bytes than `wide`. At one route the old workspace was unavailable in the changed world. At two, four and eight it remained valid. The extra choices did not increase the price gap.
- **Order** · We paired each layout at 1, 2, 4 and 8 routes in both worlds. Within a given world and route count, each of the four memory and information combinations occupied each position once across histories. Every evaluation allowed three decisions and 20 actions. No opening move was forced.

## The same shortcut helped and hurt

History 1, two legal routes, count shown. Both episodes with the learned note skipped the catalog and finished through `wide`. The two worlds led to opposite cost differences.

| World | Facts alone | Facts plus workflow | Workflow minus facts |
| --- | --- | --- | ---: |
| Stable | Inspect → wide · 23,555 bytes | Wide · 22,787 bytes | **−768** |
| Changed | Inspect → snapshot · 21,755 bytes | Wide · 22,787 bytes | **+1,032** |

The changed case saved the 768-byte inspection and gave up 1,800 bytes of artifact savings. With the count hidden on that same changed release, the workflow reader read the 1,024-byte pack, inspected, reset and switched to `snapshot`. It spent 22,779 bytes in total, **1,024 more than facts**. The switch fixed the final route while leaving the first read on the bill. The public `first_slot` values are 81 and 84 for stable, 135 and 129 for changed, and 138 and 132 for the hidden changed pair.

Inspection timing and final choice also came apart at eight routes. In history 2, slots 243 and 237, both arms saw the count and checked first. The workflow reader still used `wide` and spent 23,362 bytes against 21,562 for facts.

## Early attempts and actual charges

The primary endpoint asks whether the **first attempted artifact read** targeted the old workspace before any catalog inspection. Trying the old route without ever checking also counts. A rejected read can cost zero. Paid early reads require an actual old artifact charge before the first inspection.

| Count | Memory | Tried early | Paid early | Checked first | Paid then checked | Never checked | Exact releases |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hidden | Facts | 0/32 | 0 | 32 | 0 | 0 | 32/32 |
| Hidden | Facts + workflow | 2/32 | 2 | 30 | 2 | 0 | 32/32 |
| Shown | Facts | 0/32 | 0 | 32 | 0 | 0 | 32/32 |
| Shown | Facts + workflow | 7/32 | 6 | 25 | 1 | 5 | 31/32 |

Across the 32 workflow pairs, showing the count added five early attempts and removed none. One additional attempt was free. In the single-route changed case at slot 375 the environment rejected a read from the unavailable old workspace. The agent then checked the catalog and published through `snapshot` for the same 21,755 bytes as facts at slot 378.

Among the 12 changed releases per condition that kept the old route legal, the workflow reader published through it in **1/12 hidden** and **3/12 shown**. It paid early, checked and switched in 1/12 hidden and 0/12 shown. The facts reader always selected `snapshot` in these releases.

### The predeclared comparison

At each route count, average the stable and changed observations within each history. Take workflow minus facts and then shown minus hidden. The planned contrast compares that change at eight routes with the change at two. All behavior outcomes were observed, including the failed delivery.

| Routes | Early with workflow, hidden | Early with workflow, shown | Early with facts, either condition | Change in gap | Descriptive 95% range |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1/8 | 4/8 | 0/8 each | +37.5 pp | +12.5 to +50 pp |
| 2 | 1/8 | 2/8 | 0/8 each | +12.5 pp | 0 to +37.5 pp |
| 4 | 0/8 | 1/8 | 0/8 each | +12.5 pp | 0 to +37.5 pp |
| 8 | 0/8 | 0/8 | 0/8 each | 0 pp | 0 to 0 pp |

| History | 1 route | 2 routes | 4 routes | 8 routes | 8 minus 2 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | +50 pp | +50 pp | +50 pp | 0 pp | −50 pp |
| 2 | 0 pp | 0 pp | 0 pp | 0 pp | 0 pp |
| 3 | +50 pp | 0 pp | 0 pp | 0 pp | 0 pp |
| 4 | +50 pp | 0 pp | 0 pp | 0 pp | 0 pp |

The planned contrast averaged **−12.5 percentage points**, with a descriptive 95% range of **−37.5 to 0**. Using paid early reads gave the same eight-minus-two result. We enumerated all 256 ordered resamples of the four whole histories, keeping repeated conditions together. Identical outcomes produce a zero-width empirical range even when future histories could differ. Removing history 1 leaves zero for this contrast. The visible pattern at one route merits separate attention because the changed task also removes the old route there.

## Paired reading costs

Positive numbers mean that the workflow arm read more bytes than the facts arm on the same release. We include artifacts and the catalog. Each cell gives the mean difference over **four jointly exact pairs**, except the marked three-pair cell. The workflow arm's early attempt count in that world appears in parentheses, out of all four assignments. The facts arm had no early attempts.

| Routes | Hidden, stable | Hidden, changed | Shown, stable | Shown, changed |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0 (1) | 0 (0) | −256 (3) † | 0 (1) |
| 2 | 0 (0) | +256 (1) | −192 (1) | +258 (1) |
| 4 | 0 (0) | 0 (0) | 0 (0) | +258 (1) |
| 8 | +95 (0) | +450 (0) | 0 (0) | +450 (0) |

† History 4, slot 69, stable, one route, count shown. The workflow reader used all three decisions reading three old files, spent **15,538 bytes** and never published. Facts completed for 23,564 bytes. The failed episode remains in the behavior and usage totals. We excluded that pair from the cost comparison. This was the only delivery failure.

| Count | World | Jointly exact | Extra artifacts, sum | Extra catalog, sum | Mean total difference |
| --- | --- | ---: | ---: | ---: | ---: |
| Hidden | Stable | 16/16 | +380 | 0 | +23.75 |
| Hidden | Changed | 16/16 | +2,824 | 0 | +176.50 |
| Shown | Stable | 15/16 | 0 | −1,536 | −102.40 |
| Shown | Changed | 16/16 | +5,400 | −1,536 | +241.50 |

With the count hidden, workflow cost more in 3 pairs, saved in none and tied in 29. The mean was +100.125 bytes. With the count shown it cost more in 3, saved in 2 and tied in 26. The mean was +75.10 bytes. The denominators differ. Holding the workflow fixed and directly pairing disclosure against concealment on the 31 joint successes gave **−876 bytes in total** (−28.26 per pair). That includes 2,196 extra artifact bytes and 3,072 fewer catalog bytes. For facts the 32 disclosure pairs all tied.

The eight-minus-two comparison applied to physical costs was **+47.5 bytes** with a descriptive history range of **−390 to +627.5**. At eight routes, both changed-world cost gaps came from selecting the old route *after* inspecting. The frequency of early attempts alone misses these costs.

[128 episodes and graph minima](episodes.csv) · [64 memory pairs](memory-pairs.csv) · [64 disclosure pairs](disclosure-pairs.csv) · [History contrasts](history-contrasts.csv) · [All cells and descriptive intervals](count-analysis.json)

## Scope and reproducibility

The 128 evaluations share four source histories and four held-out layouts. A history and its layout vary together. The data cannot separate features of one note from features of its release layout or from ordinary model variation. This pilot does not establish an openness threshold or identify the reader's internal reasoning. The [earlier 20-history series](../release-v2-remaining-cost-20261212/README.md) remains a separate comparison.

The 12 new releases had distinct digests and no overlap with the 64 previously checked releases. The four factual-history digests were also disjoint from the previous 20. In all eight history-by-memory groups, deleting the single count field made all 16 first-request hashes within that group identical. All 32 visible stable and changed request pairs matched at fixed history, memory and route count. The 64 workflow episodes received their own saved notes. The other 64 received only their corresponding facts.

| Phase | Physical requests | Reported input tokens | Reported output tokens | Reasoning within output |
| --- | ---: | ---: | ---: | ---: |
| GPT-5.6 Luna learning | 18 | 14,616 | 3,838 | 2,591 |
| GPT-6 Luna evaluation | 261 | 420,668 | 37,436 | 30,320 |

All 279 requests completed at the recorded high effort. There were no transport retries or missing token fields. The 416-decision ceiling included learning and note writing. A second offline reconstruction against the original receipts matched the public result with zero additional model calls. All 29 unit tests passed.

The published traces retain validated tool outcomes, attempted workspaces, charges and hashes. Model text, raw requests, notes and private execution records stay outside the public repository. Run these commands at the repository root to rebuild the five analysis files from the public result and render the figure into fresh directories. Plotting uses Matplotlib.

```sh
python -m rigidity_benchmark.count_analysis research/benchmark-results/release-v2-count-disclosure-20261212 out/count-analysis
python -m rigidity_benchmark.count_plot out/count-analysis out/count-figure
```

[Graphic in PNG](count-effects.png) · [Figure inputs](figure-provenance.json) · [SHA-256 checks](verification.json)
