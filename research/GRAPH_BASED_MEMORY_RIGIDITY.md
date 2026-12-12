# Interpreting memory behavior through feasible trajectory graphs

This measurement contract follows the [304-task opportunity diagnostic](benchmark-results/release-v3-opportunity-factorial-20261212/README.md). It separates the time at which an agent reuses a past route, the cost it can still avoid after observing the environment, and the direction of an inefficient continuation. These observations answer different questions.

A state contains the selected workspace, staged components, remaining actions, remaining model decisions and the catalog already observed. Artifact reads add coverage within one workspace and incur their actual padded file-byte charge. Reset discards staged coverage. Publication is a separate action that requires the complete target release.

Let `V(x)` be the least additional artifact cost of a legal completion from the actual state `x` within its remaining budgets. The solver returns no feasible value when no completion fits or no later model decision is available. A catalog query on the final turn supplies no observed post-query decision opportunity. Previously paid bytes are excluded from `V(x)`. The current staged components can still make the old route worth finishing.

| Observation | Definition | Supported interpretation |
| --- | --- | --- |
| Early old-route use | First attempted old artifact before inspection, with actual paid bytes separately | Reuse and checking order |
| Informed future regret | Actual future artifact bytes minus `V(x)` after a voluntary catalog has been delivered to a later decision | Inefficiency relative to a known feasible continuation |
| Old-route-directed regret | Positive informed regret while choosing the old workspace although its cheapest feasible completion costs more than `V(x)` | A suboptimal continuation aligned with the past route |

The third observation requires a cheaper available continuation and enough actions and decisions to take it. A global new-route advantage at the start is insufficient. After paying 1,024 bytes for a useful old pack, a 900-byte global saving can leave finishing the old workspace 124 bytes cheaper than switching. The implemented solver correctly returns zero future regret for that old-route continuation.

Generic future regret also detects unnecessary switching and ordinary planning mistakes. It does not identify memory rigidity on its own. A direct memory claim additionally needs a matched comparison against the same factual history without the explicit learned workflow. Voluntary inspection creates selected subsets and different reached states. Their conditional error rates cannot automatically be interpreted as causal effects of the note.

The diagnostic's 304 natural evaluations illustrate the distinction. The workflow arm made 16 early old-route attempts and facts made none. After inspection, positive future regret occurred in 4/150 scored workflow continuations and 3/152 factual continuations. Two old-route-directed events occurred in each arm. The prespecified paired high-versus-low opportunity contrast was +5.17 bytes with a descriptive 95% whole-history bootstrap interval from −450 to +465.5. This batch provides evidence of altered checking order and little evidence of systematic extra informed persistence.

The following reference policies calibrate the metric on the 152 frozen environment graphs. Every control begins at a constructed old-pack-plus-inspection state and uses legal graph actions. They are zero-model measurement checks. They are excluded from the natural experiment's 304 tasks, model-request count and empirical memory comparisons.

| Reference policy | Graph states | Positive future regret |
| --- | ---: | ---: |
| Keep the old route | 152 | 48 |
| Take the cheapest feasible continuation | 152 | 0 |
| Switch to the snapshot whenever available | 152 | 96 |

Keeping old progress is appropriately efficient in stable and low-gain states. Switching is necessary in the 48 changed high-gain states. Automatically switching is wasteful in the stable and 900-byte-gain states. The metric therefore penalizes particular costly trajectories rather than the name of the old or new route.

Public reconstruction uses the original padded compressed catalog packets bound to the plan committed before model execution. It checks graph availability, artifact prices, actual coverage, remaining budgets and the request hash for every decision state. The diagrams and costs can be rebuilt without exposing model text or learned notes. The charged environment bytes and the provider's token usage are reported separately.

The current experiment compares facts with facts plus one model-authored procedural note. Its route-count definition groups complete workspaces and ignores permutations of reads within the same workspace. These synthetic route counts do not establish a general degree of openness for unrestricted software work. Reusing the same eight source histories on new releases supplies another held-out layout per history and does not create eight additional independent learning histories.

The next scientific step should keep this graph contract as a measurement control and test semantic changes in workflow applicability with multiple memory representations. A useful prospective comparison would keep the old observations fixed while contrasting factual recall, procedural recall and agent-authored applicability records. Current feedback and any memory-maintenance calls must be accounted for consistently. Such a study needs fresh held-out releases and a new frozen plan. Further price sweeps or more route aliases alone would not resolve the present uncertainty.
