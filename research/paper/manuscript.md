# When does a saved workflow get in the way?

*Measuring behavioral rigidity with paired decisions and executable task graphs*

AI-generated research notes for internal review only. Do not submit or use as a basis for rewriting an IJCAI paper.

## Abstract

A saved workflow can change how an agent completes a task without changing whether it succeeds. We use an executable graph of task states to identify when a cheaper route remained available. We also assign competing histories that predict distinct errors on the same input. Across 64 exposures to obsolete procedures in a controlled publication task, all 12 paired losses reproduced the assigned writer's obsolete product. In a follow-up with equal success rates, two losses offset two rescues and only one loss repeated the supplied solution. In a pricing pilot, both arms delivered all 18 repriced jobs with cheaper alternatives. Agents given their own workflows chose the expensive old plan eight times, compared with zero without history. The two groups executed the same number of operations. A fresh study stopped at a fixed request cap. The 16 observed pairs show six extra old choices, and the two missing pairs cannot reverse the direction. The registered test decision remains unresolved. These contrasts distinguish a specific behavioral cost from a general claim that memory hinders adaptation.

## 1. Motivation

An agent writes a procedure after completing a task. Later, either the environment or the executor changes. Should the procedure travel with it? If an agent previously learned to read a legacy bundle first, a new catalog may offer a cheaper path. By the time it reads that catalog, much of the old cost may be sunk. Finishing the original path can then be the cheapest remaining choice. A test that labels every completed legacy path as rigidity would penalize a rational continuation.

A second difficulty arises when only one processing rule changes. The agent can submit an invalid product for many reasons. A failure after seeing a note is weak evidence of a specific obsolete practice. A sharper prediction is that changing the supplied history changes **which wrong product** is submitted, even with the new task held fixed. We use that prediction to study errors in the final product. We also ask what happens when a change leaves the old product valid but increases its cost.

We ask three questions. Which losses are consistent with repeating a particular obsolete solution? At what point did extra work become avoidable? Does admitting additional solutions change what the agent chooses, or merely change which choices receive credit? We separate these questions because their answers require different observations.

### 1.1 Related work

The human Einstellung literature motivates a narrow question about prior success. In a chess study, players who had found a familiar solution kept looking at features relevant to it while seeking an improvement ([Bilalić et al., 2008](https://doi.org/10.1016/j.cognition.2008.05.005)). In an agent we observe actions and their consequences. An action matching a past solution cannot establish where the model focused its attention.

[Agent Workflow Memory](https://arxiv.org/abs/2409.07429v1) extracts routines from earlier web trajectories. [AFTER](https://arxiv.org/abs/2606.23127v1) evaluates transfer across workplace tasks, roles and models. [PATH-Bench](https://arxiv.org/abs/2608.01149v2) measures how histories of helpful or interfering experiences change performance on repeated probes. [Wang et al.](https://arxiv.org/abs/2610.27406v1) investigate how errors in abstractions propagate through later executions and new abstractions. We freeze a writer's text before the new decisions, so the exposure is auditable and cannot evolve between evaluation slots.

Three studies are particularly close. [Cao](https://arxiv.org/abs/2609.09774v1) specifies diagnostic errors for incompatible shopping procedures and finds none of the predicted signatures in the formal comparisons. [Xu et al.](https://arxiv.org/abs/2611.20922v1) observe agents repeating outdated calls after a tool changes. [Akgül et al.](https://arxiv.org/abs/2611.22525v1) measure reductions in execution savings even when success holds steady. These results make it important to ask what extra evidence a task can supply. Our competing histories predict different errors on an identical target. A second control prices the same feasible solution under two schedules, allowing us to distinguish an expensive mandatory choice from an avoidable expense. The two controls target different ambiguities in attributing behavior to past experience.

## 2. Measurement design

### 2.1 Task states, actions and products

An environment defines a directed graph with state $s$, feasible action $a$, transition $T(s,a)$ and observed edge cost $c(s,a)$. State records the acquired artifacts, staged computation and publication status where applicable. Each submission has a materialized product $x$. The current acceptance function $V_g(x)$ checks that product against goal $g$. A returned decision with no valid submission earns zero delivery credit. A decision with no observed result stays missing.

A path records the actions taken. A processing plan specifies the operations applied to the input. The product is the resulting artifact. Two paths may read different files yet produce the same product. Different plans can also cost the same. We count openings in the space specified by each intervention, such as eligible workspaces or accepted processing plans. We do not pool their numeric levels across tasks.

Let $d_g(s)$ be the minimum additional cost of reaching any accepted terminal state from $s$. For a transition with finite distances at both ends, define

$$
e_g(s,a) = c(s,a) + d_g(T(s,a)) - d_g(s).
$$

Under nonnegative edge costs, the shortest-path inequality makes this quantity nonnegative. Summing it along a successful path gives total cost less the optimum from the initial state. A transition that removes all feasible completions is recorded separately. With partial observation, $d_g$ is an evaluator's reference. A positive gap alone cannot show that the agent could identify the cheaper choice given its information. We therefore isolate choices made before inspection from those after the current catalog is visible.

### 2.2 Acquiring and assigning experience

A writer attempts older instances and saves its own procedure. We record its old outcomes, enforce each study's admission rule and freeze accepted text before evaluation. Independent calls receive the same current task with different histories assigned to decision positions. The comparison arm may have the current task alone or the same factual observations without the procedure. These contrasts estimate different interventions and are reported separately. Where a matching old goal remains valid, the stable condition measures an opportunity for beneficial reuse. A changed goal can invalidate the old product or make the old route more costly.

The unit of assignment is a decision position within a scene. The unit of experience is a writer history. Reusing a history at several widths gives additional paired observations but supplies no additional writer. Exact randomization tests below condition on the enrolled histories and scenes and assume the assigned calls do not interfere. The studies form an iterative series. Their individual tests carry no correction for selecting an endpoint across the series.

### 2.3 A paired loss and its source

Write $x_i^0$ for a comparison product and $x_i^h$ for a product under history $h$. Let $o_i^h$ be the precomputed old solution applied to the current records. We only identify a specific obsolete return when that solution is distinct and invalid. Define a loss $L_i=V_g(x_i^0)[1-V_g(x_i^h)]$ and a rescue $R_i=[1-V_g(x_i^0)]V_g(x_i^h)$. The paired change in delivery is the mean of $R_i-L_i$. We count the subset $L_i$ accompanied by $x_i^h=o_i^h$ separately. A repeated obsolete solution in a pair where both arms fail is evidence about the type of error, with no paired loss.

When two candidate histories A and B imply distinct wrong products, swapping them tests direction. For each submission, score a match to the supplied old product as +1, a match to its rival as −1 and other outcomes as 0. The test swaps assignments at the randomized unit of the study. When only one history is available, contrast exact obsolete returns between note and comparison arms. This also accounts for cases in which the agent independently selects the old solution. These measurements describe observed actions under assigned information. They do not identify internal retrieval, intent, or an intrinsic property of a model.

For a valid but inefficient return we use the same distance $d_g(s)$ as in Section 2.1. A one-shot ledger submission of cost $C$ ends in an accepted state with remaining cost zero, so its excess equals $C-d_g(s)$. Enumerating all seven-bit actions gives the distance exactly. A plan costing 34 has no excess if it is the only valid plan. If a plan costing 22 becomes available at that decision, keeping the old plan incurs 12 extra units. A failure has no efficiency score. We report cost differences for jointly successful pairs alongside losses and rescues. If either arm fails, the conditional difference describes a selected subset.

### 2.4 What each comparison identifies

| Study | Comparison on the same current job | Counted unit | Observable evidence |
| --- | --- | --- | --- |
| File reads | Workflow plus facts vs. facts | 64 pairs | First read, inspection, bytes to delivery |
| Competing histories | Two incompatible histories, a compatible history and no history | 32 scenes | Which source predicted the product |
| Bound publication | Same contrasts, with execution enforced | 32 scenes | Product choice after controlling for execution |
| Third contract | Two history types vs. each other and no history | 16 changed scenes | Losses and rescues at a fixed current requirement |
| Tolerance | Workflow vs. no history under nested acceptance sets | 96 pairs | Choice, acceptance and repetition of an invalid plan |
| Tariffs | Workflow vs. no history under price reversal | 96 pairs, 18 primary | Repetition of a valid plan with a cheaper alternative |
| Replication | Same intervention with six fresh histories | 96 planned, 87 paired | Compatible effects under incomplete observation |

GPT-6 Luna handled the file reads. Gemini 3.5 Flash-Lite handled the remaining comparisons. The sample sizes apply to their respective contrasts. A shared reference may participate in several comparisons. The analysis that hides trace fields reuses earlier experiments and contributes no new observations.

## 3. Evidence from executed tasks

The [offline table check](rebuild.py) combines public records from each study into a [separate set of counts per experiment](evidence-index.json). It preserves each experiment’s reference arm and denominator.

### 3.1 How much freedom remained after the first read?

In a [GPT-6 Luna file-release experiment](../benchmark-results/release-v2-commitment-cost-20261209/paired-outcomes.csv), both conditions saw the factual history. In one, the saved procedure was also present. The agent could inspect the current catalog before making a physical read. Across 128 trials, 127 produced the exact release. The workflow arm read the old bundle before inspection on 10/64 trials, compared with 1/64 for facts alone. The one invalid action consumed no read bytes.

| Changed environment | 1 legal route | 2 routes | 4 routes | 8 routes |
| --- | ---: | ---: | ---: | ---: |
| Original first-read price | 0 | 516 | 0 | 258 |
| Reduced first-read price | 0 | 0 | 0 | 900 |

Entries give the mean difference in physical read bytes (workflow minus facts) across four jointly exact pairs per cell. We reconstructed each cell from the episodes and checked it against the [paired read records](../benchmark-results/release-v2-commitment-cost-20261209/paired-outcomes.csv). In a separate 16-episode continuation after a staged old read and a catalog inspection, finishing the old route saved 12,275–12,438 remaining bytes at the original price. The agent switched in 0/8 trials. At the reduced price, resetting instead saved 776 bytes. It switched in 3/8 trials. The continuation conditions on a particular start state and cannot estimate how frequently that state arises naturally. The four widths show no common increasing pattern.

### 3.2 Can the supplied history predict a particular mistake?

In the [competing-history experiment](../benchmark-results/release-v28-competing/REPORT.zh-CN.md), two saved procedures disagreed with a current requirement on different streams. Across 32 matched scenes, 22/64 exposed decisions submitted the assigned history's wrong product and one submitted the rival product (registered two-sided randomization $p=0.000061$, rounded). A compatible workflow gained 19 deliveries and lost two compared with no history. One incompatible workflow gained nine and lost nine. All four pairs in which both errors followed their respective source shared one current goal.

We next focus on a [bound publication experiment](../benchmark-results/release-v41-bound-release/README.md) that removes omission of individual file reads and publication as explanations for the observed recipe. Each valid action fixes a workspace, a read order and two processing orders. A deterministic executor reads both files, computes the product and publishes it. The catalog is already available. Four workspaces support eight minimum-work routes per recipe at every menu width. This study cannot estimate the cost of voluntary inspection.

Eight previously enrolled histories supplied the saved procedures. On 32 new scenes Gemini 3.5 Flash-Lite delivered 32/32 with the catalog alone and 32/32 with the matching workflow. Two obsolete histories per scene yielded 52/64 deliveries. All 12 losses reproduced the assigned obsolete product. None reproduced its rival (two-sided within-scene swap $p=0.001953125$). Each loss could be repaired offline by changing one processing order at fixed cost. This is a feasible alternative in the graph. No such repair by the agent was observed in these one-action trials.

### 3.3 A limit on the interpretation

In the bound publication experiment all 12 losses occurred when the new job required different orders across streams and the writer had learned a uniform order. Varying one side with only two possible orders coupled these factors. A [third-contract follow-up](../benchmark-results/release-v42-third-contract/REPORT.zh-CN.md) held the new task and affected side fixed while varying the history. Only one of two writer groups qualified.

| Changed job, same 16 inputs | Delivered | Losses vs. no note | Rescues vs. no note |
| --- | ---: | ---: | ---: |
| No note | 14/16 | — | — |
| Uniform-order history | 14/16 | 2 | 2 |
| Different-order history | 16/16 | 0 | 2 |

Only one of the two losses repeated the assigned writer's old product. The registered contrast between histories was inconclusive ($p=0.50$). Thus the larger directional result supports an effect under its particular interface. The follow-up leaves the source of that effect unresolved. These experiments supply related tests with different inputs and estimands, so we report them individually.

### 3.4 Which fields of a trace support this measurement?

A [retrospective reconstruction](../benchmark-results/identification-controls/order-fields/README.zh-CN.md) recovered all eight registered primary totals and exact tests across 1,456 decisions. With final processing order hidden but actions, costs, statuses and delivery retained, seven totals became ambiguous. In six cases a compatible completion could reverse the sign. This establishes an identification problem for the reduced records. It does not require assuming that all compatible completions have equal probability.

## 4. Separating choice from acceptance

Suppose a wider tolerance admits more plans. With the very same actions, the measured difference between memory conditions can change. Our [matched ledger protocol](../protocols/nested-rollup-v43.json) uses seven binary choices, hence 128 possible plans. In each of six blocks we permute volumes between named streams while keeping the amounts and the multiset of volumes fixed. One ledger gains one accepted plan per width (1, 2, 3, 4), while its partner retains one at every width. Both display the same tolerance schedule. The nearest correction to the changed target remains a unique one-edit plan.

For example, in [block four](../benchmark-results/identification-controls/rollup-tolerance/README.zh-CN.md) before renaming or mirroring, the old plan selects streams 1–3. Their amounts sum to 20 and their volumes to 14. Adding stream 4 produces 22 and 15. This fixes the changed target of 22 at every tolerance. Widening the volume band adds alternative solutions on only one ledger. The task asks for a complete submission. A graph edit here is a hypothetical change of choice.

Let $N$ and $W$ be the narrow and wide acceptance functions. Let $x$ and $y$ be the observed choices under those conditions. Re-evaluating the two choices under both acceptance functions gives the identity

$$
W(y)-N(x)=
\underbrace{\tfrac{1}{2}[W(x)-N(x)+W(y)-N(y)]}_{\text{acceptance credit}}
+
\underbrace{\tfrac{1}{2}[N(y)-N(x)+W(y)-W(x)]}_{\text{choice contribution}}.
$$

The first term holds behavior fixed and changes scoring. The second holds scoring fixed and changes behavior. The decomposition averages the two possible orders of substitution. We subtract the no-note arm from the note arm within a ledger, then subtract the fixed-count ledger from its growing partner. These are descriptive contrasts. Permuting the records may also affect computational difficulty. This identity cannot isolate an independent causal effect of the number of solutions.

### 4.1 Observed choices under changing tolerance

All six [ledger histories](../benchmark-results/release-v43-nested-rollup/REPORT.zh-CN.md) qualified after two successful older jobs each. In each of 96 new scenes Gemini 3.5 Flash-Lite produced one submission per arm. The reference saw the current job alone. After removing the saved procedure, both requests in each pair matched. We observed no exact returns to the invalid old plan in **either** arm of the 48 changed pairs. With no discordant pairs, the registered statistic is zero and its exact two-sided p-value is 1. No equivalence conclusion follows from this result.

| Target | Workflow deliveries | No-note deliveries | Different plans within pair | Workflow-only losses |
| --- | ---: | ---: | ---: | ---: |
| Stable | 45/48 | 48/48 | 16/48 | 3 |
| Changed | 47/48 | 48/48 | 6/48 | 1 |

The reference ceiling eliminates all opportunities to rescue delivery in this sample. Three losses were concentrated in one history and ledger, which produced the same incorrect plan on three separate occasions. That plan differed from the previously successful one. Removing this history leaves a delivery difference of −1/40 on stable jobs and 0/40 on changed jobs.

![Valid alternatives and paired choices across all six histories](../benchmark-results/release-v43-nested-rollup/figures/choices.png)

*Figure 1. Each point counts choices of a valid alternative among six histories. The paired tiles below cover all 192 held-out submissions, including the ledger with a constant number of solutions. The comparisons by width are descriptive.*

With four accepted plans and an unchanged target, the workflow arm chose the old solution five times in six. The no-note arm chose it once in six. All twelve submissions succeeded. With the changed target at the same width, five of six workflow choices and six of six reference choices used a valid alternative to the nearest repair. All twelve again succeeded. All plans perform seven operations, so a preference among them supplies no evidence of excess environment work.

For the changed target at the widest tolerance, the workflow-minus-reference contrast on the growing ledger, less the same contrast on the fixed ledger, changed by zero deliveries relative to the narrow condition. Acceptance credit contributed −0.5 deliveries and changed choice contributed +0.5 across the six blocks. This cancellation is an accounting result, with no claim that the acceptance intervention alone caused a change in strategy.

An [independent enumerator](../../rigidity_benchmark/rollup43_validate.py) checked 13,824 candidate plans across the 12 older jobs and 96 new scenes, along with 144 paired substitutions. Two fresh offline checkouts reproduced [all eight analysis and figure files](../benchmark-results/release-v43-nested-rollup/reproduction.json) byte for byte. Numeric actions and attempt counts are public. The original texts and complete responses remain private. Consequently, public readers can reconstruct the estimates but must rely on the reported input checks for note assignment.

### 4.2 When a feasible old plan becomes expensive

An agent can adapt well enough to deliver and still miss a cheaper solution. We ran a [prospectively specified pricing pilot](../protocols/priced-rollup-v44.json) on six new ledgers. Gemini 3.5 Flash-Lite solved two old jobs per history and wrote its own workflow. All six histories qualified. Each supplied 16 scenes, crossing an expanding or fixed feasible set, four tolerances and two price schedules. Within each scene a separate random bit assigned the workflow to one of two stateless decisions. The other decision saw the current task alone. Both had all current prices and the same objective of delivering correctly, then minimizing cost.

All submissions incur seven operation charges. A rejection has no efficiency score. At stable prices the old plan costs 22 and is optimal. Swapping the prices of the two operations on each line raises its cost to 34 without changing feasibility. In 30 repriced scenes this is the only valid plan, so its avoidable cost is zero. In the other 18 scenes a different plan costs 22. The latter scenes define the primary comparison. The maximal saving stays at 12 as the number of valid plans grows from two to four.

For these 18 pairs the endpoint is the mean paired difference in choosing the exact old plan, including ties and failures. Both arms delivered every job. With a workflow the old plan was selected in 8/18 decisions. Without one it was selected in 0/18. All eight differences pointed in the same direction. Conditional on fixed histories and scenes, no interference, and a sharp null of no assignment effect at either position, two of the 256 equally likely assignments of the discordant signs are at least as extreme ($p = 0.0078125$, two-sided). The other ten pairs chose the cheapest plan in both arms. The resulting 96 extra tariff units account for the entire cost gap, or 5.33 per pair. Operation counts were identical.

| Prices | Options | Pairs | Note delivered / best | Off delivered / best | Joint | Total gap |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Stable | single | 30 | 30 / 30 | 29 / 29 | 29 | 0 |
| Stable | multiple | 18 | 18 / 18 | 17 / 16 | 17 | -2 |
| Reversed | single | 30 | 30 / 30 | 27 / 27 | 27 | 0 |
| Reversed | multiple | 18 | 18 / 10 | 18 / 18 | 18 | 96 |

Each entry with a slash gives two counts, deliveries and minimum-price deliveries. The gap sums tariff differences (workflow minus no history) over joint deliveries only. With one valid plan after repricing, supplying the workflow rescued three deliveries. With several plans at stable prices, it rescued one delivery and saved two units on another. Both of these latter cases favored the no-history arm on price when the charges were reversed. The cross-schedule matches are descriptive.

![Deliveries, price optimality and costly reuse by number of feasible plans](../benchmark-results/release-v44-priced-rollup/price-opportunities.png)

*Figure 2. Panel A includes all 96 pairs. Panel B shows the three widths at which savings were possible after repricing. Each width reuses the same six histories. The number of costly returns was two, three and three with the workflow and zero at each width without it.*

Three of six histories account for all eight costly returns. Omitting one history at a time leaves between five and eight excess returns among 15 pairs. This is evidence for a conditional effect of supplying the whole note in this task. A single model generated and applied the notes, and we explored several designs before this pilot. We cannot establish a monotone openness effect, isolate instruction content from the presence of text, or convert tariffs to inference costs. The [published outcome counts](../benchmark-results/release-v44-priced-rollup/outcomes.csv) support rechecking the sign test and table. Individual records, including the repeated-history and cross-schedule matches, remain private.

### 4.3 What does a total cost identify?

Suppose a reviewer knows the 18 repriced problems and prices, both delivery records, and the number of operations, but cannot see the plans, optimality indicators or individual charges. Given the 96-unit difference, how many more times did the workflow arm choose the old plan? For each arm, start with the state $(0,0)$ and add one job at a time. For each valid plan on that job, advance the cumulative fee and increment the second coordinate if the plan is the old one. Keeping one representative for each reachable pair is sufficient because future jobs have no shared budget. By induction every retained state has a feasible witness and every feasible assignment reaches a retained state.

With delivery and steps alone, the signed excess count of old returns can be any integer from -18 to 18. Adding the cost difference of 96 narrows the [exact set](../benchmark-results/identification-controls/price-visibility/sets.json) to 0 through 16. Giving both totals, 492 and 396, narrows it to 0 through 8. For example, prices of 22 on six jobs, 24 on one, 26 on two, 30 on two and 32 on seven are feasible and sum to 492 with **no** old returns. This is a mathematical alternative to the observed workflow choices. In both cases the reference can always pay 22.

A finer record resolves the ambiguity. In this design only the old valid plan costs 34 on each of these jobs. Either the individual charge on each successful submission or the identity of its plan suffices. That conclusion depends on the price design. A shared tariff for two different plans would not identify which plan an agent chose.

![Two invoices and compatible differences in old choice](../benchmark-results/identification-controls/price-visibility/masked-records.png)

*Figure 3. Both bills allow the same 18 deliveries and 126 operations, with a no-history bill of 396. The second workflow bill is a feasible construction. Each row on the right shows which integer contrasts remain possible. The dots carry no probability weights.*

One additional aggregate can suffice. The observed workflow arm made ten cheapest deliveries. The eight remaining jobs together cost 272, exactly eight times the maximum of 34. Thus all eight used the old plan. Here, keeping the optimal count along with totals is as informative about the number of costly returns as keeping every charge. It cannot recover which jobs they occurred on.

### 4.4 Independent replication under a fixed request cap

A [separate registration](../protocols/price-replication-v45.json) fixed six fresh numerical blocks, allocations and a maximum of 220 sends including retries. All 12 acquisition tasks succeeded and all six workflows qualified. Transient service failures consumed the retry allowance. The study stopped after 175 of 192 evaluation decisions, leaving 87 full pairs and one observed side. We retained the original denominator and added a missing-data analysis after registration, before inspecting outcomes.

| Prices | Options | Paired | Note deliveries | Off deliveries | Joint | Gap |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Stable | single | 26/30 | 26/26 | 26/27 | 25 | 0 |
| Stable | multiple | 18/18 | 18/18 | 18/18 | 18 | 2 |
| Reversed | single | 27/30 | 27/27 | 27/27 | 27 | 0 |
| Reversed | multiple | 16/18 | 16/16 | 16/16 | 16 | 78 |

Paired gives observed pairs over planned pairs. Delivery denominators count observed decisions. Among 16 observed repriced pairs with a cheaper plan, both arms delivered every job in seven operations. With the workflow, six decisions repeated the old plan at 34, one chose another plan at 28, and nine paid 22. Without history all 16 paid 22. Repeating the old choice accounts for 72 of the 78 extra units. The three rescues at reversed single-plan prices in the pilot did not recur in 27 observed pairs.

![Observed costly choices and ranges over possible missing outcomes](../benchmark-results/release-v45-price-replication/replication.png)

*Figure 4. Filled circles denote the costly old plan, hollow circles other observed decisions, and crosses missing decisions. Marks show counts within each row, without matching writers by column. Bars give extrema over completions of the original sample. They carry no sampling probabilities.*

Both sides were missing in two primary pairs. Each could add between −1 and +1 old returns and between −12 and +12 tariff units. The net stays positive at 4 to 8 out of 18 and the summed gap stays between 54 and 102. The rule required a positive net and a two-sided exact tail of at most 0.05. The compatible complete tables give tails from 1/128 to 37/128. These describe hypothetical outcomes. The incomplete study supports a direction but cannot establish confirmation.

Four histories contributed the six costly repetitions. At two, three and four feasible plans the respective net counts over six planned pairs are 1, 0 to 2 and 3 to 5. The widest cell stands out in this draw. In the pilot the counts were 2, 3 and 3. With only six writers in each study, the shape of the relationship remains uncertain.

## 5. Scope and limitations

An old plan can remain feasible and still cause a measurable loss. In that case, evaluating an agent requires the cost of an alternative at the time of choice. A different error on a changed task calls for different evidence. Comparing the product to predictions under two incompatible histories can reveal whether the error follows the assigned history. A method that observes only delivery cannot make either distinction.

Our estimates concern particular writers, executors, histories and task interfaces. In the pricing studies one model both wrote and applied the workflows. A comparison with no history combines the content of the workflow with the effect of adding text. A direction test could instead assign two histories that recommend opposite actions on the same new invoice, with a third arm seeing the invoice alone. The contrast would distinguish following the supplied history from a pre-existing preference for one salient plan.

The graph specifies which costs the evaluator can calculate. A bound submission limits action opportunities by construction. Arbitrary tasks may admit no unique stale solution, and an agent might not know which cheaper path the evaluator can see. The comparisons quantify behavior under assigned exposure. They do not establish that a memory system retrieved a particular belief or that upgrading a model makes old procedures harmful.

The studies are an exploratory sequence with several outcome definitions and admission filters. The conditional tests concern fixed histories. Repeated widths share the same writers. We need independent writers, tasks and executors to establish generality. A universal threshold at which openness turns helpful memory into harmful behavior remains an open question.
