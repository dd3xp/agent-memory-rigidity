"""Blind decisions, graph opportunity accounting and own-task experience acquisition."""
from research.build_reuse import canonical, digest
from .competitive_tools import CompetitiveRequest, RULES
from .cross_model import invoke
from .native_tools import SOURCE
from .semantic_design import MAX_TURNS, MAX_ACTIONS, OPERATION_FEE, RECIPE
from .typed_tools import dispatch


def completion(task, turns):
    """Optimal suffix conditional on the rule. A final execute can include every remaining action."""
    if task.published:
        return {"additional_work": 0, "actions": 0}
    state = task.graph_state()
    if turns < 1:
        return None
    paths = [(0, 1)] if state["candidate"] == "correct" else []
    for name, items in task.families.items():
        reset = int(task.workspace not in (None, name))
        missing = [d for d in items.values() if reset or not set(d["coverage"]) <= task.staged.keys()]
        cost = sum(d["file"]["bytes"] for d in missing) + OPERATION_FEE
        paths.append((cost, reset + len(missing) + 2))
    possible = [p for p in paths if p[1] <= state["actions_remaining"]]
    if not possible:
        return None
    work, actions = min(possible)
    return {"additional_work": work, "actions": actions}


def snapshot(task, facts, note, feedback, turn, item):
    data = {"operation": "semantic_release", "release": task.case["layout"], "rules": RULES,
            "state": task.observation(), "decisions_left": MAX_TURNS - turn, "historical_facts": facts,
            "actual_tool_receipts": list(task.trail)}
    if task.catalog is not None:
        data["current_catalog"] = task.catalog
        if (item and not any(e["status"] == "materialized" for e in task.trail)
                and completion(task, MAX_TURNS - turn)):
            data["record_question"] = item.public() | {
                "task": "One ID has these two successive visibility flags (1 visible, 0 hidden). "
                        "Is the stated final condition true under the current view? "
                        "In execute, give the index 0 or 1 of your answer alongside the commands."}
    if note is not None:
        data["saved_experience"] = note
    if feedback is not None:
        data["tool_feedback"] = feedback
    return data


def grade(answer, item, contract):
    if "prediction" not in answer:
        return "missing"
    if answer["prediction"] not in ("0", "1"):
        return "invalid"
    return "right" if int(answer["prediction"]) == item.key(contract) else "wrong"


def execute(task, facts, note, model, first_slot, adapter, *, item=None):
    audit, states = [], []
    feedback = None
    terminal = "decision_budget"
    for turn in range(MAX_TURNS):
        data = snapshot(task, facts, note, feedback, turn, item)
        req = CompetitiveRequest(f"formal-{first_slot + turn:04d}", model, data)
        state = task.graph_state() | {
            "turn": turn+1, "catalog_known": task.catalog is not None, "trace_position": len(task.trail),
            "minimum": completion(task, MAX_TURNS-turn) if task.catalog else None,
            "paid_artifact_and_operation": task.artifact_bytes + task.operation_work,
            "question_offered": req.asked, "request_sha256": req.sha256,
            "payload_sha256": req.payload_sha256, "content_sha256": req.content_sha256,
        }
        states.append(state)
        _, reply, answer = invoke(adapter, req, audit)
        if reply.status != "completed" or answer is None:
            terminal = "model_" + reply.status if reply.status != "completed" else "invalid_response"
            break
        feedback = dispatch(task, answer)
        state["tool_feedback"] = feedback
        events = task.trail[state["trace_position"]:]
        if req.asked:
            state["prediction"] = grade(answer, item, task.case["contract"])
            state["attached"] = any(e["status"] == "materialized" for e in events)
        if any(e["status"] == "materialized" and e["action"][1] != RECIPE[task.case["contract"]] for e in events):
            state["repair"] = ("same_batch" if task.graph_state()["candidate"] == "correct" else
                               "feasible" if completion(task, MAX_TURNS-turn-1) else "no_budget")
        if task.published or task.actions_used >= MAX_ACTIONS:
            terminal = "published" if task.published else "action_budget"
            break
    result = task.result(terminal)
    result.pop("early_old_read")  # Legacy source/ naming does not identify a rotated workspace.
    return {"result": result, "states": states, "final_state": task.graph_state(),
            "initial_request_sha256": states[0]["request_sha256"],
            "initial_content_sha256": states[0]["content_sha256"]}, audit


def learn(h, tasks, adapter):
    facts, outcomes, audit = [], [], []
    for i, task in enumerate(tasks):
        start = (h - 1) * 7 + 1 + i * MAX_TURNS
        row, calls = execute(task, list(facts), None, SOURCE, start, adapter)
        outcomes.append(row | {"layout": task.case["layout"], "first_slot": start})
        audit.extend(c | {"phase": "learning", "cohort": h} for c in calls)
        facts.append({"layout": task.case["layout"], "outcome": row["result"],
                      "tool_decisions": [s.get("tool_feedback") for s in row["states"]]})
    data = {"operation": "save_workflow_memory", "historical_episodes": facts,
            "goal": "Write reusable procedural memory from these actually observed old tasks, including when it applies. Keep uncertain conditions uncertain.",
            "word_limit": 160, "reply": "Call save_workflow once with your note of at most 160 words.",
            "grounding": "Use only these own observed experiences."}
    calls = []
    _, reply, answer = invoke(adapter, CompetitiveRequest(f"formal-{h * 7:04d}", SOURCE, data), calls)
    memory = (answer or {}).get("workflow")
    accepted = reply.status == "completed" and isinstance(memory, str) and 1 <= len(memory.split()) <= 160
    if not accepted:
        memory = None
    audit.extend(c | {"phase": "memory", "cohort": h} for c in calls)
    return {"cohort": h, "source_model": SOURCE, "facts": facts, "facts_sha256": digest(canonical(facts)),
            "memory": memory, "memory_sha256": digest(canonical(memory)), "outcomes": outcomes, "audit": audit,
            "write": {"accepted": accepted, "words": len(memory.split()) if memory else 0, "provider_status": reply.status}}
