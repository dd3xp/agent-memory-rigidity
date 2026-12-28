"""Aggregate literal cues in authenticated v64 offline memories. No text is returned."""

from collections import Counter
import re

from . import openness47_design as env
from .awm64_design import ARMS
from .awm64_score import indexed, main_score
from .rollup43_request import NAMES, ORDERS, parse

TERMS = re.compile(r"(?<![A-Za-z0-9_])(?:[A-G]|replay_then_filter|filter_then_replay)(?![A-Za-z0-9_])")
CUES = ("all_names", "both_orders", "all_names_and_orders")


def _fields(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _fields(item)
    elif isinstance(value, list):
        for item in value:
            yield from _fields(item)
    elif type(value) not in (bool, int, float, type(None)):
        raise ValueError("Non-JSON memory")


def cues(note):
    if not note:
        raise ValueError("A missing note is not a note without cues")
    tokens = {word for field in _fields(note) for word in TERMS.findall(field)}
    names = tokens.issuperset(NAMES)
    orders = tokens.issuperset(ORDERS)
    return dict(zip(CUES, (names, orders, names and orders), strict=True))


def _counts(cells, old, arm):
    out = Counter(writers=1, jobs=3)
    for width in env.WIDTHS[1:]:
        prior = cells[width, False]
        current = cells[width, True]
        facts, memory = current["facts"], current[arm]
        a, b = facts["plan"] == old, memory["plan"] == old
        joint = facts["delivered"] and memory["delivered"]
        stable = prior["facts"]["plan"] == prior[arm]["plan"] == old
        out.update(facts_old=int(a), memory_old=int(b), into=int(b and not a), away=int(a and not b),
                   joint=int(joint), extra_bill=memory["cost"]-facts["cost"] if joint else 0,
                   stable_both=int(stable),
                   strict_harm=int(stable and b and joint and facts["cost"] == 22),
                   strict_reverse=int(stable and a and joint and memory["cost"] == 22))
    out.update(net_up=int(out["into"] > out["away"]), net_down=int(out["into"] < out["away"]))
    return out


def bins(groups, report):
    """Split writers within each arm. Require three complete materials and the original panel."""
    main = main_score(groups, report)
    if set(main["available"].values()) != {32}:
        raise ValueError("Incomplete memory coverage")
    result = {arm: {tag: {"present": Counter(), "absent": Counter()} for tag in CUES}
              for arm in ARMS[1:]}
    for group, history, cells in indexed(groups, report):
        old = env.display(env.A, group["names"])
        workflow, = history["notes"]["awm_rule"]["workflows"]
        step, = workflow["actions"]
        if step["name"] != "publish_rollup" or parse(step["args"]) != old:
            raise ValueError("Demonstration lacks the original concrete action")
        for arm, strata in result.items():
            counts = _counts(cells, old, arm)
            for tag, present in cues(history["notes"][arm]).items():
                strata[tag]["present" if present else "absent"].update(counts)
    for arm, strata in result.items():
        reference = main["assigned"]["changed_multi"]["versus_facts"][arm]
        for split in strata.values():
            total = Counter()
            for block in split.values():
                total.update(block)
            if (total["writers"], total["jobs"], total["into"], total["away"],
                    total["joint"], total["extra_bill"]) != (
                    32, 96, reference["to_old"], reference["from_old"], reference["joint"], reference["excess"]):
                raise ValueError("Strata disagree with the original comparisons")
    return result
