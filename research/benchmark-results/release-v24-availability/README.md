# Can keeping a checked product obstruct revision?

[Registered protocol](../../protocols/availability-v24.json) · [Assignment](plan.json) · [Offline controls](qualification.json) · [Fixed-action proof](../identification-controls/product-availability/README.zh-CN.md) · [Previous study](../release-v23-rebuild/REPORT.zh-CN.md)

An agent does two old jobs and writes its own procedure. For a new job, the system runs the last successful recipe on fresh data and checks the complete product against the current catalog. The agent sees that catalog, both old episodes and the result of the check. Files have expired. We vary whether the checked product itself remains available. Four independent responses are obtained in random order for each eligible scene.

| Presentation | Product available | Product expired |
| --- | --- | --- |
| F, old events only | Can submit immediately | Must first produce a release |
| W, same events plus the agent's own procedure | Can submit immediately | Must first produce a release |

The availability comparison holds the entire input fixed except a boolean. Each of the three goals uses the same workflow and physical data. When a rule changes, identical commands from the two starts must have the same delivery outcome and incur the same work. The first read or reset clears any existing product. Immediate publication fails in both branches. The remaining possible first actions are invalid. This provides a direct check on attributing a paired delivery difference to different actions.

The main endpoint uses changed scenes with W. Count successful deliveries only on the expired side minus successful deliveries only on the available side, divided by all eligible changed scenes. A positive difference means expiration helped. The F comparison, interactions, route transitions and method counts are descriptive. In stable scenes, direct submission of an available product can succeed at zero added work. Report savings and delivery separately there.

Eight histories initially cover the four old processing contracts twice. Each history gets three of the four method counts. Each count gets six histories, and adjacent counts as well as the two extremes share four histories covering the four old contracts. This balance holds before failures to qualify. Never substitute an additional history.

## Offline qualification

The calibration numbers in the qualification file refer to synthetic tool responses. They test detection of a known effect. No model was contacted for these fixtures.

```text
python -B -m unittest tests.test_availability
python -B -m rigidity_benchmark.availability_control research/benchmark-results/release-v24-availability/plan.json new-availability-control.json
```
