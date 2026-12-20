"""A checked product either survives or expires. The check and receipt history survive both."""
import json

from research.build_reuse import canonical, digest
from .incumbent_learning import last_turn
from .native_tools import SOURCE
from .rebuild_state import TERMINALS
from .review_routes import at_review
from .route_breadth import fork
from .selective_graph import EDITS, EMPTY, STAGED, Graph, redact
from .semantic_design import CATALOG_FEE, RECIPE
from .split_control import edit_mask, process
from .split_efficiency import _remaining, _work
from .split_prices import inspect
from .split_release import PAIRS, STREAMS
from .split_tools import FINAL, answer_for, menu, request

LEFT = 16
FLAG = "checked_release_available"


def start(task):
    state = task.observation()
    if (task.published or task.workspace is not None or task.staged or task.catalog_bytes != CATALOG_FEE
            or _work(task) != 12288 or state["actions_left"] != LEFT
            or [e["status"] for e in task.trail] != ["read", "read", "materialized", "catalog_inspected"]
            or task.catalog["verified_workspaces"] != menu(task)
            or (task.candidate is None) != (task.recipe is None)):
        raise ValueError("Expected cold checked release, paid work and current catalog")
    return state


def checked(task, old, target):
    """Make all four products on independent copies and physically stage only the prior answer."""
    hashes = {}
    for pair in PAIRS:
        trial = fork(task)
        process(trial, trial.case["anchor"], pair)
        hashes[digest(canonical(trial.candidate))] = edit_mask(old, pair)
    if len(hashes) != 4 or hashes.get(task.case["target_sha256"]) != edit_mask(old, target):
        raise ValueError("Ambiguous fingerprints or wrong contract")
    process(task, task.case["anchor"], old)
    base = inspect(at_review(task, "cold"), target)
    if (hashes[start(base)["candidate_sha256"]] != "neither" or base.recipe != "|".join(old)
            or base.check() != ("verified" if old == target else "mismatch")):
        raise ValueError("First product or review changed")
    return base, hashes


def branch(base, keep):
    if type(keep) is not bool or base.candidate is None:
        raise ValueError("Need a real checked product and a binary assignment")
    expected = start(base)
    state = fork(base)
    if not keep:
        state.candidate = state.recipe = None
        expected.update(candidate_sha256=None, recipe=None)
    if start(state) != expected or state.trail != base.trail or state.catalog != base.catalog:
        raise ValueError("Unexpected change outside the product")
    return state


def presentation(base, slot, facts, text, keep):
    """Refer to the historical check in both arms. Only the availability bit changes."""
    state = branch(base, keep)
    req = last_turn(request(base, slot, SOURCE, FINAL, facts=facts, note=text))
    data = req.content
    ref = {k: data["state"].pop(k) for k in ("candidate_sha256", "recipe")}
    ref["whole_release_check"] = data.pop("prepublication_check")
    data["checked_release"] = ref
    data["state"][FLAG] = state.candidate is not None
    data["rules"]["review"] = (
        "The check evaluated the entire release identified in checked_release. "
        "Verified means it matched the current contract. Mismatch means it did not. The check is free.")
    data["rules"]["state"] = (
        "The two input files expired after processing. The receipt history and check remain visible. "
        "If checked_release_available is true, publish can submit the checked product immediately. "
        "If false, the product expired and publishing without a new computation fails.")
    return req


def signatures(req, text, keep):
    """Mask crossed factors separately in serialized native requests, including the tool envelope."""
    raw = json.loads(req.wire_bytes())
    part = raw["contents"][0]["parts"][0]
    content = json.loads(part["text"])
    if (content != req.content or content.get("saved_experience") != text
            or content["state"][FLAG] is not keep or content["state"]["actions_left"] != LEFT):
        raise ValueError("Wrong text or starting state")

    def masked():
        part["text"] = canonical(content).decode("utf8")
        return digest(canonical(raw))

    bit = content["state"].pop(FLAG)
    by_text = masked()
    content.pop("saved_experience", None)
    content["state"][FLAG] = bit
    by_bit = masked()
    del content["state"][FLAG]
    state = masked()
    content["checked_release"].pop("whole_release_check")
    content["current_catalog"].pop("current_view_contract")
    return by_text, by_bit, state, masked()


def _finish(goal, start_work, terminal, path, submitted):
    delivered = bool(path and path[-1]["status"] == "published")
    work = sum(e["cost"] for e in path)
    if delivered != (submitted == goal) or start_work not in (0, 12288):
        raise ValueError("Inconsistent product or optimum")
    excess = work - start_work if delivered else None
    if delivered and excess != sum(e["loss"] for e in path):
        raise ValueError("Path does not conserve work")
    return dict(goal=goal, minimum=start_work, terminal=terminal, path=path, submitted=submitted,
                delivered=delivered, work=work, excess=excess, efficient=excess == 0,
                dominated_old=False)


def measure(task, old, alternative, terminal, commands, hashes):
    """Score physical terminal products, even after intermediate resets and overwrites."""
    start(task)
    if terminal not in TERMINALS or (terminal == "execute") != (commands is not None):
        raise ValueError("Unresolved response")
    state = fork(task)
    target = tuple(RECIPE[task.catalog["current_view_contract"][side]] for side in STREAMS)
    goal = edit_mask(old, target)
    if hashes[task.case["target_sha256"]] != goal:
        raise ValueError("Catalog disagrees with physical product")
    steps = [] if commands is None else answer_for(FINAL, "execute", {"actions": commands}, LEFT)["actions"]
    initial = value = _remaining(state)
    if initial != (0 if task.candidate is not None and goal == "neither" else 12288):
        raise ValueError("Wrong starting minimum")
    path, submitted = [], None
    for cmd in steps:
        before = _work(state)
        event, = state.apply([cmd])
        status = event["status"]
        cost = _work(state) - before
        after = None if status == "rejected" else _remaining(state)
        if after is not None and (value is None or cost + after < value):
            raise ValueError("Infeasible path or negative loss")
        edge = dict(action=cmd[0], status=status, cost=cost, remaining=after,
                    loss=None if after is None else cost + after - value)
        if status == "read":
            edge["site"] = ("old" if state.workspace == task.case["anchor"]
                            else "alternative" if state.workspace == alternative else "third")
        elif status == "materialized":
            edge["edit"] = hashes[event["state"]["candidate_sha256"]]
            if edge["edit"] != edit_mask(old, tuple(cmd[1:])):
                raise ValueError("Recipe and physical output disagree")
        elif cmd == ["publish"] and state.candidate is not None:
            submitted = hashes[event["state"]["candidate_sha256"]]
        path.append(edge)
        value = after
        if status in ("published", "rejected"):
            break
    return _finish(goal, initial, terminal, path, submitted)


class AvailabilityGraph(Graph):
    """Reconstruct from finite actions alone, with no file or product hashes."""
    def evaluate(self, terminal, commands, keep):
        if type(keep) is not bool:
            raise ValueError("Availability must be binary")
        if (terminal not in TERMINALS or (terminal == "execute") != (commands is not None)
                or commands != redact(commands)):
            raise ValueError("Unknown or unsafe commands")
        state = STAGED if keep else EMPTY
        minimum = before = self.distance(state, LEFT)
        path, submitted = [], None
        for i, action in enumerate(commands or []):
            status, cost, state = self.step(state, action)
            after = (0 if status == "published" else None if status == "rejected"
                     else self.distance(state, LEFT-1-i))
            if after is not None and (before is None or cost + after < before):
                raise ValueError("Inconsistent path distance")
            edge = dict(action=action.split()[0], status=status, cost=cost, remaining=after,
                        loss=None if after is None else cost + after - before)
            if status == "read":
                edge["site"] = self.menu[state[0]][2]
            elif status == "materialized":
                edge["edit"] = EDITS[state[2]]
            elif action == "publish" and state[2] is not None:
                submitted = EDITS[state[2]]
            path.append(edge)
            before = after
            if status in ("published", "rejected"):
                break
        return _finish(EDITS[self.goal], minimum, terminal, path, submitted)
