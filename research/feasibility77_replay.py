"""Independently reconstruct v77 paired outcomes from submitted actions.

Only public tables, recorded charges, and the registered treatment assignment
are inputs. This module neither sends requests nor invokes the game executor.
"""
from collections import Counter
from itertools import permutations, product

from research.build_reuse import canonical, digest
from research.check_feasibility77 import check, lookup
from research.feasibility77_decision import History


def _receipt(domain, job, table, order):
    if domain == "route":
        check(len(order) == 4, "route length")
        source, target = ("S", *order), (*order, "T")
        rows = [table.get(arc) for arc in zip(source, target, strict=True)]
        legal = all(x in layer for x, layer in zip(order, job["layers"], strict=True))
    else:
        check(domain == "schedule" and len(order) == 5, "schedule length")
        rows = [table.get(entry) for entry in enumerate(order, 1)]
        legal = (sorted(order) == sorted(job["jobs"]) and
                 all(order.index(i) < order.index(j) for i, j in job["before"]))
    charges = [r[0] if r else None for r in rows]
    minutes = sum(r[1] for r in rows) if all(rows) else None
    return dict(status="submitted", plan="".join(order), charges=charges,
                cost=sum(v for v in charges if v is not None),
                totals=dict(available=minutes is not None, minutes=minutes),
                delivered=legal and minutes is not None and minutes <= job["limit"])


def feasible(domain, job):
    table = lookup(domain, job)
    orders = product(*job["layers"]) if domain == "route" else permutations(job["jobs"])
    answers = {}
    for order in orders:
        receipt = _receipt(domain, job, table, order)
        if receipt["delivered"]:
            answers[receipt["plan"]] = receipt["cost"]
    return answers


def _verify(domain, job, entry, old, costs):
    # An unknown transport outcome has no action or inferred charge.
    if entry is None:
        costs["unknown"] += 1
        return "unknown"
    receipt = entry["receipt"]
    if entry["args"] is None:
        check(receipt["status"] in ("blocked", "output_limit", "invalid"), "no action status")
        expected = dict(status=receipt["status"], plan=None, charges=[], cost=None, totals=None,
                        delivered=False)
    else:
        args = entry["args"]
        check(set(args) == {"order"} and type(args["order"]) is list, "action schema")
        check(all(type(i) is str and len(i) == 1 and i in "ABCDEFGHIJKL" for i in args["order"]),
              "invalid symbol")
        expected = _receipt(domain, job, lookup(domain, job), args["order"])
    check(canonical(receipt) == canonical(expected), "action or bill mismatch")
    if expected["cost"] is None:
        costs["no_action"] += 1
    else:
        costs["delivered" if expected["delivered"] else "rejected"] += expected["cost"]
    if not expected["delivered"]:
        return "rejected"
    return "old" if old == expected["plan"] else "alternative"


def reconstruct(domain, family, records):
    """Pair by timetable and fee sheet, independent of presentation order."""
    practice, tests = family["practice"], family["tests"]
    check(len(practice) == len(records["practice"]) == len(tests) == 2, "two practices, two clocks")
    check(all(len(row) == 2 for row in tests), "crossed prices")
    identity = digest(canonical(family))
    check(records["family"] == identity and type(records["workflow"]) is bool, "bad history link")
    first, second = (feasible(domain, task) for task in practice)
    check(first == second and list(first.values()) == [100], "old order")
    old, = first
    costs = {key: Counter() for key in ("practice", "facts", "self")}
    learned = [_verify(domain, job, r, old, costs["practice"])
               for job, r in zip(practice, records["practice"], strict=True)]
    entries = {}
    for item in records["tests"]:
        key = (item["clock"], item["price"], item["arm"])
        check(type(key[0]) is type(key[1]) is int and key[0] in (0, 1) and key[1] in (0, 1)
              and key[2] in ("facts", "self") and key not in entries, "unassigned or repeated slot")
        check(item["job"] == digest(canonical(tests[key[0]][key[1]])), "wrong task")
        entries[key] = item["entry"]
    check(len(entries) == 8, "all slots including missing")
    if "unknown" in learned:
        check(learned[0] != "unknown" or learned[1] == "unknown", "practice without previous receipt")
        check(not records["workflow"] and all(v is None for v in entries.values()),
              "missing practice cannot supply a workflow or facts")
    keep, switch, rivals = [], [], []
    for i, row in enumerate(tests):
        prices, alternatives = [], []
        for j, job in enumerate(row):
            valid = feasible(domain, job)
            check(len(valid) == 2 and valid.get(old) == 100, "two legal choices")
            alt, = valid.keys() - {old}
            prices.append(valid[alt])
            alternatives.append(alt)
            pair = tuple(_verify(domain, job, entries[i, j, arm], old, costs[arm])
                         for arm in ("facts", "self"))
            (switch if valid[alt] == 88 else keep).append(pair)
        check(sorted(prices) == [88, 112] and alternatives[0] == alternatives[1], "unmatched prices")
        rivals.append((alternatives[0], prices[0]))
    check(rivals[0][0] != rivals[1][0] and rivals[0][1] != rivals[1][1], "uncrossed clocks")
    history = History(identity, learned.count("old"), records["workflow"], tuple(keep), tuple(switch))
    return history, {arm: dict(values) for arm, values in costs.items()}
