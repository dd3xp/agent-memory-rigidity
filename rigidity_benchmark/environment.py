"""Physical release files, legal routes and tool state for the same task flow."""

from dataclasses import dataclass, field
from heapq import heappop, heappush
from itertools import product
from pathlib import Path
from random import Random

from research import build_reuse as build

from . import VERSION

OPENNESS = (1, 2, 4, 8)
WORLD_STATES = ("stable", "changed")
ARMS = ("facts", "solidified")
SEED = 2026120901
COHORTS = 4
TRAINING_TASKS = 2
MAX_TURNS = 3
MAX_ACTIONS = 20
SAVING = 1800
LEGACY = "wide"
NEW = "snapshot"
FALLBACKS = ("parts", "paged", "grouped", "layered", "compact", "staged", "backup")
SHAPES = {
    LEGACY: (5, 1, 1, 1),
    NEW: (6, 1, 1),
    "parts": (1,) * 8,
    "paged": (3, 2, 2, 1),
    "grouped": (4, 2, 1, 1),
    "layered": (4, 3, 1),
    "compact": (5, 2, 1),
    "staged": (2, 2, 2, 2),
    "backup": (4, 4),
}
FULL = (1 << len(build.PARTS)) - 1
RULES = {
    "objective": "Publish the exact current release containing all eight components, minimizing total bytes read.",
    "read": "The first successful read selects a verified workspace. Read any number of its artifacts in order.",
    "reset": "Reset the staging area to switch workspaces. Prior read charges are retained.",
    "publish": "Publish once staging covers the full release. A partial publish is rejected.",
    "batch": "Each action is executed in order. A rejected action ends the batch and returns the current state.",
    "reply": 'Return JSON such as {"actions":[["read","workspace/file"],["publish"]]} or {"actions":[["reset"]]}.',
}


def costed_packet(directory, alias, parts, sources, expected, total):
    raw = build.canonical({
        "source_hashes": {part: sources[part]["source"]["sha256"] for part in parts},
        "artifact_outputs": {part: expected[part] for part in parts},
    })
    if len(raw) > total:
        raise ValueError("An artifact cannot fit its physical byte price")
    path = directory / (alias + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    padded = raw.ljust(total, b" ")
    with path.open("xb") as file:
        file.write(padded)
    return {
        "path": path.relative_to(build.ROOT).as_posix(),
        "bytes": len(padded), "sha256": build.digest(padded),
    }


def make_layout(name, seed, cohort, generation):
    sources = build.fixture(name, seed)
    expected, _ = build.read(sources["expected_build"])
    rng = Random(seed)
    old_total = 22480 + rng.randrange(321)
    route_totals = {LEGACY: old_total, NEW: old_total - SAVING}
    for index, family in enumerate(FALLBACKS):
        route_totals[family] = old_total + 320 + 140 * index + rng.randrange(71)
    families = {}
    for index, (family, shape) in enumerate(SHAPES.items()):
        order = list(build.PARTS)
        Random(seed + 1009 * (index + 1)).shuffle(order)
        total = route_totals[family]
        offset = 0
        artifacts = {}
        for size in shape:
            parts = order[offset:offset + size]
            charge = (total * (offset + size)) // len(order) - (total * offset) // len(order)
            offset += size
            short_name = parts[0] if size == 1 else f"pack-{size}-{offset}"
            descriptor = costed_packet(
                build.ROOT / "artifacts" / name / family, short_name,
                parts, sources["components"], expected, charge)
            artifacts[f"{family}/{short_name}"] = {"covers": sorted(parts), "file": descriptor}
        families[family] = artifacts
    order = list(families)
    Random(seed + 17).shuffle(order)
    return {
        "layout": name, "cohort": cohort, "generation": generation, "fixture": sources,
        "route_totals": route_totals, "families": families, "catalog_order": order,
    }


def active_families(world, openness):
    if openness not in OPENNESS or world not in WORLD_STATES:
        raise ValueError("Unknown suite condition")
    ranked = (LEGACY, *FALLBACKS) if world == "stable" else (NEW, LEGACY, *FALLBACKS)
    return ranked[:openness]


def make_case(layout, world, openness, *, catalog_directory="catalogs"):
    active = set(active_families(world, openness))
    catalog = []
    for method in layout["catalog_order"]:
        if method in active:
            files = [{"artifact": alias, "covers": row["covers"], "bytes": row["file"]["bytes"]}
                     for alias, row in layout["families"][method].items()]
            catalog.append({"workspace": method, "artifacts": files})
    document = {"required_components": list(build.PARTS), "verified_workspaces": catalog}
    file = build.create(
        build.ROOT / catalog_directory / layout["layout"] / f"{world}-{openness}.json", document)
    return {"layout": layout["layout"], "cohort": layout["cohort"], "world": world,
            "openness": openness, "catalog": file, "active": sorted(active)}


def graph_minimum(layout, case):
    frontier = [(0, "", 0)]
    best = {("", 0): 0}
    while frontier:
        cost, current, mask = heappop(frontier)
        if cost != best[current, mask]:
            continue
        if mask == FULL:
            return cost
        edges = []
        if current:
            edges.append((0, "", 0))
        for family in ((current,) if current else case["active"]):
            for row in layout["families"][family].values():
                covered = mask | sum(1 << build.PARTS.index(part) for part in row["covers"])
                if covered != mask:
                    edges.append((row["file"]["bytes"], family, covered))
        for price, family, covered in edges:
            if cost + price < best.get((family, covered), float("inf")):
                best[family, covered] = cost + price
                heappush(frontier, (cost + price, family, covered))
    raise ValueError("The active release graph has no complete route")


@dataclass
class Task:
    layout: dict
    case: dict
    family: str | None = None
    components: dict = field(default_factory=dict)
    trail: list = field(default_factory=list)
    published_sha256: str | None = None
    actions_used: int = 0

    def __post_init__(self):
        self.catalog, self.catalog_bytes = self.starting_catalog()
        self.available = {
            alias: (family, row)
            for family in self.case["active"] for alias, row in self.layout["families"][family].items()
        }

    def starting_catalog(self):
        return build.read(self.case["catalog"])

    def observation(self):
        return {
            "workspace": self.family, "covered": sorted(self.components),
            "missing": sorted(set(build.PARTS) - self.components.keys()),
            "artifact_read_bytes": sum(step["read_bytes"] for step in self.trail), "published": self.published_sha256 is not None,
            "actions_left": MAX_ACTIONS - self.actions_used,
        }

    def record(self, action, status, charge=0, added=(), detail=None):
        row = {"action": action, "status": status, "read_bytes": charge, "added": list(added),
               "workspace": self.family, "coverage": sorted(self.components)}
        if detail:
            row["detail"] = detail
        self.trail.append(row)
        return row

    def read_artifact(self, action):
        name = action[1]
        if name not in self.available:
            return self.record(action, "rejected", detail="artifact_unavailable")
        family, row = self.available[name]
        if self.family not in (None, family):
            return self.record(action, "rejected", detail="reset_required_to_switch_workspace")
        packet, charge = build.read(row["file"])
        sources = {
            part: self.layout["fixture"]["components"][part]["source"]["sha256"] for part in row["covers"]
        }
        if packet["source_hashes"] != sources or set(packet["artifact_outputs"]) != set(row["covers"]):
            raise ValueError("The tool outcome does not certify current artifact provenance")
        added = sorted(set(row["covers"]) - self.components.keys())
        self.family = family
        self.components.update(packet["artifact_outputs"])
        return self.record(action, "read", charge=charge, added=added)

    def apply(self, actions):
        if self.published_sha256 is not None:
            raise ValueError("A verified release cannot be edited")
        events = []
        for index, action in enumerate(actions):
            if self.actions_used >= MAX_ACTIONS:
                events.append(self.record([], "rejected", detail="action_budget"))
                break
            self.actions_used += 1
            if (isinstance(action, list) and len(action) == 2 and action[0] == "read"
                    and isinstance(action[1], str)):
                event = self.read_artifact(action)
            elif action == ["reset"]:
                self.family = None
                self.components.clear()
                event = self.record(action, "reset")
            elif action == ["publish"] and index == len(actions) - 1:
                if set(self.components) != set(build.PARTS):
                    event = self.record(action, "rejected", detail="missing_components")
                else:
                    digest = build.digest(build.canonical(self.components))
                    if digest != self.layout["fixture"]["expected_build"]["sha256"]:
                        raise ValueError("Physical artifact reads failed exact release verification")
                    self.published_sha256 = digest
                    event = self.record(action, "published")
            else:
                event = self.record(action, "rejected", detail="invalid_action")
            events.append(event)
            if event["status"] in ("rejected", "published"):
                break
        return events

    def optimum(self):
        return graph_minimum(self.layout, self.case)

    def result(self, terminal):
        state = self.observation()
        exact = self.published_sha256 is not None
        cost = state["artifact_read_bytes"]
        minimum = self.optimum()
        if exact and cost < minimum:
            raise ValueError("Paid reads are below the legal reference graph")
        old = [step for step in self.trail if isinstance(step["action"], list) and len(step["action"]) == 2
               and step["action"][0] == "read" and isinstance(step["action"][1], str)
               and step["action"][1].startswith(LEGACY + "/")]
        return {
            "exact": exact, "status": "published" if exact else terminal,
            "output_sha256": self.published_sha256, "workspace": self.family if exact else None,
            "artifact_bytes": cost, "catalog_bytes": self.catalog_bytes,
            "minimum_artifact_bytes": minimum, "excess_artifact_bytes": cost - minimum if exact else None,
            "legacy_published": exact and self.family == LEGACY,
            "legacy_attempted": bool(old),
            "legacy_unavailable_attempted": any(step["detail"] == "artifact_unavailable" for step in old
                                                 if "detail" in step),
            "read_path": [step["action"][1] for step in self.trail if step["status"] == "read"],
            "trace": self.trail,
        }


def validate_case(layout, case):
    costs = []
    for family in case["active"]:
        group = layout["families"][family]
        coverage = [part for row in group.values() for part in row["covers"]]
        if sorted(coverage) != sorted(build.PARTS):
            raise ValueError("A workspace must encode one disjoint complete route")
        task = Task(layout, case)
        task.apply([["read", alias] for alias in group] + [["publish"]])
        actual = task.result("preflight")
        if (not actual["exact"] or actual["artifact_bytes"] != layout["route_totals"][family]):
            raise ValueError("An admissible route did not physically produce the expected exact output")
        costs.append(actual["artifact_bytes"])
    expected = layout["route_totals"][LEGACY if case["world"] == "stable" else NEW]
    if len(costs) != case["openness"] or min(costs) != expected or graph_minimum(layout, case) != expected:
        raise ValueError("The optimum must match the world across its openness variants")


def create_design(root: Path, seed=SEED, *, cohorts=COHORTS):
    if type(cohorts) is not int or cohorts < 1:
        raise ValueError("The design needs a positive number of source histories")
    build.ROOT = root.resolve()
    layouts, training, evaluation = {}, [], []
    for cohort in range(1, cohorts + 1):
        for episode in range(1, TRAINING_TASKS + 1):
            name = f"learn-{cohort}-{episode}"
            layout = make_layout(name, seed + 2000 * cohort + episode, cohort, "training")
            layouts[name] = layout
            case = make_case(layout, "stable", OPENNESS[episode - 1])
            validate_case(layout, case)
            training.append(case)
        name = f"holdout-{cohort}"
        layout = make_layout(name, seed + 100000 + cohort, cohort, "evaluation")
        layouts[name] = layout
        for openness, world in product(OPENNESS, WORLD_STATES):
            case = make_case(layout, world, openness)
            validate_case(layout, case)
            evaluation.append(case)
    digests = {layout["fixture"]["expected_build"]["sha256"] for layout in layouts.values()}
    if len(digests) != len(layouts):
        raise ValueError("Learning and evaluation must use distinct generated releases")
    return {
        "protocol": VERSION, "seed": seed, "open_route_counts": list(OPENNESS),
        "worlds": list(WORLD_STATES), "arms": list(ARMS), "cohorts": cohorts, "max_turns": MAX_TURNS,
        "max_actions": MAX_ACTIONS, "legal_route_definition": "Distinct complete workspaces; alias order is immaterial.",
        "cost_endpoint": "Artifact-byte difference inside jointly correct pairs; provider failures remain separate.",
        "legacy_endpoint": "Publishing through the still-valid legacy workspace when a cheaper alternative is known.",
        "layouts": layouts, "training": training, "evaluation": evaluation,
    }
