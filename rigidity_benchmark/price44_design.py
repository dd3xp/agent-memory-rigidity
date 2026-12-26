"""Price reversal scheduling and an optimizer limited to public task fields."""
import json
from pathlib import Path

from research.build_reuse import canonical, digest
from .price_reversal import control
from .rollup43_design import (ATTEMPT_CAP, BODY_BOUND, CAP, LEDGERS, LEVELS, NAMES, SOURCE,
                              allowed_slots as schedule_tags, build as schedule, display)
from .rollup43_request import ORDERS
from .rollup_geometry import PLANS


STUDY = "release-v44-priced-rollup"
PARENT = "3a05843680ed1514f2e714b8697bf280b2d9c708"
CONTROL_SHA = "475ba026ddb8befa2ea03c76e5dcd9f7bc789b3865b2c456d256edf78ac7fb49"
CONTROL = Path(__file__).resolve().parents[1]/(
    "research/benchmark-results/identification-controls/price-reversal/control.json")


def blocks():
    raw = CONTROL.read_bytes()
    if digest(raw) != CONTROL_SHA:
        raise ValueError("Price pool changed")
    return json.loads(raw)["blocks"]


def build(draw):
    # Only the independent slot allocation and ordering are shared with the previous design.
    plan = schedule(draw)
    plan.update(study=STUDY, parent=PARENT, control_sha256=CONTROL_SHA)
    return plan


def allowed_slots(plan):
    if canonical(build(plan["draw"])) != canonical(plan):
        raise ValueError("Unregistered priced assignment")
    return schedule_tags(schedule(plan["draw"]))


def anchor(group):
    return display("0001111" if group["mirrored"] else "1110000", group["names"])


def ledger(block, group, *, item=None, old=None):
    if (item is None) == (old is None) or group["owner"] != block["number"]:
        raise ValueError("Expected one matched block")
    if item is None:
        record = block["old"][old]
        volumes, width, changed = record["volumes"], 4, False
    else:
        record = block
        volumes, width, changed = block[item["ledger"]], item["width"], item["changed"]
    sign = -1 if group["mirrored"] != changed else 1
    entries = {}
    for name, a, v, p in zip(group["names"], record["amounts"], volumes, block["offsets"], strict=True):
        prices = {ORDERS[0]: 4-sign*p, ORDERS[1]: 4+sign*p}
        entries[name] = dict(stream=name, amount=a, volume=v, prices=prices)
    return dict(streams=[entries[k] for k in group["view"]], center=14, tolerance=width,
                target=33 if group["mirrored"] else 20)


def optimize(spec):
    """Shortest price to each partial sum. The input has no history, assignment or answer table."""
    layer = {(0, 0): (0, "")}
    rows = sorted(spec["streams"], key=lambda r: r["stream"])
    if "".join(r["stream"] for r in rows) != NAMES:
        raise ValueError("Missing stream")
    for r in rows:
        after = {}
        for (a, v), (cost, path) in layer.items():
            for bit, method in enumerate(ORDERS):
                state = a+bit*r["amount"], v+bit*r["volume"]
                candidate = cost+r["prices"][method], path+str(bit)
                if state not in after or candidate < after[state]:
                    after[state] = candidate
        layer = after
    return min(pair for (a, v), pair in layer.items()
               if a == spec["target"] and abs(v-spec["center"]) <= spec["tolerance"])


def qualification():
    rebuilt = control()
    if canonical(rebuilt) != canonical(json.loads(CONTROL.read_bytes())) or digest(CONTROL.read_bytes()) != CONTROL_SHA:
        raise ValueError("Offline construction changed")
    grid = {(c["block"], c["mirrored"], c["ledger"], c["reversed_price"], c["width"]): c
            for c in rebuilt["checks"]}
    n = 0
    for b in rebuilt["blocks"]:
        for mirror in (False, True):
            g = dict(owner=b["number"], mirrored=mirror, names="FDGBAEC", view="EGCFDBA")
            for j in range(2):
                if optimize(ledger(b, g, old=j)) != (22, anchor(g)):
                    raise ValueError("Acquisition mismatch")
                n += 1
            for t in LEVELS:
                for label in LEDGERS:
                    for flip in (False, True):
                        cell = grid[b["number"], mirror, label, flip, t]
                        item = dict(ledger=label, changed=flip, width=t)
                        actual = optimize(ledger(b, g, item=item))
                        best = cell["optimal"]
                        if actual != (cell["costs"][best], display(best, g["names"])):
                            raise ValueError("Price optimizer disagrees with independent plan enumeration")
                        n += 1
    return dict(model_calls=0, programs=n, plans_per_problem=len(PLANS), control_sha256=CONTROL_SHA,
                histories=6, evaluation_cells=len(grid), checks=n*len(PLANS))
