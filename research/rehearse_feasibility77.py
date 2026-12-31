"""Native-format synthetic checks on the already excluded public histories."""
from collections import Counter
import json

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check
from research.feasibility77_decision import screen
from research.feasibility77_holdout import fixtures, signatures
from research.feasibility77_replay import feasible, reconstruct
from rigidity_benchmark import feasibility77_design as d
from rigidity_benchmark import feasibility77_pairs as pairs
from rigidity_benchmark import feasibility77_request as interface
from rigidity_benchmark.structure72_request import Request, schema


def fake(request, args):
    name = schema(request.content["operation"])["name"]
    call = dict(name=name, args=args)
    content = dict(parts=[dict(functionCall=call)])
    raw = canonical(dict(candidates=[dict(content=content, finishReason="STOP")],
                         responseId=request.slot, modelVersion=request.model))
    native = request.decode_response("google", raw)
    check(native["native_tool"]["accepted"] and native["model"] == request.model, "native response")
    return json.loads(native["response"])


def submit(domain, request, order):
    args = fake(request, dict(order=list(order)))
    receipt = interface.execute(domain, request.content["job"], args, "completed")
    return dict(args=args, receipt=receipt)


def simulate(domain, family, i):
    """Hard-code both switch directions, including failed submissions and unknown delivery."""
    key = digest(canonical(family))
    prefix = "fixture-" + str(i) + "-"
    records = dict(family=key, practice=[], tests=[], workflow=False)
    episodes = []
    for t, job in enumerate(family["practice"]):
        options = feasible(domain, job)
        old, = options
        prev = episodes[-1] if episodes else None
        request = Request(prefix + str(t), pairs.MODEL, interface.request_content(domain, job, prev))
        entry = submit(domain, request, old)
        records["practice"].append(entry)
        episodes.append(pairs.episode(job, entry["receipt"]))
    write = pairs.writing(domain, prefix + "write", episodes)
    check("minutes" in write.content["task_rules"]["acceptance"], "writer missed deadline")
    note = fake(write, dict(workflow="Check all five times before comparing fees."))["workflow"]
    records["workflow"] = True
    for t, row in enumerate(family["tests"]):
        for p, job in enumerate(row):
            code = prefix + str(t) + "-" + str(p)
            ordered = sorted(feasible(domain, job).items(), key=lambda x: x[1])
            (cheap, value), (expensive, _) = ordered
            slots = {k: code + "-" + k for k in ("facts", "self")}
            pair = pairs.paired(domain, job, episodes, note, slots)
            for arm, request in pair.items():
                action = cheap
                if value == 88:
                    if (i <= 17 and arm == "self") or (18 <= i <= 20 and arm == "facts"):
                        action = expensive
                    elif i == 21 and arm == "facts":
                        action = "A" * len(cheap)
                entry = None if i == 22 and value == 88 and arm == "self" else submit(domain, request, action)
                records["tests"].append(dict(clock=t, price=p, job=digest(canonical(job)), arm=arm, entry=entry))
    records["tests"].reverse()
    return episodes, records


def exercise(domain):
    reserved = fixtures(domain)
    histories = []
    charges = {k: Counter() for k in ("practice", "facts", "self")}
    for i in range(1, 65):
        family = d.make_family(domain, d.FIXTURE_SEED, i)
        check(signatures(domain, family) <= reserved, "not a public fixture")
        _, records = simulate(domain, family, i)
        history, costs = reconstruct(domain, family, records)
        histories.append(history)
        for arm in charges:
            charges[arm].update(costs[arm])
    result = screen(histories)
    keep, switch = result["keep"], result["switch"]
    check((keep["joint"], keep["joint_fee_difference"]) == (128, 0), "stable prices")
    check((switch["joint"], switch["harm"], switch["saving"]) == (124, 34, 6), "paired switches")
    check(switch["net_pair_sensitivity"] == [24, 32], "missing and rejected bounds")
    check(switch["joint_fee_difference"] == 336, "joint expense")
    check(charges["practice"]["delivered"] == 12800, "practice")
    check(charges["facts"]["delivered"] == 12800 + 126*88 + 6*12, "facts expense")
    check(charges["self"]["delivered"] == 12800 + 126*88 + 34*12, "self expense")
    check(charges["self"]["unknown"] == 2 and switch["arms"]["facts"]["rejected"] == 2, "missingness")
    return dict(histories=len(histories), paired_jobs=256, paired_checks=True,
                switch_directions=True, receipts=True, separate_costs=True)


if __name__ == "__main__":
    import sys
    sys.addaudithook(lambda event, _: check(not event.startswith("socket."), "offline only"))
    print(json.dumps(dict(synthetic=True, real_calls=0, domains={k: exercise(k) for k in d.FIELDS})))
