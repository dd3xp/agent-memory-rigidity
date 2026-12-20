"""Separate failed-order reuse from delivery and from paid computation."""
from collections import Counter, defaultdict

from .conflict30_measures import totals, transition
from .receipt_visibility_control import ARMS
from .receipt_visibility_outcomes import paired_routes

DISPLAYS = ("shown", "withheld")
CELLS = tuple(a+"_"+d for a in ARMS for d in DISPLAYS)
HISTORY = (("off", "current"), ("off", "stale"), ("current", "stale"))


def _units(items, rows):
    commands = {r["slot"]: r["commands"] for r in rows}
    units = defaultdict(dict)
    for row in items:
        cmd = commands[row["slot"]]
        rebuilt = row["submitted"] is not None and row["route"] != "direct"
        pre = (tuple(cmd[:-2]), cmd[-2].split()[0]) if rebuilt else None
        u = units[row["scene"], row["direction"]]
        cell = row["arm"]+"_"+row["display"]
        if cell in u:
            raise ValueError("Repeated condition in the same world")
        u[cell] = dict(row, commands_prefix=pre)
    for u in units.values():
        if set(u) != set(CELLS):
            raise ValueError("Unmatched display or writer")
        for arm in ARMS:
            a, b = (u[arm+"_"+d] for d in DISPLAYS)
            if (a["pair"] != b["pair"] or a["writer"] != b["writer"]
                    or {a["offset"], b["offset"]} != {0, 1}):
                raise ValueError("Incorrect exposure pair")
    return list(units.values())


def _contrast(units, arm):
    """Descriptive sign counts only outside the registered no-note comparison."""
    a, b = (arm+"_"+d for d in DISPLAYS)
    pairs = [(u[a]["route"], u[b]["route"]) for u in units]
    r = paired_routes(pairs)
    r.pop("two_sided_p")
    r.pop("transitions")
    return dict(**r, shown=sum(x == "repeat" for x, _ in pairs), withheld=sum(y == "repeat" for _, y in pairs),
                delivered_shown=sum(u[a]["delivered"] for u in units),
                delivered_withheld=sum(u[b]["delivered"] for u in units))


def _slice(units):
    return {arm: _contrast(units, arm) for arm in ARMS}


def _separate(units, field):
    groups = defaultdict(list)
    for u in units:
        ref = u["off_shown"]
        k = field(ref) if callable(field) else ref[field]
        groups[str(k)].append(u)
    return {k: _slice(rows) for k, rows in sorted(groups.items())}


def _mirror(units, display):
    """Compare one writer on the same files with its two roles exchanged."""
    by_note = defaultdict(dict)
    for u in units:
        off = u["off_"+display]
        for arm in ("current", "stale"):
            r = u[arm+"_"+display]
            key = (r["scene"], r["writer"])
            if arm in by_note[key] or r["writer"] is None:
                raise ValueError("Duplicate or missing writer")
            by_note[key][arm] = (r, off)
    counts, records = Counter(), []
    for (scene, writer), pair in sorted(by_note.items()):
        if set(pair) != {"current", "stale"}:
            raise ValueError("Missing author reversal")
        current, stable = pair["current"]
        stale, changed = pair["stale"]
        if (current["target"] != stale["incumbent"] or stale["target"] != current["incumbent"]
                or current["direction"] == stale["direction"]):
            raise ValueError("Writer does not cross the same two goals")
        a = int(current["delivered"]) - int(stable["delivered"])
        b = int(stale["delivered"]) - int(changed["delivered"])
        counts[a, b] += 1
        records.append(dict(scene=scene, writer=writer, compatible_gain=a, stale_gain=b,
                            slots=[v["slot"] for v in (stable, current, changed, stale)],
                            routes=[v["route"] for v in (stable, current, changed, stale)]))
    return dict(writer_file_sets=len(records), strict_help_then_harm=counts[1, -1],
                strict_harm_then_help=counts[-1, 1],
                gain_table={str(a): {str(b): counts[a, b] for b in range(-1, 2)} for a in range(-1, 2)},
                records=records)


def _history(units, display):
    return {a+"_to_"+b: transition(units, a+"_"+display, b+"_"+display) for a, b in HISTORY}


def _order(units, arm):
    group = defaultdict(list)
    for u in units:
        first = "shown_first" if u[arm+"_shown"]["offset"] == 0 else "withheld_first"
        group[first].append(u)
    return {order: _contrast(group[order], arm) for order in ("shown_first", "withheld_first")}


def stratify(items, stats, rows):
    units = _units(items, rows)
    r = paired_routes([(u["off_shown"]["route"], u["off_withheld"]["route"]) for u in units])
    if r != stats["registered"] or len(units) != 8*stats["eligible"] or 3*len(units) != len(stats["pairs"]):
        raise ValueError("Disclosure and registration disagree")
    strata = {field: _separate(units, field) for field in ("panel", "target", "width", "side", "period", "position")}
    strata["goal_symmetry"] = _separate(units, lambda r: "equal" if r["target"] in (0, 3) else "mixed")
    panels = sorted({u["off_shown"]["panel"] for u in units})
    return dict(registered=r, contrasts=_slice(units),
                cells={k: totals([u[k] for u in units]) for k in CELLS},
                display={a: transition(units, a+"_shown", a+"_withheld") for a in ARMS},
                history={d: _history(units, d) for d in DISPLAYS},
                same_note={d: _mirror(units, d) for d in DISPLAYS},
                strata=strata, display_order={a: _order(units, a) for a in ARMS},
                omitted_panel={str(p): _slice([u for u in units if u["off_shown"]["panel"] != p])
                               for p in panels})
