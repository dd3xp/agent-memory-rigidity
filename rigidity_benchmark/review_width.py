"""Check how staging changes the number of equally cheap methods at a repair decision."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .competitive_episode import completion
from .persistence_design import MENU
from .review_design import reconstruct
from .review_routes import at_review, breadth
from .route_breadth import checked_catalog
from .runner import save
from .split_control import process
from .split_release import ORDERS, PAIRS, PAIR_FEE, build
from .strategy_lab import MINIMUM, StrategyTask


def _counts(cells):
    result = {}
    for label, group in sorted(cells.items()):
        profiles = {tuple(sorted(item.items())) for item in group}
        if len(profiles) != 1:
            raise ValueError("Report different prices or widths separately")
        result[label] = dict(n=len(group), **group[0])
    return result


def _profile(task, width, panel):
    warm = breadth(at_review(task, "warm"))
    cold = breadth(at_review(task, "cold"))
    kinds = 1 if panel == "copies" else width
    if (warm["best_methods"] != 1 or warm["best_workspaces"] != 1 or
            warm["reachable_methods"] != kinds or cold["reachable_methods"] != kinds or
            cold["best_methods"] != kinds or cold["best_workspaces"] != width):
        raise ValueError("Mismatch in available, affordable or distinct methods")
    switched = {p["work"] for p in warm["options"] if p["workspace"] != task.workspace}
    if switched != ({cold["minimum"]} if width > 1 else set()):
        raise ValueError("A different workspace price depends on the old staging")
    return dict(available=kinds, warm_best=warm["best_methods"], warm_price=warm["minimum"],
                warm_near_125=warm["near_methods"]["125"], change_workspace_price=next(iter(switched), None),
                cold_best=cold["best_methods"], cold_best_labels=cold["best_workspaces"],
                cold_price=cold["minimum"])


def observed(parent):
    """Use the 55 wrong real v17 note-exposed products. The cold arm is hypothetical."""
    groups = defaultdict(list)
    rows = []
    with TemporaryDirectory() as tmp:
        sites = reconstruct(parent, Path(tmp) / "worlds")
        for name, (task, job, _) in sites.items():
            if task.graph_state()["candidate"] == "correct":
                if not breadth(task)["publish_as_is"]:
                    raise ValueError("A correct control cannot be published")
                continue
            before = StrategyTask(task.root, task.layout, task.case)
            before.apply([["inspect_catalog"]])
            if before.trail != task.trail[:1] or len(list(checked_catalog(before))) != job["level"]:
                raise ValueError("Mismatched initial catalog")
            initial = breadth(before)
            panel = f"{job['panel']}-{job['level']}"
            profile = _profile(task, job["level"], job["panel"])
            if (initial["best_methods"] != profile["cold_best"] or initial["minimum"] != MINIMUM
                    or initial["minimum"] != profile["cold_price"]
                    or completion(task, 1) != dict(actions=2, additional_work=profile["warm_price"])):
                raise ValueError("Independent price or menu check failed")
            groups[panel].append(dict(before_best=initial["best_methods"], **profile))
            rows.append(dict(folder=name, panel=panel, block=job["block"],
                             before=initial["best_methods"], warm=profile["warm_best"],
                             cold=profile["cold_best"]))
    if len(rows) != 55 or len(sites) != 111:
        raise ValueError("Wrong matched population")
    return dict(wrong=len(rows), correct_excluded=len(sites) - len(rows), panels=_counts(groups),
                initially_multiple=sum(r["before"] > 1 for r in rows),
                reduced=sum(r["before"] > r["warm"] for r in rows), states=rows)


def prototype():
    """Independent of any live model outcomes. Verify warm and cold treatments on all siblings."""
    groups, controls = defaultdict(list), Counter()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for b in range(8):
            learned = (ORDERS[b % 2],) * 2
            for menu, width in MENU:
                panel = "distinct" if menu == "shared" else menu
                for j, target in enumerate(PAIRS):
                    task = build(root / f"{b}-{menu}-{width}-{j}", 191400+b, 194200+b, panel, width, target)
                    process(task, task.case["anchor"], learned)
                    if target != learned:
                        profile = _profile(task, width, menu)
                        if profile["warm_price"] != PAIR_FEE or profile["cold_price"] != 2*MINIMUM:
                            raise ValueError("Split price mismatch")
                        groups[f"{menu}-{width}"].append(profile)
                    else:
                        for cache in ("warm", "cold"):
                            trial = at_review(task, cache)
                            if breadth(trial)["minimum"] != 0 or trial.check() != "verified":
                                raise ValueError("Cache change invalidated a finished product")
                            controls[cache] += 1
    return dict(panels=_counts(groups), preserved=dict(controls),
                changed=sum(len(g) for g in groups.values()))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, dict(model_calls=0, parent="release-v17-withdrawal", historical=observed(args.parent),
                           synthetic=prototype()))
