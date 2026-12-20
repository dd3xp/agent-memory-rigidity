"""Replay the finite, executed part of old lessons independently of any writer."""
from .incumbent_control import equal_menu
from .incumbent_design import old_slots
from .selective_graph import ALIASES, EMPTY, Graph, METHODS, ORDER
from .split_tools import FINAL

INVALID = {"invalid_response", "model_invalid_tool", "model_output_limit", "model_blocked"}


def encode(command):
    if command in (["reset"], ["publish"]):
        return command[0]
    if len(command) == 2 and command[0] == "read":
        return "read " + (command[1] if command[1] in ALIASES else "unavailable")
    if len(command) == 3 and command[0] in METHODS and all(s in ORDER for s in command[1:]):
        return " ".join(command)
    raise ValueError("Unexpected action")


def replay(person, episode, item):
    lesson = person["lesson"]
    owner = lesson["owner"]
    slot = old_slots(owner)[f"old-{owner}-{episode}-{FINAL}"]
    if set(item) != {"slot", "executed", "invalid"} or item["slot"] != slot:
        raise ValueError("Unexpected lesson slot")
    actions, error = item["executed"], item["invalid"]
    if (not isinstance(actions, list) or (error is None and not 1 <= len(actions) <= 19)
            or (error is not None and (error not in INVALID or actions))):
        raise ValueError("Unexpected learning decision")
    menu = equal_menu(lesson["seeds"][episode]+37, dict(price="equal", alternative=None, width=1, panel="shared"))
    graph = Graph(menu, tuple(lesson["orders"]), "neither")
    state = EMPTY
    path = [dict(status="catalog_inspected", work=768)]
    reason = error or "not_submitted"
    for i, action in enumerate(actions, 1):
        if encode(action.split()) != action:
            raise ValueError("Non-canonical action")
        status, work, state = graph.step(state, action)
        path.append(dict(status=status, work=work))
        if status in {"rejected", "published"}:
            if i != len(actions):
                raise ValueError("Unexecuted suffix in learning record")
            if status == "published":
                reason = "delivered"
            elif action == "publish":
                reason = "incorrect_release"
            elif action.startswith("read "):
                reason = "artifact_unavailable"
            else:
                reason = "wrong_inputs_or_orders"
    return dict(owner=owner, episode=episode+1, slot=slot, path=path,
                work=sum(e["work"] for e in path), outcome=reason)


def finite_learning(plan, histories):
    lessons = []
    for person, history in zip(plan["acquisition"], histories, strict=True):
        if history["owner"] != person["lesson"]["owner"] or len(history["facts"]) != 2:
            raise ValueError("Wrong learning source")
        for i, fact in enumerate(history["facts"]):
            events = fact["events"]
            slot = old_slots(history["owner"])[f"old-{history['owner']}-{i}-{FINAL}"]
            item = dict(slot=slot, executed=[encode(e["action"]) for e in events[1:]],
                        invalid=fact["outcome"] if fact["outcome"] in INVALID else None)
            result = replay(person, i, item)
            if (result["work"] != fact["work"] or result["outcome"] != fact["outcome"]
                    or [e["status"] for e in events] != [e["status"] for e in result["path"]]):
                raise ValueError("Learning graph disagrees with original")
            lessons.append(item)
    return lessons
