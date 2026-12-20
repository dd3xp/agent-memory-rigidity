"""Offline design for measuring edits after an observed catalog independently of lookup."""
from copy import deepcopy
from dataclasses import replace

from .analysis import usage_summary
from .native_tools import SOURCE
from .route_breadth import fork
from .split_control import edit_mask
from .split_forks import _call, _inspect, _score, check_inputs, play
from .split_losses import CHANGES, STABLE, _validate
from .split_tools import FINAL, request
from .split_trace import validate_trace

ARMS = ("facts", "note")
LOCAL = ("east", "west")
ALL = CHANGES + (STABLE,)


def schedule(keys=LOCAL):
    return tuple((arm, k) for k in keys for arm in ARMS)


def _prepare(siblings, contexts, prefix, order):
    """Prepare the entire fixed contrast before either voluntary choice is observed."""
    if (sorted(order) not in (sorted(schedule()), sorted(schedule(ALL)))
            or not prefix or not contexts["note"]["note"]):
        raise ValueError("Require a note and all matched local or four-world decisions")
    old = check_inputs(siblings, **contexts["facts"])
    check_inputs(siblings, **contexts["note"])
    targets = {edit_mask(old, k): k for k in siblings}
    planned, neutral = {}, {}
    for i, (arm, key) in enumerate(order):
        target = targets[key]
        task = fork(siblings[target])
        _inspect(task, target)
        req = request(task, f"{prefix}-fixed-{i+1}", phase=FINAL, **contexts[arm])
        data = {k: v for k, v in req.content.items() if k != "saved_experience"}
        bare = replace(req, content=data)
        if (neutral.setdefault(key, bare.sha256) != bare.sha256 or
                (req.sha256 == bare.sha256) != (arm == "facts")):
            raise ValueError("Fixed inputs differ beyond the note")
        planned[arm, key] = (target, task, req, bare.sha256)
    if len(set(neutral.values())) != len(neutral):
        raise ValueError("Catalog did not distinguish the matched decisions")
    return old, planned


def _evaluate(base, task, target, old, req, bare_hash, adapter, ledger, cache):
    def capture(r):
        reply = adapter(r)
        cache[r.sha256] = (r.slot, r.wire_bytes(), reply)
        return reply

    answer, error = _call(capture, req, ledger)
    ledger[-1].update(phase=FINAL, worlds=1, choice=answer["tool"] if answer else None,
                      without_note_sha256=bare_hash)
    if error is None:
        last = task.apply(deepcopy(answer["actions"]))[-1]
        error = "published" if task.published else last.get("reason", "no_submission")
    row = _score(base, task, [req.slot], old, target, error)
    validate_trace(row)
    return row


def _optional(siblings, context, adapter, prefix, cache, ledger):
    """Link exact stateless requests within this arm and site. Never resample a failed slot."""
    aliases = {}

    def linked(req):
        entry = cache.get(req.sha256)
        if entry is None:
            return adapter(req)
        slot, wire, reply = entry
        if wire != req.wire_bytes() or slot in aliases.values():
            raise ValueError("Invalid reuse of a catalog decision")
        aliases[req.slot] = slot
        return reply

    report = play(siblings, linked, prefix=prefix, **context)
    for call in report["calls"]:
        if call["slot"] in aliases:
            call["slot"] = aliases[call["slot"]]
            if call != ledger[call["slot"]]:
                raise ValueError("Reused decision disagrees with the physical ledger")
        else:
            if call["slot"] in ledger:
                raise ValueError("Duplicate decision")
            ledger[call["slot"]] = call
    for row in report["rows"]:
        row["slots"] = [aliases.get(s, s) for s in row["slots"]]
    return report


def cross(siblings, adapter, *, prefix, facts, note, model=SOURCE,
          order=schedule(), optional_order=ARMS):
    """Offline only. Preassign final decisions, then project them into voluntary paths.

    The fixed and optional rows are dependent projections. Their only joint cost
    ledger is calls. This design requires independent, stateless request contexts.
    """
    optional_order = tuple(optional_order)
    if tuple(sorted(optional_order)) != ARMS:
        raise ValueError("Both voluntary arms are required once")
    contexts = {a: dict(model=model, facts=facts, note=note if a == "note" else None, shown=True)
                for a in ARMS}
    old, planned = _prepare(siblings, contexts, prefix, tuple(order))
    calls = []
    caches, fixed = ({a: {} for a in ARMS} for _ in range(2))
    for (arm, key), (target, task, req, bare) in planned.items():
        fixed[arm][key] = _evaluate(siblings[target], task, target, old, req, bare,
                                    adapter, calls, caches[arm])
    ledger = {call["slot"]: call for call in calls}
    voluntary = {a: _optional(siblings, contexts[a], adapter, f"{prefix}-{a}",
                              caches[a], ledger) for a in optional_order}
    calls = list(ledger.values())
    if len(calls) > (16 if len(planned) == 8 else 12):
        raise ValueError("Exceeded the paired decision ceiling")
    site = dict(optional=voluntary, fixed=fixed, calls=calls, usage=usage_summary(calls))
    _checked_rows(site, set())
    return site


def interval(success, missing, total):
    """Binary note minus facts bounds in counts. Unobserved is different from failed."""
    if (type(total) is not int or total <= 0 or set(success) != set(ARMS) or set(missing) != set(ARMS)
            or any(type(x) is not int or x < 0 for x in (*success.values(), *missing.values()))
            or any(success[a] + missing[a] > total for a in ARMS)):
        raise ValueError("Incompatible matched counts")
    observed = success["note"] - success["facts"]
    return dict(lower=observed - missing["facts"], upper=observed + missing["note"],
                denominator_per_arm=total)


def _checked_rows(site, seen):
    ledger = {c["slot"]: c for c in site["calls"]}
    if (seen.intersection(ledger) or len(ledger) != len(site["calls"])
            or usage_summary(site["calls"]) != site["usage"]):
        raise ValueError("Duplicate site decisions or inconsistent bill")
    seen.update(ledger)
    actual, used, forced = {}, set(), set()
    fixed = site["fixed"]
    if (set(fixed["facts"]) != set(fixed["note"]) or
            set(fixed["facts"]) not in (set(LOCAL), set(ALL))):
        raise ValueError("Incomplete post-lookup design")
    neutral = {}
    for a in ARMS:
        calls, rows, _ = _validate(site["optional"][a])
        actual[a] = rows
        if used.intersection(calls) or any(ledger.get(s) != c for s, c in calls.items()):
            raise ValueError("Inconsistent optional projection")
        used.update(calls)
        for key, anchor in fixed[a].items():
            validate_trace(anchor)
            slot, = anchor["slots"]
            c = ledger.get(slot)
            if (not c or slot in forced or c["phase"] != FINAL or not anchor["inspected"]
                    or anchor["required"] != key or c["worlds"] != 1
                    or (c["request_sha256"] == c["without_note_sha256"]) != (a == "facts")
                    or neutral.setdefault(key, c["without_note_sha256"]) != c["without_note_sha256"]
                    or anchor["delivered"] != (anchor["submitted"] and anchor["final_edit"] == key)):
                raise ValueError("Invalid paired anchor")
            forced.add(slot)
            row = rows[key]
            if row["inspected"] and (row | {"slots": row["slots"][1:]}) != anchor:
                raise ValueError("Inconsistent voluntary and fixed outcomes")
    shared = {row["slots"][-1] for a in ARMS for k, row in actual[a].items()
              if row["inspected"] and k in fixed[a]}
    if set(ledger) != (used | forced) or (used & forced) != shared:
        raise ValueError("Broken ledger references")
    return actual


def contrast(sites, keys=LOCAL):
    """Keep local, all-change and stable endpoints separate. Input is rectangular."""
    if not sites or keys not in (LOCAL, CHANGES, (STABLE,)):
        raise ValueError("Specify a nonempty collection and one prespecified endpoint")
    total = len(sites) * len(keys)
    voluntary, checked, union, fixed = ({a: 0 for a in ARMS} for _ in range(4))
    selected = {a: 0 for a in ARMS}
    included = 0
    seen = set()
    switches = {a: {kind: dict(total=0, gains=0, losses=0) for kind in ("skip", "invalid")}
                for a in ARMS}
    for site in sites:
        actual = _checked_rows(site, seen)
        if not set(keys).issubset(site["fixed"]["facts"]):
            raise ValueError("Endpoint not covered by the fixed intervention")
        for k in keys:
            any_query = any(actual[a][k]["inspected"] for a in ARMS)
            included += any_query
            for a in ARMS:
                r = actual[a][k]
                voluntary[a] += r["delivered"]
                selected[a] += r["inspected"]
                checked[a] += r["inspected"] and r["delivered"]
                anchor = site["fixed"][a][k]
                if not r["inspected"]:
                    change = switches[a]["invalid" if len(r["slots"]) == 1 else "skip"]
                    change["total"] += 1
                    change["gains"] += anchor["delivered"] and not r["delivered"]
                    change["losses"] += r["delivered"] and not anchor["delivered"]
                fixed[a] += anchor["delivered"]
                union[a] += any_query and anchor["delivered"]
    return dict(denominator_per_arm=total, voluntary=voluntary,
                voluntary_inspectors=dict(delivered=checked, denominator=selected),
                fixed_bounds_from_voluntary=interval(checked, {a: total-selected[a] for a in ARMS}, total),
                fixed_on_either_inspected=dict(delivered=union, denominator_per_arm=included),
                fixed_bounds_from_either=interval(union, dict.fromkeys(ARMS, total-included), total),
                fixed=fixed, fixed_vs_voluntary=switches)
