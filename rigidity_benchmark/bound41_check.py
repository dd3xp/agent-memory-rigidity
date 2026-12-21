"""Offline controls for all menus, independent graph replay and paired submission controls."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .bound41_design import CAP, STUDY, ARMS, check_plan
from .bound41_score import summarize
from .bound41_trial import execute
from .symmetric40_design import lessons
from .diversity_check import check_world
from tests.test_selective import scripted as scripted_full
from .diversity_learning import learn
from .diversity_state import environment, sites
from .rebuild_state import EmptyGraph, products, redact
from .split_control import edit_mask
from .split_release import PAIRS, build
from .split_learning import _inputs


def scripted(req):
    """Positive control using only the visible synthetic note or the current rule."""
    from .runner import Reply
    from .semantic_design import RECIPE
    c = req.content
    order = c.get("saved_experience", "").split()
    if not order:
        order = [RECIPE[c["current_catalog"]["current_view_contract"][s]] for s in ("east", "west")]
    args = dict(workspace=c["available_workspaces"][-1]["workspace"], first=1, east=order[0], west=order[1])
    call = dict(functionCall=dict(name="release", args=args))
    raw = dict(modelVersion=req.model, responseId="fixture-"+req.slot,
               candidates=[dict(finishReason="STOP", content=dict(parts=[call]))])
    answer = req.decode_response("google", canonical(raw))
    return Reply(req.model, answer["status"], answer["response"], (dict(status="fixture", usage={}),), answer["id"])


def graph_check(plan, root):
    check_plan(plan)
    counts, scenes, panel_stamps = Counter(), [], set()
    for group in plan["schedule"]:
        name, seed = group["name"], group["menu_seed"]
        mirror, refs = {}, {}
        for item in group["sequence"][::4]:
            idx, w, r = item["target"], item["width"], item["rotation"]
            target, old = PAIRS[idx], PAIRS[item["reference"]]
            here = root/name/str(idx)
            if idx not in refs:
                refs[idx] = build(here/"ref", group["heldout"], seed, "distinct", 4, target)
            task = environment(here/str(w), refs[idx], target, seed, w, r)
            hashes = products(task, old)
            files = {k: v["file"]["sha256"] for family in task.families.values() for k, v in family.items()}
            absolute = [next(h for h, tag in hashes.items() if tag == edit_mask(old, pair)) for pair in PAIRS]
            panel_stamps.add(digest(canonical([_inputs(task), absolute])))
            stamp = digest(canonical([files, absolute]))
            if mirror.setdefault(w, stamp) != stamp or absolute[idx] != task.case["target_sha256"]:
                raise ValueError("Reversing the target must preserve the underlying files and products")
            counts.update(check_world(task, sites(seed, w, r), old, item["goal"], hashes))
            scenes.append(dict(matched_order=idx, reference_order=item["reference"], width=w, scene_sha256=stamp))
    if (len(scenes) != 32 or len(set(s["scene_sha256"] for s in scenes)) != 8
            or len(panel_stamps) != 2 or counts["routes"] != 4096):
        raise ValueError("Incomplete physical qualification")
    return dict(counts), scenes


def fixtures(root):
    return [learn(root/str(h.owner), h, scripted_full)[0] for h in lessons()]


def graph_replay(plan, rows):
    for row in rows:
        group = plan["schedule"][row["scene"]//16]
        menu = sites(group["menu_seed"], row["width"], row["rotation"])
        graph = EmptyGraph(menu, PAIRS[row["reference"]], row["goal"])
        if graph.evaluate(row["outcome"]["terminal"], redact(row["commands"])) != row["outcome"]:
            raise ValueError("Independent graph mismatch")
        graph.distance.cache_clear()
    return len(rows)


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls, scenes = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted,
                                histories=fixtures(root/"learning"), workers=2)
        stats = summarize(plan, report)
        n = graph_replay(plan, report["rows"])
        if (len(calls) != CAP or n != CAP or len(stats["scenes"]) != 32
                or stats["registered"]["net"] != 64 or stats["registered"]["extreme"] != 2
                or not all(s["arms"][a]["delivered"] == (a in ("off", "matched"))
                           for s in stats["scenes"] for a in ARMS)
                or any(c["physical_attempts"][0]["status"] != "fixture" for c in calls)):
            raise ValueError("Unreliable recovery control")
        return dict(study=STUDY, plan_sha256=check_plan(plan), synthetic_only=True, model_calls=0,
                    physical_controls=controls, identities=scenes, graph_reconstructions=n,
                    calibration=stats["registered"], synthetic_outcomes_sha256=digest(canonical(report["rows"])),
                    synthetic_inputs_sha256=digest(canonical([c["payload_sha256"] for c in calls])))
