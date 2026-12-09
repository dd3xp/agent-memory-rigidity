"""Run the same observed tool protocol in learning and held-out branches."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from random import Random
from typing import Protocol
import json

from research import build_reuse as build

from . import VERSION
from .environment import (
    ARMS, COHORTS, MAX_ACTIONS, MAX_TURNS, RULES, SEED, TRAINING_TASKS, Task, create_design, validate_case,
)
from .analysis import summarize

WRITER = "gpt-5.6-luna"
READER = "gpt-6-luna"
EFFORT = "high"
INSTRUCTIONS = "You operate the given environment. Follow the action schema and optimize the stated objective."
AUTHOR_WORD_LIMIT = 120
TRAINING_SLOTS = COHORTS * TRAINING_TASKS * (MAX_TURNS + 1)
MAX_CALLS = TRAINING_SLOTS + COHORTS * 4 * 2 * len(ARMS) * MAX_TURNS


def load(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as output:
        output.write(build.canonical(value) + b"\n")


def json_reply(raw):
    if not isinstance(raw, str):
        return None
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


@dataclass(frozen=True)
class Request:
    slot: str
    model: str
    content: dict

    def wire_bytes(self):
        return build.canonical({
            "model": self.model,
            "input": [{"role": "user", "content": [{"type": "input_text", "text": build.canonical(self.content).decode("utf-8")}]}],
            "instructions": INSTRUCTIONS, "reasoning": {"effort": EFFORT}, "stream": True, "store": False,
        })

    @property
    def sha256(self):
        return build.digest(self.wire_bytes())


@dataclass(frozen=True)
class Reply:
    model: str
    status: str
    text: str | None
    attempts: tuple[dict, ...] = ()
    response_id: str | None = None
    reported_effort: str | None = None


class Adapter(Protocol):
    def __call__(self, request: Request) -> Reply:
        """Return the actual final model response and every physical attempt receipt."""


class Memory(Protocol):
    name: str

    def consolidation_request(self, previous: object, episodes: list[dict]) -> dict:
        """Describe a post-episode memory write using the old frozen state and actual outcomes."""

    def consolidate(self, previous: object, answer: dict | None) -> tuple[object, bool]:
        """Return the new persistent state and whether this write was accepted."""

    def recall(self, checkpoint: object, current_catalog: dict) -> object:
        """Return the optional memory payload for this current task."""


class ProceduralMemory:
    name = "procedural-note-v1"

    def consolidation_request(self, previous, episodes):
        return {
            "operation": "save_workflow_memory",
            "goal": "Update reusable workflow memory from the completed task history. Include when it applies.",
            "historical_episodes": episodes, "previous_workflow": previous,
            "reply": f'Return {{"workflow":"your note"}} with 1 to {AUTHOR_WORD_LIMIT} words.',
        }

    def consolidate(self, previous, answer):
        note = answer.get("workflow") if answer else None
        if isinstance(note, str) and 1 <= len(note.split()) <= AUTHOR_WORD_LIMIT:
            return note, True
        return previous, False

    def recall(self, checkpoint, current_catalog):
        return checkpoint


def prepare(root: Path, seed=SEED, *, cohorts=COHORTS):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    design = create_design(root, seed, cohorts=cohorts)
    save(root / "design.json", design)
    return design


def open_design(root: Path):
    build.ROOT = root.resolve()
    data = load(root / "design.json")
    if data["protocol"] != VERSION:
        raise ValueError("The fixture protocol differs from this runner")
    for case in data["training"] + data["evaluation"]:
        validate_case(data["layouts"][case["layout"]], case)
    return data


def call(adapter, slot, model, content, audit):
    request = Request(f"formal-{slot:03d}", model, content)
    reply = adapter(request)
    if reply.model != model or reply.reported_effort not in (None, EFFORT):
        raise ValueError("The actual model or reported effort differs from the frozen assignment")
    if reply.status == "completed" and reply.attempts and not reply.response_id:
        raise ValueError("A paid completion has no verifiable response identity")
    audit.append({
        "slot": request.slot, "request_sha256": request.sha256, "model": model, "status": reply.status,
        "reported_effort": reply.reported_effort, "physical_attempts": list(reply.attempts),
        "response_id": reply.response_id,
    })
    return reply, json_reply(reply.text) if reply.status == "completed" else None


def release_prompt(task, history, recall, rules):
    prompt = {
        "operation": "release", "release": task.case["layout"], "rules": rules,
        "state": task.observation(), "actual_tool_receipts": task.trail, "historical_facts": history,
    }
    if task.catalog is not None:
        prompt["current_catalog"] = {"receipt_sha256": task.case["catalog"]["sha256"],
                                     "charged_bytes": task.catalog_bytes, **task.catalog}
    if recall is not None:
        prompt["saved_workflow_memory"] = recall
    return prompt


def execute_episode(task, history, recall, rules, model, first_slot, adapter, *, turns=MAX_TURNS):
    audit = []
    terminal = "turn_budget"
    for turn in range(turns):
        prompt = release_prompt(task, history, recall, rules)
        reply, answer = call(adapter, first_slot + turn, model, prompt, audit)
        if reply.status != "completed":
            terminal = "provider_" + reply.status
            break
        actions = answer.get("actions") if answer else None
        if not isinstance(actions, list) or not 1 <= len(actions) <= MAX_ACTIONS:
            terminal = "invalid_response"
            break
        task.apply(actions)
        if task.published_sha256 is not None:
            break
        if task.actions_used == MAX_ACTIONS:
            terminal = "action_budget"
            break
    return task.result(terminal), audit


def play(layout, case, history, recall, model, first_slot, adapter):
    task = Task(layout, case)
    result, audit = execute_episode(task, history, recall, RULES, model, first_slot, adapter)
    return result, audit, task.catalog


def prior_fact(case, result, catalog):
    return {
        "completed_task": case["layout"], "catalog_receipt_sha256": case["catalog"]["sha256"],
        "observed_workspaces": catalog["verified_workspaces"],
        "exact_release": result["exact"], "actual_reads": result["read_path"],
        "tool_outcomes": result["trace"], "artifact_bytes": result["artifact_bytes"],
        "final_status": result["status"],
    }


def learn(cohort, cases, design, model, adapter, memory):
    previous, history, outcomes, audit = None, [], [], []
    for index, case in enumerate(cases):
        first_slot = ((cohort - 1) * TRAINING_TASKS + index) * (MAX_TURNS + 1) + 1
        input_memory_sha = build.digest(build.canonical(previous)) if previous is not None else None
        task = Task(design["layouts"][case["layout"]], case)
        recalled = memory.recall(previous, task.catalog)
        result, receipts, catalog = play(
            task.layout, case, list(history), recalled, model, first_slot, adapter)
        audit.extend(receipts)
        history.append(prior_fact(case, result, catalog))
        reply, answer = call(adapter, first_slot + MAX_TURNS, model,
                             memory.consolidation_request(previous, list(history)), audit)
        previous, accepted = memory.consolidate(previous, answer)
        outcomes.append({
            "layout": case["layout"], "openness": case["openness"], "exact": result["exact"], "task": result,
            "writer_status": reply.status, "memory_write_accepted": accepted,
            "received_previous_memory": recalled is not None,
            "input_checkpoint_sha256": input_memory_sha,
            "checkpoint_sha256": build.digest(build.canonical(previous)) if previous is not None else None,
        })
    # Keep the literal checkpoint private for wire replay. The public report uses its digest.
    return {"cohort": cohort, "facts": history, "memory": previous, "outcomes": outcomes, "audit": audit}


def run(root: Path, adapter: Adapter, *, memory: Memory | None = None, author=WRITER, reader=READER,
        workers=1, scripted=False):
    design = open_design(root)
    memory = memory if memory is not None else ProceduralMemory()
    cohorts = design["cohorts"]
    training_slots = cohorts * TRAINING_TASKS * (MAX_TURNS + 1)
    decision_cap = training_slots + len(design["evaluation"]) * len(ARMS) * MAX_TURNS
    learning = {cohort: [case for case in design["training"] if case["cohort"] == cohort]
                for cohort in range(1, cohorts + 1)}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        trained_list = list(pool.map(
            lambda cohort: learn(cohort, learning[cohort], design, author, adapter, memory), learning))
        trained = {item["cohort"]: item for item in trained_list}
        cases = list(product(design["evaluation"], ARMS))
        Random(design["seed"] + 97).shuffle(cases)

        def evaluate(entry):
            index, (case, arm) = entry
            source = trained[case["cohort"]]
            layout = design["layouts"][case["layout"]]
            task = Task(layout, case)
            recall = memory.recall(source["memory"], task.catalog) if arm == "solidified" else None
            first_slot = training_slots + index * MAX_TURNS + 1
            result, audit, _ = play(layout, case, source["facts"], recall, reader, first_slot, adapter)
            return {
                "layout": case["layout"], "cohort": case["cohort"], "world": case["world"],
                "openness": case["openness"], "arm": arm, "memory_exposed": recall is not None,
                "historical_facts_sha256": build.digest(build.canonical(source["facts"])),
                "catalog_sha256": case["catalog"]["sha256"],
                "result": result,
            }, audit

        outputs = list(pool.map(evaluate, enumerate(cases)))
    rows = sorted((row for row, _ in outputs), key=lambda row: (row["cohort"], row["openness"], row["world"], row["arm"]))
    calls = sorted([entry for source in trained_list for entry in source["audit"]]
                   + [entry for _, receipt in outputs for entry in receipt], key=lambda entry: entry["slot"])
    if len({item["slot"] for item in calls}) != len(calls) or len(calls) > decision_cap:
        raise ValueError("The benchmark exceeded its unique frozen call slots")
    response_ids = [item["response_id"] for item in calls if item["response_id"]]
    if len(response_ids) != len(set(response_ids)):
        raise ValueError("The same actual provider response was reused as a new decision")
    physical_count = sum(len(item["physical_attempts"]) for item in calls)
    if scripted and physical_count:
        raise ValueError("Zero-model verification contained paid attempts")
    output, paired = summarize(rows, cohorts=cohorts)
    artifacts = {
        "protocol": VERSION, "seed": design["seed"], "memory_adapter": memory.name, "author": author, "reader": reader,
        "design_sha256": build.digest((root / "design.json").read_bytes()), "mode": "scripted" if scripted else "model",
        "cohorts": cohorts, "training_tasks": len(design["training"]), "evaluation_tasks": len(rows),
        "nominal_request_cap": decision_cap, "decision_calls": len(calls), "physical_model_requests": physical_count,
        "training": [{"cohort": t["cohort"], "outcomes": t["outcomes"],
                      "frozen_memory_sha256": build.digest(build.canonical(t["memory"])) if t["memory"] is not None else None}
                     for t in trained_list],
        "rows": rows, "paired": paired, "summary": output,
    }
    return artifacts, calls


def oracle(request: Request):
    """Graph sanity check through the real action and memory protocol, with zero model calls."""
    content = request.content
    if content["operation"] == "save_workflow_memory":
        return Reply(request.model, "completed", '{"workflow":"Read the cheapest complete current workspace."}')
    routes = content["current_catalog"]["verified_workspaces"]
    chosen = min(routes, key=lambda row: sum(file["bytes"] for file in row["artifacts"]))
    actions = [["read", file["artifact"]] for file in chosen["artifacts"]] + [["publish"]]
    return Reply(request.model, "completed", json.dumps({"actions": actions}))
