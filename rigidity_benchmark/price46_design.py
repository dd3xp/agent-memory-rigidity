"""Two acquired solutions and a no-memory control on the very same priced job."""
from copy import deepcopy
import json
from math import comb
from pathlib import Path
from random import Random

from research.build_reuse import canonical, digest
from .price44_design import ledger, optimize
from .price_exchange import audit, switch
from .rollup43_design import ATTEMPT_CAP, BODY_BOUND, LEVELS, NAMES, SOURCE, display
from .rollup43_request import ORDERS
from .rollup_geometry import PLANS

STUDY = "release-v46-history-exchange"
PARENT = "ca22e38dea6c29facbfd6ed1d082b323de630246"
CONTROL_SHA = "8c6c0200d6803e47ac18fa92a2a7c44a411a54b73e4e79810594afd252df89a4"
BANK = Path(__file__).resolve().parents[1]/"research/benchmark-results/identification-controls"
ARMS = ("a", "b", "off")
CAP = 180


def blocks():
    raw = (BANK/"price-exchange/control.json").read_bytes()
    if digest(raw) != CONTROL_SHA:
        raise ValueError("Numerical bank drift")
    return json.loads(raw)["blocks"]


def build(draw):
    """Off positions and task order are fixed independently of 48 history-order bits."""
    if (set(draw) != {"seed", "coins"} or len(draw["seed"]) != 64 or len(draw["coins"]) != 48
            or not set(draw["seed"]) <= set("0123456789abcdef") or not set(draw["coins"]) <= set("01")):
        raise ValueError("Invalid draw")
    rng = Random(int(draw["seed"], 16))
    owners = range(1, 7)
    mirrored, b_cheaper, b_first = (rng.sample(owners, 3) for _ in range(3))
    ids = iter(f"formal-{k:04}" for k in range(1, CAP+1))
    coins = iter(draw["coins"])
    schedule = []
    for owner in rng.sample(owners, 6):
        assignments = ["b", "a"] if owner in b_first else ["a", "b"]
        writers = [dict(arm=arm, slots=[next(ids) for _ in range(3)]) for arm in assignments]
        names, view = ("".join(rng.sample(NAMES, 7)) for _ in range(2))
        schedule.append(dict(owner=owner, mirrored=owner in mirrored, names=names, view=view,
                             cheap_before="b" if owner in b_cheaper else "a", writers=writers, sequence=[]))
    orders = [rng.sample([(k, flip) for k in LEVELS for flip in (False, True)], 8) for _ in owners]
    for turn in range(8):
        for group, order in zip(schedule, orders, strict=True):
            width, changed = order[turn]
            arms = ["a", "b"] if next(coins) == "0" else ["b", "a"]
            arms.insert(rng.randrange(3), "off")
            for pos, arm in enumerate(arms, 1):
                group["sequence"].append(dict(slot=next(ids), scene=6*turn+group["owner"],
                                              ledger="growing", width=width, changed=changed,
                                              arm=arm, position=pos))
    return dict(study=STUDY, parent=PARENT, model=SOURCE, control_sha256=CONTROL_SHA,
                max_body_bytes=BODY_BOUND, attempt_cap=ATTEMPT_CAP, draw=deepcopy(draw), schedule=schedule)


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["draw"])):
        raise ValueError("Altered schedule")
    allowed = {}
    for g in plan["schedule"]:
        common = dict(block=g["owner"], model=SOURCE)
        for writer in g["writers"]:
            for stage, slot in zip(("old1", "old2", "write"), writer["slots"], strict=True):
                allowed[slot] = dict(**common, phase="acquisition", stage=stage, arm=writer["arm"])
        for x in g["sequence"]:
            allowed[x["slot"]] = dict(**common, phase="evaluation", **{k: v for k, v in x.items() if k != "slot"})
    if set(allowed) != {f"formal-{n:04}" for n in range(1, CAP+1)}:
        raise ValueError("Slot mismatch")
    return allowed


def counterpart(arm):
    return {"a": "b", "b": "a"}[arm]


def cheap(g, changed):
    return counterpart(g["cheap_before"]) if changed else g["cheap_before"]


def prior(b, g, arm):
    bits = "0001111" if g["mirrored"] else "1110000"
    if arm == "a":
        return display(bits, g["names"])
    if arm == "b":
        return display(switch(bits, b["perm"]), g["names"])
    raise ValueError("No history for this arm")


def task(b, g, *, writer=None, old=None, item=None):
    """On old jobs swap only the amount/volume bundles. Keep all named tariffs fixed."""
    if (old is None) != (writer is None) or writer not in (None, "a", "b"):
        raise ValueError("Invalid job type")
    rates = b["offsets"]
    data = dict(b, offsets=rates if g["cheap_before"] == "a" else [-v for v in rates])
    if writer == "b":
        data["old"] = [{k: switch(r[k], b["perm"]) for k in ("amounts", "volumes")} for r in b["old"]]
    return ledger(data, g, old=old, item=item)


def feasible(spec):
    """Independent enumeration from displayed streams and named processing orders."""
    costs = {}
    rows = sorted(spec["streams"], key=lambda row: row["stream"])
    for bits in PLANS:
        selected = [r for r, x in zip(rows, bits, strict=True) if x == "1"]
        if (sum(r["amount"] for r in selected) == spec["target"]
                and abs(sum(r["volume"] for r in selected)-spec["center"]) <= spec["tolerance"]):
            costs[bits] = sum(r["prices"][ORDERS[int(x)]] for r, x in zip(rows, bits, strict=True))
    if min((cost, key) for key, cost in costs.items()) != optimize(spec):
        raise ValueError("Dynamic program disagrees with enumeration")
    return costs


def check_group(b, g):
    anchors = {a: prior(b, g, a) for a in ("a", "b")}
    if sum(x != y for x, y in zip(*anchors.values(), strict=True)) != 4:
        raise ValueError("The old solutions must differ at exactly four positions")
    tariff = None
    for i in range(2):
        bundles = []
        for arm, key in anchors.items():
            spec = task(b, g, writer=arm, old=i)
            rows = spec["streams"]
            bundles.append(sorted((r["amount"], r["volume"]) for r in rows))
            named = [(r["stream"], r["prices"]) for r in rows]
            tariff = tariff or named
            if tariff != named or feasible(spec) != {key: 22 if arm == cheap(g, False) else 34}:
                raise ValueError("History or tariff mismatch")
        if bundles[0] != bundles[1]:
            raise ValueError("Unmatched old operands")
    last = set()
    for width in LEVELS:
        tasks, choices = [], []
        for changed in (False, True):
            spec = task(b, g, item=dict(ledger="growing", width=width, changed=changed))
            costs = feasible(spec)
            tasks.append(spec)
            choices.append(costs)
            low = cheap(g, changed)
            if (len(costs) != width or len(set(costs.values())) != width or not last <= costs.keys()
                    or (width == 1 and costs != {anchors["a"]: 22 if low == "a" else 34})
                    or (width > 1 and (costs.get(anchors[low]) != min(costs.values())
                                      or costs.get(anchors[low]) != 22
                                      or costs.get(anchors[counterpart(low)]) != max(costs.values())
                                      or max(costs.values()) != 34))):
                raise ValueError("Incorrect feasible set or price ranking")
        if (choices[0].keys() != choices[1].keys()
                or any(choices[0][p]+choices[1][p] != 56 for p in choices[0])):
            raise ValueError("Repricing changed feasibility or failed to reverse costs")
        for old, new, (name, prices) in zip(tasks[0]["streams"], tasks[1]["streams"], tariff, strict=True):
            if (old["stream"] != name or old["prices"] != prices
                    or dict(old, prices={k: 8-p for k, p in prices.items()}) != new):
                raise ValueError("Stable or reversed line items not matched")
        last = set(choices[0])


def qualification():
    pool = blocks()
    audit(pool)
    earlier = json.loads((BANK/"price-replication/control.json").read_bytes())["blocks"]

    def amounts(bank):
        return {tuple(sorted(r["amounts"])) for b in bank for r in (b, *b["old"])}

    if len(amounts(pool)) != 18 or amounts(pool) & amounts(earlier):
        raise ValueError("Numerical reuse")
    for b in pool:
        for mirror in (False, True):
            for price in ("a", "b"):
                check_group(b, dict(owner=b["number"], names="FDGBACE", view="CABDFGE",
                                    mirrored=mirror, cheap_before=price))
    programs = len(pool)*2*2*(4+8)
    return dict(model_calls=0, programs=programs, enumerated=programs*len(PLANS), unique_amount_sets=18,
                histories=12, held_out=48, single_solution=12, multiple_solutions=36,
                old_distance=4, plans_per_problem=len(PLANS), control_sha256=CONTROL_SHA)


def design_sensitivity():
    """Planning calculations under explicit independent draws, not observed power."""
    def binomial(n, k, p):
        return comb(n, k)*p**k*(1-p)**(n-k)

    def detectable(n, k):
        return 40*sum(comb(n, j) for j in range(n-k+1)) <= 2**n and k*2 > n

    def chance(eligible, discordant, plus):
        return sum(binomial(eligible, n, discordant)*binomial(n, k, plus)
                   for n in range(1, eligible+1) for k in range(n+1) if detectable(n, k))

    return dict(contrast="positive net and two-sided p <= .05",
                iid_sign_sensitivity=[dict(scenes=n, discordant=q, positive_if_discordant=p,
                                           chance=round(chance(n, q, p), 6))
                                      for n in (24, 36) for q in (.20, .35) for p in (.8, 1.)],
                iid_budget_only=[dict(transient_probability=p, slots=slots, complete=round(sum(
                    binomial(ATTEMPT_CAP, i, p) for i in range(ATTEMPT_CAP-slots+1)), 6))
                                 for slots in (CAP, 210) for p in (.12, .15, .20)])
