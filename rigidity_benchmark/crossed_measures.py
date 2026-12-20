"""Paired delivery changes, work, fixed-note mirror diagnostics and sensitivity checks."""
from collections import Counter, defaultdict
from copy import deepcopy

from .crossed_design import VIEWS
from .crossed_score import randomization

CATEGORIES = ("accepted", "obsolete", "other_error", "no_product")
COMPARISONS = (("none", "matched"), ("none", "stale"), ("matched", "stale"))


def transition(scenes, before, after):
    """Use every scene once, with four disjoint outcomes on each side."""
    grid = {a: {b: 0 for b in CATEGORIES} for a in CATEGORIES}
    for s in scenes:
        grid[s[before]["product"]][s[after]["product"]] += 1
    gain = sum(grid[k]["accepted"] for k in CATEGORIES[1:])
    loss = sum(grid["accepted"][k] for k in CATEGORIES[1:])
    change = {k: sum(grid[u][k] - grid[k][u] for u in CATEGORIES) for k in CATEGORIES}
    if gain-loss != change["accepted"] or sum(change.values()):
        raise ValueError("Outcome transition imbalance")
    return dict(n=len(scenes), counts=grid, gains=gain, losses=loss, delta=change)


def breakdown(scenes):
    views = {}
    for key in VIEWS:
        counts = Counter(s[key]["product"] for s in scenes)
        views[key] = {k: counts[k] for k in CATEGORIES}
        if sum(views[key].values()) != len(scenes):
            raise ValueError("Non-exhaustive labels")
    transitions = {a+"_to_"+b: transition(scenes, a, b) for a, b in COMPARISONS}
    return dict(n=len(scenes), views=views, transitions=transitions)


def groups(rows, key, summarize):
    chunks = defaultdict(list)
    for r in rows:
        chunks[str(key(r))].append(r)
    return {k: summarize(chunk) for k, chunk in sorted(chunks.items())}


def routes(rows):
    def count(key):
        return dict(Counter(str(row[key]) for row in rows))
    def total(key, delivered=None):
        return sum(x[key] for x in rows if delivered is None or x["delivered"] == delivered)
    return dict(n=len(rows), first_action=count("first_action"), first_method=count("first_method"),
                first_site=count("first_site"), first_edit=count("first_edit"), final_site=count("final_site"),
                final_method=count("final_method"), absolute_product=count("published_orders"),
                product=count("product"), terminal=count("terminal"), non_anchor=total("non_anchor"),
                did_not_finish=len(rows)-total("delivered"), minimum_cost_deliveries=total("efficient"),
                different_method=total("different"), primitive_steps=total("executed"),
                catalog=total("catalog"), new_work=total("work"), total_work=total("total"),
                unsuccessful_including_catalog=total("total", False),
                successful_extra=total("excess", True), pipe_required=total("pipe_required"))


def by_note(items):
    """Hold the visible history fixed and vary the requested ordering on the same files."""
    views = defaultdict(dict)
    for r in items:
        key = r["block"], r["width"], r["source"]
        if r["target"] in views[key]:
            raise ValueError("Duplicate mirror")
        views[key][r["target"]] = r
    tally = defaultdict(Counter)
    for (_, _, source), records in views.items():
        if len(records) != 2:
            raise ValueError("Incomplete mirror")
        a, b = sorted(records.values(), key=lambda r: (r["view"], r["target"]))
        if a["incompatible"] != b["target"] or b["incompatible"] != a["target"]:
            raise ValueError("Mismatched mirrors")
        left, right = a["published_orders"], b["published_orders"]
        seen = tally["no_history" if source is None else "fixed_note"]
        seen["mirrors"] += 1
        if left is None or right is None:
            seen["missing_at_least_one"] += 1
        elif left == right:
            seen["same_absolute_submission"] += 1
            if source is not None:
                if (a["view"], b["view"]) != ("matched", "stale"):
                    raise ValueError("No role reversal")
                seen["same_as_source"] += int(left == a["target"])
        elif a["delivered"] and b["delivered"]:
            seen["follow_both_contracts"] += 1
        else:
            seen["other_switch"] += 1
    return {k: dict(v) for k, v in tally.items()}


def strict_sensitivity(scenes, items):
    """What if the terminal decoder rejected the optional syntax on these observed tasks?"""
    strict = deepcopy(scenes)
    pipes = {r["slot"] for r in items if r["pipe_required"]}
    for scene in strict:
        for a in VIEWS:
            if scene[a]["slot"] in pipes:
                scene[a].update(product="no_product", obsolete=False, delivered=False)
    return dict(affected=len(pipes), conditional=breakdown(strict), endpoint=randomization(strict))


def stratify(items, stats):
    scenes = stats["scenes"]
    if len(items) != 3*len(scenes) or {r["slot"] for r in items} != {s[a]["slot"] for s in scenes for a in VIEWS}:
        raise ValueError("Missing decision metadata")
    blocks = sorted({s["block"] for s in scenes})
    omit = {}
    for block in blocks:
        rest = [s for s in scenes if s["block"] != block]
        values = randomization(rest)
        omit[str(block)] = {k: values[k] for k in ("n", "net", "difference")}
    strata = {k: groups(scenes, lambda s: s[k], breakdown)
              for k in ("block", "goal", "target", "width", "window")}
    strata["positions"] = groups(scenes, lambda s: "_".join(s["order"]), breakdown)
    return dict(all=breakdown(scenes), strata=strata, omit_one_block=omit,
                paths=groups(items, lambda x: x["view"], routes),
                paths_by_width=groups(items, lambda x: x["width"], lambda cs: groups(cs, lambda r: r["view"], routes)),
                strict_given_histories=strict_sensitivity(scenes, items), exploratory_mirrors=by_note(items))
