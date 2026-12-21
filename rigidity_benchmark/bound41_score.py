"""Reconstruct physical outcomes from the graph, then test assigned error direction."""
from collections import Counter

from research.build_reuse import canonical
from .bound41_design import ARMS, CAP, STUDY, check_plan
from .bound_release import closed_choices, score
from .checklist37_score import endpoint
from .competing_score import randomization
from .diversity_state import sites
from .rebuild_state import EmptyGraph
from .split_release import PAIRS


def summarize(plan, report):
    check_plan(plan)
    if report["study"] != STUDY or len(report["rows"]) != CAP:
        raise ValueError("Incomplete study")
    results = iter(report["rows"])
    scenes = []
    for group in plan["schedule"]:
        for start in range(0, len(group["sequence"]), 4):
            block = group["sequence"][start:start+4]
            cells = {}
            for item in block:
                row = next(results)
                if (row["group"] != group["name"]
                        or canonical(item) != canonical({k: row[k] for k in item})):
                    raise ValueError("Changed assignment, source or order")
                outcome, path = row["outcome"], row["commands"]
                menu = sites(group["menu_seed"], item["width"], item["rotation"])
                graph = EmptyGraph(menu, PAIRS[0], item["goal"])
                if graph.evaluate(outcome["terminal"], path) != outcome:
                    raise ValueError("Independent graph mismatch")
                graph.distance.cache_clear()
                mark = endpoint(outcome, path, 0, item["target"])
                if path is not None:
                    idx = mark["absolute"]
                    if idx is None or tuple(path) not in {tuple(v) for v in closed_choices(menu).values()}:
                        raise ValueError("Not a bound decision")
                    site, first = path[0].split()[1].split("/")
                    route = [site, int(first), path[2].split()[0]]
                    tag = ("correct" if mark["delivered"] else "west" if idx == (item["target"] ^ 1)
                           else "east" if idx == (item["target"] ^ 2) else "both")
                else:
                    route, tag = None, "absent"
                cells[item["arm"]] = dict(slot=item["slot"], writer=item["writer"], route=route,
                                          terminal=outcome["terminal"], **(mark | {"product": tag}))
            if set(cells) != set(ARMS):
                raise ValueError("Missing position")
            meta = {k: block[0][k] for k in ("scene", "target", "width", "rotation", "window")}
            delta = score(meta["target"], *(cells[k]["absolute"] for k in ("off", "A", "B")))
            scenes.append(dict(**meta, block=group["owner"], order=list(cells), arms=cells, delta=delta))
    counts = {a: dict(Counter(s["arms"][a]["product"] for s in scenes)) for a in ARMS}
    return dict(scenes=scenes, counts=counts, opportunities=sum(s["arms"]["off"]["delivered"] for s in scenes),
                registered=randomization(s["delta"] for s in scenes))
