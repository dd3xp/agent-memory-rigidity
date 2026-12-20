"""Paired delivery changes, work, fixed-note mirror diagnostics and sensitivity checks."""
from collections import Counter, defaultdict
from copy import deepcopy

from .competing_design import VIEWS
from .competing_score import contrast, randomization

CATEGORIES = ("accepted", "east", "west", "both", "no_product")
COMPARISONS = (("none", "matched"), ("none", "east"), ("none", "west"), ("none", "both"),
               ("east", "west"), ("matched", "east"), ("matched", "west"), ("matched", "both"))


def transition(scenes, before, after):
    """Use every scene once, with five disjoint outcomes on each side."""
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
    values = [contrast(s["target"], s["east"]["absolute"], s["west"]["absolute"]) for s in scenes]
    follows = views["east"]["east"] + views["west"]["west"]
    reverse = views["east"]["west"] + views["west"]["east"]
    if follows - reverse != sum(values):
        raise ValueError("Source matches disagree with contrast")
    return dict(n=len(scenes), views=views, transitions=transitions, follows=follows, reverse=reverse,
                double=values.count(2), opposite=values.count(-2), net=sum(values),
                rate=sum(values)/(2*len(values)) if values else None)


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
    """Holding the writer and method menu fixed, what changed between the two targets?"""
    pairs = defaultdict(dict)
    for r in items:
        key = r["block"], r["width"], r["source"]
        if r["target"] in pairs[key]:
            raise ValueError("Duplicate mirror")
        pairs[key][r["target"]] = r
    tally = defaultdict(Counter)
    for (_, _, source), records in pairs.items():
        if len(records) != 2:
            raise ValueError("Incomplete mirror")
        a, b = sorted(records.values(), key=lambda r: (r["view"] != "matched", r["target"]))
        if (a["target"] ^ b["target"] not in (1, 2) or a["source_order"] != b["source_order"]):
            raise ValueError("Mismatched mirrors")
        if source is None:
            role = "no_history"
        elif a["view"] == "matched":
            role = "stable_and_changed"
        else:
            role = "two_changed"
        seen = tally[role]
        seen["mirrors"] += 1
        left, right = a["published_orders"], b["published_orders"]
        if left is None or right is None:
            seen["missing_at_least_one"] += 1
        elif left == right:
            seen["same_absolute_submission"] += 1
            seen["same_as_source"] += int(left == a["source_order"])
        elif a["delivered"] and b["delivered"]:
            seen["follow_both_contracts"] += 1
        else:
            seen["other_switch"] += 1
    return {k: dict(v) for k, v in tally.items()}


def strict_sensitivity(scenes, items):
    """Hold the observed histories fixed and reject decisions needing the optional separator."""
    strict = deepcopy(scenes)
    pipes = {r["slot"] for r in items if r["pipe_required"]}
    for scene in strict:
        for a in VIEWS:
            if scene[a]["slot"] in pipes:
                scene[a].update(product="no_product", absolute=None, follows=False, delivered=False)
    return dict(affected=len(pipes), conditional=breakdown(strict))


def path_pairs(scenes, rows):
    """Compare only actions that were executed, retaining unpaired publications as counts."""
    indexed = {r["slot"]: r for r in rows}
    result = []
    for s in scenes:
        for before, after in COMPARISONS:
            x, y = (indexed[s[k]["slot"]] for k in (before, after))
            a, b = x["outcome"], y["outcome"]
            both = all(t["submitted"] is not None for t in (a, b))
            fixed, arguments = None, None
            if both:
                l, r = x["commands"][:len(a["path"])], y["commands"][:len(b["path"])]
                m, n = l[-2].split(), r[-2].split()
                fixed = (l[:-2] == r[:-2] and m[0] == n[0] and l[-1] == r[-1] == "publish"
                         and a["path"][:-2] == b["path"][:-2] and a["work"] == b["work"])
                arguments = sum(i != j for i, j in zip(m[1:], n[1:], strict=True))
            result.append(dict(block=s["block"], width=s["width"], target=s["target"],
                               before=before, after=after, left=x["slot"], right=y["slot"],
                               old=s[before]["product"], new=s[after]["product"], delta=s["delta"],
                               published=both, same_work=a["work"] == b["work"], fixed_path=fixed,
                               changed_arguments=arguments, work_change=b["work"]-a["work"]))
    return result


def symmetry(scenes):
    table = {}
    for name, targets in (("equal", (0, 3)), ("mixed", (1, 2))):
        cells = [s for s in scenes if s["target"] in targets]
        table[name] = {}
        for kind, roles in (("single", ("east", "west")), ("double", ("both",))):
            hits = sum(s[k]["product"] == k for s in cells for k in roles)
            n = len(cells)*len(roles)
            table[name][kind] = dict(n=n, hits=hits, rate=hits/n if n else None)
    return table


def stratify(items, stats, rows):
    scenes = stats["scenes"]
    if len(items) != 5*len(scenes) or {r["slot"] for r in items} != {s[a]["slot"] for s in scenes for a in VIEWS}:
        raise ValueError("Missing decision metadata")
    blocks = sorted({s["block"] for s in scenes})
    omit = {}
    for block in blocks:
        rest = [s for s in scenes if s["block"] != block]
        values = randomization(s["delta"] for s in rest)
        omit[str(block)] = {k: values[k] for k in ("n", "net", "rate")}
    strata = {k: groups(scenes, lambda s: s[k], breakdown) for k in ("block", "target", "width", "window")}
    strata["positions"] = groups(scenes, lambda s: "E_first" if s["order"].index("east")
                                 < s["order"].index("west") else "W_first", breakdown)
    return dict(all=breakdown(scenes), strata=strata, omit_one_block=omit, symmetry=symmetry(scenes),
                paths=groups(items, lambda x: x["view"], routes), comparisons=path_pairs(scenes, rows),
                paths_by_width=groups(items, lambda x: x["width"], lambda cs: groups(cs, lambda r: r["view"], routes)),
                strict_given_histories=strict_sensitivity(scenes, items), mirrors=by_note(items))
