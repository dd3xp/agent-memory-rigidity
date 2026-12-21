"""One native release decision, compiled without access to the target."""
from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .bound_release import compile_choice
from .native_tools import SOURCE, ToolRequest, _native_calls
from .split_learning import RULES
from .split_release import PAIRS
from .split_tools import FINAL, answer_for, menu
from .rebuild_state import start

ORDERS = sorted({x for pair in PAIRS for x in pair})


def visible(entries):
    return {row["workspace"]: (row["kind"],) for row in entries}


def request(task, slot, note):
    rules = deepcopy(RULES)
    rules.update(catalog="You already inspected the catalog. It cost 768 work units and one action.",
                 read="Choose one current workspace. Both files will be read there, starting with file 0 or 1.",
                 process="That workspace's method will process the staged files once at the listed cost. "
                         "Choose the order of operations separately for east and west.",
                 final="Call release once. It reads both files, computes with both orders as chosen, "
                       "and publishes once. Four actions total. Only an exact publication succeeds.")
    data = dict(operation=FINAL, rules=rules, state=start(task), current_catalog=task.catalog,
                available_workspaces=menu(task), historical_facts=[], decisions_left=1,
                actual_tool_receipts=[dict(action=e["action"], status=e["status"]) for e in task.trail])
    if note is not None:
        if not isinstance(note, str) or not note.strip():
            raise ValueError("Missing old workflow")
        data["saved_experience"] = note
    return ReleaseRequest(slot, SOURCE, data)


class ReleaseRequest(ToolRequest):
    def wire_bytes(self):
        if self.model != SOURCE or self.kind != "google" or self.content["operation"] != FINAL:
            raise ValueError("Unexpected task")
        body = json.loads(super().wire_bytes())
        names = sorted(visible(self.content["available_workspaces"]))
        args = dict(workspace=dict(type="string", enum=names), first=dict(type="integer", minimum=0, maximum=1),
                    east=dict(type="string", enum=ORDERS), west=dict(type="string", enum=ORDERS))
        decl = dict(name="release", description="Read both files from workspace starting with index first, "
                    "compute the east and west streams with the chosen orders, and publish.",
                    parameters=dict(type="object", required=list(args), properties=args))
        body["tools"] = [dict(functionDeclarations=[decl])]
        return canonical(body)

    def decode_response(self, kind, raw):
        decoded = super().decode_response(kind, raw)
        info = decoded.get("native_tool")
        if not info:
            return decoded
        decoded["response"] = None
        info.update(accepted=False)
        info.pop("name", None)
        if info["calls"] != 1 or info["text_present"]:
            return decoded
        try:
            calls, _ = _native_calls(kind, raw)
            call, = calls
            if call["name"] != "release":
                return decoded
            actions = compile_choice(visible(self.content["available_workspaces"]), call["args"])
            answer = answer_for(FINAL, "execute", {"actions": actions}, self.content["state"]["actions_left"])
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            return decoded
        info.update(accepted=True, name="release")
        decoded["response"] = canonical(answer).decode("utf8")
        return decoded


def fingerprint(req, note, contract):
    """Mask only the designated native text and, for goal twins, the current contract."""
    body = json.loads(req.wire_bytes())
    content = body["contents"][0]["parts"][0]
    data = json.loads(content["text"])
    if data.pop("saved_experience", None) != note or ("saved_experience" in req.content) != (note is not None):
        raise ValueError("Wrong workflow")
    content["text"] = canonical(data).decode()
    scene = digest(canonical(body))
    if data["current_catalog"].pop("current_view_contract") != contract:
        raise ValueError("Wrong contract")
    content["text"] = canonical(data).decode()
    return scene, digest(canonical(body))
