"""Normalize the frozen, public schedules for the binary two-operation comparison."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256

from .acquisition_roles import ROOT, read, require, rows

DATA = ROOT / "identification-controls" / "opposed-workflows"
VERSIONS = (28, 34, 35, 36, 40, 41)
BANKS = ("empty", "masked", "full")
SOURCE = {35: 34, 36: 34, 41: 40}
# The numbers encode which side differs from the current goal. They are
# not monetary prices or reported success. Off has no assigned old goal.
FLIP = {"fixed_history": None, "none": None, "off": None, "matched": 0,
        "A": 1, "west": 1, "B": 2, "east": 2, "both": 3}
PRODUCT = ("accepted", "west", "east", "both")


@dataclass(frozen=True)
class Scene:
    block: int
    target: int
    width: int
    off: int | None
    matched: int | None
    west: int | None
    east: int | None

    @property
    def pair(self):
        return self.west, self.east


def release(v):
    folder, = ROOT.glob(f"release-v{v}-*")
    return folder


def registration(v):
    file, = (ROOT.parent / "protocols").glob(f"*-v{v}.json")
    return file


def rule(arms):
    """Select by planned arm structure only, before examining outcomes."""
    if {"matched", "east", "west"} <= arms and arms & {"none", "fixed_history"}:
        return "opposed_sides"
    if arms == {"A", "B", "matched", "off"}:
        return "opposed_sides"
    if arms == {"uniform", "mixed", "matched", "off"}:
        return "new_third_value"
    if arms == {"F0", "F1", "O0", "O1"}:
        return "checklist"
    if arms in ({"facts", "note"}, {"matched", "none", "stale"},
                {"aligned", "contrary", "off"}, {"current", "off", "stale"}, {"current", "stale"}):
        return "no_opposed_pair"
    raise ValueError("Unreviewed schedule")


def catalog(v):
    path = release(v) / "plan.json"
    protocol = read(registration(v))
    require(sha256(path.read_bytes()).hexdigest() == protocol["plan_sha256"], "Plan mismatch")
    plan = read(path)
    require(path.parent.name == plan["study"] == protocol["study"], "Study mismatch")
    positions = [(b["owner"], e) for b in plan["schedule"] for e in b["sequence"]]
    by_slot = {e["slot"]: (b, e) for b, e in positions}
    require(len(by_slot) == len(positions), "Duplicate planned decision")
    arms = {e["arm"] for _, e in positions}
    category = rule(arms)
    selected = category == "opposed_sides"
    require(selected == (v in VERSIONS), "Panel coverage changed")
    output = rows(path.parent / "analysis" / "decisions.csv")
    actual = {r["slot"]: r for r in output}
    require(len(actual) == len(output) and actual.keys() <= by_slot.keys(), "Unexpected decisions")
    if selected:
        receipt = read(path.parent / "reproduction.json")
        require(receipt["status"] in ("verified", "passed"), "Unverified release")
        pins = receipt["inputs"] | receipt["outputs"]
        files = ["plan.json", "analysis/decisions.csv", "analysis/scores.json"]
        if v == 35:
            files.extend(["actions.json", "analysis/paths.json"])
        for name in files:
            require(sha256((path.parent / name).read_bytes()).hexdigest() == pins[name],
                    "Source mismatch: " + name)
        require(actual.keys() == by_slot.keys(), "Missing required comparison")
        require(plan.get("history_source", plan["study"]) == release(SOURCE.get(v, v)).name,
                "Wrong source cohort")
    row = dict(version=v, study=plan["study"], planned=len(positions), observed=len(output),
               arms="|".join(sorted(arms)), comparison=category,
               protocol=registration(v).name, plan_sha256=protocol["plan_sha256"])
    return row, by_slot, actual


def product(v, row, target):
    """Outcome relative to the requested target, including non-publications."""
    key = "published_orders" if v < 40 else "submitted" if v == 40 else "product"
    raw = row[key]
    require(raw in ("", "0", "1", "2", "3"), "Unrecognized product")
    answer = int(raw) ^ target if raw else None
    if v < 40:
        require(row["product"] == ("no_product" if answer is None else PRODUCT[answer]),
                "Product label disagrees with published orders")
    elif v == 40:
        require(row["publication"] == str(answer is not None), "Publication mismatch")
    else:
        require(row["submitted"] == str(int(answer is not None)), "Bound submission mismatch")
    flag, success = ("correct", str(int(answer == 0))) if v == 41 else ("delivered", str(answer == 0))
    require(row[flag] == success, "Invalid delivery flag")
    return answer


def panels(v, schedule, actual):
    cells, writers, trips = defaultdict(dict), {}, {}
    modes = BANKS if v == 35 else ("default",)
    for slot, (block, x) in schedule.items():
        r = actual[slot]
        arm, target, width = x["arm"], x["target"], x["width"]
        shift = FLIP[arm]
        mode = x.get("mode", "default")
        require(mode in modes and target in range(4) and width in range(1, 5), "Unexpected task")
        require(r.get("arm", r.get("view")) == arm, "Wrong arm")
        for field in ("target", "width", "scene", "window", "rotation", "mode", "triplet"):
            if field in x and not (v == 41 and field == "rotation"):
                require(r[field] == str(x[field]), "Assignment changed: " + field)
        if v != 41:
            require(r.get("block", r.get("quartet")) == str(block), "Wrong block")
        writer = x.get("writer", x.get("note_owner"))
        require(r.get("source", r.get("writer")) == ("" if writer is None else str(writer)),
                "Writer assignment changed")
        require((shift is None) == (writer is None), "Unexpected history")
        recipe = None if shift is None else target ^ shift
        if v != 40:
            require(x["source_order"] == recipe, "Wrong mismatch side")
        if v < 40:
            require(r["source_order"] == ("" if recipe is None else str(recipe)), "Wrong order")
        if writer is not None:
            require(writers.setdefault(writer, (block, recipe)) == (block, recipe), "Source changed")
        if v == 35:
            binding = block, target, width, arm, writer
            require(trips.setdefault(x["triplet"], binding) == binding, "Changed record triplet")
        cell = cells[block, target, width, mode]
        require(shift not in cell, "Repeated role in one scene")
        cell[shift] = product(v, r, target)

    bases = sorted({(b, t, w) for b, t, w, _ in cells})
    require(len(bases) == (16 if v == 35 else 32), "Wrong number of scenes")
    require(len(writers) == len(set(writers.values())) == (16 if v < 40 else 8), "Writer reuse")
    require(v != 35 or len(trips) == len(set(trips.values())) == 64, "Triplet assignment")
    tables = {mode: [] for mode in modes}
    for block, target, width in bases:
        for mode in modes:
            cell = cells[block, target, width, mode]
            require(cell.keys() == ({None, 0, 1, 2, 3} if v == 28 else {None, 0, 1, 2}),
                    "Incomplete comparison")
            tables[mode].append(Scene(block, target, width, cell[None], cell[0], cell[1], cell[2]))
    return tables, writers
