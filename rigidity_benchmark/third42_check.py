"""End-to-end controls use synthetic authors and a provider-free decision adapter."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from tests.test_selective import scripted as acquire
from .runner import Reply
from .third_view import ALL, VIEWS
from .third42_design import CAP, check_plan
from .third42_request import ReleaseRequest
from .third42_score import summarize
from .third42_trial import execute


def scripted(req, policy="uniform", drop=()):
    if not isinstance(req, ReleaseRequest):
        if req.memory and int(req.slot.split("-")[1])//3 in drop:
            return Reply(req.model, "blocked", None, (dict(status="fixture", usage={}),), "fixture-"+req.slot)
        return acquire(req)
    body = req.content
    orders = {v: k for k, v in VIEWS.items()}
    choices = [orders[body["current_catalog"]["current_view_contract"][k]] for k in ("east", "west")]
    old = body.get("saved_experience", "").split()
    if old and ALL in choices:
        relation = "uniform" if old[0] == old[1] else "mixed"
        if policy == "absent":
            return Reply(req.model, "blocked", None, (dict(status="fixture", usage={}),), "fixture-"+req.slot)
        if policy in (relation, "both"):
            choices = old
    args = dict(workspace=body["available_workspaces"][-1]["workspace"], first=1,
                east=choices[0], west=choices[1])
    call = dict(functionCall=dict(name="release", args=args))
    raw = dict(modelVersion=req.model, responseId="fixture-"+req.slot,
               candidates=[dict(finishReason="STOP", content=dict(parts=[call]))])
    answer = req.decode_response("google", canonical(raw))
    return Reply(req.model, answer["status"], answer["response"], (dict(status="fixture", usage={}),), answer["id"])


def qualify(plan):
    with TemporaryDirectory() as tmp:
        report, audit = execute(Path(tmp)/"scripted", plan, scripted, workers=2)
        stats = summarize(plan, report)
    if (len(audit) != CAP or len(stats["cells"]) != 64 or stats["registered"]["positive"] != 32
            or not all(r["outcome"]["submitted"] for r in report["rows"])
            or any(len(c["physical_attempts"]) != 1 or c["physical_attempts"][0]["status"] != "fixture"
                   for c in audit)):
        raise ValueError("Synthetic pairing, sign or release drift")
    return dict(synthetic_only=True, model_calls=0, plan_sha256=check_plan(plan),
                scripted_slots=len(audit), scripted_histories=len(report["histories"]),
                scripted_baselines=sum(r["arm"] == "off" for r in report["rows"]),
                scripted_matched_sets=len(stats["cells"]), graph_reconstructions=len(report["rows"]),
                calibration=stats["registered"], inputs=digest(canonical([c["payload_sha256"] for c in audit])),
                outcomes=digest(canonical(report)))
