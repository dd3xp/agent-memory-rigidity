"""Separate source matching, displaced deliveries and other substitutions."""
from collections import Counter, defaultdict

from .factual_note_margins import limits


def outcome(row):
    return "T" if row["route"] == "target" else "J" if row["route"] == "opposite" else "other"


def compare(pair, items, commands):
    """Match on author, files and current target. Include failed and absent actions."""
    a, b = (items[pair[k]["slot"]] for k in ("facts", "plus"))
    sequence = [commands[x["slot"]] for x in (a, b)]
    same_route = all(c and len(c) >= 2 and c[-1] == "publish" and x["last_method"] == c[-2].split()[0]
                     and x["route"] not in ("absent", "direct") for x, c in zip((a, b), sequence))
    if same_route:
        left, right = sequence
        same_route = left[:-2] == right[:-2] and a["last_method"] == b["last_method"]
        if same_route and a["work"] != b["work"]:
            raise ValueError("Equal preparation was charged differently")
    source = a["target"] if a["arm"] == "current" else a["competitor"]
    if a["display"] != "facts" or b["display"] != "plus" or a["visible"] or b["visible"]:
        raise ValueError("Unmatched views")
    return dict(pair=a["pair"], panel=a["panel"], writer=a["writer"], scene=a["scene"],
                width=a["width"], target=a["target"], source=source, arm=a["arm"],
                source_pattern="same" if source in (0, 3) else "mixed",
                target_pattern="same" if a["target"] in (0, 3) else "mixed",
                first="plus" if pair["plus_first"] else "facts",
                role_order=a["position"], goal_order=a["period"],
                facts=outcome(a), plus=outcome(b), transition=outcome(a)+"->"+outcome(b),
                delivery_delta=int(b["delivered"])-int(a["delivered"]),
                same_work=a["work"] == b["work"], same_route=same_route,
                same_first_site=a["first_site"] is not None and a["first_site"] == b["first_site"],
                same_last_method=a["last_method"] is not None and a["last_method"] == b["last_method"],
                work_delta=b["work"]-a["work"], facts_work=a["work"], plus_work=b["work"])


def summarize(rows):
    def count(key, value):
        return sum(r[key] == value for r in rows)

    def shifts(value):
        return dict(total=count("delivery_delta", value),
                    **{k: sum(r[k] for r in rows if r["delivery_delta"] == value)
                       for k in ("same_work", "same_route", "same_first_site", "same_last_method")})

    j0, j1 = count("facts", "J"), count("plus", "J")
    t0, t1 = count("facts", "T"), count("plus", "T")
    return dict(n=len(rows), facts_t=t0, plus_t=t1, delta_t=t1-t0, facts_j=j0, plus_j=j1,
                delta_j=j1-j0, up_j=sum(r["facts"] != "J" and r["plus"] == "J" for r in rows),
                down_j=sum(r["facts"] == "J" and r["plus"] != "J" for r in rows),
                loss=shifts(-1), rescue=shifts(1), transitions=dict(Counter(r["transition"] for r in rows)),
                equal_work=dict(Counter(r["transition"] for r in rows if r["same_work"])),
                common_route=dict(Counter(r["transition"] for r in rows if r["same_route"])),
                work={k: sum(r[k] for r in rows) for k in ("facts_work", "plus_work", "work_delta")})


def _group(rows, field):
    groups = defaultdict(list)
    for r in rows:
        groups[str(r[field])].append(r)
    return {v: summarize(group) for v, group in sorted(groups.items())}


def profile(rows):
    cuts = ("source_pattern", "target_pattern", "width", "target", "source", "writer",
            "panel", "first", "role_order", "goal_order")
    keep = {str(k): summarize([r for r in rows if r["panel"] != k]) for k in range(1, 5)}
    if len(rows) != 32 or any(k["n"] != 24 for k in keep.values()):
        raise ValueError("Incomplete matched panel")
    return dict(total=summarize(rows), strata={k: _group(rows, k) for k in cuts}, omit_panel=keep)


def reversals(rows):
    """Compare the same writer on the same files when only the goal direction changes."""
    twins = defaultdict(dict)
    for r in rows:
        twins[r["scene"], r["writer"]][r["arm"]] = r
    if len(twins) != 32:
        raise ValueError("Missing reversed tasks")
    patterns = []
    for (scene, writer), group in sorted(twins.items()):
        c, s = group["current"], group["stale"]
        if c["source"] != s["source"] or c["target"] == s["target"] or c["width"] != s["width"]:
            raise ValueError("Not the same reversed goal comparison")

        def response(policy):
            match = (c[policy] == "T", s[policy] == "J")
            return {(True, True): "source_both", (False, True): "changed_only",
                    (True, False): "compatible_only", (False, False): "neither"}[match]
        patterns.append(dict(writer=writer, scene=scene, current=c["pair"], stale=s["pair"],
                             facts=response("facts"), plus=response("plus"),
                             delta_fit=c["delivery_delta"], delta_changed=s["delivery_delta"],
                             fit=c["transition"], changed=s["transition"]))
    both = Counter(v["facts"]+"->"+v["plus"] for v in patterns)
    cross = Counter(str((v["delta_fit"], v["delta_changed"])) for v in patterns)
    return dict(n=len(patterns), source_match_transitions=dict(both),
                delivery_delta_joint=dict(cross), rows=patterns)


def tabulate(rows, items, stats):
    index = {r["slot"]: r for r in items}
    commands = {r["slot"]: r["commands"] for r in rows}
    matched = [compare(p, index, commands) for p in stats["pairs"]]
    stale, current = (profile([r for r in matched if r["arm"] == arm]) for arm in ("stale", "current"))
    primary, cell = stats["registered"], stale["total"]
    if (primary["net_deliveries"] != cell["delta_t"] or primary["excess_j"] != cell["delta_j"]
            or primary["lost_to_j"] != cell["transitions"].get("T->J", 0)
            or primary["rescued_from_j"] != cell["transitions"].get("J->T", 0)):
        raise ValueError("Recount failed")
    return dict(stale=stale, current=current, headroom=limits()[cell["facts_j"]],
                reversals=reversals(matched), matched=matched)
