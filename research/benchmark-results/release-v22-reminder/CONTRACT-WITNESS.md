# Does the submitted product identify which side changed?

Exploratory analysis for the two paid-inspection cohorts, reported separately. It changes neither the registered endpoint nor enrollment. It uses the fixed action batches and already verified trajectories. No new model decisions are made.

The two changed siblings share the same mismatch warning, artifacts, menu, staged product, action budget and saved history in a given presentation. Only the current view contract distinguishes east from west. Both sides of a historical recipe have two possible orders. The generator distinguishes all four resulting products. The agent gets no feedback inside its final batch, and a publication attempt ends it.

## Four checks on the same actions

Replay the exact finite commands in the state graph. Change only the final acceptance predicate to each of the four possible targets. Require a match with the original trajectory under the assigned predicate and require the same executed commands, costs and pre-publication events under all four predicates. At most one target can accept the product.

| Changed-state category | Accepted target |
| --- | --- |
| own | Exactly the indicated side |
| opposite | Only the other side |
| old_direct | Old product, submitted immediately |
| old_indirect | Old recipe after intervening actions |
| both_edited | Both sides changed |
| no_delivery | No predicate accepts, including a missing publication or invalid batch |

For every history, width and presentation, include both changed siblings. Give +1 for own, −1 for opposite, 0 otherwise. Divide the sum by all changed decisions. A fixed batch used under both contracts scores zero even if it delivers once. The same holds in expectation for identical action distributions across the two contracts. Verify separately how often the model directly delivers the stable product and correctly delivers both changes at minimum cost.

This signed descriptive quantity measures the alignment of the final product with the indicated side. It also depends on willingness to rebuild. Report the full partition beside it. This check cannot infer a decision the model would make if shown a different contract. It adds no independent histories or inferential tests. A target changing both sides is a graph predicate only, never an additional live task.

From the repository root, after reconstructing the public paths, pass either cohort directory and a fresh output path to `python -B -m rigidity_benchmark.contract_witness`.
