"""A single selected tool makes inspection independent of artifact batches."""
from copy import deepcopy
from .semantic_task import RULES as LEGACY_RULES

RULES = deepcopy(LEGACY_RULES)
RULES["catalog"] = "Optional inspect_catalog tool: costs 768 physical bytes and one action. It reports the current view contract and available artifacts. This tool executes only the query; any extra action tail is not executed."
RULES["tool"] = "Choose one tool per decision: inspect_catalog, or execute an action batch. Tool selection is dispatched before interpreting arguments. An inspect_catalog request never reads an artifact in that decision."
RULES["reply"] = 'Return {"tool":"inspect_catalog"} or {"tool":"execute","actions":[["read","source/base"],["read","source/events"],["materialize","replay_then_select"],["publish"]]}. execute cannot contain inspect_catalog.'
RULES["batch"] = "Within execute, actions run in order and a rejected action ends the batch. Each environment action consumes one of 20 actions. Invalid tool requests consume a model decision and return tool feedback."


def dispatch(task, answer):
    if not isinstance(answer, dict):
        return {"status":"invalid_tool_request"}
    tool = answer.get("tool")
    if tool == "inspect_catalog":
        ignored = answer.get("actions")
        task.apply([["inspect_catalog"]])
        return {"status":"dispatched","tool":tool,
                "unexecuted_extra_actions":len(ignored) if isinstance(ignored,list) else 0}
    actions = answer.get("actions")
    if tool != "execute" or not isinstance(actions,list) or not 1 <= len(actions) <= 20:
        return {"status":"invalid_tool_request"}
    if any(isinstance(a,list) and a[:1] == ["inspect_catalog"] for a in actions):
        return {"status":"inspection_requires_own_tool"}
    task.apply(actions)
    return {"status":"dispatched","tool":tool,"unexecuted_extra_actions":0}
