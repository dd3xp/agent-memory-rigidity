"""When does the same note save a delivery and lose one after a one-field change?

A unit is a file panel and width with two uses of a note.
The two possible authors share the same controls. Never flip those controls
independently for separate authors.
"""
import csv
import json
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
from pathlib import Path

from .runner import save

# In this set the first two archives randomized full permutations by scene.
# The record panels support descriptive diagnostics, not the same swap test.
RELEASES = {
    27: ("crossed", "none", {"matched", "none", "stale"}),
    28: ("competing", "none", {"matched", "none", "east", "west", "both"}),
    34: ("common-records", "fixed_history", {"matched", "fixed_history", "east", "west"}),
    35: ("record-bank", "fixed_history", {"matched", "fixed_history", "east", "west"}),
    36: ("paired-examples", "fixed_history", {"matched", "fixed_history", "east", "west"}),
}


@dataclass(frozen=True)
class Arm:
    slot: str
    source: int | None
    order: int | None
    work: int
    site: str = ""
    method: str = ""

    @classmethod
    def read(cls, row, entry, panel):
        order = row["published_orders"]
        if order not in {"", "0", "1", "2", "3"}:
            raise ValueError("Unknown final order")
        source = entry["note_owner"]
        expected = dict(block=panel, source="" if source is None else source,
                        view=entry["arm"], width=entry["width"], rotation=entry["rotation"],
                        target=entry["target"], slot=entry["slot"])
        if "mode" in entry:
            expected["mode"] = entry["mode"]
        if any(row[k] != str(v) for k, v in expected.items()):
            raise ValueError("Result does not match its planned position")
        if (row["delivered"] != str(order == row["target"])
                or (row["product"] == "no_product") != (order == "")
                or int(row["work"]) < 0):
            raise ValueError("Inconsistent outcome")
        site, method = row["final_site"], row["final_method"]
        if (site not in {"", *(f"w{i}" for i in range(8))}
                or method not in {"", "materialize", "advance", "lookup", "anti_join"}
                or (order and not (site and method))):
            raise ValueError("Unrecognized workspace or method")
        return cls(row["slot"], source, int(order) if order else None, int(row["work"]),
                   site, method)


@dataclass(frozen=True)
class Scene:
    target: int
    ref: Arm
    matched: Arm
    stale: Arm

    def swap(self):
        return Scene(self.target, self.stale, self.matched, self.ref)


def classify(stable, changed):
    """Score one direction. Inputs may also be reassigned for a null draw."""
    old, new = stable.target, changed.target
    a, b = stable.ref.order, stable.matched.order
    c, d = changed.ref.order, changed.stale.order
    gain = a != old and b == old
    loss = c == new and d != new
    forward = gain and c == new and d == old
    reverse = gain and d == new and c == old
    # A necessary condition for a parameter-only change across all four paths.
    routes = {(p.site, p.method) for p in (stable.ref, stable.matched,
                                           changed.ref, changed.stale)}
    return dict(common_site_method=forward and a is not None and len(routes) == 1,
                opportunity=a != old and c == new, gain=gain, loss=loss,
                gain_loss=gain and loss, old_loss=c == new and d == old,
                forward=forward, reverse=reverse, signed=int(forward)-int(reverse),
                from_absent=forward and a is None, from_wrong=forward and a is not None)


def assignments(left, right):
    """Joint exchange of both ref/stale pairs, recomputing both eligibility gates."""
    return tuple(classify(a, b)["signed"] + classify(b, a)["signed"]
                 for a, b in product((left, left.swap()), (right, right.swap())))


def exact(groups):
    """Inclusive two-sided tail on the signed total, with non-symmetric clusters."""
    observed = 0
    counts = Counter({0: 1})
    for group in groups:
        if len(group) != 4 or sum(group) != 0:
            raise ValueError("Incomplete or uncentered reference swap")
        observed += group[0]
        updated = Counter()
        for k, n in counts.items():
            for score in group:
                updated[k + score] += n
        counts = updated
    extreme = sum(n for k, n in counts.items() if abs(k) >= abs(observed))
    return dict(signed=observed, assignments=counts.total(), extreme=extreme,
                two_sided_p=extreme/counts.total(),
                distribution=[[k, counts[k]] for k in sorted(counts)])


def scenes(panel, rows, width, baseline, views):
    edge = panel["edge"]
    if len(edge) != 2 or any(t not in range(4) for t in edge) or edge[0] ^ edge[1] not in (1, 2):
        raise ValueError("Need two matched targets one field apart")
    orders = dict(zip(panel["sources"], panel.get("contracts", edge), strict=True))
    if len(orders) != len(panel["sources"]) or len(set(orders.values())) != len(orders):
        raise ValueError("Invalid source identity")
    groups = {t: {} for t in edge}
    turns = set()
    for spec in panel["sequence"]:
        if spec["width"] != width:
            continue
        member = Arm.read(rows[spec["slot"]], spec, panel["owner"])
        if member.source is not None:
            expected = (spec["target"] if spec["arm"] == "matched" else spec.get("stale"))
            if (member.source not in orders
                    or orders[member.source] != spec.get("source_order", expected)):
                raise ValueError("Source never acquired this order")
        turns.add(spec["rotation"])
        group = groups[spec["target"]]
        if spec["arm"] in group:
            raise ValueError("Duplicate condition")
        group[spec["arm"]] = member
    if len(turns) != 1 or any(set(g) != views for g in groups.values()):
        raise ValueError("Missing condition or different rotations")
    result = []
    for goal, other in (edge, edge[::-1]):
        group = groups[goal]
        source = groups[other]["matched"].source
        rivals = [a for a in group.values() if a.source == source]
        if (source not in panel["sources"] or group[baseline].source is not None
                or orders[source] != other or len(rivals) != 1 or rivals[0] == group["matched"]):
            raise ValueError("Cannot match note identity across both goals")
        result.append(Scene(goal, group[baseline], group["matched"], rivals[0]))
    return tuple(result)


def totals(rows):
    keys = ("opportunity", "gain", "loss", "gain_loss", "old_loss", "forward",
            "reverse", "signed", "from_absent", "from_wrong", "common_site_method")
    return dict(n=len(rows), **{k: sum(r[k] for r in rows) for k in keys},
                forward_writers=sorted({r["writer"] for r in rows if r["forward"]}))


def study(folder, version, mode=None):
    _, baseline, views = RELEASES[version]
    pin = json.loads((folder/"reproduction.json").read_bytes())
    inputs = {"plan.json": pin["inputs"]["plan.json"],
              "analysis/decisions.csv": pin["outputs"]["analysis/decisions.csv"]}
    if pin["status"] not in {"verified", "passed"} or any(sha256((folder/k).read_bytes()).hexdigest() != h
                                        for k, h in inputs.items()):
        raise ValueError("Need the original verified study")
    schedule = json.loads((folder/"plan.json").read_bytes())["schedule"]
    with (folder/"analysis/decisions.csv").open(encoding="utf8", newline="") as f:
        data = list(csv.DictReader(f))
    rows = {r["slot"]: r for r in data}
    planned = [a for p in schedule for a in p["sequence"]]
    n = 8 if version == 27 else 4
    copies = 3 if version == 35 else 1
    per_panel = 2 if version == 35 else 4
    if (len(schedule) != n or len({p["heldout"] for p in schedule}) != n
            or {p["owner"] for p in schedule} != set(range(1, n+1))
            or len(rows) != len(data) or len(data) != len(planned)
            or len(planned) != n*2*per_panel*copies*len(views) or set(rows) != {a["slot"] for a in planned}):
        raise ValueError("Incomplete or duplicate decisions")
    pairs, groups = [], []
    panels = []
    for panel in schedule:
        subset = [s for s in panel["sequence"] if s.get("mode") == mode]
        widths = sorted({s["width"] for s in subset})
        if len(widths) != per_panel or not set(widths).issubset(range(1, 5)):
            raise ValueError("Unexpected method counts")
        panels.extend((dict(panel, sequence=subset), w) for w in widths)
    for panel, width in panels:
        left, right = scenes(panel, rows, width, baseline, views)
        groups.append(assignments(left, right))
        for u, v in [(left, right), (right, left)]:
            paths = [u.ref, u.matched, v.ref, v.stale]
            pairs.append(dict(panel=panel["owner"], width=width, writer=u.matched.source,
                              stable=u.target, changed=v.target, slots=[p.slot for p in paths],
                              work=[p.work for p in paths], products=[p.order for p in paths],
                              sites=[p.site for p in paths], methods=[p.method for p in paths],
                              **classify(u, v)))
    return dict(inputs=inputs, baseline=baseline, record_mode=mode, archived_decisions=len(data),
                selected_slots=len({k for pair in pairs for k in pair["slots"]}),
                totals=totals(pairs), by_width=[totals([r for r in pairs if r["width"] == i])
                                               for i in range(1, 5)],
                swap=exact(groups) if version in (27, 28) else None, pairs=pairs)


def analyze(root):
    studies = {}
    for version, (name, _, _) in RELEASES.items():
        for mode in (("empty", "masked", "full") if version == 35 else (None,)):
            key = str(version) if mode is None else f"{version}-{mode}"
            studies[key] = study(root/f"release-v{version}-{name}", version, mode)
    return dict(post_hoc=True, model_calls=0,
                path_order=["stable_ref", "stable_note", "changed_ref", "changed_same_note"],
                studies=studies)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.releases))
