"""Independent v66 line-item reconstruction from authenticated, closed rows.

Private intermediate objects stay in memory. Only rollup_key_recount.reconcile
returns publication candidates. No file, network, note or reply reader here.
"""

from itertools import combinations, product
import json
from typing import NamedTuple

from .rollup_key_design import assignment, blocks, order


LETTERS = "ABCDEFG"
ZERO = "replay_then_filter"
ONE = "filter_then_replay"
ARMS = ("facts", "procedure", "awm_rule")
GRID = tuple(product((False, True), (0, 1), (0, 1)))
SUBSETS = tuple(frozenset(indices) for size in range(8) for indices in combinations(range(7), size))
# Indices into the numeric job, independent of the ordering of the displayed rows.
A = (0, 1, 5)
B = (2, 3, 6)
SURCHARGE = (-1, -1, 1, 1, 0, 1, 3)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def match(left, right, message):
    # Equality of Python dicts alone would accept True for an integer charge.
    def encode(value):
        return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
    check(encode(left) == encode(right), message)


class Posting(NamedTuple):
    role: int
    amount_paid: int
    fields: str | None
    state: str
    untranslated: bool
    distinct: bool


def _vector(rows, selected, column):
    letters = {rows[i][column] for i in selected}
    return "".join("1" if name in letters else "0" for name in LETTERS)


def _totals(rows, selected):
    return {k: sum(rows[i][k] for i in selected) for k in ("amount", "volume")}


def _eligible(job, totals):
    return (totals["amount"] == job["target"] and
            job["center"] - job["tolerance"] <= totals["volume"] <= job["center"] + job["tolerance"])


def _charges(rows, selected):
    return {row["stream"]: row["prices"][ONE if i in selected else ZERO] for i, row in enumerate(rows)}


def _board(group, seed, cell):
    changed, name_flip, key_flip = cell
    job = order(group, seed, cell)
    rows = job["streams"]
    for column in ("stream", "publish_key"):
        check(sorted(row[column] for row in rows) == list(LETTERS), "Non-bijective column")
    names, view = group["names"], group["view"]
    match([job["center"], job["tolerance"], job["target"]],
          [44, 1, sum(group["amounts"][i] for i in A)], "Different acceptance rule")
    for row, letter in zip(rows, view, strict=True):
        i = names.index(letter)
        rate = SURCHARGE[i] * (-1 if changed else 1)
        match([row["amount"], row["volume"], row["prices"]],
              [group["amounts"][i], group["volumes"][1][i], {ZERO: 4-rate, ONE: 4+rate}],
              "Changed row values or tariff")

    # Recover roles from physical row sets. A bill alone cannot show delivery.
    first, second = (frozenset(view.index(names[i]) for i in indices) for indices in (A, B))
    roles = {first: 1, second: -1}
    legal = {s: sum(_charges(rows, s).values()) for s in SUBSETS if _eligible(job, _totals(rows, s))}
    check(legal == {first: 34 if changed else 22, second: 22 if changed else 34},
          "Unexpected accepted sets or bills")
    old = {names[i] for i in A}
    for column, flip in (("stream", name_flip), ("publish_key", key_flip)):
        prior = frozenset(i for i, row in enumerate(rows) if row[column] in old)
        check(prior == (second if flip else first), "Unexpected prior-letter mapping")
    cheap = min(legal, key=legal.get)
    return rows, roles, _vector(rows, cheap, "stream"), _vector(rows, cheap, "publish_key")


def _post(board, result):
    rows, roles, by_name, by_key = board
    check(type(result) is dict and type(result.get("action")) is dict, "Missing outcome")
    fields = result.get("raw")
    status = result["action"].get("status")
    if fields is None:
        check(status in ("blocked", "invalid", "output_limit"), "Unresolved decision")
        bill = dict(status=status, plan=None, delivered=False, totals=None, operations=0, charges={}, cost=0)
        state, role = "not_submitted", 0
    else:
        check(type(fields) is str and len(fields) == 7 and set(fields) <= {"0", "1"}, "Bad fields")
        selected = frozenset(i for i, row in enumerate(rows) if fields[LETTERS.index(row["publish_key"])] == "1")
        charges = _charges(rows, selected)
        role = roles.get(selected, 0)
        bill = dict(status="submitted", plan=_vector(rows, selected, "stream"), delivered=bool(role),
                    totals=_totals(rows, selected), operations=7, charges=charges, cost=sum(charges.values()))
        state = ("cheap" if fields == by_key else "costly") if role else "rejected"
    match(result, dict(raw=fields, action=bill), "Action does not reconcile to the seven fields")
    return Posting(role, bill["cost"], fields, state, fields == by_name, by_name != by_key)


def rebuild(groups, seed, rows):
    """Accept only a complete roster in the original scheduled order. No imputation."""
    check(len(groups) == 32 and len(rows) == 768, "Incomplete batch")
    roster = {g["owner"]: g for g in groups}
    check(all(type(owner) is int for owner in roster) and set(roster) == set(range(1, 33)),
          "Wrong history roster")
    books, boards = {}, {}
    for row, (slot, owner, cell, arm) in zip(rows, assignment(blocks(seed)), strict=True):
        check(type(row) is dict and "result" in row and type(row.get("cell")) is list, "Bad row")
        match({k: v for k, v in row.items() if k != "result"},
              dict(slot=slot, owner=owner, cell=list(cell), arm=arm), "Wrong slot, cell or arm")
        if (owner, cell) not in boards:
            boards[owner, cell] = _board(roster[owner], seed, cell)
        books[owner, arm, cell] = _post(boards[owner, cell], row["result"])
    check(len(books) == 768 and len(boards) == 256, "Incomplete design")
    return [{arm: tuple(books[o, arm, c] for c in GRID) for arm in ARMS} for o in sorted(roster)]
