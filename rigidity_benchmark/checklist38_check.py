"""Graph controls, synthetic Responses and a deterministic full positive control."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .checklist37_check import fixtures, graph_check, graph_replay
from .checklist38_design import ARMS, CAP, STUDY, check_plan, original
from .checklist38_score import summarize
from .checklist38_trial import execute
from .runner import Reply
from .semantic_design import RECIPE


def scripted(req):
    """Synthetic effects known by construction. Never call a provider."""
    c = req.content
    site = c["available_workspaces"][-1]
    steps = ["read " + key for key in site["artifacts"]]
    if c.get("completion_checklist") or "saved_experience" in c:
        rules = c["current_catalog"]["current_view_contract"]
        orders = c.get("saved_experience", "").split() or [RECIPE[rules[s]] for s in ("east", "west")]
        steps += [site["kind"] + " " + "|".join(orders), "publish"]
    args = canonical(dict(actions=steps)).decode("utf8")
    call = dict(type="function_call", status="completed", name="execute", arguments=args)
    event = dict(type="response.completed", response=dict(id="fixture-"+req.slot, model=req.model,
                 status="completed", output=[call], reasoning=dict(effort="high"), usage=dict(output_tokens=42)))
    raw = b"data: " + canonical(event) + b"\n\ndata: [DONE]\n\n"
    decoded = req.decode_response("responses", raw)
    if not decoded["native_tool"]["accepted"]:
        raise ValueError("Positive control failed")
    return Reply(req.model, decoded["status"], decoded["response"], (dict(status="fixture", usage={}),),
                 decoded["id"], decoded["reported_effort"])


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls, scenes = graph_check(original(), root/"controls")
        report, calls = execute(root/"suite", plan, scripted,
                                histories=fixtures(root/"learning"), workers=4)
        stats = summarize(plan, report)
        n = graph_replay(plan, report["rows"])
        if (len(calls) != CAP or n != CAP or len(stats["scenes"]) != 32
                or stats["registered"]["net"] != 32 or stats["registered"]["extreme"] != 2
                or not all(s["arms"][a]["delivered"] == (a == "F1" or (a.startswith("O") and not s["changed"]))
                           for s in stats["scenes"] for a in ARMS)
                or any(c["physical_attempts"][0]["status"] != "fixture" for c in calls)):
            raise ValueError("Unreliable recovery control")
        return dict(study=STUDY, plan_sha256=check_plan(plan), synthetic_only=True, model_calls=0,
                    physical_controls=controls, identities=scenes, graph_reconstructions=n,
                    calibration=stats["registered"], synthetic_outcomes_sha256=digest(canonical(report["rows"])),
                    synthetic_inputs_sha256=digest(canonical([c["payload_sha256"] for c in calls])))
