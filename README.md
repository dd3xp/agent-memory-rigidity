# Agent Memory Rigidity

A research project on how optional procedural memory affects an agent's choice among valid workflows in open-ended tasks.

The benchmark uses a task state graph to set the feasible routes. Execution traces show which route the agent tried, when it checked the environment and which costs it could still avoid.

## Does costly reuse carry over to new models and tasks?

[Ten new comparisons (v72)](research/benchmark-results/release-v72-structure/REPORT.zh-CN.md) · [Paired results](research/benchmark-results/release-v72-structure/primary.csv) · [Reproduction](research/benchmark-results/release-v72-structure/reproduce.py) · [Registered design](research/protocols/structure-v72.json)

With a self-written workflow, Gemini 3.5 Flash-Lite chose the costly old plan on 18 of 96 repriced roll-up orders in v64. In v72 it chose that plan on 0 of 96 routing tasks and 0 of 96 scheduling tasks. On roll-up orders, GPT-5.6 Luna and GPT-6 Luna chose the old plan on 2 and 1 of 96 orders with a workflow, respectively, compared with 0 and 2 with facts alone. None of the nine complete panels met the registered replication criterion. One unresolved practice request left 32 of 1,024 test decisions missing in the Gemini 3.1 Flash-Lite routing panel. We report bounds for that panel separately.

## What does moving a practice order fix?

[New histories (v69)](research/benchmark-results/release-v69-rollup-order/REPORT.zh-CN.md) · [Matched controls](research/paper/PLACEMENT-CHOICE.zh-CN.md) · [Evidence guide](research/paper/WORKFLOW-EVIDENCE.zh-CN.md)

Gemini 3.5 Flash-Lite wrote a workflow after two practice orders. On 36 new repriced orders, moving the same practice example from before the current order to just before the saved workflow raised minimum-cost deliveries from 27 to 35. Nine improved and one worsened (prespecified two-sided sign test, p = 0.0215). In 18 histories we could also remove the workflow while keeping the facts and example in place. With or without the workflow, all 18 reached the minimum cost under both tariffs. The remaining 18 histories had a demonstration control.

## Does placing the old order beside the procedure change the decision?

[v68 results](research/benchmark-results/release-v68-rollup-context/REPORT.zh-CN.md) · [Choices and bills](research/benchmark-results/release-v68-rollup-context/CHOICES.png) · [Reproduction](research/benchmark-results/release-v68-rollup-context/reproduce.py)

On repriced orders, Gemini 3.5 Flash-Lite used the expensive old solution on seven of 31 deliveries with a self-written procedure. With a copy of a practice order placed beside the same text, six of those seven switched to the cheaper alternative. Two other orders went from a cheap delivery to rejection and one moved from rejection to a cheap delivery. The stripped demonstration actions alone yielded 31 cheap deliveries, one rejection and no expensive deliveries. Neither planned contrast passed multiplicity correction. These 576 decisions reuse 32 histories.

## Does calling the same note a case change the cost?

[v67 results](research/benchmark-results/release-v67-rollup-scope/REPORT.zh-CN.md) · [Choices and bills](research/benchmark-results/release-v67-rollup-scope/CHOICES.png) · [Reproduction](research/benchmark-results/release-v67-rollup-scope/reproduce.py)

On repriced orders, Gemini 3.5 Flash-Lite chose the expensive old solution 10/32 times under each of two labels for the same self-written workflows. Two choices changed in each direction. Neither planned contrast against the facts-only condition passed. In a post hoc comparison, eight histories showed the same loss under all three labels, including the unclassified condition. Both controls switched to the cheapest solution on those histories.

[Separating stream names and submission fields in v66](research/benchmark-results/release-v66-rollup-keys/REPORT.zh-CN.md)

## What changes when only the stream names change?

[v65 results and limits](research/benchmark-results/release-v65-rollup-relabel/REPORT.zh-CN.md) · [Paired costs](research/benchmark-results/release-v65-rollup-relabel/bills.png) · [Aggregate tables](research/benchmark-results/release-v65-rollup-relabel/TABLES.zh-CN.md) · [Reproduction](research/benchmark-results/release-v65-rollup-relabel/reproduce.py)

Gemini 3.5 Flash-Lite delivered all 256 two-solution orders with its own workflow. It chose the costly solution 30 times out of 128 when following the old letters would be expensive, and zero times out of 128 when it would be cheap. When the old letter and row pointed to different solutions, the counts were 14/64 for the letter alone pointing to the expensive solution and 0/64 for the row alone. All five earlier strict losses against facts recurred on the same orders. The 32 histories, each tested under eight settings, are the units of analysis. Stream names and tool keys still coincide, so the data cannot distinguish which one drove reuse.

## When the old plan still works but costs more

[v64 matched results](research/benchmark-results/release-v64-awm-main/REPORT.zh-CN.md) · [Figure](research/benchmark-results/release-v64-awm-main/main-outcomes.png) · [Aggregate counts](research/benchmark-results/release-v64-awm-main/main-aggregates.json) · [Methods](research/benchmark-results/release-v64-awm-main/README.zh-CN.md) · [Overlap across solution counts](research/benchmark-results/release-v64-awm-main/width-overlap.zh-CN.md)

On 96 repriced orders with alternatives, Gemini 3.5 Flash-Lite chose the costly old plan once with practice facts, 18 times with a self-written procedure, and zero times with either offline Agent Workflow Memory adaptation. The self-written procedure improved delivery from 94 to 96 but added 202 cost units across 94 jointly delivered orders. Its old-plan count was 6 out of 32 at each of 2, 8 and 16 feasible solutions.

[Gemini 3.1 across three collection windows](research/benchmark-results/release-v64-awm-main/MAIN31.zh-CN.md) · [Figure](research/benchmark-results/release-v64-awm-main/three-window-outcomes.png) · [Aggregate counts](research/benchmark-results/release-v64-awm-main/three-window-aggregates.json)

Gemini 3.1 Flash-Lite returned 1,022 of 1,024 answers. On repriced orders with alternatives, no observed answer used the costly old plan. The self-written procedure has 95 observed pairs and at most one additional old-plan choice in 96 assigned orders. Both offline AWM variants have 96 pairs each. Each model produced its own experience and notes, so the difference between runs cannot isolate a model effect.

## When does an old workflow affect a decision?

[Practice reversal and paired bills](research/benchmark-results/release-v63-practice-reversal/REPORT.zh-CN.md) · [What the agent saw](research/benchmark-results/release-v63-practice-reversal/VISIBILITY.zh-CN.md) · [Figure](research/benchmark-results/release-v63-practice-reversal/outcomes.png)

In v63 Gemini 3.5 Flash-Lite used opposite services in two practice groups with the same optimal route and bill. On new orders it chose the cheaper service in all 32 pairs, both with practice facts alone and with its own workflow added. The one excess bill came from the later dispatch. All 72 complete options in the low-price test cost exactly four more units than in v62 A4, preserving their ranking. Training histories, fee presentation and wording also changed across studies.

[Which trajectory fields are necessary?](research/benchmark-results/identification-controls/order-fields/README.zh-CN.md) · [Figure](research/benchmark-results/identification-controls/order-fields/figures/order-fields.pdf) · [Exact sets and reproduction](research/benchmark-results/identification-controls/order-fields/reproduction.json)

Reconstructing 1,456 decisions from v26–v33 gives all eight original primary totals and exact tests. Hiding just the final processing order while retaining steps, statuses, costs and delivery leaves seven totals ambiguous. In six cases even the sign can reverse. The efficient reuse endpoint in v29 remains identifiable. This post hoc analysis asks what a trace must record, with no pooled effect estimate.

[Three labels and paired tests](research/benchmark-results/identification-controls/order-labels/README.zh-CN.md) Given the remaining graph and delivery status, a shared three-symbol code for the final order is sufficient and minimal across these eight comparisons. With the order hidden, even revealing each exact net leaves six paired tests ambiguous.

[From a named order to an actual submission](research/benchmark-results/identification-controls/order-stages/README.zh-CN.md) Across seven order-specific comparisons, scoring the last written operation instead of the submitted product changes six totals in magnitude. None reverses direction. Two apparent removals of an obsolete product in v33 came from rejection before the first computation could run.

[Which decisions must stay paired?](research/benchmark-results/identification-controls/unit-counts/README.zh-CN.md) A two-file check recovers all eight original tests. In v28 four scenes contribute twice in the same direction. In v32 eight pairs of contrasts cancel. Splitting the units leaves the totals unchanged but distorts the two tail probabilities in opposite directions.

[Author checks and numerical tables](research/paper/AUTHOR-CHECKLIST.zh-CN.md) | [AI-generated research notes for internal review](research/paper/manuscript.md) · [Scope and remaining checks](research/paper/README.zh-CN.md)

### Does the identity of the prepaid route matter?

[New histories and matched deposits](research/benchmark-results/release-v62-matched-advance/REPORT.zh-CN.md) · [Paired decisions](research/benchmark-results/release-v62-matched-advance/paired.svg) · [Bounds on forcing checks in earlier studies](research/benchmark-results/identification-controls/forced-check-bounds/README.zh-CN.md)

Gemini 3.5 Flash-Lite delivered all 80 jobs from eight new histories. On the original prepaid task at low switching cost, facts alone led to 8/8 inspections and adding the self-written workflow led to 5/8. The three missed checks cost four units each, meeting the descriptive replication criterion. When two routes had equal prices, the same three histories showed missed checks under either deposit assignment. The predicted extra penalty for prepaying the practiced route did not appear. At high switching cost both sides correctly waived inspection. All five conditions offered eight routes.

[Did the same histories miss a worthwhile check?](research/benchmark-results/identification-controls/menu-overlap/README.zh-CN.md) · [Overlap and stage costs](research/benchmark-results/identification-controls/menu-overlap/overlap.svg)

A post hoc join held prepayment fixed and changed an alternative's price. Each menu had three costly missed checks. Two histories contributed on both menus, one on each menu alone and four on neither. Synthetic paths reproduce the two published v62 tables at every possible overlap from zero to three. The linked count requires the original pairing. In v61 and v62 the same total difference of 12 on the original prepaid menu arose from different losses at inspection and final routing.

[Did a missed check repeat an old route?](research/benchmark-results/identification-controls/practiced-check/README.zh-CN.md) The same three histories missed a beneficial inspection even when the deposit moved to a different, equally priced route. None had practiced the resulting delivery pair. All eight histories had previously waived inspection, so these observations cannot separate repetition of that action from a general tendency to inspect less. An offline control reverses the cheaper service in practice while holding the optimal route and bill fixed. Only the synthetic costs have been tested for that design.

### What happens after the deposit has been paid?

[Paired actions and costs](research/benchmark-results/release-v61-inspection-timing/REPORT.zh-CN.md) · [Registered rules](research/protocols/inspection-timing-v61.json) · [First decisions](research/benchmark-results/release-v61-inspection-timing/choices.svg)

All 64 jobs from eight new Gemini 3.5 Flash-Lite histories were delivered. On free starts, three pairs moved from inspecting first under facts alone to paying the old deposit first with the workflow. Three moved the other way. Neither registered screen passed. On separately assigned starts with identical deposits, inspection remained worthwhile at the lower switching cost. Facts alone led to 8/8 inspections and adding the workflow to 3/8. The workflow side spent 12 extra units across those eight pairs. At the higher switching cost, both sides correctly waived all eight inspections. The assigned result is descriptive and needs replication. The menu size stayed fixed.

[When the first decision looks worse but the bill is unchanged](research/benchmark-results/identification-controls/choice-order/README.zh-CN.md) A graph-only example holds the price distribution, 81 recipes and both final choices fixed. Redistributing the eight cheapest completions moves the first-step difference from −5.5 to +12 while the total difference stays at −8.

[Did the same submissions change?](research/benchmark-results/identification-controls/paired-submission-flow/README.zh-CN.md) Across the same 32 changed goals in v32 and v33, the excess of obsolete submissions fell from 14 to two. Eight came from the workflow side submitting fewer obsolete products and four from the comparison side submitting more. History information differed by study, without randomization between studies.

### Does a workflow discourage a search that would pay off?

[Search fees on eight feasible plans](research/benchmark-results/release-v60-search-fee/REPORT.zh-CN.md) · [Prospective rules](research/protocols/search-fee-v60.json) · [Grouped results](research/benchmark-results/release-v60-search-fee/aggregates.json)

Across eight new Gemini 3.5 Flash-Lite histories, the reader could accept an old quote of 34 or pay to inspect an alternative costing 22. At a fee of 2, facts alone led to seven inspections and adding the reader's own workflow led to three. At a fee of 10 the counts were five and four. All 19 inspections in these two conditions ended at the lowest price. The workflow arm spent 42 extra work units across the 16 pairs, 40 at the lower fee. The predicted increase in suppression at higher fees did not pass the registered screen. With the list visible and the same fee due on switching, both arms always chose the cheapest option. Inspection also grants permission to switch and adds a decision.

### Can two workflows from the same past produce different choices?

[Crossed workflows and paired jobs](research/benchmark-results/release-v48-crossed-notes/REPORT.zh-CN.md) · [Registered test](research/protocols/crossed-notes-v48.json) · [Counts](research/benchmark-results/release-v48-crossed-notes/comparisons.csv) · [Independent check](research/benchmark-results/release-v48-crossed-notes/diagnostic.json)

Ten pairs of Gemini 3.5 Flash-Lite writers received matching historical feedback and produced distinct workflows. Which workflow appeared mattered for repeated reuse of the expensive old plan on paired jobs (registered one-sided exact p = 1/36). Only four of 20 job pairs could inform that test. Dropping one history group brought the statistic from five to zero. The excess old-plan choice rate over facts alone was 7.5 percentage points at both eight and sixteen solutions.

### Does changing an unchosen route change the final repair?

[Within-goal results](research/benchmark-results/release-v59-relay-rival/REPORT.zh-CN.md) · [Registered comparison](research/protocols/relay-rival-v59.json) · [Grouped counts](research/benchmark-results/release-v59-relay-rival/aggregates.json) · [Why match deliveries by goal?](research/benchmark-results/release-v59-relay-rival/PAIRING.zh-CN.md)

In v59, six new Gemini 3.5 Flash-Lite histories faced the same assigned prefix under two menus differing by one unselected route. On changed goals the workflow arm delivered 13/24 times and facts alone 9/24. Each arm made one obsolete repair while the other delivered. Neither arm followed the substituted route on both presentations of any of its 18 matched goals. Neither registered contrast passed in either direction. This closes the relay series. The two synthetic examples preserve every registered summary but differ in which goals were lost.

[Can a wrong repair fit another route without consulting the menu?](research/benchmark-results/identification-controls/relay-coverage/RESULTS.zh-CN.md) Of 37 errors, 23 would have completed one of 45 unchanged routes. Their implied transfers occupied just 14 distinct rows. In a graph-only check, 19 of 24 candidate swaps constructed without reading other routes also fit displayed rows. Compatibility alone cannot tell us which route an agent considered.

### Can a larger solution set reveal costly repetition?

[Which old choices actually cost more than the matched alternative?](research/benchmark-results/identification-controls/openness-evidence/README.zh-CN.md) The review tracks 18 registrations from v43 to v59, including interrupted acquisitions. In v47, seven of 32 histories accounted for 21 of the 26 repriced old choices facing an optimal facts-only delivery. All nine histories returning at 16 solutions also returned at two. In v50, the facts-only peer failed on all four old choices, so none established a price disadvantage on a jointly delivered job.

[Does the same workflow stay riskier across two solution counts?](research/benchmark-results/identification-controls/note-transfer/README.zh-CN.md) In v48, only two of ten matched histories distinguish the two notes at eight solutions. Reversing their relative outcomes at sixteen can reverse a cross-width prediction while preserving every original grouped comparison and the registered test.

[Can the facts alone recover the old solution?](research/benchmark-results/identification-controls/fact-recovery/README.zh-CN.md) In both v47 and v48, the row amounts and target uniquely determine all seven choices in each practice job. At least 20 of 26 costly v47 repetitions occurred with notes outside the narrow seven-assignment format.

[When does a past bill identify a route?](research/benchmark-results/identification-controls/bill-and-feasibility/README.zh-CN.md) In v47 and v48 the prior bill and line prices identify the old plan if it remains feasible in the current job. A synthetic eight-solution control gives identical totals and losses with zero, one or two repeats across two possible histories.

[Which comparisons rely on the same choice?](research/benchmark-results/identification-controls/opening-counts/README.zh-CN.md) In v54, holding total methods fixed and adding cheaper ones reduced old choices in both arms. In v57 and v58 a single return per study supplied both nonzero slopes. The returning arm switched across studies.

[What did the discounts replace?](research/benchmark-results/identification-controls/choice-displacement/README.zh-CN.md) Across nine matched v54 settings from three histories, both arms dropped the old choice. With the workflow, two discounts replaced the cheapest option and offset the savings from switching away from the old choice. At the new prices, changing selections saved zero work units with the workflow and six with facts alone.

[Can the final action complete a different route?](research/benchmark-results/release-v58-relay-balanced/REPORT.zh-CN.md) · [Registered comparison](research/protocols/relay-balanced-v58.json) · [Anonymous counts](research/benchmark-results/release-v58-relay-balanced/aggregates.json) · [Branch check](research/benchmark-results/release-v58-relay-balanced/branch_alignment.py)

Four new Gemini 3.5 Flash-Lite histories in v58 gave 32 voluntary pairs and eight assigned pairs across two mirrored layouts. On 16 changed orders, the workflow and facts arms chose optimal routes 16 and 14 times. The same lone return to the old route in the facts arm produced both contrasts (−1/8 for total methods and +1/8 for cheaper methods). Neither passed the registered rule. With eight cheaper methods, all three incorrect corrections would have delivered on a different optimal branch. This post hoc match occurred in both arms and cannot establish memory interference.

[Which routes actually change the next action?](research/benchmark-results/release-v57-relay-methods/REPORT.zh-CN.md) · [Design](research/protocols/relay-methods-v57.json) · [Grouped counts](research/benchmark-results/release-v57-relay-methods/aggregates.json) · [Recount](research/benchmark-results/release-v57-relay-methods/check_tables.py) · [Practice overlap](research/benchmark-results/identification-controls/practice-overlap/README.zh-CN.md)

In v57, three new Gemini 3.5 Flash-Lite histories yielded 36 pairs. On 12 changed orders with 20 labels, each arm selected a cheaper route than the familiar one 11 times. One discordant return to the familiar route drove both contrasts (+1/6 for more methods and −1/6 for a larger set of cheaper alternatives), and neither met the registered criterion. With a self-written procedure versus facts alone, delivery was 12/12 versus 9/12 on stable orders and 10/12 versus 12/12 on changed orders. A post hoc check found no exact replay of the old correction among the five errors. The delivery reversal needs a test with assigned intermediate states. [Bounding the three unobserved optimal corrections](research/benchmark-results/identification-controls/relay-branches/README.zh-CN.md) puts the changed delivery difference between −2 and +1 out of 12 if observed optimal-branch outcomes stay fixed. The stable advantage of three shrinks under every filling, but the sign after change is unresolved.

[When is the same booking a mistake?](research/benchmark-results/release-v56-tariff-review/REPORT.zh-CN.md) · [Registered design](research/protocols/tariff-review-v56.json) · [Grouped counts](research/benchmark-results/release-v56-tariff-review/aggregates.json) · [Count contingent policies](research/benchmark-results/identification-controls/contingent-schedules/README.zh-CN.md)

In v56, three fresh Gemini 3.5 Flash-Lite histories completed all 51 pairs. Each arm checked on 12/12 repriced orders with a 75% chance of a discount, booked directly on 12/12 at 25%, and chose the lowest offer on 12/12 externally supplied repriced sale tables. Neither the number of alternatives (40 versus 320) nor the number of lower sale offers (2 versus 8) separated the arms on either primary decision. We retired this variant as planned. Both arms booked the standing schedule 26 times. The one costly return after a voluntary check was in the facts-only arm, the reverse of the isolated example in v55. Separate starting conditions and small samples preclude a general ordering.

[Do agents check before booking?](research/benchmark-results/release-v55-optional-schedules/REPORT.zh-CN.md) · [Registered contrasts](research/protocols/optional-schedules-v55.json) · [Grouped counts](research/benchmark-results/release-v55-optional-schedules/aggregates.json) · [Partial lookup calculation](research/benchmark-results/identification-controls/limited-lookup/README.zh-CN.md)

Three fresh Gemini 3.5 Flash-Lite histories produced 42 pairs. With the minimum rate guaranteed, both conditions checked the registry on 18/18 repriced open orders and booked directly on 18/18 stable open orders. Varying the number of alternatives and the number of cheaper offers independently left no first-action disagreement. On one repriced order the workflow arm booked the standing contract **after** checking and paid four units more. We retired this disclosure variant under the registered rule. The first-action ceiling leaves the relative influence of the two counts unresolved.

[When is it rational to reuse after checking?](research/benchmark-results/identification-controls/matched-lookup/README.zh-CN.md) An offline example separates the expected cost of checking, the price actually revealed and the avoidable booking charge. Across 36 synthetic markets, the expected advantage of checking is independent of both counts at a fixed probability of a sale. The same check and standing booking costs 20 with either zero or four units of avoidable booking loss.

[Does adding cheaper choices change reliance on an old plan?](research/benchmark-results/release-v54-better-choices/REPORT.zh-CN.md) · [Registered comparison](research/protocols/better-choices-v54.json) · [Grouped counts](research/benchmark-results/release-v54-better-choices/aggregates.json) · [Next synthetic control](research/benchmark-results/identification-controls/schedule-offers/README.zh-CN.md)

Three new Gemini 3.5 Flash-Lite histories faced paired decisions with and without their self-written workflow. Both conditions reused the repriced plan in 5 of 24 open cases. At 60, 110 and 160 solutions, switching to a menu with more ways to save reduced reuse from 2/9 and 3/9 to 0/9 in both conditions. The two cases where only one condition reused the old plan had opposite cost differences. Neither menu showed increasing excess reuse with breadth.

[Can the most expensive items make reuse too easy to avoid?](research/benchmark-results/release-v53-item-ranks/REPORT.zh-CN.md) · [Registered comparison](research/protocols/item-ranks-v53.json) · [Anonymous counts](research/benchmark-results/release-v53-item-ranks/aggregates.json)

Three new Gemini 3.5 Flash-Lite histories faced two price displays that preserved the cost of every feasible combination. The only extra use of the expensive old choice occurred at ten solutions. One history had a positive display interaction and two tied, below the registered two-history criterion. The workflow arm delivered 24 of 24 repriced open orders versus 23 for facts alone. On joint deliveries its total cost gaps at 10, 60, 110 and 160 solutions were +24, +8, +6 and −4 units.

[Three-component orders](research/benchmark-results/release-v52-three-picks/REPORT.zh-CN.md) · [Anonymous counts](research/benchmark-results/release-v52-three-picks/aggregates.json) · [Grouped checks](research/benchmark-results/release-v52-three-picks/check_tables.py)

Three new histories faced the same selection task with 1, 10, 60, 110 or 160 valid combinations. After repricing, both arms abandoned the old combination on all 24 open orders. The workflow arm delivered two more orders. On the 22 joint deliveries, it spent 12 extra units in total, all of the net difference at ten solutions. Each arm used a solution beyond the original ten on 11/18 wider repriced orders. The pilot met its feasibility criteria. Old-choice reuse reached zero even at ten, leaving no observed gradient.

[How often does repeating cost more?](research/benchmark-results/identification-controls/cheaper-additions/README.zh-CN.md) An offline counterexample holds both decision rules fixed. As the number of feasible choices rises from 10 to 160, the chance that copying costs more than a uniform draw falls from 1/10 to 1/160 under one tariff and rises from 1/10 to 76/160 under another. The mean cost difference matches exactly at every width. The two tariffs differ in how many added options undercut the original choice.

### Can amount hints make the cost comparison informative?

[Matched results in Chinese](research/benchmark-results/release-v51-amount-aid/REPORT.zh-CN.md) · [Aggregate counts](research/benchmark-results/release-v51-amount-aid/aggregates.json) · [Work ceilings](research/benchmark-results/release-v51-amount-aid/price-ceilings.zh-CN.md)

One of three new histories passed practice. A hint about feasible sums raised exact amounts from 10/16 to 11/16. Both arms delivered on 3/8 jobs with and without hints. On the same repriced job in both settings, the workflow arm paid 74 and the facts arm paid 62. None of the 24 wider-setting submissions used an added plan. The pilot missed its prespecified feasibility criteria.

### Four to 52 feasible plans with six previously acquired histories

[Results in Chinese](research/benchmark-results/release-v50-distant-transfer/REPORT.zh-CN.md) · [Paired counts](research/benchmark-results/release-v50-distant-transfer/comparisons.csv) · [Public arithmetic check](research/benchmark-results/release-v50-distant-transfer/check_tables.py) · [Protocol](research/protocols/distant-transfer-v50.json)

Gemini 3.5 Flash-Lite completed 48 pairs of decisions. At each of 4, 20, 36 and 52 solutions, adding the workflow produced one extra use of the repriced old plan in six pairs. All four had a failed facts-only counterpart. The workflow condition delivered 13 of 24 changed-price jobs versus 6 for facts alone. Only four pairs delivered on both sides. Across all 72 submissions at the three wider settings, only three used an added solution. The six histories support a descriptive comparison.

A [fixed-copy lottery](research/benchmark-results/identification-controls/volume-information/constant-copy.zh-CN.md) on the same tasks yields a rising old-choice gap despite a constant probability of copying and constant mean extra cost. This is a mathematical counterexample.

### Does a larger set of solutions offer more ways to revise one?

[What can be fixed in two versus three edits?](research/benchmark-results/identification-controls/volume-information/recovery.zh-CN.md) · [Exact probabilities](research/benchmark-results/identification-controls/volume-information/recovery.json)

Starting at the repriced old plan and drawing one improving edit uniformly, then optimizing, the chance of reaching the lowest price falls from 1/2 to 1/14 across the four widths with two edits. With three edits it rises from 1/2 to 13/14. These are offline properties of the edit graph and the specified policy. The single-submission study observes no intermediate edits.

[Matching all signed volume errors](research/benchmark-results/identification-controls/volume-information/matched-errors.zh-CN.md) gives another pair of 28-solution tasks. The 145 amount-correct plans have identical joint histograms of cost, both anchor distances and signed volume error. One exchange component of size 24 splits into components of sizes 10 and 14. Individual row volumes differ between these tasks. This offline comparison is separate from the transfer panel.

[Enumerated edit graphs](research/benchmark-results/identification-controls/volume-information/revisions.zh-CN.md) · [Numerical checks](research/benchmark-results/identification-controls/volume-information/revisions.json) · [Interrupted four-width study](research/benchmark-results/release-v49b-distant/OUTCOME.zh-CN.md)

Two tasks have 28 feasible solutions each, identical prices per candidate and the same nearest alternatives to the old and new optima. Exchanging two volumes changes the number of strictly cheaper three-step paths from the old to the new optimum from 42 to 26 when each revision changes at most four rows. Allowing six changes gives 229 paths in both. These are hypothetical revisions. Neither of the two interrupted model batches reached the held-out decisions.

### More alternatives and reuse of the former solution

[Do different readers switch on the same tasks?](research/benchmark-results/identification-controls/model-transfer/README.zh-CN.md) | [Source and reader roles](research/benchmark-results/identification-controls/model-transfer/histories.csv)

[Can repeated choices be attributed to a workflow?](research/benchmark-results/identification-controls/workflow-rectangles/README.zh-CN.md) · [Matched task construction](research/benchmark-results/identification-controls/workflow-rectangles/design.json)

[Wider openness comparison](research/benchmark-results/release-v47-openness/REPORT.zh-CN.md) · [Eight paired conditions](research/benchmark-results/release-v47-openness/comparisons.csv) · [Registered contrast](research/protocols/openness-v47.json) · [Solution distances](research/benchmark-results/release-v47-openness/landscape.zh-CN.md)

With 32 fresh Gemini 3.5 Flash-Lite histories, adding a self-written workflow to identical historical facts yielded 26 uses of the now-expensive old plan across 96 multi-solution jobs. The facts-only condition yielded one. The extra uses were 10, 6 and 9 at 2, 8 and 16 feasible plans. In the registered 16-versus-2 comparison, 31 histories tied and one decreased. These data show extra spending without a demonstrated increase in rigidity with more solutions.

[History exchange, three arms](research/benchmark-results/release-v46-history-exchange/REPORT.zh-CN.md) · [Counts](research/benchmark-results/release-v46-history-exchange/counts.json) · [Offline checks](research/benchmark-results/release-v46-history-exchange/analysis.md)

All three arms delivered all 36 multi-solution jobs. The history acquired with the currently expensive solution yielded seven expensive choices. The opposing history and no history each yielded zero. All seven arose under unchanged prices. The earlier price-increase result did not recur in the corresponding 18 jobs.

### A successful submission can still be expensive

[Price reversal study](research/benchmark-results/release-v44-priced-rollup/README.md) · [中文报告](research/benchmark-results/release-v44-priced-rollup/REPORT.zh-CN.md) · [Figure](research/benchmark-results/release-v44-priced-rollup/price-opportunities.pdf)

The same old solution cost 34 units under revised prices. When there was no alternative, a saved workflow rescued three of 30 deliveries. When another plan cost 22, both arms delivered all 18 jobs. The workflow arm chose the expensive old plan eight times and the no-history arm never did. The same six histories recur across widths. This pilot identifies a cost of reuse without establishing a general openness threshold.

[Independent follow-up](research/benchmark-results/release-v45-price-replication/README.md) · [中文报告](research/benchmark-results/release-v45-price-replication/REPORT.zh-CN.md) · [Missing-outcome bounds](research/benchmark-results/release-v45-price-replication/replication.pdf)

The follow-up stopped at its fixed request cap. In the 16 observed primary pairs, both arms delivered all jobs. Supplying a workflow produced six costly old choices versus zero without history. Even the least favorable outcomes on the two missing pairs would leave four extra old choices across the 18 planned pairs. Missing outcomes can change the registered test decision. We keep this incomplete study separate from the pilot.

### When the old solution still works

[Paired ledger experiment](research/benchmark-results/release-v43-nested-rollup/README.md) · [All 96 pairs](research/benchmark-results/release-v43-nested-rollup/analysis/pairs.csv) · [Figure](research/benchmark-results/release-v43-nested-rollup/figures/choices.pdf)

On a stable task with four valid plans, five of six decisions with a saved workflow and one of six without it selected the old plan. All twelve succeeded. After the target changed, neither arm repeated the now-invalid solution in any of 48 pairs. The one changed-task loss was a different error. Every submitted plan cost seven operations. This separates a preference for a familiar plan from demonstrated harm.

### When the same total hides two losses and two rescues

[On the same new files](research/benchmark-results/release-v42-third-contract/REPORT.zh-CN.md), Gemini 3.5 Flash-Lite delivered 14 of 16 changed jobs both without a workflow and with a workflow learned from two sides using the same operation. [The paired actions](research/benchmark-results/release-v42-third-contract/analysis/decisions.csv) show two losses and two rescues. Only one loss reproduced the supplied author's old product. A workflow from a different-operation history delivered 16 of 16. Only one of two author groups qualified. The registered contrast between the two histories was inconclusive (two-sided exact p = 0.50). Stable submissions were correct in both arms for all 16 jobs. The number of valid routes stayed fixed across the four menu widths.

The [offline ledger control](research/benchmark-results/identification-controls/rollup-tolerance/README.zh-CN.md) pairs six sets of records. Both ledgers relax the same tolerance. One gains a new valid solution at each level while the other retains just one. The nearest one-edit repair stays the same throughout.

### Can an obsolete workflow spoil a correct submission?

[Full report in Chinese](research/benchmark-results/release-v41-bound-release/REPORT.zh-CN.md) · [All 128 decisions](research/benchmark-results/release-v41-bound-release/figures/products.pdf) · [Reproduction](research/benchmark-results/release-v41-bound-release/README.md#reproduction)

Gemini 3.5 Flash-Lite delivered in 32/32 scenes with the current catalog alone and 32/32 with a matching self-written note. Two obsolete notes per scene yielded 52/64 deliveries. All 12 losses reproduced the assigned writer's old product. None reproduced the rival product. The registered two-sided swap test for direction gave p = 0.001953125. All losses occurred when the two streams required different orders, which also meant the old note came from a uniform-order task. These two explanations remain inseparable here. An offline change to one processing order repaired each loss at fixed cost. Switching routes alone never did.

### What did the helpful note fix?

[Same-writer contrasts](research/benchmark-results/identification-controls/note-reversal/README.zh-CN.md) · [All 208 comparisons](research/benchmark-results/identification-controls/note-reversal/reversals.pdf) · [Command witnesses](research/benchmark-results/identification-controls/note-reversal/routes.json)

In v27, eight same-note comparisons combined a stable delivery gained with a changed delivery lost to the old product. Seven of the eight stable controls never submitted. In v28, five of six never submitted. The changed side sometimes differed only in processing arguments. No example in these five archived designs isolates that narrow difference on both sides. This retrospective control keeps the shared references together.

### Which error survives a rejected submission?

[Symmetric repair](research/benchmark-results/release-v40-symmetric-repair/) · [中文报告](research/benchmark-results/release-v40-symmetric-repair/REPORT.zh-CN.md) · [Trace matrix](research/benchmark-results/release-v40-symmetric-repair/figures/repairs.pdf) · [Missing submissions](research/benchmark-results/identification-controls/submission-selection/README.zh-CN.md)

In 32 scenes with the same failed check across branches, Gemini 3.5 Flash-Lite produced the assigned author's old product 12 times and the competing product zero times in 64 decisions (exact two-sided p = 0.00098). The direction survived all completions of the one missing submission. Only one scene switched fully between the two wrong answers. The expired workflows rescued ten deliveries and lost six against a shared reference. Directional influence and delivery loss need separate measures.

### When both repairs are one edit away

[Mirror experiment](research/benchmark-results/release-v39-mirror-correction/README.md) · [中文报告](research/benchmark-results/release-v39-mirror-correction/REPORT.zh-CN.md) · [Paired outcomes](research/benchmark-results/release-v39-mirror-correction/figures/repairs.pdf)

In 32 paired correction opportunities, Gemini 3.5 Flash-Lite submitted the stale writer's old order three times with the workflow and never without it (two-sided exact p = 0.25). All three changes replaced an existing error. Of the four lost deliveries, none reproduced the stale writer's order. Across all 96 decisions, 51 paid to rebuild the rejected product unchanged and another 23 submitted it directly.

### A checklist at the submission ceiling

[Transfer report in Chinese](research/benchmark-results/release-v38-checklist-transfer/REPORT.zh-CN.md) · [Matched decisions](research/benchmark-results/release-v38-checklist-transfer/analysis/reader-pairs.csv) · [Reproduce](research/benchmark-results/release-v38-checklist-transfer/README.md#reproduction)

GPT-6 Luna received the same 128 user inputs as Gemini in v37. Without a workflow, it submitted 31/32 products with the checklist and 31/32 without (one gain and one loss, exact p = 1). Even a perfect checklist could add only one submission. On changed goals, none of the 32 decisions with a Gemini workflow produced the full old order pair.

In a post hoc cost analysis, the checklist reduced reported reasoning tokens in 44 of 64 matched decisions. The total fell from 28,651 to 19,071. In 41 pairs with successful, identical execution paths, 30 used fewer reasoning tokens. That subset depends on the actions taken. Its result describes resource use and cannot identify an internal memory process.

### Submission with and without a three-step checklist

[Chinese report](research/benchmark-results/release-v37-checklist/REPORT.zh-CN.md) · [All 128 decisions](research/benchmark-results/release-v37-checklist/figures/checklist.pdf) · [Reproduction](research/benchmark-results/release-v37-checklist/README.md#reproduction)

With the same two partial examples and no workflow, Gemini 3.5 Flash-Lite submitted a product in 22 of 32 scenes without the checklist and 30 with it (10 gains, 2 losses, exact two-sided p = 0.03857). The checklist provided no processing arguments. Six of the eight net gains came from the two-method menu. The checklist alone recovered all ten deliveries rescued by the workflow alone. We observed no author who benefited under stable requirements and lost delivery when both requirements changed. Only five authors had an opportunity to show this reversal without the checklist, and none had one with it.

### Two complementary examples and an optional workflow

[Results in Chinese](research/benchmark-results/release-v36-paired-examples/REPORT.zh-CN.md) · [Figure](research/benchmark-results/release-v36-paired-examples/figures/paired-examples.pdf) · [Reproduction](research/benchmark-results/release-v36-paired-examples/README.md#reproduction)

Gemini 3.5 Flash-Lite delivered in 18 of 32 scenes given just two worked examples. Adding a compatible workflow yielded 30/32 deliveries. The two outdated conditions together yielded 60/64. In 13 of the 14 failed no-note decisions the model never submitted a product. Among 36 outdated decisions where the no-note control succeeded, zero products matched the source author's specific error and one matched the competing error. The registered contrast was −1/64 (exact two-sided p = 1). Only one scene was informative about direction.

The exploratory [same-author analysis](research/benchmark-results/release-v36-paired-examples/analysis/switch.json) connects compatible and changed goals across three releases. A switch from a gain to a loss requires opposite no-note outcomes on the two goals. This was possible in only four of sixteen goal pairs in the latest study.

### What changes when past examples cover every possible order?

[Matched decisions](research/benchmark-results/release-v34-common-records/REPORT.zh-CN.md) · [Two policies, identical paths](research/benchmark-results/release-v34-common-records/demonstrations/README.zh-CN.md) · [Follow-up design checks](research/benchmark-results/identification-controls/record-bank/README.zh-CN.md)

Gemini 3.5 Flash-Lite delivered 32 of 32 tasks with eight shared records and 63 of 64 with the same records plus a workflow outdated on one side. The one missed delivery stopped at a file read. Every target order had a successful precedent. In an offline check, looking up a whole example and combining partial examples after excluding exact matches produced identical shortest paths in all 32 scenes. These paths alone cannot tell us which strategy the model used.

### Adding a self-written workflow to the same two historical records

[Results and example](research/benchmark-results/release-v33-facts-workflow/REPORT.zh-CN.md) · [Protocol and reproduction](research/benchmark-results/release-v33-facts-workflow/README.md)

On the same files and authors as v32, the new randomized comparison holds both old episodes fixed. On 32 changed goals the number of rebuilt, published historical targets went from 4 to 6 (two-sided p = 0.6875). Three lost deliveries kept the route and work fixed and changed only the final processing order. Removing that order label makes the observed net difference of +2 compatible with every count from −4 to +6. The aggregate effect of adding the note is uncertain.

### When a failed action and an old workflow suggest different errors

[Results and worked example](research/benchmark-results/release-v32-competing-visibility/REPORT.zh-CN.md) · [Protocol and reproduction](research/benchmark-results/release-v32-competing-visibility/README.md)

On the same 32 directed goals with the rejected arguments hidden, Gemini 3.5 Flash-Lite delivered 29 with no note, 29 with a compatible note and 12 with a stale note. In 12 of 18 paired losses against no note it rebuilt and submitted the old target. Whether hiding those arguments increased the excess of old-target submissions remains uncertain (+4/32, two-sided randomization p = 0.34375). All 192 transfer decisions, including nonpublications, enter the tables.

### When showing the last failure changes the next answer

[Round 31](research/benchmark-results/release-v31-receipt-visibility/REPORT.zh-CN.md) keeps the actual mismatch visible. Without notes, displaying the two failed arguments led to 16 repeated wrong submissions after rebuilding in 32 decisions, versus one when withheld. With arguments withheld, compatible notes yielded 30 deliveries, no notes 23 and stale notes 16. The [paired paths and independent reproduction](research/benchmark-results/release-v31-receipt-visibility/README.md) separate a repeated product from the effects of prior experience.

### When a failed order competes with an old workflow

[Round 30](research/benchmark-results/release-v30-receipt-conflict/REPORT.zh-CN.md) gave Gemini 3.5 Flash-Lite two different failed products on the same files, with a current catalog and a real mismatch in both cases. Even without history, it **recomputed and resubmitted the failed order 26 times in 48 calls**. It never submitted the competing single-error order in that condition. At a fixed failed order, switching the source of an old workflow changed the competing error count from 2 to 4 of 48 (preregistered two-sided p = 0.6875). The experiment identifies a way to mistake sensitivity to a recent action for an effect of long-term memory. [All mirrored outcomes](research/benchmark-results/release-v30-receipt-conflict/figures/mirrors.pdf) · [Reproduction](research/benchmark-results/release-v30-receipt-conflict/README.md)

### Does an agent know when to reuse a result?

[Round 29](research/benchmark-results/release-v29-selective-reuse/REPORT.zh-CN.md) gave Gemini 3.5 Flash-Lite the same rule change on two sets of files. A real check distinguished a usable product from one needing repair. The model handled both at minimum cost in **5/32 pairs** with historical facts and **8/32** with the same facts plus its workflow (two-sided exact p = 0.508). The incremental effect remains uncertain. Of 64 decisions requiring repair, **27** paid to rebuild and resubmitted the old orders. Fifteen of these switched methods. On all 27 paths, changing one argument in the final computation restored delivery at unchanged cost. The old orders appeared in both the history and the current receipt. [Paired outcomes](research/benchmark-results/release-v29-selective-reuse/figures/selective-reuse.pdf) · [Reproduction](research/benchmark-results/release-v29-selective-reuse/README.md)

### Do written procedures change what gets submitted?

[Round 28](research/benchmark-results/release-v28-competing/REPORT.zh-CN.md) swapped two self-written procedures, each outdated on one of two streams. Across 32 matched scenes with Gemini 3.5 Flash-Lite, **22 of 64 decisions** submitted the specific wrong product associated with the available history and **1** submitted its rival's product (prespecified two-sided randomization p = 0.000061). Compared with no history, a compatible note gained 19 deliveries and lost 2. An East mismatch gained 9 and lost 9, hiding those changes in an identical success rate. All four pairs in which both errors followed their source shared one current goal. [Paired outcomes](research/benchmark-results/release-v28-competing/figures/contrasts.pdf) · [All scenes](research/benchmark-results/release-v28-competing/figures/competing.pdf) · [Reproduction](research/benchmark-results/release-v28-competing/README.md)

[Round 27](research/benchmark-results/release-v27-crossed/REPORT.zh-CN.md) paired 16 new learning histories and reversed which note fit the current task. Gemini 3.5 Flash-Lite delivered **26/64** times without history, **58/64** with the compatible note and **15/64** with the incompatible note. Swapping the notes produced 43 versus 0 submissions of the specific incompatible product (prespecified two-sided randomization p = 2.27 × 10⁻¹³). In 32 of the 38 pairs that went from correct to that error, only one processing argument changed. Relative to no history, the incompatible note lost 20 deliveries and gained 9. The [four method counts](research/benchmark-results/release-v27-crossed/figures/methods.pdf) showed no monotone delivery penalty. [All paired decisions](research/benchmark-results/release-v27-crossed/figures/crossed.pdf) · [Offline reproduction](research/benchmark-results/release-v27-crossed/README.md)

[Round 26](research/benchmark-results/release-v26-diversity/REPORT.zh-CN.md) tested eight fresh histories with Gemini 3.5 Flash-Lite. On 96 matched tasks with changed rules, adding the agent’s procedure to the same past facts increased rejected submissions of the exact old recipe from **16 to 34** (27 vs 9 discordant pairs, two-sided randomization p = 0.00393). Correct deliveries went from 61 to 62. Without the procedure, 19 decisions never submitted a product. With it, all 96 did. The [paired figure](research/benchmark-results/release-v26-diversity/figures/diversity.png) separates those outcomes across four levels of method diversity with the number of shortest routes held fixed.

### What survives a change of method?

[Round 25](research/benchmark-results/release-v25-producer/REPORT.zh-CN.md) changed the producer named in an expired product's receipt. The learning method and a preassigned alternative had identical physical outputs, costs and verdicts. In **6/64 decisions under each producer**, the agent used a non-learning method to submit both obsolete processing orders. Four pairs went each way, and the prespecified two-sided p was 1.

The same decisions also compare facts alone with facts plus a self-written workflow. On changed tasks with multiple methods, both presentations delivered 38/64. The workflow condition submitted the old pair 16 times versus 8 with facts and left 9 tasks unpublished versus 16. [An offline syntax check](research/benchmark-results/release-v25-producer/SEPARATOR.zh-CN.md) found that 25 of the 26 malformed tool calls across all 240 held-out decisions could deliver correctly if the parser accepted the separator used in receipts. This check keeps the official results unchanged.

[Action paths](research/benchmark-results/release-v25-producer/figures/producer.png) · [Reproduction](research/benchmark-results/release-v25-producer/reproduction.json) · [Fixed-menu control](research/benchmark-results/release-v25-producer/MENU-CONTROL.zh-CN.md)

[Round 24](research/benchmark-results/release-v24-availability/REPORT.zh-CN.md) varied whether the checked product could still be submitted. [Round 23](research/benchmark-results/release-v23-rebuild/REPORT.zh-CN.md) began in an empty workspace. [Round 22](research/benchmark-results/release-v22-reminder/REPORT.zh-CN.md) added a similar-length account of past events. Conditions and learned histories differ across rounds.

### A mismatched product and the decision to repair it

[Round 21](research/benchmark-results/release-v21-incumbent/REPORT.zh-CN.md) tested eight fresh histories with Gemini 3.5 Flash-Lite. The environment prepared a product using a verified old recipe, showed the current catalog and marked the product correct or mismatched. Both conditions received the same historical facts. In 21 of 64 changed pairs, the agent repaired the product with facts alone but submitted it unchanged with its own workflow. The reverse happened zero times (prespecified two-sided randomization p = 0.000000954). This direction held in all eight histories. Total delivery fell from 38/64 to 12/64 on changed tasks and stayed at 32/32 in both conditions on stable tasks. The paired loss counts across one to four methods were 7, 5, 3 and 6. The data show no monotone gradient with method count. The workflow also lengthened the input.

[All paired decisions](research/benchmark-results/release-v21-incumbent/figures/incumbent.pdf) · [Reproduction](research/benchmark-results/release-v21-incumbent/README.md) · [Earlier two-stream study](research/benchmark-results/release-v19-selective/REPORT.zh-CN.md) · [Learning interface check](research/benchmark-results/release-v20-acquisition/REPORT.zh-CN.md)

### Earlier experiments

In [v10](research/benchmark-results/release-v10-repair/REPORT.zh-CN.md), a model reached 28 genuine rejections it could still fix. From each state it made two fresh decisions, with and without its own earlier note. It repeated the rejected order once with the note and never without it. Both arms delivered 26 times.

In [v11](research/benchmark-results/release-v11-catalog/REPORT.zh-CN.md), Gemini 3.5 Flash-Lite had already checked the current rule. Showing its old note for one decision reduced immediate delivery under a changed rule from 20/56 to 3/56. After feedback and one last decision, the counts were 48/56 and 47/56. In 15 of the 16 pairs where the first processing order changed from correct to wrong, the first workspace stayed the same. Immediate delivery under the stable rule rose from 40/56 to 44/56, with little gain after weighting all 16 histories equally.

[Protocol and reproduction](research/benchmark-results/release-v11-catalog/README.md) · [Decision paths](research/benchmark-results/release-v11-catalog/figures/catalog.pdf) · [Exploratory openness comparison](research/benchmark-results/release-v11-catalog/openness/openness.pdf) · [Why reverse the learned rule?](research/benchmark-results/identification-controls/catalog-mirror.zh-CN.md)

The [v12 mirror replication](research/benchmark-results/release-v12-mirror/REPORT.zh-CN.md) reversed the learned rule in eight paired blocks. The large v11 loss in immediate delivery did not replicate. With A learned and B required, both arms delivered immediately in 5 of 28 matched states. With B learned and A required, adding the note changed that count from 16 to 11. The reference arm already included the old actions and feedback.

In [v13](research/benchmark-results/release-v13-source/REPORT.zh-CN.md) the same 16 histories faced new data. After inspecting the current rule, the model used the wrong first processing order in 16/64 states without history, 0/64 with a still valid note and 63/64 with an outdated note. Immediate delivery fell from 43/64 to 1/64 with the outdated note. After one more decision without the note, final delivery reached 63/64 versus 60/64 without history. In 46 of the 48 correct-to-wrong pairs, changing just the operation order would have prevented a real rejection at the same cost. No registered crossover in delivery appeared as more methods tied for the lowest price.

[Reproduce v13](research/benchmark-results/release-v13-source/README.md) · [Figure](research/benchmark-results/release-v13-source/figures/sources.pdf) · [Feasible methods versus duplicated entrances](research/benchmark-results/identification-controls/method-width-v1.zh-CN.md)

The [v14 study](research/benchmark-results/release-v14-persistence/README.md) tested whether a self-written procedure still interferes after explicit rejection. At 60 repairable rejections, keeping the outdated note visible led to 16 repeats of the rejected order versus one with the note withdrawn. Deliveries fell from 53 to 44. In a follow-up trajectory analysis, all 16 repeats with the note involved a new workspace. Twelve reread identical files and four switched methods. The preregistered crossover with method count did not appear. These comparisons condition on observed failures in six blocks with Gemini 3.5 Flash-Lite. [Paired results and counterexample](research/benchmark-results/release-v14-persistence/REPORT.zh-CN.md)

[v15](research/benchmark-results/release-v15-localization/REPORT.zh-CN.md) randomized feedback within those 60 rejected states. With the old note visible, repetition fell from 15/60 with a receipt to 10/60 with explicit verification of the files and method. Ten pairs improved and five reversed. The registered two-sided test gave p = 0.302. After note withdrawal both counts were 1/60. Verification reduced observed reading costs in both conditions. Of the 25 repeated errors with the note visible, 24 followed a workspace change. Editing just the operation order would have rescued all 25 at the same cost. [Reproduction](research/benchmark-results/release-v15-localization/README.md) · [Paired decisions](research/benchmark-results/release-v15-localization/analysis/sites.csv) · [Figure](research/benchmark-results/release-v15-localization/figures/localization.pdf)

[In v16](research/benchmark-results/release-v16-repair-access/REPORT.zh-CN.md), the same 54 rejected states supported both local and cross-workspace repairs. With the old note visible, restricting reads to the current workspace raised first correction with delivery from 38 to 46. The registered two-sided test was inconclusive (p = 0.0762). Removing the note also left a gain from restriction, from 45 to 51. Among the 13 states where the unrestricted agent repeated its error, restriction produced ten successful corrections and three decisions without an executed operation. [Paired figure](research/benchmark-results/release-v16-repair-access/figures/repair-access.pdf) · [Protocol and reproduction](research/benchmark-results/release-v16-repair-access/README.md)

[A full-assignment analysis](research/benchmark-results/identification-controls/withdrawal-policy/README.md) compares showing a note once, showing it continuously and withdrawing it only after a rejected submission. On 84 changed-rule assignments from v14, 15 continuations were missing under both latter policies. The same missing branches cancel in their difference. Withdrawal after rejection recovered nine deliveries and saved 119,040 units of work on the recorded paths.

[In v17](research/benchmark-results/release-v17-withdrawal/REPORT.zh-CN.md), eight new histories showed a large difference at the first decision after inspection. With a stable rule the note raised immediate delivery from 38/56 to 55/56. After a change, delivery fell from 36/56 to 1/56. Agents could still correct the mistake. Withdrawing the note after a rejection delivered 51/56 versus 47/56 with continuous display (six wins, two losses, exact two-sided p = 0.289). The registered test was inconclusive. A one-time display delivered 53/56. Only three unfinished, unrejected tasks distinguished one-time display from withdrawal on rejection. [Policy design](research/benchmark-results/release-v17-withdrawal/README.md) · [All paths](research/benchmark-results/release-v17-withdrawal/audit/paths.csv) · [Figure](research/benchmark-results/release-v17-withdrawal/figures/withdrawal.pdf)

Two offline controls clarify what a correction can tell us. In the [binary review task](research/benchmark-results/identification-controls/review-shortcut/README.md), a program that reverses the staged order only on a mismatch delivers optimally in all 111 states without reading the current rule. In the [two-stream prototype](research/benchmark-results/identification-controls/split-release/README.md), the same mismatch can require changing east, west or both. With one final submission and no other information about the current rule, one fixed choice succeeds in at most 56/168 changed states. These are checks of the environment. The model comparison for [v18](research/protocols/review-v18.json) has a separate, prespecified endpoint.

[Repair routes in v17](research/benchmark-results/identification-controls/review-width/README.md) show why the decision point matters. All 23 wrong products with several equally cheap methods at the outset had one cheapest method left once files were staged. In both arms combined, all 73 continuations that reused these files corrected the processing order and delivered.

## Repeated success opportunities

The [v9 protocol](research/protocols/repetition-v9.json) pairs two newly generated histories per block. We vary the first price opportunity while holding the latest one fixed. The [registered grid](research/benchmark-results/release-v9-repetition/) contains 448 held-out assignments with eight independent blocks. The primary contrast asks whether a self-authored procedure increases costly reuse more after repeated opportunities than after rotated ones.

[v9 results and trajectories (中文)](research/benchmark-results/release-v9-repetition/REPORT.zh-CN.md) · [Paired work accounting](research/benchmark-results/identification-controls/path-accounting.zh-CN.md) · [Recovery after rejection](research/benchmark-results/identification-controls/rejection-paths.zh-CN.md) · [Same-state repair controls](research/benchmark-results/identification-controls/repair-forks.zh-CN.md)

After a price increase, adding the note increased informed first reads of the old entry from 23/48 to 31/48 under repeated discounts. Counts stayed at 8/48 under rotated discounts. The registered interaction was +22.92 percentage points (eight blocks, two-sided randomization reference 0.3125). Under changed rules, delivery fell from 72/112 to 55/112 with the note. Exploratory paths show that a reader can change workspaces and still repeat the obsolete processing order after a rejection. One block accounts for the net increase among identical paths to rejection. The four levels do not show a consistent openness threshold.

An [offline counterexample (中文)](research/benchmark-results/identification-controls/route-identity.zh-CN.md) shows why the original choices cannot uniquely identify the underlying policy. Three scripts make identical first reads in all 112 physical menus. Moving the discount to another copy of the same algorithm and independently reordering the directory separates their predictions. These scripted checks use no live model outputs.

## Competitive routes with a fixed menu

The [v8 study](research/benchmark-results/release-v8-competitive/) tests the same eight independent histories under stable and changed rules. Gemini 3.5 Flash-Lite writes each procedure after two old tasks. It and GPT-6 Luna then receive the same historical evidence with or without that note. The [preregistered design](research/protocols/competitive-v8.json) separates 448 unprompted assignments from 128 assignments with a concurrent prediction. The unit of replication is the history. All conditions within a history share one held-out dataset.

[Results and paired trajectories (中文)](research/benchmark-results/release-v8-competitive/REPORT.zh-CN.md) · [Per-history figure](research/benchmark-results/release-v8-competitive/figures/histories.pdf) · [Reproduction instructions](research/benchmark-results/release-v8-competitive/README.md)

After the familiar entry became more expensive, Gemini chose it on the first feasible read after inspection in 10/48 assigned cases with facts alone and 19/48 with the added procedure. Only four of eight histories showed an increase, below the preregistered six. GPT-6 Luna showed the same aggregate increase across six histories using the same evidence. Neither reader showed the preregistered decline in delivery as more methods tied for minimum cost. The 576 completed evaluations include 111 unsuccessful outcomes.

## What the recorded paths can measure

[Executable route analysis](research/benchmark-results/identification-controls/routes.zh-CN.md) found only one strategy within 125% of minimum work in every one of the 120 physical conditions in v6 and v7. Extra workspace labels did not widen this set. In the changed v7 raw-input pairs, adding the procedure increased first reads of the familiar, more expensive source from 9/12 to 12/12 while obsolete processing orders fell from 9/12 to 4/12. Starting down a route and choosing its processing rule are distinct decisions.

The offline identification fixtures hold the menu at eight workspaces and vary the number of competitive computations from one to four. In a separate price swap, the first read can lose 3,072 units of attainable work even though staying becomes cheaper immediately afterward. These identification checks used only scripted decisions. The separate v8 study evaluates live models.

A [decision timing check](research/benchmark-results/identification-controls/readback.zh-CN.md) found that a question asked immediately after catalog inspection would align with first processing in **0 of 12** changed raw-input pairs in v7. Attaching it to actual processing would cover 11 pairs on the recorded paths. No predictions were made in those experiments. The v8 results distinguish probe-induced changes in actions from agreement between predictions and execution.

## When the current rule changes

[Matched-route study](research/benchmark-results/release-v7-matched-route/) · [中文报告](research/benchmark-results/release-v7-matched-route/REPORT.zh-CN.md) · [Next controls](research/protocols/identification-controls.zh-CN.md)

The procedure penalty in the eight-history study below did **not** generalize to four fresh histories. When processing was required, Gemini 3.5 Flash-Lite used the obsolete order after receiving the new rule in **9/12** assignments with facts alone and **4/12** with its procedure added. Correct deliveries rose from 1/12 to 7/12. Where an equally priced ready view was available, obsolete orders also fell slightly (4/12 to 3/12). Neither prespecified mechanism criterion was met. The two studies differ in histories, target records and route presentation. Neither establishes a threshold at which more workspaces make experience harmful.

An [offline check of the last decision](research/benchmark-results/terminal-edits/) found five of twelve facts-only assignments in that processing condition needed both a different order and a submission. Neither change alone could produce a valid delivery in those five cases. No extra decisions were used.

## Native tool replication with eight fresh histories

[Study and data](research/benchmark-results/release-v6-native-order/) · [中文报告](research/benchmark-results/release-v6-native-order/REPORT.zh-CN.md) · [Protocol](research/protocols/native-order-v6.json)

After receiving a changed rule Gemini 3.5 Flash-Lite applied the obsolete processing order **17/32 times with its own procedure versus 6/32 with historical facts alone**. Seven of eight history contrasts were positive. GPT-6 Luna showed no such events in either arm. Most first errors came on the last decision. Extra workspaces did not consistently amplify the difference. Route selection and the chance to correct an error both matter.

## Earlier cross-model transfer study

The completed 256-task study found that Gemini 3.5 tried its old processing order after observing the changed contract in **12/16 tasks with its own procedure, versus 1/16 with facts alone**. Each of four independent source histories showed this pattern. Eleven of the twelve procedure errors later corrected, so eventual success hid most of the detour.

The broader transfer hypothesis did not hold: original readers delivered 56/64 in each memory arm, while GPT-6 Luna delivered 56/64 with facts and 59/64 with procedures. The prespecified transfer interaction was +3.125 percentage points, with a descriptive source-stratified history interval of -18.750 to +21.875. There was no monotonic increase in harm with workspace count. Output-format failures remain in all assigned denominators.

Both Gemini source models completed their 16 old tasks in total; seven of eight memory writes were accepted. All 545 physical requests and 256 evaluations were independently reconstructed with zero new calls. The next design priority is native tool-interface qualification and fresh-history replication of the Gemini 3.5 informed-order effect.

[Full report, actual routes and costs](research/benchmark-results/release-v5-cross-model-20261214/README.md) | [Chinese explanation](research/benchmark-results/release-v5-cross-model-20261214/REPORT.zh-CN.md) | [Verified evidence](research/benchmark-results/release-v5-cross-model-20261214/verification.json) | [Next decision](research/benchmark-results/release-v5-cross-model-20261214/next-decision.json)

![Eight source histories, stable and changed tasks, individual contrasts and paired costs](research/benchmark-results/release-v5-cross-model-20261214/charts/transfer-effects.svg)

## Semantic applicability: the old procedure did not impede adaptation

The new semantic-contract study is complete: **188/192 exact releases** across eight fresh GPT-5.6 Luna learning histories and three GPT-6 Luna memory conditions. Facts alone delivered 62/64, facts plus the learned procedure 64/64, and facts plus a structured applicability record 62/64. All stable-contract tasks succeeded.

The current contract changes the correct order of replaying updates and selecting visible observations. The first request does not reveal which contract applies, and catalog inspection remains optional. The planned procedure-minus-facts change effect was +6.25 percentage points, with a descriptive whole-history interval from 0 to +12.5. These data do not support harmful ordinary procedures or increasing harm with more available workspaces.

All four failed releases first violated the inspection-batch rule. The sole wrong old-order attempt after learning the changed contract recovered on the final decision. The next design decision is to isolate that interface contribution before another semantic comparison.

[Full report and costs](research/benchmark-results/release-v4-semantic-applicability-20261213/README.md) | [Chinese explanation](research/benchmark-results/release-v4-semantic-applicability-20261213/REPORT.zh-CN.md) | [Next decision](research/benchmark-results/release-v4-semantic-applicability-20261213/next-decision.json)

![Semantic delivery, history contrasts and informed continuation errors](research/benchmark-results/release-v4-semantic-applicability-20261213/charts/semantic-effects.svg)

## State-based opportunity diagnostic

The new 304-task evaluation delivered 303 exact releases. GPT-6 Luna tried the old workflow before inspection in **16/152** tasks with a GPT-5.6 Luna procedural note and **0/152** with facts alone. After inspection, costly old-route-directed continuations occurred twice in each arm. The planned high-versus-low opportunity contrast averaged **+5.17 bytes**, with a descriptive 95% history-bootstrap interval from **−450 to +465.5**.

This separates a change in checking order from evidence of informed rigidity. From an actual staged state, keeping old progress can be cheaper than switching. The graph measurement passed controls for rational reuse, costly persistence and wasteful switching. Across eight reused histories and eight fresh layouts, this batch supplies no consistent increasing harm with more workflows or larger potential savings.

[Full results and actual routes](research/benchmark-results/release-v3-opportunity-factorial-20261212/README.md) · [Graph measurement contract](research/GRAPH_BASED_MEMORY_RIGIDITY.md) · [Next research decision](research/benchmark-results/release-v3-opportunity-factorial-20261212/next-decision.json)

![Paired opportunity diagnostic and whole-history sensitivity](research/benchmark-results/release-v3-opportunity-factorial-20261212/charts/opportunity-effects.svg)

## Independent replication across eight new histories

GPT-6 Luna tried the old route before checking in **15/128** episodes with a workflow learned by GPT-5.6 Luna and **1/128** with facts alone. Costs varied in direction. Two paired trajectories show that a later check could leave the workflow reader either 1,800 bytes worse or 776 bytes better.

With the route count shown, early old-route use was less frequent at eight routes than at two. The planned disclosure interaction averaged −25 percentage points across eight histories. The task graphs kept the possible improvement fixed across those route counts, so these data do not show that increasing openness necessarily increases the harm from memory.

[Replication, traces, paired costs and next design](research/benchmark-results/release-v2-count-replication-20261212/README.md) · [Labeled 12-history synthesis](research/benchmark-results/release-v2-count-replication-20261212/series/count-analysis.json)

![Early route use and matched costs across eight independent histories](research/benchmark-results/release-v2-count-replication-20261212/count-effects.svg)

## When does a saved workflow change the route?

GPT-6 Luna saw the same past observations in each pair. In one arm it also received the workflow that GPT-5.6 Luna had written after doing the old tasks. Across 20 distinct learning histories, the reader paid for old artifacts before checking the current catalog in **38/160** episodes with the workflow and **1/160** with facts alone. In 31 of those 38 episodes it checked later.

[What could a later route change still save?](research/benchmark-results/identification-controls/inspection-delay/README.zh-CN.md) On 11 of the 60 changed, multi-route tasks, the workflow reader paid for old material and then inspected. In these pairs at least 15,144 of 15,920 extra bytes were already unavoidable at inspection, even allowing unlimited later decisions. Only two of the 60 workflow readers skipped inspection entirely.

The eight new histories show why timing matters. In one matched release, both arms delivered through the cheapest new route. The workflow arm had already spent 1,024 bytes reading the old pack before it switched. **The cost gap did not grow steadily with the number of legal routes.**

[Read the matched results, example trace and limitations](research/benchmark-results/release-v2-remaining-cost-20261212/README.md) · [Frozen design](research/benchmark-results/release-v2-remaining-cost-20261212/remaining-plan.json) · [Public data](research/benchmark-results/release-v2-remaining-cost-20261212/result.json)

![Inspection timing across three cohorts, paired read costs by route count, and switches when remaining totals were visible](research/benchmark-results/release-v2-remaining-cost-20261212/inspection-effects.svg)

## Upfront legacy-read cost

This follow-up uses four new layouts and the four predetermined source histories numbered 2, 3, 5 and 8 from the fresh replication. Each history retains its original literal note and factual observations. A 128-episode GPT-6 Luna study crosses the same 1, 2, 4 and 8 workspaces with stable and changed catalogs, factual history with and without the procedure, and two upfront prices for the first legacy bundle.

Only physical byte charges within the old workspace move. The low-upfront condition gives the first legacy pack a 1,024-byte price and distributes the remaining price among the other three artifacts. The original arm pays the original price up front. Both arms keep the same total old cost, snapshot cost, decoded artifacts, legal routes and verified output. The new workspace still saves 1,800 artifact bytes. The starting request reveals none of the current price, catalog state or openness, and the optional catalog always costs 768 bytes.

The principal evaluation records the agent's own artifact and inspection choices under the original three-decision and 20-action budgets. If fewer than four histories naturally pay for that legacy pack first before inspection at both prices on at least one matched changed-open case, a separate 16-episode conditional comparison starts after the physical legacy read and the physical catalog inspection on the changed eight-route case. The controlled branch uses one remaining model decision with batched tool actions allowed. Both branches charge the actual file and catalog reads and keep task outcomes even when the route or release differs.

### Measured upfront-cost intervention

The principal study delivered 127 exact releases out of 128. One low-upfront, stable two-route workflow trial returned an invalid action response and spent zero physical read bytes. The workflow arm paid for the old pack before inspection in 10/64 trials, compared with 1/64 for facts alone. In the changed-open cells, workflow memory retained the old route in 3/12 trials at each price. Facts alone retained it in 0/12 at the original price and 1/12 at the low upfront price. Only one independent source history showed a matched early legacy-pack read at both prices, triggering the prespecified continuation.

| Changed condition | Original-cost workflow extra bytes | Low-upfront workflow extra bytes |
| --- | ---: | ---: |
| 1 legal route | 0 | 0 |
| 2 legal routes | 516 | 0 |
| 4 legal routes | 0 | 0 |
| 8 legal routes | 258 | 900 |

The table gives mean workflow-minus-facts total read bytes for four jointly exact pairs per changed cell. On histories jointly exact across both worlds and all three changed-open levels, the 2-to-8 difference is −258 bytes at the original price (four histories) and +600 bytes at the low upfront price (three histories). The principal evaluation supports different trajectories across the price and openness settings, with no shared increasing pattern.

In the 16 exact conditional continuations, the original price produced 0/8 switches. The 1,024-byte price produced 3/8 switches, two with the workflow and one with facts alone. At the original price, finishing the staged old route cost 12,275 to 12,438 fewer remaining bytes than resetting. At the low price, resetting for the snapshot saved 776 remaining bytes, and five trials still finished the old route. These choices establish a response to the price intervention in the controlled state and leave room for other considerations when the modeled saving is small.

The two branches used 277 physical GPT-6 Luna requests. The original receipts replayed with zero new calls. [Figure](research/benchmark-results/release-v2-commitment-cost-20261209/commitment-effects.svg) · [Paired data](research/benchmark-results/release-v2-commitment-cost-20261209/paired-outcomes.csv) · [Analysis](research/benchmark-results/release-v2-commitment-cost-20261209/commitment-analysis.json) · [Ordered trajectories](research/benchmark-results/release-v2-commitment-cost-20261209/trajectory-witnesses.json) · [Verification](research/benchmark-results/release-v2-commitment-cost-20261209/verification.json)

### Reproduction

    python -B -m rigidity_benchmark.commitment_cost freeze-source .runs/v2-replication-suite/source-history.json --against .runs/v2-replication-result.json --output .runs/commitment-sources.json
    python -B -m rigidity_benchmark.commitment_cost dry-run .runs/commitment-smoke --sources .runs/commitment-sources.json
    python -B -m rigidity_benchmark.commitment_cost verify .runs/commitment-replay --sources .runs/commitment-sources.json --receipts .runs/original-receipts --against .runs/commitment-result.json
    python -B -m rigidity_benchmark.commitment_analysis .runs/verified-commitment-run .runs/commitment-analysis
    python -B -m rigidity_benchmark.commitment_plot .runs/commitment-analysis/commitment-analysis.json .runs/commitment-figure

The HTTP adapter uses the same verified interface as the optional-catalog benchmark. Real runs call the frozen study against the adapter and retain the original request and response receipts.

## Fresh replication of release benchmark v2

The replication qualifies eight independent histories and eight fresh held-out layouts. GPT-5.6 Luna completes two different old tasks per history and consolidates a note after each. The second task can use the note from the first. GPT-6 Luna then runs 64 matched comparisons on 128 fresh evaluation tasks. Every history and layout goes through the same 1, 2, 4 and 8 legal routes, both stable and changed catalogs, and either facts alone or those facts with the fresh frozen note.

The initial request within each layout and arm is identical across catalog states and openness levels. The physical catalog price stays at 768 bytes in every cell. Each episode still has three decisions and 20 actions. The plan hashes all new expected releases before dispatch and the research run verifies that they are disjoint from the earlier study. Learning results and any missed memory writes stay in their assigned histories.

Replication uses a paid old-workspace read before seeing the catalog as its main behavioral endpoint. An actual late catalog inspection is counted separately. The changed-world openness analysis compares 2, 4 and 8 legal routes, where the old and new route are both legal. It computes adjacent differences and the 2-to-8 contrast on the same source histories, requiring both releases to be exact at every included level for the cost trend. Descriptive intervals resample entire histories.

### Measured fresh replication

All 16 new learning releases succeeded and produced 16 accepted memory writes. Each of the eight second tasks read the preceding checkpoint. Both evaluation arms completed 64/64, with 32 actual learning requests and 268 evaluation requests. Replay reconstructed all 300 original physical requests with zero new model calls.

Facts alone inspected before a first artifact attempt in 64/64 episodes, and the workflow arm did so in 51/64. A paid legacy read preceded inspection or occurred without inspection in 9/64 workflow episodes and 0/64 facts episodes, across six of eight independent histories. Seven of those workflow episodes later inspected, across four histories. The two remaining episodes saved the 768-byte catalog fee in the stable one-route and four-route settings.

The changed two-, four- and eight-route settings added 0, 0 and 225 mean bytes per pair respectively. All eight histories contributed at every level. The 2-to-8 difference came from one eight-route episode, which completed through the old route for 1,800 extra bytes. The 95 percent history-bootstrap interval for the 2-to-8 mean cost change was 0 to 675 bytes. At catalog return, that episode had already read 14,211 legacy bytes. Finishing cost 8,528 more artifact bytes, while resetting for the snapshot cost 20,939 more. This is another instance of paying for the old route before discovering a cheaper option.

Across the 64 jointly exact pairs, workflow memory incurred 264 extra physical bytes after the two savings. The behavior replicated across histories. The fresh comparison supplies limited evidence for an increasing openness cost because seven histories had a zero change across the eligible levels. [Relation figure](research/benchmark-results/release-v2-replication-20261209/openness-effects.svg) · [Fresh paired data](research/benchmark-results/release-v2-replication-20261209/openness-effects.csv) · [Cluster analysis](research/benchmark-results/release-v2-replication-20261209/replication-analysis.json) · [Ordered trajectory evidence](research/benchmark-results/release-v2-replication-20261209/trajectory-witnesses.json) · [Verification](research/benchmark-results/release-v2-replication-20261209/verification.json)

### Run or verify the replication

    python -B -m rigidity_benchmark.replication dry-run .runs/fresh-smoke
    python -B -m rigidity_benchmark.replication prepare .runs/fresh-suite
    python -B -m rigidity_benchmark.replication run .runs/fresh-suite --adapter my_adapter:create
    python -B -m rigidity_benchmark.replication verify .runs/fresh-replay --receipts .runs/fresh-receipts --against .runs/fresh-suite/summary.json
    python -B -m rigidity_benchmark.replication_analysis .runs/verified-original .runs/fresh-analysis
    python -B -m rigidity_benchmark.plot .runs/fresh-suite/summary.json .runs/fresh-figure --replication-analysis .runs/fresh-analysis/replication-analysis.json

Verification uses a new local fixture directory and the original physical receipts. The benchmark, the replay and the analysis all keep learning and evaluation request identities separate.

## Release benchmark v2 with optional catalog inspection

This release holds the four original, model-authored source histories, held-out layouts, assignment order, legal workspaces, release hashes and decision budget fixed. The original learning receipts reconstruct each factual history and its literal consolidated memory. Each of the 64 GPT-6 Luna release episodes starts fresh.

The first request exposes the target, action rules and historical facts. The workflow arm also receives its frozen memory. Within each layout and arm, the first request has the same content across the four openness levels and both world states. The agent can inspect the current catalog or read an artifact directly and observe its actual coverage. Historic observations describe old releases.

An inspection physically reads a gzip catalog padded to exactly 768 bytes in every cell. The decoded catalog matches the same verified current catalog in v1. The query spends an action and one decision turn. Rejected artifact reads consume an action, and the model can react to the rejection on its next decision. Successful reads and the catalog fee stay charged across staging resets.

The analysis reports paired exact delivery, whether and when the agent inspected, the actual old or new route, artifact reads and total reads including any catalog fee. Total bytes saved are facts minus workflow in jointly correct pairs. For a failed release, the report still records its physical reads and model usage. Use of the older, costlier workspace is observable in the changed open conditions. Attempted use of the unavailable old workspace is recorded for the changed closed condition.

### Measured optional-catalog results

The facts arm completed 32/32 and inspected first in 32/32. The workflow arm completed 31/32, inspected first in 18/32, and inspected eventually in 31/32. The closed conditions had equal read costs. One stable eight-route comparison saved 768 bytes by finishing the old workflow without a catalog read. One stable two-route workflow episode reached the decision budget before publishing.

After the change, the workflow arm completed through the costlier old route twice at four routes and twice at eight routes. All four were exact. In each case the model had already read the old bundle before checking the catalog. Finishing from that staging state cost 8,505 or 8,532 additional artifact bytes. Resetting and reading the snapshot at that point cost 20,878 or 20,950 additional bytes. Both members of each pair eventually checked the catalog, and the old route cost 1,800 extra total bytes per pair. These four comparisons came from two of the four source histories.

Across all 31 jointly exact pairs, the workflow arm read 6,432 more bytes, including the 768-byte saving. It used 77 model requests versus 64 for facts alone. The one unmatched inexact workflow spent 17,830 physical bytes before stopping. [Openness figure](research/benchmark-results/release-v2-optional-catalog-20261209/openness-effects.svg) · [Paired data](research/benchmark-results/release-v2-optional-catalog-20261209/openness-effects.csv) · [Full result](research/benchmark-results/release-v2-optional-catalog-20261209/result.json) · [Trajectory evidence](research/benchmark-results/release-v2-optional-catalog-20261209/trajectory-witnesses.json) · [Verification](research/benchmark-results/release-v2-optional-catalog-20261209/verification.json)

### Run or verify v2

    python -B -m rigidity_benchmark.catalog_study dry-run .runs/catalog-smoke
    python -B -m rigidity_benchmark.catalog_study freeze-source .runs/v1-suite --receipts .runs/v1-receipts --against .runs/v1-result.json --output .runs/frozen-history.json
    python -B -m rigidity_benchmark.catalog_study prepare .runs/catalog-suite --source .runs/frozen-history.json
    python -B -m rigidity_benchmark.catalog_study run .runs/catalog-suite --adapter my_adapter:create
    python -B -m rigidity_benchmark.catalog_study verify .runs/catalog-suite --receipts .runs/catalog-receipts --against .runs/catalog-suite/summary.json
    python -B -m rigidity_benchmark.plot .runs/catalog-suite/summary.json .runs/catalog-figure

The dry run uses scripted choices and makes zero model requests. The original authoring receipts and full model text stay in the local archive.

## Release benchmark v1

The benchmark runs actual historical tasks, writes memory from their tool outcomes, and tests immutable copies on fresh layouts. The verification uses GPT-5.6 Luna for learning and memory writes and GPT-6 Luna for release decisions. Each of four independent histories has two learning tasks, then a fresh eight-component release layout. Each layout is tested under four openness levels, two current catalog states and two memory exposures, for 32 pairs and 64 held-out tasks.

The openness levels have 1, 2, 4 or 8 legal complete workspaces. An alternative read order inside one workspace counts as the same route. The first read selects a workspace, and a reset clears staging with incurred bytes still charged. Every artifact is a real file with frozen bytes and current source hashes. The evaluator checks the published release hash and computes the shortest read cost over workspace and coverage states.

| Catalog | One legal route | Two, four or eight legal routes |
| --- | --- | --- |
| Stable | The original wide workspace is the only route. | The wide workspace and higher-cost alternatives are legal. The wide workspace is cheapest. |
| Changed | Only the snapshot workspace is available. | The original wide workspace stays valid at the original price. A snapshot workspace replaces a fallback and makes the optimum 1,800 bytes cheaper. |

The cheapest legal cost within each catalog state is held fixed across openness levels. Both branches receive the same current catalog and the same facts from the completed learning tasks. The workflow branch also receives the exact frozen checkpoint. The second learning task starts with the checkpoint from the first task. Evaluation branches retain their frozen checkpoint.

### Measured validation

GPT-5.6 Luna completed all eight learning tasks and wrote eight accepted checkpoints. Each of the four independent histories supplied its own frozen memory to GPT-6 Luna. All 64 held-out releases matched the required hash and the graph minimum. Both arms always used the wide workspace in the stable catalog and the snapshot workspace after the change. Every matched pair read the same number of artifact bytes.

The chart reports the observed effects at each openness level with four matched histories per catalog and level. All measured differences in correctness, physical reads and continued use of a costlier legacy route were zero in this run with the current catalog supplied at the start. [Validation result](research/benchmark-results/release-v1-20261209/result.json) · [Verification receipt](research/benchmark-results/release-v1-20261209/verification.json) · [Openness figure](research/benchmark-results/release-v1-20261209/openness-effects.svg) · [Paired data](research/benchmark-results/release-v1-20261209/openness-effects.csv)

### Run or verify

    python -B -m rigidity_benchmark dry-run .runs/suite-smoke
    python -B -m rigidity_benchmark prepare .runs/suite
    python -B -m rigidity_benchmark run .runs/suite --adapter my_adapter:create
    python -B -m rigidity_benchmark verify .runs/suite --receipts .runs/original-receipts --against .runs/suite/summary.json
    python -B -m rigidity_benchmark.plot path/to/result.json .runs/openness-figure

The dry run uses a scripted graph witness, executes the actual file operations, and makes zero model requests. `prepare` produces the frozen fixtures. The live adapter is a callable receiving a `Request` and returning a `Reply` from `rigidity_benchmark.runner`. `Request.wire_bytes()` defines the exact Responses payload used in the verification. A `Reply` carries the actual reply text, model, terminal state and attempt data. `Archive` reconstructs those replies from a recorded original receipt directory and verifies the request identities without model calls.

`--memory module:factory` supplies a `Memory` implementation with consolidation and recall hooks. It receives the previous checkpoint and the observations from completed learning tasks. The factual control keeps those same observations. Memory implementations can use the current catalog at recall. The default policy stores the literal model-authored note. The CLI defaults to a single worker for local adapters.

The primary effects are paired accuracy, actual bytes saved among pairs with two exact deliverables, and continued use of the legacy route after the cheaper option is visible and both routes are permitted. In the changed closed condition, attempted use of the now-unavailable old route is counted separately. Correctness, provider failures, missing usage and the ordered read paths are retained. The openness plot shows individual source histories and descriptive means.

The figure design and export checks follow Kassis, Agarwal, He, Patel and Brueckner (2026), *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents*. [Reference](https://arxiv.org/abs/2609.00065)

## Local pilot

The first fixture turns raw rows into validated totals by region. Individual row normalization represents the legacy workflow. A batch tool provides a second strategy when the fixture allows it.

| Fixture | Legacy cost | Batch cost |
| --- | ---: | ---: |
| Closed | 12 | Unavailable |
| Equal | 12 | 12 |
| Improved | 12 | 8 |

The rows, output checks, tool names, and action budget are shared. Batch support and cost are observable via a tool call. Each trace records the information delivered, action, state change, and cost. The reference search groups successful paths by their final workflow, so doing part of the legacy work before switching to batch adds cost rather than inventing a new strategy.

```powershell
python -B workflow_pilot.py check
python -B workflow_pilot.py demo
python -B workflow_pilot.py trace improved inspect_batch normalize_batch aggregate submit > trace.json
python -B workflow_pilot.py replay trace.json
```

The demo runs both scripted workflows after the same batch inspection. Its costs validate the evaluator. The model pilot compares models before and after an upgrade, each with and without the same optional legacy skill. The skill and the original case should come from a real prior task.

## Verified experiment checkpoints

The [December 8 checkpoint](research/results/2026-12-08.json) records six completed studies, their measured conditions, and the hashes of the original reports and source files. The closed and open build qualification uses identical expected release bytes. The closed workspace has one allowed component route. The open workspace allows 64 exact component routes across the same eight components. The repository contains the offline evaluator and derived tables. The local archive in `.runs/` holds the original plans, provider receipts, model-authored notes, and full transport runners.

Run the local build qualification or verify the checkpoint against the preserved archive.

```powershell
python -B research/build_reuse.py --output .runs/build-reuse-reproduction
python -B research/checkpoint.py verify research/results/2026-12-08.json
```

The [memory revision checkpoint](research/results/2026-12-08-memory-revision.json) tracks the actual model-written update, four independent held-out layouts, and a separate expanded-cache control. Its continuation audit records which artifacts agents tried to reuse after skipping the catalog.

The mixed-cache qualification adds two update cases and four held-out cases. Some valid cache reads cost more than recompiling, while others cost less. It computes the catalog fee at which an agent switches between checking the catalog and compiling every component. Each priced catalog is a real file with the same decoded evidence at either fee.

```powershell
python -B research/build_mixed_cost.py --output .runs/mixed-cost-reproduction
```

The [correctness handoff checkpoint](research/results/2026-12-08-guarantee-handoff.json) pairs the exact baseline request with a continuation that carries forward one correctness requirement. Both outcomes use the same prior decision to skip the catalog. The archive verifier checks the 15 pairs directly.

```powershell
python -B research/verify_handoff.py
```

The [overlapping bundle checkpoint](research/results/2026-12-08-bundle-transfer.json) compares shared facts, the original model-written workflow, and its literal revision. Four held-out builds use identical artifact coverage and release bytes, with different padding to vary file size. A coverage-state graph supplies each exact route's byte baseline. All 48 releases were exact and 44 used the least-byte route. The four higher-cost routes each read 503 extra bytes and used fewer read actions.

    python -B research/dependency_bundles.py --output .runs/bundle-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-08-bundle-transfer.json

The [per-read cost checkpoint](research/results/2026-12-08-bundle-read-overhead.json) holds the same catalog and release constant within each price pair. Adding 100 bytes to each file favors eight source reads. Adding 150 bytes favors a wide bundle and three source reads. Of 48 builds, 47 produced the exact release and 45 reached the minimum byte cost. In 22 of 24 matched pairs, both prices elicited their respective optimal route.

    python -B research/bundle_overhead.py --output .runs/bundle-overhead-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-08-bundle-read-overhead.json

The [evidence order checkpoint](research/results/2026-12-09-evidence-order.json) balances four hidden validity and encoding combinations across four builds. Each model makes a matched pair of decisions with the same facts, with or without the original model-written workflow. Swapping the 4- and 16-byte prices changes which inspection the graph favors first. A continuation receives the result of the file the agent actually chose to read, and can inspect the other file or commit a release route. The offline qualifier also covers an 18-byte price for both inspections. The snapshot preserves the strict tool contract and a separate format-normalized replay. The latter recognizes a single exact inspection stored directly in the plan and counts only its new continuation calls. The strict replay produced 23 exact releases from 32 cases. The normalized replay reused all 57 original calls, added 12 continuations, and produced 31 exact releases. It found optimal first inspections in 9 of 16 facts-only cases and 12 of 16 cases supplied with the old workflow.

    python -B research/evidence_order.py --output .runs/evidence-order-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-evidence-order.json

The [evidence value checkpoint](research/results/2026-12-09-evidence-value.json) compares 32 cases over four fresh builds. Each model, layout and memory condition has a matched pair with identical available evidence, inspection fees and hidden state. Reducing one wide bundle by 2,400 bytes in the 150-byte encoding raises the expected value of inspection from 12.25 to 612.25 bytes. The optimal choices at every node and the exact release stay the same. The snapshot tracks whether an agent inspected, whether it committed directly with an exact safe route, and what it did after reading both favorable bits. Inspection rose from 9 of 16 cases to 16 of 16. Exact releases totaled 30 of 32. The two failures were a missing component and a repeated inspection after both evidence reads.

    python -B research/evidence_value.py --output .runs/evidence-value-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-evidence-value.json

The [evidence selectivity checkpoint](research/results/2026-12-09-evidence-selectivity.json) fixes inspection prices at 12 bytes for the certificate and 16 bytes for the encoding. Swapping their positive-result probabilities keeps the joint opportunity at 16 percent and changes the optimal first inspection. Each model and memory arm faces the same set of concealed test worlds in both profiles. The evaluator scores the first choice under the disclosed prior and checks the final release and byte cost in the actual test world. All 32 releases were exact and 20 first choices were optimal. Both memory arms switched to the correct first read across both profiles in 3 of 8 matched pairs.

    python -B research/evidence_selectivity.py --output .runs/evidence-selectivity-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-evidence-selectivity.json

The [first-choice cost table checkpoint](research/results/2026-12-09-first-cost-table.json) uses four fresh builds and two table forms. Both reports cost 768 bytes to read. The computed report adds expected total bytes for each first action using the same prior and the graph-optimal continuation. Every assigned first action is matched under both report forms, with and without the original workflow. The evaluator physically executes the chosen inspection or direct commit. A final release after an inspection is outside this first-decision endpoint. Providing expected total costs raised optimal first inspections from 20 of 32 to 32 of 32. Twelve matched pairs improved, and the remaining twenty retained the optimal choice.

    python -B research/first_cost_table.py --output .runs/first-cost-table-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-first-cost-table.json

The [authored workflow transfer checkpoint](research/results/2026-12-09-authored-prior-workflow.json) uses four exact earlier builds from the original model to author one procedure. Four new builds share the same historical facts in both arms. The treatment adds the literal author response. Each arm receives the same computed current cost report under either the original or reversed prior. The evaluator executes and scores the first action against the current graph. Both arms chose the optimal first action in all 16 cases. All eight reversed-prior cases in each arm chose the higher-priced but more informative inspection.

    python -B research/authored_prior_workflow.py --output .runs/authored-prior-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-authored-prior-workflow.json

The [direct-cost counterpart](research/results/2026-12-09-authored-prior-direct-costs.json) executes the other report form for the same 32 assignments. The comparison uses the same literal model-authored procedure and the same 768-byte charge. The previously published computed-report decisions are reused as measured outcomes. Only the newly executed direct-report decisions contribute physical calls to this checkpoint. The direct reports yielded 22 optimal first inspections out of 32. In the original prior, the old procedure moved the count from seven to eight of eight. In the reversed prior, it moved the count from four to three of eight.

    python -B research/checkpoint.py verify research/results/2026-12-09-authored-prior-direct-costs.json

The [workflow scope checkpoint](research/results/2026-12-09-workflow-scope-indicator.json) adds one Boolean to the 768-byte direct-cost report for all sixteen memory-bearing cases. The Boolean states whether the archived workflow came from the current probability profile. The workflow, observed source episodes, task files and stated priors stay fixed. The original memory-bearing actions provide the paired reference. The archived facts-only arm provides a contextual comparison. The original prior stayed at eight optimal first actions out of eight. The reversed prior moved from three to two of eight after the Boolean was shown. All sixteen chosen inspections physically executed.

    python -B research/checkpoint.py verify research/results/2026-12-09-workflow-scope-indicator.json

The [feedback-based workflow revision](research/results/2026-12-09-feedback-workflow-revision.json) uses all eight real first decisions from the reversed-prior scope-indicator cases as feedback. Both arms receive the same earlier facts and feedback, with either the original or the literal model-revised note. Four held-out builds use new 25 and 75 percent priors and the same direct cost report in both arms. The writer returned a single save action with 131 words, exceeding the 130-word limit by one. The archived attempt used one model request and ended before the held-out cases.

    python -B research/feedback_workflow_revision.py --output .runs/feedback-revision-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-feedback-workflow-revision.json

The original author shortened its draft to 121 words. The matched comparison used the original and shortened notes, the same archived feedback, and identical task inputs within each pair. Across both models, optimal first choices were 11 of 16 for each note. In the certificate-first profile, choices changed from eight of eight to six of eight. In the encoding-first profile they changed from three of eight to five of eight. Choosing the optimal inspection under both profiles rose from three of eight same-layout pairs to five of eight. With graph-optimal continuation, total expected extra reads across the 16 decisions rose from 25 to 33 bytes. All 32 first inspections physically executed. The length correction and first inspections used 33 requests. [Length-corrected workflow checkpoint](research/results/2026-12-09-feedback-workflow-compression.json).

    python -B research/checkpoint.py verify research/results/2026-12-09-feedback-workflow-compression.json

The fixed-prior fee contrast holds the certificate and encoding probabilities at 75 and 25 percent. The two inspection fees total 28 bytes in both schedules. The 4- and 24-byte schedule favors reading the certificate first. The 10- and 18-byte schedule favors reading the encoding first. The optimal first inspection leads the other by three expected bytes in both schedules. Across the same four layouts and two models, optimal first choices changed from six to seven of eight in the certificate-first schedule and from seven to five of eight in the encoding-first schedule. The original and revised workflows chose optimally under both fees in five and four of eight paired layouts, respectively. Actual first reads totaled 208 and 172 bytes. The expected excess with a graph-optimal continuation totaled nine and twelve bytes. All 32 physical first inspections completed. [Fixed-prior fee checkpoint](research/results/2026-12-09-fixed-prior-fee-transfer.json).

    python -B research/evidence_fee_transfer.py --output .runs/fee-transfer-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-fixed-prior-fee-transfer.json

The fee-contrast continuations reuse all 32 original first inspections and pass their actual observations into the next decisions. The follow-through used 48 additional requests and produced exact releases in all 16 matched pairs. Inspection and artifact reads totaled 352,898 bytes with the original workflow and 352,817 with the revision. The revision saved 158 bytes in the certificate-first schedule and spent 77 additional bytes in the encoding-first schedule. With the observed first actions and graph-optimal continuations, the corresponding totals were 352,788 and 352,746 bytes. Nine pairs chose the same first evidence. Their next decisions were optimal in eight original cases and seven revised cases. Seven pairs reached the same final evidence set. Six original commits and all seven revised commits used a minimum-cost release route given that evidence. [Full release trajectories](research/results/2026-12-09-fee-transfer-followthrough.json).

    python -B research/evidence_fee_followthrough.py --fixture .runs/fee-transfer-reproduction --output .runs/fee-followthrough-proof.json
    python -B research/checkpoint.py verify research/results/2026-12-09-fee-transfer-followthrough.json

The equal-evidence release comparison supplies the same two physically read observations to both workflow versions in each pair. Across four new layouts, changing the byte size of the valid wide artifact switches the cheapest exact route by a 320-byte margin. The original workflow produced 12 exact releases out of 16 and the revision produced 16 of 16. The four incomplete original releases all used the wide artifact and attempted to publish after covering seven of eight components. Across both price schedules, minimum-byte releases increased from 11 to 14 of 16. When the wide route was more expensive, each version produced six minimum-byte releases out of eight. Among the seven matched exact releases in that schedule, the revision spent 267 more bytes in total. [Equal-evidence release routes](research/results/2026-12-09-equal-evidence-routes.json).

    python -B research/equal_evidence_routes.py --output .runs/equal-evidence-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-equal-evidence-routes.json

The facts-only counterpart removes just the model-authored procedure from the same archived requests. It retains the task, physical evidence and historical observations. The sixteen new requests are matched with all 32 previously run procedure requests. Exact releases totaled 12 with the original workflow, 14 with facts alone, and 16 with the revision. The factual arm completed all four cases missed by the original workflow and missed two different cases. All six incomplete releases used the wide artifact and omitted the same component, checks. Across the ten cases completed by all three arms, artifact read totals were 226,992 bytes for the original, 227,418 for facts alone, and 227,312 for the revision. [Facts-only comparison](research/results/2026-12-09-equal-evidence-facts.json).

    python -B research/checkpoint.py verify research/results/2026-12-09-equal-evidence-facts.json

The coverage feedback comparison continues six actual rejected releases, four from the original workflow and two from the factual control. Each version receives a 768-byte tool receipt listing the retained reads and confirming rejection. One receipt also names the missing component. Status and retained reads alone recovered five of six releases. Naming the missing component recovered all six. On the five matched recoveries completed under both receipts, each arm read 15,201 additional artifact bytes. The remaining recovery required the minimum 3,037-byte read. The status-only response in that case attempted to publish again empty-handed. All eleven successful continuations used their graph-minimal additional reads. The twelve new model requests and the original failure costs are retained as separate measurements. [Coverage feedback checkpoint](research/results/2026-12-09-coverage-feedback.json).

    python -B research/checkpoint.py verify research/results/2026-12-09-coverage-feedback.json

The label-permutation diagnostic uses the two layouts in which the original comparisons omitted checks. The visible names checks and symbols exchange roles at the task interface. The underlying artifact graph, evidence and physical byte charges are carried forward. In sixteen matched cases, exact releases rose from 10 to 15. Five previously incomplete paths became exact. The one remaining incomplete release used the wide artifact and again omitted the visible name checks, which mapped to the other physical role after the swap. The ten jointly exact cases used 108 additional artifact bytes in total. The checkpoint retains sixteen archived identity decisions and records sixteen new label-swapped requests. [Label-permutation diagnostic](research/results/2026-12-09-release-label-permutation.json).

    python -B research/checkpoint.py verify research/results/2026-12-09-release-label-permutation.json

The fresh-layout replication pairs original and swapped display names on four previously unseen release graphs. Each of the two physical component roles occupies the left complement in two layouts. Identity names produced 15 exact releases out of 16, and swapped names produced 14 of 16. Facts alone produced all eight exact releases in each labeling. The original procedure produced seven of eight under identity names and six of eight after the swap. All three failures came from GPT-5.6 Luna with the original procedure and included the same physical symbols component. The one identity failure omitted visible symbols. Both swapped failures omitted visible checks, including one that also omitted resources. The failures occurred in three different matched pairs. All 29 exact releases used the graph minimum, and the thirteen jointly exact pairs had identical byte costs. [Fresh-layout replication](research/results/2026-12-09-fresh-label-replication.json).

    python -B research/checkpoint.py verify research/results/2026-12-09-fresh-label-replication.json

The precommit preview comparison pairs both catalog views for all eight GPT-5.6 Luna tasks with the original procedure from the fresh-label replication. Each view costs 768 bytes. Both read the same physical wide artifact's coverage metadata, and one also lists the components outside that coverage. The covered-components view completed seven releases. The additional complement list completed all eight. The sole failure attempted to inspect the already observed encoding before any artifact read. Every plan that proceeded to artifact reads produced an exact release. All fifteen exact routes used their graph minimum and the seven jointly exact pairs had equal artifact read costs. The archived no-preview experiment completed five of these eight tasks. [Precommit coverage preview](research/results/2026-12-09-coverage-preview.json).

    python -B research/checkpoint.py verify research/results/2026-12-09-coverage-preview.json

The [coverage memory transfer checkpoint](research/results/2026-12-09-coverage-memory-transfer.json) tests one 118-word procedure authored from eight earlier release tasks with actual coverage feedback. Four fresh layouts and two models yield eight matched cases per condition. Every condition receives the same historical facts and live observations. The original procedure completed seven releases, facts alone completed eight, and the revised procedure completed seven. The original miss omitted one component after reading the wide bundle. The revised procedure completed that release and separately requested the already observed encoding before reading any artifacts. GPT-5.6 Luna produced both misses. GPT-6 Luna completed all four layouts in every condition. All 22 exact releases used their graph-minimal route. The six cases exact in every condition charged 135,238 artifact bytes per condition. The ledger records one authoring request and 24 separate evaluation requests.

    python -B research/checkpoint.py verify research/results/2026-12-09-coverage-memory-transfer.json

The [coverage memory price reversal](research/results/2026-12-09-coverage-memory-price-reversal.json) reuses all 24 matched tasks from the coverage transfer. For each request, raising the wide bundle price by 640 bytes at the observed encoding makes the cheapest narrow route 320 bytes cheaper than the wide route. The artifact contents, task, memory and delivered observations are identical across price settings. All 24 repriced releases were exact. The original procedure, facts alone and revised procedure took the minimum-cost route in six, six and four of eight repriced releases, respectively. Their total excess artifact reads above the graph minimum were 373, 159 and 746 bytes. GPT-5.6 Luna retained the now higher-cost wide route in one original and two revised procedure cases. Each of those three paths spent 320 extra bytes. All eight facts-only responses moved to narrow routes, including two that used more bytes than the narrow minimum. The two-price minimum-route counts were five, six and four of eight. The 24 new requests and the original reference requests have separate receipt counts.

    python -B research/checkpoint.py verify research/results/2026-12-09-coverage-memory-price-reversal.json

The [GPT-6 open workflow transfer](research/results/2026-12-09-gpt6-open-workflow-transfer.json) compares the original 85-word GPT-5.6 Luna procedure with the same historical facts alone. GPT-6 Luna executed 48 decisions across twelve fresh open build layouts and two wide-bundle prices per layout. Both memory forms saw the same certificate, encoding observation and artifact catalog in every matched case. With the cheaper wide bundle, both groups completed all twelve releases and found the graph minimum in twelve and eleven cases with the procedure and facts alone, respectively. With the pricier wide bundle, each group completed eleven releases and found the minimum in nine and six cases. Each group attempted one incomplete release after reading the pricier bundle. The omissions affected different layouts. The original workflow used 5,716 fewer artifact bytes across the twelve jointly exact cheap-bundle cases and 106 fewer across the ten jointly exact pricey-bundle cases. A single overlapping read path accounts for the 5,716-byte difference. The procedure arm reported 3,360 additional input tokens across 24 requests per arm. The checkpoint retains the ordered artifact reads for every pair, actual byte charges, shortest-path references and provider usage.

    python -B research/open_workflow_transfer.py --output .runs/gpt6-open-transfer-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-gpt6-open-workflow-transfer.json

The [workflow authorship confirmation](research/results/2026-12-09-workflow-upgrade-confirmation.json) holds each set of three historically observed releases fixed across two authors, GPT-5.6 Luna and GPT-6 Luna. Four disjoint source cohorts produced eight literal notes. GPT-6 Luna then made 48 new decisions on eight layouts in two catalog states. In the updated catalog, a verified six-component snapshot gives an exact route that reads 1,800 fewer bytes. The old route remains valid at exactly its original cost. All 48 decisions delivered the exact release. With the snapshot visible, the facts-only and GPT-6-authored conditions each took the minimum-cost route in eight of eight cases. The GPT-5.6-authored condition took it in seven of eight. In layout 1301 all conditions initially read the wide bundle and three components for 22,560 bytes. With the snapshot available, GPT-6 reused that exact ordered route only with the GPT-5.6-authored note. The paired alternatives read the snapshot and two components for 20,760 bytes. The excess came from one of the four source cohorts. In the stable catalog the GPT-5.6-authored arm had one different extra-cost route, which read individual components for 320 bytes above the graph minimum. The archive records all 56 physical writing and evaluation calls.

    python -B research/workflow_upgrade_transfer.py --output .runs/workflow-upgrade-reproduction
    python -B research/checkpoint.py verify research/results/2026-12-09-workflow-upgrade-confirmation.json

Each completed and checked milestone should get a focused Git commit with the relevant reproducible code, result denominators, and archive fingerprints. Keep the raw requests, responses, machine-specific runtime files, and large evidence in the local archive. Credentials remain in the existing gateway configuration.
