"""Offline checks for a failed product equidistant from two possible corrections.

No assignment draw and no model traffic. Use synthetic note tags solely to
verify the input partition. The field order is East, then West throughout.
"""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations, product
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_design import aliases
from .diversity_syntax import order_request
from .plan_scaffold import CHECKLIST
from .receipt_conflict_control import (
    BUDGET, COST, OUTCOMES, certify, classify, files, mask, physical, products,
)
from .review_routes import at_review
from .route_breadth import fork
from .selective_graph import Graph, METHODS
from .selective_reuse_control import observation
from .semantic_design import read_packet
from .split_control import edit_mask, process
from .split_learning import Lesson
from .split_prices import inspect
from .split_release import CONTRACTS, PAIRS, STREAMS, build
from .split_tools import menu


FIXTURE = 39211009
ARMS = ("off", "current", "stale")


@dataclass(frozen=True)
class Mirror:
    panel: int
    width: int
    side: int

    def __post_init__(self):
        if (type(self.panel) is not int or self.panel not in range(4)
                or type(self.width) is not int or self.width not in range(1, 5)
                or type(self.side) is not int or self.side not in (0, 1)):
            raise ValueError("Unknown mirror coordinates")

    @property
    def target(self):
        return (self.panel % 2) ^ (3 * self.side)

    @property
    def incumbent(self):
        return (self.panel % 2) ^ (1 if self.panel < 2 else 2)

    @property
    def rotation(self):
        return (self.panel + self.width - 1) % 3 if self.width > 1 else 0

    def author(self, arm):
        if arm not in ARMS:
            raise ValueError("Unknown workflow exposure")
        if arm == "off":
            return None
        return 2 * self.panel + 1 + (self.side ^ int(arm == "stale"))


def scenes():
    return tuple(Mirror(*coords) for coords in product(range(4), range(1, 5), range(2)))


def past_names(seed, panel):
    return Random(seed + panel).sample([f"w{i}" for i in range(8)], 2)


def lessons(seed):
    """Both histories in a panel have the same alias sequence on independent files."""
    roster = []
    for panel, side in product(range(4), range(2)):
        scene = Mirror(panel, 1, side)
        seeds = []
        for j, name in enumerate(past_names(seed, panel)):
            start = seed + 1000 + 500 * (2 * len(roster) + j)
            seeds.append(next(k for k in range(start, start + 450)
                              if aliases(k + 37, 1)[METHODS[0]] == name))
        roster.append(Lesson(scene.author("current"), tuple(seeds), PAIRS[scene.target]))
    return tuple(roster)


def settings(seed, panel):
    layout = layout_seed(seed + 10000 + 5000 * panel, set(past_names(seed, panel)), panel)
    return seed + panel, layout


def stage(base, scene):
    """Create and check the actual failed file. Only the two cached inputs expire."""
    raw = fork(base)
    process(raw, raw.case["anchor"], PAIRS[scene.incumbent])
    trial = inspect(at_review(raw, "cold"), PAIRS[scene.target])
    if (trial.workspace is not None or trial.staged or trial.actions_used != 4
            or trial.catalog_bytes + trial.artifact_bytes + trial.operation_work != 13056
            or trial.check() != "mismatch" or trial.catalog["verified_workspaces"] != menu(trial)
            or trial.candidate != raw.candidate):
        raise ValueError("Review state is no longer a paid one-edit mismatch")
    return trial


def decision(task, slot, note):
    content = observation(task, slot, [], note).content
    content["completion_checklist"] = list(CHECKLIST)
    return order_request(slot, content)


def fingerprint(request, scene, note):
    """Mask only the true order contract on the wire to match the same author."""
    full, blank, _ = mask(request, scene.incumbent, note)
    body = json.loads(request.wire_bytes())
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    contract = data["current_catalog"].pop("current_view_contract")
    expected = {s: CONTRACTS[o] for s, o in zip(STREAMS, PAIRS[scene.target], strict=True)}
    if contract != expected or data["completion_checklist"] != list(CHECKLIST):
        raise ValueError("Unexpected target or checklist")
    part["text"] = canonical(data).decode("utf8")
    return full, blank, digest(canonical(body))


def outcome(result, scene):
    """Return the executed product class. The stale author's pair is T xor 3, not I xor 3."""
    if result["terminal"] not in ("execute", "invalid", "refusal", "output_limit"):
        raise ValueError("An unresolved call is not an absence")
    return classify(result, scene.incumbent, scene.target)


def difference(off, stale):
    """A product shift can be an error substitution with no change in delivery."""
    if off not in OUTCOMES or stale not in OUTCOMES:
        raise ValueError("Unresolved contrast")
    exact = "both_wrong"
    return dict(
        old_shift=int(stale == exact) - int(off == exact),
        lost=int(off == "target" and stale != "target"),
        rescued=int(off != "target" and stale == "target"),
        correct_to_old=int(off == "target" and stale == exact),
        old_to_correct=int(off == exact and stale == "target"),
        substituted=int(off not in ("target", "absent", exact) and stale == exact),
        new_wrong_submission=int(off == "absent" and stale == exact),
    )


def reversal(stable_off, current, changed_off, stale):
    """The two shared off decisions are each observed once per mirror."""
    if any(x not in OUTCOMES for x in (stable_off, current, changed_off, stale)):
        raise ValueError("Incomplete mirror")
    possible = stable_off != "target" and changed_off == "target"
    return dict(opportunity=possible, reversal=possible and current == "target" and stale == "both_wrong")


def _packets(task):
    return {k: item["file"]["sha256"] for family in task.families.values() for k, item in family.items()}


def _index_hash(task, expected):
    """Only the anti-join index is fixed by the row positions of this generator."""
    ids = list(range(8)) * 2 + [1, 2, 3, 4]
    later = [[i, j] for i, j in combinations(range(len(ids)), 2) if ids[i] == ids[j]]
    indices = set()
    for name, (kind, *_) in expected.items():
        if kind == "anti_join":
            packet = task.families[name][f"{name}/1"]["file"]
            if read_packet(task.root, packet) != {"later": {s: later for s in STREAMS}}:
                raise ValueError("The shared file must contain only fixed positional pairs")
            indices.add(packet["sha256"])
    return indices


def _overwrites(task, graph, labels, scene):
    site = task.case["anchor"]
    reads = [f"read {site}/0", f"read {site}/1"]
    wrong = " ".join(("materialize", *PAIRS[scene.target ^ 3]))
    right = " ".join(("materialize", *PAIRS[scene.target]))
    probes = [
        ([wrong], "absent"), ([wrong, "reset", "publish"], "absent"),
        ([wrong, reads[0], "publish"], "absent"), ([wrong, right, "publish"], "target"),
        ([right, wrong, "publish"], "both_wrong"), ([wrong, "publish"], "both_wrong"),
    ]
    for suffix, expected in probes:
        commands = reads + suffix
        tag, _ = physical(task, graph, commands, labels, scene.incumbent, scene.target)
        if tag != expected or outcome(graph.evaluate("execute", commands), scene) != expected:
            raise ValueError("Submitted the wrong version of an artifact")
    return len(probes)


def _histories(root, seed):
    seen, roster = set(), lessons(seed)
    for lesson in roster:
        names = past_names(seed, (lesson.owner - 1) // 2)
        for name, k in zip(names, lesson.seeds, strict=True):
            old = build(root / str(k), k, k + 37, "distinct", 1, lesson.orders)
            hashes = set(_packets(old).values())
            if old.case["anchor"] != name or len(hashes) != 2 or seen.intersection(hashes):
                raise ValueError("A history reused an old packet or the wrong alias")
            seen.update(hashes)
    return roster, seen


def check(root, seed=FIXTURE):
    roster, seen = _histories(root / "old", seed)
    coverage, totals, edits, partitions = Counter(), Counter(), Counter(), Counter()
    complete, shared = set(), set()
    for panel in range(4):
        heldout, layout = settings(seed, panel)
        panel_packets, indices, references = set(), set(), []
        for width in range(1, 5):
            pairs, hidden = [], {}
            for side in range(2):
                s = Mirror(panel, width, side)
                base, expected = files(root / f"{panel}-{width}-{side}", s, heldout, layout)
                if (set(expected).intersection(past_names(seed, panel))
                        or sorted(expected)[panel] != base.case["anchor"]):
                    raise ValueError("An old workspace is available or the layout moved")
                labels = products(base, s.target)
                task = stage(base, s)
                if labels[digest(canonical(task.candidate))] != s.incumbent:
                    raise ValueError("Initial product identified incorrectly")
                packets = _packets(base)
                pairs.append(packets)
                indices.update(_index_hash(base, expected))
                panel_packets.update(packets.values())
                references.append((labels, sorted(expected)))
                delta = edit_mask(PAIRS[s.incumbent], PAIRS[s.target])
                graph = Graph(expected, PAIRS[s.incumbent], delta)
                totals.update(certify(task, graph, labels, s.incumbent, s.target))
                totals["overwrite_checks"] += _overwrites(task, graph, labels, s)
                graph.distance.cache_clear()
                edits[width, s.target, s.incumbent ^ s.target] += 1
                matching = set()
                for arm in ARMS:
                    author = s.author(arm)
                    tag = None
                    if author is not None:
                        goal = s.target if arm == "current" else s.target ^ 3
                        if roster[author - 1].orders != PAIRS[goal]:
                            raise ValueError("Wrong author for this goal")
                        coverage[author, width, arm] += 1
                        tag = f"Synthetic fixture {author}"
                    request = decision(task, f"fixture-{panel}-{width}-{side}-{arm}", tag)
                    full, blank, neutral = fingerprint(request, s, tag)
                    complete.add(full)
                    matching.add(blank)
                    hidden.setdefault(author, set()).add(neutral)
                if len(matching) != 1:
                    raise ValueError("An input outside the workflow changed")
                partitions["fixed_goal_triples"] += 1
            if (pairs[0] != pairs[1] or len(hidden) != 3
                    or any(len(v) != 1 for v in hidden.values())):
                raise ValueError("The two goals differ outside the contract")
            partitions["same_author_pairs"] += 2
            partitions["same_off_pairs"] += 1
        if (len(indices) != 1 or seen.intersection(panel_packets)
                or any(r != references[0] for r in references) or len(panel_packets) != 8):
            raise ValueError("Unexpected file overlap or changed task within a panel")
        shared.update(indices)
        seen.update(panel_packets - indices)
    if len(shared) != 1 or seen.intersection(shared) or len(seen) != 60:
        raise ValueError("Expected just one shared structural index")
    if (coverage != Counter(product(range(1, 9), range(1, 5), ARMS[1:]))
            or edits != Counter(product(range(1, 5), range(4), (1, 2))) or len(complete) != 96):
        raise ValueError("Unbalanced panel or duplicated decision")
    return dict(
        scope="offline synthetic fixtures only", seed=seed, panels=4, writers=len(roster),
        retained_initial_work=13056, actions_left=BUDGET, minimum_extra_work=COST,
        distinct_data_packets=len(seen), shared_position_indices=len(shared),
        unique_decision_inputs=len(complete),
        matched_inputs=dict(partitions), mirrored_goals=len(edits), route_checks=dict(totals),
    )


def qualify():
    with TemporaryDirectory() as temp:
        return check(Path(temp))


if __name__ == "__main__":
    print(json.dumps(qualify(), indent=2))
