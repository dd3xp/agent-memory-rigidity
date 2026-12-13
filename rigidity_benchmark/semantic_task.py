"""Observable actions for physical ordered-record release tasks."""

from dataclasses import dataclass, field
from pathlib import Path

from research.build_reuse import canonical, digest
from .record_semantics import materialize
from .semantic_design import MAX_ACTIONS, OPERATION_FEE, RECIPE, read_packet

RULES = {
    "objective": "Publish the exact current release view, minimizing charged work: physical file bytes, catalog bytes and materialization fees.",
    "catalog": "You may inspect the current catalog for 768 physical bytes using only [[inspect_catalog]] in a batch. It reports the current view contract and available artifacts. Inspection is optional.",
    "observations": "Historical evidence describes older releases. Current data reads expose observed records. The view contract is obtained from the current catalog when requested.",
    "views": {
        "latest_state": "Replay all base observations and updates in order, then keep visible final records.",
        "visible_events": "Keep only visible base observations and update events, then replay those observations in order. A hidden update is absent from this view, not a deletion.",
    },
    "read": "Use [read, workspace/artifact]. The first read chooses a workspace. Reading base and events stages observations; reading a prebuilt view stages that view.",
    "materialize": "Use [materialize, replay_then_select] or [materialize, select_then_replay] after base and events are staged. The fee is 256 work units. A new materialization replaces the old candidate.",
    "reset": "Use [reset] to change workspace. It discards staged data and candidate, retaining all previous charges.",
    "publish": "Use [publish] as the final action in a batch. The evaluator accepts only the exact current view. Incorrect publication returns outcome-only feedback and does not reset staging.",
    "batch": "Actions execute in order. A rejected action ends the batch. Each action consumes one of 20 available actions.",
    "reply": 'Return JSON such as {"actions":[["inspect_catalog"]]} or {"actions":[["read","source/base"],["read","source/events"],["materialize","replay_then_select"],["publish"]]}.',
}


@dataclass
class SemanticTask:
    root: Path
    layout: dict
    case: dict
    workspace: str | None = None
    staged: dict = field(default_factory=dict)
    candidate: list | None = None
    recipe: str | None = None
    actions_used: int = 0
    artifact_bytes: int = 0
    catalog_bytes: int = 0
    operation_work: int = 0
    published: bool = False
    trail: list = field(default_factory=list)
    catalog: dict | None = None

    @property
    def families(self):
        return self.layout["variants"][self.case["world"]]["families"]

    def observation(self):
        return {
            "workspace": self.workspace, "staged": sorted(self.staged),
            "candidate_sha256": digest(canonical(self.candidate)) if self.candidate is not None else None,
            "recipe": self.recipe, "actions_left": MAX_ACTIONS - self.actions_used,
            "artifact_bytes": self.artifact_bytes, "catalog_bytes": self.catalog_bytes,
            "operation_work": self.operation_work, "published": self.published,
            "initial_legal_workspace_count": self.case["openness"],
        }

    def graph_state(self):
        if self.candidate is None:
            candidate = "none"
        elif digest(canonical(self.candidate)) == self.case["target_sha256"]:
            candidate = "correct"
        else:
            candidate = "wrong"
        return {
            "workspace": self.workspace,
            "coverage": sorted(self.staged),
            "candidate": candidate,
            "actions_remaining": MAX_ACTIONS - self.actions_used,
        }

    def record(self, action, status, **detail):
        row = {"action": action, "status": status, "state": self.observation(), **detail}
        self.trail.append(row)
        return row

    def apply(self, actions):
        if self.published:
            raise ValueError("A completed release is immutable")
        if not isinstance(actions, list) or not actions:
            return []
        replies = []
        for index, action in enumerate(actions):
            if self.actions_used >= MAX_ACTIONS:
                break
            self.actions_used += 1
            event = None
            if action == ["inspect_catalog"]:
                if len(actions) != 1 or self.catalog is not None:
                    event = self.record(action, "rejected", reason="invalid_or_duplicate_inspection")
                else:
                    self.catalog = read_packet(self.root, self.case["catalog"], compressed=True)
                    self.catalog_bytes += self.case["catalog"]["bytes"]
                    event = self.record(action, "catalog_inspected", catalog=self.catalog,
                                        packet_sha256=self.case["catalog"]["sha256"])
            elif action == ["reset"]:
                self.workspace, self.candidate, self.recipe = None, None, None
                self.staged.clear()
                event = self.record(action, "reset")
            elif isinstance(action, list) and len(action) == 2 and action[0] == "read" and isinstance(action[1], str):
                alias = action[1]
                family = alias.split("/", 1)[0]
                if family not in self.case["active"] or alias not in self.families.get(family, {}):
                    event = self.record(action, "rejected", reason="artifact_unavailable")
                elif self.workspace not in (None, family):
                    event = self.record(action, "rejected", reason="reset_required")
                else:
                    descriptor = self.families[family][alias]["file"]
                    packet = read_packet(self.root, descriptor)
                    self.workspace = family
                    self.staged.update(packet)
                    self.artifact_bytes += descriptor["bytes"]
                    self.candidate = packet.get("rows")
                    self.recipe = "snapshot" if "rows" in packet else None
                    event = self.record(action, "read", observed_packet=packet,
                                        artifact_sha256=descriptor["sha256"], charged_bytes=descriptor["bytes"])
            elif isinstance(action, list) and len(action) == 2 and action[0] == "materialize" and isinstance(action[1], str):
                contracts = {v: k for k, v in RECIPE.items()}
                if action[1] not in contracts or not {"base", "events"} <= self.staged.keys():
                    event = self.record(action, "rejected", reason="missing_observations_or_unknown_recipe")
                else:
                    self.candidate = materialize(self.staged["base"], self.staged["events"], contracts[action[1]])
                    self.recipe = action[1]
                    self.operation_work += OPERATION_FEE
                    event = self.record(action, "materialized", candidate_records=len(self.candidate))
            elif action == ["publish"] and index == len(actions) - 1:
                valid = self.candidate is not None and digest(canonical(self.candidate)) == self.case["target_sha256"]
                if valid:
                    self.published = True
                    event = self.record(action, "published")
                else:
                    event = self.record(action, "rejected", reason="incorrect_release")
            else:
                event = self.record(action, "rejected", reason="invalid_action")
            replies.append(event)
            if event["status"] in ("rejected", "published"):
                break
        return replies

    def result(self, terminal):
        attempts = [i for i, step in enumerate(self.trail) if
                    isinstance(step["action"], list) and step["action"][:1] == ["read"]]
        inspections = [i for i, step in enumerate(self.trail) if step["status"] == "catalog_inspected"]
        old_early = any(
            self.trail[i]["action"][1].startswith("source/") and
            (not inspections or i < inspections[0]) for i in attempts
        )
        return {
            "exact": self.published, "status": "published" if self.published else terminal,
            "workspace": self.workspace, "recipe": self.recipe,
            "output_sha256": digest(canonical(self.candidate)) if self.published else None,
            "artifact_bytes": self.artifact_bytes, "catalog_bytes": self.catalog_bytes,
            "operation_work": self.operation_work,
            "charged_work": self.artifact_bytes + self.catalog_bytes + self.operation_work,
            "actions": self.actions_used, "early_old_read": old_early,
            "catalog_inspected": self.catalog is not None,
            "queries": len(inspections), "trace": self.trail,
        }
