"""Account for shared decisions at a split release. A unit is an unordered set of worlds."""
from collections import Counter

from .analysis import usage_summary
from .persistence_design import MENU
from .semantic_design import CATALOG_FEE
from .split_tools import FINAL, INSPECT, LOOKUP, SKIP
from .split_trace import validate_trace

CHANGES = ("east", "west", "both")
STABLE = "neither"


def _validate(report):
    calls = {c["slot"]: c for c in report["calls"]}
    rows = {r["required"]: r for r in report["rows"]}
    if (not report["site"]["shown"] or set(rows) != {*CHANGES, STABLE} or len(report["rows"]) != 4
            or len(calls) != len(report["calls"]) or usage_summary(report["calls"]) != report["usage"]):
        raise ValueError("Expected a complete visible-check report and unique decision ledger")
    refs = Counter(s for r in rows.values() for s in r["slots"])
    if set(refs) != set(calls) or any(refs[s] != c["worlds"] for s, c in calls.items()):
        raise ValueError("Mismatched decision ledger")
    for r in rows.values():
        validate_trace(r)
        start, *end = [calls[s] for s in r["slots"]]
        if (start["phase"] != LOOKUP or start["choice"] not in (INSPECT, SKIP, None) or
                len(end) != int(start["choice"] is not None) or
                end and (end[0]["phase"] != FINAL or end[0]["choice"] not in ("execute", None)) or
                r["inspected"] != (start["choice"] == INSPECT) or
                r["catalog"] != CATALOG_FEE * r["inspected"] or
                r["extra_work"] != r["catalog"] + r["operations"] + r["reads"] or
                r["delivered"] != (r["submitted"] and r["final_edit"] == r["required"]) or
                r["delivered"] and (not end or end[0]["choice"] != "execute")):
            raise ValueError("Charge, action, or delivery disagrees with the decision ledger")
    initial = {rows[k]["slots"][0] for k in CHANGES}
    if len(initial) != 1 or rows[STABLE]["slots"][0] in initial:
        raise ValueError("Expected a single shared decision on the three mismatches")
    choice = calls[next(iter(initial))]["choice"]
    finals = {rows[k]["slots"][-1] for k in CHANGES if len(rows[k]["slots"]) == 2}
    if (len(finals) != {INSPECT: 3, SKIP: 1, None: 0}[choice] or
            set(rows[STABLE]["slots"]) & finals):
        raise ValueError("Wrong final decision sharing")
    if choice == SKIP:
        compared = [{k: v for k, v in rows[c].items()
                     if k not in ("required", "delivered", "status", "first_matches")} for c in CHANGES]
        if any(r != compared[0] for r in compared):
            raise ValueError("Hidden target influenced actions before publication")
    return calls, rows, choice


def _error(row):
    if row["status"] == "invalid_response" or row["status"].startswith("model_"):
        return "no_valid_final_decision"
    if not row["materializations"]:
        if row["attempted_processing"]:
            return "processing_rejected"
        return "submitted_unchanged" if row["submitted"] else "no_new_processing"
    req, actual = row["required"], row["final_edit"]
    if actual is None:
        return "product_missing"
    if actual == req:
        return "ready_unsubmitted"
    if actual == STABLE:
        return "recomputed_old_order"
    if actual == "both":
        return "both_changed_instead_of_one"
    if req == "both":
        return "only_one_changed"
    return "wrong_side"


def _loss(rows, decision, keys):
    """Disjoint missing deliveries. Skipping imposes a joint lower bound, never a per-world label."""
    subset = [rows[k] for k in keys]
    wins = sum(r["delivered"] for r in subset)
    n = len(keys)
    result = Counter(worlds=n, delivered=wins, sites=1, queried=int(decision == INSPECT),
                     invalid_choice=n if decision is None else 0,
                     minimum_loss_if_skipped=n-1 if decision == SKIP else 0,
                     missed_blind_opportunity=1-wins if decision == SKIP else 0,
                     missed_after_inspection=n-wins if decision == INSPECT else 0,
                     work=sum(r["extra_work"] for r in subset))
    losses = sum(result[k] for k in ("invalid_choice", "minimum_loss_if_skipped",
                                     "missed_blind_opportunity", "missed_after_inspection"))
    if min(result.values()) < 0 or losses != n-wins:
        raise ValueError("Unreconciled outcome or violation of the blind bound")
    return result


def score(report):
    """Only for a shown verdict. The two local changes form a nested diagnostic."""
    _, rows, decision = _validate(report)
    stable = rows[STABLE]
    errors = Counter(_error(rows[k]) for k in CHANGES if rows[k]["inspected"] and not rows[k]["delivered"])
    return dict(changes=_loss(rows, decision, CHANGES), local=_loss(rows, decision, CHANGES[:2]),
                errors_after_inspection=errors, stable=Counter(worlds=1, delivered=int(stable["delivered"]),
                    queried=int(stable["inspected"]), work=stable["extra_work"]))


def paired(sites):
    """All seven menus of each enrolled history. Never infer sample size from cloned outcomes."""
    histories, seen, calls = {}, set(), []
    notes = {}
    for item in sites:
        facts, note = item["facts"], item["note"]
        a, ra, _ = _validate(facts)
        b, rb, _ = _validate(note)
        meta = facts["site"]
        if meta["note"] or note["site"] != meta | {"note": True}:
            raise ValueError("Different sites or interventions")
        source = note["note_sha256"]
        if (facts["note_sha256"] is not None or not source or
                notes.setdefault(item["history"], source) != source):
            raise ValueError("History cannot switch notes between menus")
        for key, row in ra.items():
            for i, (x, y) in enumerate(zip(row["slots"], rb[key]["slots"])):
                if i and row["inspected"] != rb[key]["inspected"]:
                    continue
                if (a[x]["request_sha256"] != a[x]["without_note_sha256"] or
                        a[x]["request_sha256"] != b[y]["without_note_sha256"] or
                        a[x]["request_sha256"] == b[y]["request_sha256"]):
                    raise ValueError("Paired requests differ beyond the note")
        if seen.intersection(a) or seen.intersection(b) or set(a).intersection(b):
            raise ValueError("Decision charged twice across arms or sites")
        seen.update(a)
        seen.update(b)
        calls.extend([*a.values(), *b.values()])
        width = meta["width"]
        if meta["methods"] not in (1, width):
            raise ValueError("Unexpected method count")
        panel = "shared" if width == 1 else "copies" if meta["methods"] == 1 else "distinct"
        menu = (panel, width)
        history = histories.setdefault(item["history"], {})
        if menu in history:
            raise ValueError("Duplicate menu")
        history[menu] = (meta, score(facts), score(note))
    if not histories or any(set(h) != set(MENU) for h in histories.values()):
        raise ValueError("Incomplete history")
    groups = [{m["common_sha256"] for m, _, _ in h.values()} for h in histories.values()]
    if any(len(g) != 1 for g in groups) or len(set.union(*groups)) != len(groups):
        raise ValueError("Mixed or duplicated learning sites")
    if len({m["cache"] for h in histories.values() for m, _, _ in h.values()}) != 1:
        raise ValueError("Separate cache conditions")

    def effect(v):
        _, a, b = v
        return b["local"]["delivered"] - a["local"]["delivered"]

    rows = []
    for name, history in histories.items():
        differences = [effect(history["distinct", w])-effect(history["copies", w]) for w in (2, 3, 4)]
        rows.append(dict(history=name, menu_effects=[effect(history[k]) for k in MENU],
                         local_note_minus_facts=sum(effect(v) for v in history.values()),
                         local_per_arm=2*len(MENU), distinct_minus_copies=differences))
    return dict(histories=rows, menu_order=list(MENU), usage=usage_summary(calls),
                history_count=len(rows),
                local_note_minus_facts=sum(r["local_note_minus_facts"] for r in rows),
                local_per_arm=sum(r["local_per_arm"] for r in rows))
