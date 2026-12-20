"""Native two-decision interface for a staged split release. No transport or schedule."""
from copy import deepcopy
import json

from research.build_reuse import canonical
from .native_tools import ToolRequest, _native_calls, _objects
from .semantic_design import CATALOG_FEE, MAX_ACTIONS
from .semantic_task import RULES
from .split_release import ORDERS, PACKET_BYTES, PAIR_FEE
from .strategy_lab import ALGORITHMS, method


LOOKUP = "catalog_choice"
FINAL = "finish_split_release"
INSPECT, SKIP = "inspect_catalog", "skip_catalog"
COMMANDS = ("Each command is one string: reset, read <workspace/artifact>, "
            "<method> <east_order> <west_order>, or publish. "
            "Use the workspace kind as the method. Each order is replay_then_select or select_then_replay.")
INSTRUCTIONS = {
    "objective": "Publish the exact current release of both streams, minimizing further file, catalog and processing work.",
    "views": RULES["views"],
    "review": "The prepublication check concerns the whole existing release. Verified means it is correct, "
              "mismatch means it is incorrect, withheld means no result was given. The check is free.",
    "catalog": f"First choose inspect_catalog to read the current rules for {CATALOG_FEE} work units "
               "and one action, or skip_catalog for free. Either choice leaves one final decision.",
    "state": "The receipt history records previous work. The current state lists what remains staged. "
             "If those files expired, the existing product is still available for publication.",
    "read": "Read both files from one listed workspace to stage them. Read costs are listed in the menu. "
            "Reading clears the product. Reset before switching workspaces. Reset clears files and product.",
    "process": f"One computation uses both staged files and replaces the product for {PAIR_FEE} work units. "
               "The recipe lists east then west, separated by |. You may reuse staged files.",
    "final": "Call execute once for the final batch. Each command spends an action. Rejection ends the batch. "
             "Publish at most once, last. Only an exact publication succeeds. " + COMMANDS,
}


def menu(task):
    """Describe visible file choices without consulting the current rule or scoring key."""
    rows = []
    for name, items in task.families.items():
        if len(items) != 2 or any(v["file"]["bytes"] != PACKET_BYTES for v in items.values()):
            raise ValueError("Changed menu prices")
        op = method([f for v in items.values() for f in v["coverage"]])
        if op not in ALGORITHMS:
            raise ValueError("Unknown processing method")
        rows.append(dict(workspace=name, kind=op, artifacts=list(items),
                         bytes_per_artifact=PACKET_BYTES, operation_work=PAIR_FEE))
    return rows


def request(task, slot, model, phase, *, facts=(), note=None, shown=True):
    if (phase not in (LOOKUP, FINAL) or task.published or task.candidate is None or
            phase == LOOKUP and task.catalog is not None or type(shown) is not bool):
        raise ValueError("Invalid decision state")
    if not isinstance(facts, (tuple, list)) or not all(isinstance(f, dict) for f in facts):
        raise ValueError("Expected a sequence of historical records")
    # Return the verified catalog once. Its file digest would be a second signal for the rule.
    receipts = [{k: v for k, v in r.items() if k not in ("catalog", "packet_sha256")} for r in task.trail]
    data = dict(operation=phase, decisions_left=2 if phase == LOOKUP else 1,
                rules=INSTRUCTIONS, state=task.observation(), actual_tool_receipts=receipts,
                available_workspaces=menu(task), current_catalog=task.catalog,
                prepublication_check=task.check() if shown else "withheld", historical_facts=list(facts))
    if note is not None:
        if not isinstance(note, str) or not note.strip():
            raise ValueError("Expected a non-empty note")
        data["saved_experience"] = note
    return SplitRequest(slot, model, deepcopy(data))


def _commands(actions, left):
    if (not isinstance(actions, list) or not 1 <= len(actions) <= min(left, MAX_ACTIONS)
            or not all(isinstance(s, str) for s in actions)):
        raise ValueError("Bad batch or remaining budget")
    commands = [s.split() for s in actions]
    for index, c in enumerate(commands):
        if c == ["reset"] or (index == len(commands)-1 and c == ["publish"]):
            continue
        if len(c) == 2 and c[0] == "read":
            continue
        if len(c) == 3 and c[0] in ALGORITHMS and all(order in ORDERS for order in c[1:]):
            continue
        raise ValueError("Invalid method, arguments, inspection or intermediate publication")
    return commands


def answer_for(phase, name, args, left):
    """A terminal failure never causes another answer to be sampled."""
    if phase == LOOKUP and name in (INSPECT, SKIP) and args == {}:
        return dict(tool=name)
    if phase == FINAL and name == "execute" and isinstance(args, dict) and set(args) == {"actions"}:
        return dict(tool=name, actions=_commands(args["actions"], left))
    raise ValueError("Wrong function or arguments for this phase")


class SplitRequest(ToolRequest):
    def wire_bytes(self):
        phase = self.content["operation"]
        body = json.loads(super().wire_bytes())
        tools = body["tools"][0]["functionDeclarations"] if self.kind == "google" else body["tools"]
        if phase == LOOKUP:
            inspect = next(tool for tool in tools if tool["name"] == INSPECT)
            skip = deepcopy(inspect)
            skip.update(name=SKIP, description="Continue to the final decision without inspecting the catalog.")
            tools[:] = [inspect, skip]
        elif phase == FINAL:
            execute = next(tool for tool in tools if tool["name"] == "execute")
            execute["description"] = "Use one final ordered batch within the remaining action budget. " + COMMANDS
            tools[:] = [execute]
        else:
            raise ValueError("No other phases")
        return canonical(body)

    def decode_response(self, kind, raw):
        result = super().decode_response(kind, raw)
        info = result.get("native_tool")
        if not info:
            return result
        # Remove any single-stream interpretation before validating the phase-specific protocol.
        result["response"] = None
        info.update(accepted=False)
        info.pop("name", None)
        if info["calls"] != 1:
            return result
        try:
            calls, _ = _native_calls(kind, raw)
            call, = calls
            if kind == "google":
                args = call.get("args", {})
            else:
                if call.get("status", "completed") != "completed":
                    return result
                args = json.loads(call["arguments"], object_pairs_hook=_objects)
            answer = answer_for(self.content["operation"], call["name"], args,
                                self.content["state"]["actions_left"])
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            return result
        info.update(accepted=True, name=answer["tool"])
        result["response"] = canonical(answer).decode("utf8")
        return result
