"""Explain signed losses, net delivery, observable opportunities and same-writer pairs."""
from collections import Counter, defaultdict

from .common34_design import VIEWS
from .competing_measures import routes, transition
from .selective_graph import METHODS

F, M, E, W = VIEWS


def signature(row):
    """An actual submission with identical prefix, method and environment work."""
    if row["outcome"]["submitted"] is None:
        return None
    commands = row["commands"]
    path = row["outcome"]["path"]
    if len(path) != len(commands) or commands[-1] != "publish" or path[-2]["status"] != "materialized":
        raise ValueError("No executed final computation")
    return tuple(commands[:-2]), commands[-2].split()[0], row["outcome"]["work"]


def stopped(row):
    out = row["outcome"]
    path = out["path"]
    if out["submitted"] is not None:
        return "published" if out["delivered"] else "rejected_product"
    if not path:
        return out["terminal"]
    if path[-1]["status"] != "rejected":
        return "no_submission"
    action = path[-1]["action"]
    if action in METHODS:
        return "process_before_read" if len(path) == 1 else "process_rejected_later"
    return action + "_rejected"


def table(scenes, records):
    counts = Counter()
    signs = Counter()
    for s in scenes:
        good = s[F]["delivered"]
        f = signature(records[s[F]["slot"]])
        m = s[M]["delivered"]
        counts.update(scenes=1, baseline=int(good), matched=int(m), match_gains=int(m and not good),
                      match_losses=int(good and not m), possible_positions=2*int(good))
        signs[s["delta"]] += 1
        for view, other in ((E, W), (W, E)):
            r = s[view]
            product = r["product"]
            counts["changed"] += int(r["delivered"])
            counts["all_own"] += int(product == view)
            counts["all_other"] += int(product == other)
            if not good:
                counts["gains"] += int(r["delivered"])
            elif not r["delivered"]:
                counts["losses"] += 1
                name = "own" if product == view else "other" if product == other else product
                counts[name] += 1
                if f is not None and f == signature(records[r["slot"]]):
                    counts["same_route_"+name] += 1
    if (counts["losses"] != sum(counts[k] for k in ("own", "other", "both", "no_product"))
            or counts["changed"]-2*counts["baseline"] != counts["gains"]-counts["losses"]
            or counts["own"]-counts["other"] != sum(k*n for k, n in signs.items())):
        raise ValueError("Signed and gross accounting disagree")
    keys = ("scenes baseline matched match_gains match_losses possible_positions changed losses gains "
            "own other both no_product same_route_own same_route_other same_route_both all_own all_other").split()
    return dict(**{k: counts[k] for k in keys}, numerator=counts["own"]-counts["other"],
                denominator=2*len(scenes), nonzero=len(scenes)-signs[0],
                signs={str(k): signs[k] for k in range(-2, 3)})


def paired_authors(items):
    # The remaining eight authors have no matched position and cannot identify this contrast.
    writers = defaultdict(dict)
    for x in items:
        if x["source"] is not None:
            key = x["source"], x["width"]
            if x["target"] in writers[key]:
                raise ValueError("Duplicated target")
            writers[key][x["target"]] = x
    pairs = []
    for (owner, width), cells in sorted(writers.items()):
        if len(cells) == 1:
            if next(iter(cells.values()))["view"] == M:
                raise ValueError("Lost the same author's changed target")
            continue
        a, b = sorted(cells.values(), key=lambda x: x["view"] != M)
        if (a["view"] != M or b["view"] not in (E, W) or a["block"] != b["block"]
                or a["target"] ^ b["target"] not in (1, 2) or a["source_order"] != b["source_order"]):
            raise ValueError("Different note or invalid mirror")
        pairs.append(dict(owner=owner, width=width, stable=a["slot"], changed=b["slot"],
                          good_before=a["delivered"], good_after=b["delivered"],
                          carried_over=b["follows"], changed_result=b["product"]))
    return pairs


def stratify(items, stats, rows):
    scenes = stats["scenes"]
    records = {r["slot"]: r for r in rows}
    labels = {r["slot"]: stopped(r) for r in rows}
    panels = sorted({s["block"] for s in scenes})

    def split(key):
        groups = defaultdict(list)
        for s in scenes:
            groups[str(key(s))].append(s)
        return {k: table(g, records) for k, g in sorted(groups.items())}

    total = table(scenes, records)
    if total["numerator"] != stats["registered"]["net"]:
        raise ValueError("Graph and slot tests disagree")
    by_actor = defaultdict(Counter)
    for s in scenes:
        for view in (E, W):
            r = s[view]
            a = by_actor[str(r["owner"])]
            a["n"] += 1
            a["baseline"] += int(s[F]["delivered"])
            a["delivered"] += int(r["delivered"])
            a["own_loss"] += int(s[F]["delivered"] and r["product"] == view)
            a["other_loss"] += int(s[F]["delivered"] and r["product"] in (E, W) and r["product"] != view)
    mirrors = paired_authors(items)
    if len(mirrors) != len(scenes):
        raise ValueError("Missing stable to changed matches")
    return dict(total=total, by_panel=split(lambda s: s["block"]), by_width=split(lambda s: s["width"]),
                by_target=split(lambda s: s["target"]), by_east_first=split(lambda s: s["order"].index(E) < s["order"].index(W)),
                by_baseline_position=split(lambda s: 1+s["order"].index(F)), by_writer=dict(by_actor),
                by_queue_half=split(lambda s: "early" if s["window"] <= 4 else "late"),
                without_panel={str(i): table([s for s in scenes if s["block"] != i], records) for i in panels},
                per_scene={str(s["scene"]): table([s], records) for s in scenes},
                stop={k: dict(Counter(labels[s[k]["slot"]] for s in scenes)) for k in VIEWS},
                work={k: routes([x for x in items if x["view"] == k]) for k in VIEWS},
                transitions={a+"_"+b: transition(scenes, a, b) for a, b in ((F, M), (F, E), (F, W), (E, W))},
                author_pairs=mirrors)
