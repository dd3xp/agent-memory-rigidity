"""Delivery-gap bounds allowing only previously invalid terminals to change."""
from collections import defaultdict
import csv
from hashlib import sha256
from pathlib import Path
import sys


STUDIES = {
    21: ("incumbent", 192),
    22: ("reminder", 288),
    23: ("rebuild", 252),
    24: ("availability", 288),
    25: ("producer", 240),
}
ROOT = Path(__file__).resolve().parent / "benchmark-results"


def score_gap(pairs):
    """Enumerate compatible outcome pairs within a slot, then sum both extrema."""
    low = high = 0
    hits = dict(note=0, control=0)
    invalid = dict(note=0, control=0)
    for note, control in pairs:
        for key, (correct, bad) in (("note", note), ("control", control)):
            if bad and correct:
                raise ValueError("A grammar failure cannot deliver")
            hits[key] += correct
            invalid[key] += bad
        def possible(v):
            return (0, 1) if v[1] else (int(v[0]),)
        options = [a-b for a in possible(note) for b in possible(control)]
        low += min(options)
        high += max(options)
    gap = hits["note"] - hits["control"]
    if (low, high) != (gap-invalid["control"], gap+invalid["note"]):
        raise ValueError("Outcome enumeration and closed form disagree")
    return dict(n=len(pairs), delivered_note=hits["note"], delivered_control=hits["control"],
                invalid_note=invalid["note"], invalid_control=invalid["control"],
                gap=gap, low=low, high=high)


def read_evidence(version, folder, expected):
    source = ROOT / f"release-v{version}-{folder}" / "analysis" / "decisions.csv"
    with source.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != expected or len({r["slot"] for r in rows}) != expected:
        raise ValueError("Lost or duplicated records")
    groups = defaultdict(lambda: defaultdict(dict))
    controls = ("facts", "record") if version in (22, 23) else ("facts",)
    for row in rows:
        side = row["goal"]
        if (row["delivered"] not in ("True", "False") or row["terminal"] not in ("invalid", "execute")
                or side not in ("neither", "east", "west")):
            raise ValueError("Unexpected terminal or assignment")
        invalid = row["terminal"] == "invalid"
        if invalid and (int(row["actions"]) or int(row["work"])):
            raise ValueError("A failed parse incurred action costs")
        view, _, subtype = row["arm"].partition("_")
        if version == 25 and row["width"] == "1":
            if subtype != "a":
                raise ValueError("Unassigned producer")
            subtype = "single"
        state = ("stable" if side == "neither" else "changed", subtype or folder)
        match = (row["history"], row["group"], row["width"], side)
        pair = groups[state][match]
        if view in pair:
            raise ValueError("Repeated exposure in a matched state")
        pair[view] = (row["delivered"] == "True", invalid)
    for (target, context), matched in sorted(groups.items()):
        if any(set(p) != {"note", *controls} for p in matched.values()):
            raise ValueError("An exposure is missing")
        for name in controls:
            pairs = [(p["note"], p[name]) for p in matched.values()]
            yield dict(version=version, context=context, target=target, control=name,
                       **score_gap(pairs), input_sha256=sha256(source.read_bytes()).hexdigest())


def all_bounds():
    return [item for v, (folder, expected) in STUDIES.items() for item in read_evidence(v, folder, expected)]


if __name__ == "__main__":
    table = all_bounds()
    out = csv.DictWriter(sys.stdout, list(table[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(table)
