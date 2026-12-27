"""Costly missed inspections at two menus, conditional on the same prepayment.

The public check takes one empirical intersection count as input. It cannot
infer that count from marginals. Only the offline caller supplies a closed
report to linked_count. No histories or allocations are emitted.
"""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from . import advance62_check as checks, advance62_paths as paths, assigned_advance as graph
from .inspection_ledger import ledger, require


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT/"research/benchmark-results"
DIRECTORY = RESULTS/"identification-controls/menu-overlap"
STUDIES = ("release-v60-search-fee", "release-v61-inspection-timing", "release-v62-matched-advance")
LOW = ("A4", "B4", "C4")


def tables(n, left, right):
    """All two-by-two count tables with fixed margins, one per intersection."""
    require(all(type(v) is int for v in (n, left, right)))
    require(0 <= left <= n and 0 <= right <= n)
    return [dict(both=k, A_only=left-k, B_only=right-k, neither=n-left-right+k)
            for k in range(max(0, left+right-n), min(left, right)+1)]


def graph_change():
    """Move the same finish between menus. No assumption about actual behavior."""
    impact = Counter()
    cells = {key: {} for key in LOW[:2]}
    for look in (False, True):
        for choices in graph.actions(look):
            totals = []
            for key, mode in (("A4", "original"), ("B4", "equal")):
                invoice = graph.charge(graph.menu(mode), 4, graph.OLD, look, choices)
                require(list(invoice) == paths.invoice(key, look, choices))
                cells[key][look, choices] = sum(invoice)
                totals.append(sum(invoice))
            saving = totals[0] - totals[1]
            require(saving == 14*choices.count(graph.OTHER))
            impact[saving] += 1
    best = {}
    for look in (False, True):
        winners = []
        for key, prices in cells.items():
            floor = paths.minimum(key, look)
            branch = {route: cost for (action, route), cost in prices.items() if action == look}
            require(floor == min(branch.values()))
            optimum, = [route for route, cost in branch.items() if cost == floor]
            winners.append((floor, optimum))
        require(winners[0] == winners[1])
        best["inspect" if look else "waive"] = winners[0][0]
    return dict(paths=sum(impact.values()), saving_counts={str(k): impact[k] for k in sorted(impact)},
                best=best, same_unique_finish_per_branch=True)


def from_primary(cell):
    """Use the registered comparison, including its observed delivery requirement."""
    from .advance62_score import contrast
    pair = contrast(cell, True)
    require(pair["observed"] == pair["joint"] == 1)
    return bool(pair["forward_costlier"])


def from_invoices(cell):
    f, p = (cell[arm] for arm in paths.ARMS)
    require(all(x.delivery is not None and x.check is not None for x in (f, p)))
    return f.check == 1 and p.check == 0 and p.paid > f.paid


def linked_count(plan, report, scores, supplement):
    """Private derivation, called after sealing and digest checks by the custodian."""
    from . import advance62_score as score
    require(score.summarize(plan, report) == scores)
    require(paths.aggregate(plan, report, scores) == supplement)
    checks.verify(scores, supplement)
    n = scores["retained"]
    require(n == 8)
    # Sequential scoring and the separate slot join both return groups in plan order.
    primary = list(score.paired(plan, report))
    independent = paths.rejoin(plan, report)
    require(len(primary) == len(independent) == n)
    matches = Counter()
    for group, bills in zip(primary, independent, strict=True):
        hits = [from_primary(group[k]) for k in LOW]
        require(hits == [from_invoices(bills[k]) for k in LOW])
        require(hits[1] == hits[2])
        for key, other in (("A4", "B4"), ("B4", "A4")):
            for item in bills[key].values():
                # Verify that the graph-level invariance holds on the executed paths too.
                require(item.paid == sum(paths.invoice(other, bool(item.check), item.delivery)))
        matches[tuple(hits[:2])] += 1
    a, b = [scores["cells"][k]["pairs"]["forward_costlier"] for k in LOW[:2]]
    found = dict(both=matches[True, True], A_only=matches[True, False],
                 B_only=matches[False, True], neither=matches[False, False])
    require(found in tables(n, a, b))
    return found["both"]


def projection(scores, supplement, both):
    """Specialize to the published complete cells. Do not turn missing data into ties."""
    checks.verify(scores, supplement)
    n = scores["retained"]
    require(n == 8 and type(both) is int)
    margins = {}
    for key in LOW:
        cell = scores["cells"][key]
        pair = cell["pairs"]
        require(pair["observed"] == pair["joint"] == cell["facts"]["inspect_second"] == n)
        require(pair["forward_costlier"] == pair["forward"] == cell["procedure"]["waive"])
        require(pair["reverse"] == pair["missing"] == 0)
        require(all(cell[arm]["final_gap"] == 0 for arm in paths.ARMS))
        require(cell["joint_signs"]["zero"] == n-pair["forward"])
        margins[key] = pair["forward_costlier"]
    twins = scores["twins"]["4"]["directions"]
    require(twins["forward"]["forward"] == margins["B4"] == margins["C4"])
    require(twins["same"]["same"] == n-margins["B4"])
    options = tables(n, margins["A4"], margins["B4"])
    found = [t for t in options if t["both"] == both]
    require(len(found) == 1)
    return dict(histories=n, margins=margins, attainable=options, linked=found[0],
                switches=found[0]["A_only"]+found[0]["B_only"], unchanged=n-found[0]["A_only"]-found[0]["B_only"],
                missing=0, all_three=both)


def inputs():
    scope = json.loads((DIRECTORY/"scope.json").read_bytes())
    for name, digest in scope["inputs"].items():
        path = (ROOT/name).resolve()
        require(path.is_relative_to(ROOT/"research") and sha256(path.read_bytes()).hexdigest() == digest)
    def load(directory, name):
        path = RESULTS/directory/name
        require(path.relative_to(ROOT).as_posix() in scope["inputs"])
        return json.loads(path.read_bytes())
    return (*(load(study, "aggregates.json") for study in STUDIES),
            load(STUDIES[-1], "continuations-summary.json"))


def summary(both):
    search, timing, scores, supplement = inputs()
    require(timing["timing_screen"] is False and timing["cost_screen"] is False)
    require(search["contrasts"]["net"]["gate"]["net"] == -3)
    return dict(post_hoc=True, new_model_calls=0, arm_order=list(paths.ARMS),
                overlap=projection(scores, supplement, both), repricing=graph_change(),
                conditions=ledger(search, timing, scores))


def verify(released):
    expected = summary(released["overlap"]["linked"]["both"])
    require(json.dumps(released, sort_keys=True) == json.dumps(expected, sort_keys=True))
    return expected


if __name__ == "__main__":
    data = verify(json.loads((DIRECTORY/"summary.json").read_bytes()))
    print(json.dumps(dict(public_arithmetic=True, linked_count_supplied=True, overlap=data["overlap"])))
