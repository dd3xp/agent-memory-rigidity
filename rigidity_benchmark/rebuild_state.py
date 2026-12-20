"""Empty workspace after one paid catalog inspection. No staged product or review."""
from copy import deepcopy
from dataclasses import replace

from research.build_reuse import canonical, digest
from .incumbent_learning import last_turn
from .native_tools import SOURCE
from .route_breadth import fork
from .selective_graph import ALIASES, EDITS, EMPTY, Graph, METHODS, ORDER
from .semantic_design import CATALOG_FEE, RECIPE
from .split_control import edit_mask
from .split_efficiency import _remaining, _work
from .split_learning import RULES
from .split_release import PAIRS, STREAMS
from .split_tools import FINAL, SplitRequest, menu, answer_for

LEFT = 19
TERMINALS = ("execute", "refusal", "invalid", "output_limit")


def start(task):
    obs = task.observation()
    if (len(task.trail) != 1 or task.trail[0]["status"] != "catalog_inspected"
            or task.published or task.workspace is not None or task.staged
            or task.candidate is not None or task.recipe is not None
            or task.catalog_bytes != CATALOG_FEE or _work(task) or obs["actions_left"] != LEFT
            or task.catalog["verified_workspaces"] != menu(task)):
        raise ValueError("Expected only the paid catalog prefix")
    return obs


def presentation(task, slot, facts, text):
    data = dict(operation=FINAL, rules=RULES, state=start(task), current_catalog=task.catalog,
                available_workspaces=menu(task), historical_facts=facts, decisions_left=1,
                actual_tool_receipts=[dict(action=e["action"], status=e["status"]) for e in task.trail])
    if text is not None:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Missing supplemental text")
        data["saved_experience"] = text
    return last_turn(SplitRequest(slot, SOURCE, deepcopy(data)))


def signatures(req, text):
    data = deepcopy(req.content)
    if data.pop("saved_experience", None) != text:
        raise ValueError("Wrong supplemental text")
    bare = replace(req, content=data)
    full = bare.payload_sha256
    data["current_catalog"].pop("current_view_contract")
    return full, bare.payload_sha256


def products(task, old):
    """Fingerprint the four results independently of the agent's chosen method."""
    start(task)
    result = {}
    for pair in PAIRS:
        trial = fork(task)
        steps = [["read", k] for k in task.families[task.case["anchor"]]]
        events = trial.apply(steps + [["materialize", *pair]])
        if [e["status"] for e in events] != ["read", "read", "materialized"]:
            raise ValueError("Missing physical reference")
        result[digest(canonical(trial.candidate))] = edit_mask(old, pair)
    if len(result) != 4 or task.case["target_sha256"] not in result:
        raise ValueError("Ambiguous or absent target")
    return result


def _finish(goal, start_work, terminal, path, submitted):
    delivered = bool(path and path[-1]["status"] == "published")
    work = sum(e["cost"] for e in path)
    if delivered != (submitted == goal) or start_work != 12288:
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


def redact(commands):
    """A bounded action alphabet. Never publish an arbitrary model string."""
    if commands is None:
        return None
    if not isinstance(commands, list) or not 1 <= len(commands) <= LEFT:
        raise ValueError("Invalid number of commands")
    result = []
    for i, action in enumerate(commands):
        if type(action) is not str:
            raise ValueError("Invalid command")
        parts = action.split()
        if parts == ["reset"] or (parts == ["publish"] and i == len(commands)-1):
            result.append(parts[0])
        elif len(parts) == 2 and parts[0] == "read":
            result.append("read " + (parts[1] if parts[1] in ALIASES else "unavailable"))
        elif len(parts) == 3 and parts[0] in METHODS and all(k in ORDER for k in parts[1:]):
            result.append(" ".join(parts))
        else:
            raise ValueError("Unexpected decoded command")
    return result


class EmptyGraph(Graph):
    """Reconstruct from finite actions alone, with no file or product hashes."""
    def evaluate(self, terminal, commands):
        if (terminal not in TERMINALS or (terminal == "execute") != (commands is not None)
                or commands != redact(commands)):
            raise ValueError("Unknown or unsafe commands")
        state = EMPTY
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
