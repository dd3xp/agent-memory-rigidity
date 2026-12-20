"""Offline controls for all menus, independent graph replay and known recovery signs."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .bank35_design import CAP, STUDY, VIEWS, check_plan
from .bank35_score import endpoints, summarize
from .bank35_trial import execute
from .bank_exposure import HIDDEN, scenario
from .common34_design import lessons
from .diversity_check import check_world, scripted
from .diversity_learning import learn
from .diversity_state import environment, sites
from .rebuild_state import EmptyGraph, products, redact
from .semantic_design import RECIPE
from .split_control import edit_mask
from .split_release import PAIRS, build


def graph_check(plan, root):
    check_plan(plan)
    counts, scenes = Counter(), []
    for group in plan["schedule"]:
        name, seed = group["name"], group["menu_seed"]
        mirror, refs = {}, {}
        for item in group["sequence"][::12]:
            idx, w, r = item["target"], item["width"], item["rotation"]
            target, old = PAIRS[idx], PAIRS[item["reference"]]
            here = root/name/str(idx)
            if idx not in refs:
                refs[idx] = build(here/"ref", group["heldout"], seed, "distinct", 4, target)
            task = environment(here/str(w), refs[idx], target, seed, w, r)
            hashes = products(task, old)
            files = {k: v["file"]["sha256"] for family in task.families.values() for k, v in family.items()}
            absolute = [next(h for h, tag in hashes.items() if tag == edit_mask(old, pair)) for pair in PAIRS]
            stamp = digest(canonical([files, absolute]))
            if mirror.setdefault(w, stamp) != stamp or absolute[idx] != task.case["target_sha256"]:
                raise ValueError("Reversing the target must preserve the underlying files and products")
            counts.update(check_world(task, sites(seed, w, r), old, item["goal"], hashes))
            scenes.append(dict(matched_order=idx, reference_order=item["reference"], width=w, scene_sha256=stamp))
    if (len(scenes) != 16 or len(set(s["scene_sha256"] for s in scenes)) != 8
            or counts["routes"] != 2048):
        raise ValueError("Incomplete physical qualification")
    return dict(counts), scenes


def calibration(req):
    """Copy the synthetic author unless the full historical operands are visible."""
    from tests.test_selective import synthetic

    c = req.content
    records = c["historical_facts"]
    if not records or HIDDEN.encode() in canonical(records):
        return scripted(req)
    site = c["available_workspaces"][-1]
    rules = c["current_catalog"]["current_view_contract"]
    orders = [RECIPE[rules[s]] for s in ("east", "west")]
    steps = ["read " + key for key in site["artifacts"]]
    return synthetic(req, steps + [site["kind"] + " " + "|".join(orders), "publish"])


def fixtures(root):
    return [learn(root/str(h.owner), h, scripted)[0] for h in lessons()]


def graph_replay(plan, rows):
    for row in rows:
        group = plan["schedule"][row["scene"]//4]
        menu = sites(group["menu_seed"], row["width"], row["rotation"])
        graph = EmptyGraph(menu, PAIRS[row["reference"]], row["goal"])
        if graph.evaluate("execute", redact(row["commands"])) != row["outcome"]:
            raise ValueError("Independent graph mismatch")
        graph.distance.cache_clear()
    return len(rows)


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls, scenes = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, calibration,
                                histories=fixtures(root/"learning"), workers=4)
        stats = summarize(plan, report)
        n = graph_replay(plan, report["rows"])
        if (len(calls) != CAP or n != CAP or len(stats["scenes"]) != 16
                or stats["registered"] != endpoints(scenario("only_full_helps"))
                or not all(s["arms"][a]["full"]["delivered"] for s in stats["scenes"] for a in VIEWS)
                or any(c["physical_attempts"][0]["status"] != "fixture" for c in calls)):
            raise ValueError("Unreliable recovery control")
        return dict(study=STUDY, plan_sha256=check_plan(plan), synthetic_only=True, model_calls=0,
                    physical_controls=controls, identities=scenes, graph_reconstructions=n,
                    calibration=stats["registered"], synthetic_outcomes_sha256=digest(canonical(report["rows"])),
                    synthetic_inputs_sha256=digest(canonical([c["payload_sha256"] for c in calls])))
