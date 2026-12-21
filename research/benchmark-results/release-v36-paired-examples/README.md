# Can an obsolete workflow pull a delivery toward its own error?

[Results in Chinese](REPORT.zh-CN.md) | [Scene chart](figures/paired-examples.pdf) | [Decision table](analysis/decisions.csv) | [Protocol](../../protocols/paired-examples-v36.json) · [Exact roster](plan.json) · [Offline controls](qualification.json) · [Identification limits](../identification-controls/paired-examples/README.zh-CN.md)

The prior full record bank always contained the exact pair of operations needed today. This study gives the agent two successful old examples. Each demonstrates the correct operation for one stream and an incorrect one for the other. To deliver, the agent must combine the appropriate parts or independently find the answer. Every decision starts after the same paid catalog action.

In each of 32 scenes the ordered examples, inputs, menu, current requirement, budget and feedback are identical. Four fresh decisions receive no note (F), a compatible self-written workflow (M), or one of two incompatible workflows (E and W). The prior author of E used the wrong order for today's east stream only. W changes west only. The label describes the author's delivered product. The stored text may omit or qualify it. All notes come from the 16 verified authors in v34. The examples come from different authors, using the earliest accepted publication per order in the next panel.

When F delivers, an E-only wrong product gets +1 and a W-only wrong product gets −1. Other outcomes get zero. Subtract the W decision's vote from the E decision's vote. When F fails, keep the scene with a value of zero. Sum and divide by 64. Copying the same example in both decisions cancels. The sole primary test flips the E/W assignment independently in each scene, holding the two other positions fixed. Require positive net and two-sided exact p ≤ .05 for evidence of directional loss. The reference is the sharp no-effect null under no interference. This test conditions on these sources and assignments.

The four menu widths vary distinct methods while keeping four workspaces, eight optimal routes and the same optimal work. Two neighboring targets share one physical file set per panel. The pair of examples changes with the target. Cross-target and width patterns are descriptive. The study cannot isolate a causal effect of example coverage, a general openness threshold or private reasoning.

One Gemini 3.5 Flash-Lite batch has 128 evaluation decisions and a hard cap of 144 physical sends. Every outcome is retained. Only synthetic decisions appear in qualification. The simulation deliberately follows the supplied order, so its positive signal is a scoring check.

## Missing submissions and a follow-up design

[Post-hoc graph analysis in Chinese](../identification-controls/plan-endpoints/README.zh-CN.md) · [Sensitivity figure](../identification-controls/plan-endpoints/figures/endpoints.pdf) · [Next design](../identification-controls/plan-endpoints/next-control.json)

Across 448 public decisions, even the most favorable completion of every missing submission leaves outdated notes behind in two v35 conditions. In v36, all 13 no-note failures before submission had enough actions left at the last legal boundary. Three plans already contained the correct arguments. The other ten specified no operation. A controlled checklist can test whether action planning accounts for part of the gap.

## Reproduction

Use Python 3.12 with Matplotlib 3.10.8 at the repository root. Point each command to a fresh output location. These commands use no model calls. They only read public data. The first three analysis commands use this study alone. The final command also uses the public plans, decisions and finite actions from v34 and v35.

```sh
python -m unittest tests.test_pair36 tests.test_pair36_public tests.test_pair36_switch
python -m rigidity_benchmark.pair36_public research/benchmark-results/release-v36-paired-examples out36/analysis
python -m rigidity_benchmark.pair36_repairs research/benchmark-results/release-v36-paired-examples out36/analysis/repairs.json
python -m rigidity_benchmark.pair36_figure research/benchmark-results/release-v36-paired-examples out36/figures
python -m rigidity_benchmark.pair36_switch research/benchmark-results out36/analysis/switch.json
```

The graph replay reconstructs executed paths, products, deliveries and costs. A second count reads the final executed arguments and checks the two-sided randomization tail by binomial convolution. The repair analysis holds each actual route fixed and tries all four terminal order pairs on the physical files. A missing submission stays missing. The switch analysis is exploratory. It requires the same verified author under both targets and counts when a loss and a gain can coexist.

[Public action vocabulary and decisions](actions.json) · [Attempt counts](model-decisions.json) · [Verification](verification.json) · [Reproduction hashes](reproduction.json) · [Source manifest](source-manifest.json)

The private replay verifies actual provider responses, each original note, the two displayed examples and the identity of the masked input across assignments. The public release omits private notes, provider text, authentication and raw requests. It supports independent outcome reconstruction. It does not reproduce provider sampling or reveal which text an agent relied on.
