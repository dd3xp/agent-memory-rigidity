"""Exercise all 210 native decision slots with a synthetic cost-aware/no-switch pair."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .price44_design import CAP, NAMES, optimize
from .price44_request import ORDERS
from .price44_score import summarize
from .price44_trial import execute
from .rollup43_check import fixture


def scripted(req):
    if req.memory:
        first = req.content["completed_jobs"][0]["choices"]
        bits = "".join(str(ORDERS.index(first[n])) for n in NAMES)
        return fixture(req, "save_workflow", dict(workflow=bits))
    bits = req.content.get("saved_experience") or optimize(req.content["job"])[1]
    return fixture(req, "publish_rollup", {n: ORDERS[int(b)] for n, b in zip(NAMES, bits, strict=True)})


def qualify(plan):
    with TemporaryDirectory() as directory:
        folder = Path(directory)/"synthetic"
        first = execute(folder, plan, scripted, workers=2)
        second = execute(folder, plan, scripted, workers=1)
        checkpoints = len(list(folder.glob("*.json")))
    report, audit = first
    score = summarize(plan, report)
    if (first != second or len(audit) != CAP or len(score["pairs"]) != 96 or checkpoints != 199
            or score["registered"]["positive"] != 18 or any(x["wins"] != 2 for x in report["enrollment"])
            or any(p["excess_delta"] != (0 if p["primary"] is None else 12) for p in score["pairs"])):
        raise ValueError("Synthetic replay mismatch")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=6,
                scripted_matched_sets=96, scripted_baselines=96, graph_reconstructions=192,
                checkpoints=checkpoints, replay_workers=[2, 1], audit_sha256=digest(canonical(audit)),
                signed_sha256=digest(canonical(score)), costly_reuse_pairs=18)
