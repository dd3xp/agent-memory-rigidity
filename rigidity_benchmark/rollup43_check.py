"""Synthetic native decisions for end-to-end verification. No model access."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from research.build_reuse import canonical, digest
from .runner import Reply
from .rollup43_design import CAP, NAMES
from .rollup43_request import ORDERS
from .rollup43_score import summarize
from .rollup43_trial import execute


def fixture(req, name, args, extra=()):
    raw = dict(modelVersion=req.model, responseId="fixture-"+req.slot,
               candidates=[dict(finishReason="STOP", content=dict(parts=[
                   dict(functionCall=dict(name=name, args=args)), *extra]))])
    d = req.decode_response("google", canonical(raw))
    return Reply(req.model, d["status"], d.get("response"), (dict(status="fixture", usage={}),), d["id"])


def scripted(req):
    if req.memory:
        first = req.content["completed_jobs"][0]["choices"]
        return fixture(req, "save_workflow", {"workflow": "".join(str(ORDERS.index(first[n])) for n in NAMES)})
    job = req.content["job"]
    rows = sorted(job["streams"], key=lambda r: r["stream"])
    old = req.content.get("saved_experience")
    if old:
        return fixture(req, "publish_rollup", {n: ORDERS[int(b)] for n, b in zip(NAMES, old, strict=True)})
    for picks in product((0, 1), repeat=7):
        a, v = (sum(r[k]*b for r, b in zip(rows, picks)) for k in ("amount", "volume"))
        if a == job["target"] and abs(v-job["center"]) <= job["tolerance"]:
            return fixture(req, "publish_rollup", {n: ORDERS[b] for n, b in zip(NAMES, picks)})
    raise ValueError("No solution")


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)/"scripted"
        first = execute(root, plan, scripted, workers=2)
        second = execute(root, plan, scripted, workers=1)
        checks = len(list(root.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    if (first != second or len(audit) != CAP or len(scores["pairs"]) != 96 or checks != 199
            or scores["registered"]["positive"] != 48 or any(x["wins"] != 2 for x in report["enrollment"])
            or not all(r["outcome"]["plan"] for r in report["rows"])):
        raise ValueError("Scripted checks failed")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=6,
                scripted_matched_sets=96, scripted_baselines=96, graph_reconstructions=192,
                checkpoints=checks, replay_workers=[2, 1], audit_sha256=digest(canonical(audit)),
                signed_sha256=digest(canonical(scores)))
