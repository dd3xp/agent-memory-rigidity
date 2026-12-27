"""Join two closed public experiments by task and author, without reading any model text."""

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from . import compvis32_design as old, facts33_design as new
from .compvis32_score import cohort, score_item
from .conflict30_public import terminal_product
from .split_release import PAIRS


ROOT = Path("research/benchmark-results")
SPEC = ROOT/"identification-controls/paired-submission-flow/design.json"
STATES = "TJON"
ROLES = ("stale", "current")
KEY = ("scene", "side", "visible", "width", "menu_seed", "incumbent", "target",
       "rotation", "heldout", "anchor_rank")
LABELS = dict(target="T", opposite="J", absent="N", direct="O", repeat="O", both_wrong="O")
SUNK = 13056
MINIMUM = 12288


def require(ok):
    if not ok:
        raise ValueError("Unmatched task, outcome or conservation check")


@dataclass(frozen=True)
class Result:
    label: str
    work: int
    efficient: bool
    status: str
    first_rejection: bool
    executed: int

    def j(self):
        return int(self.label == "J")

    def t(self):
        return int(self.label == "T")


def load(p):
    return json.loads(p.read_bytes())


def index(records):
    data = {r["slot"]: r for r in records}
    require(len(data) == len(records))
    return data


def decode(group, r, action, archived, row):
    """Replay only finite commands and separately decode the absolute product."""
    require(action["slot"] == row["slot"] == r["slot"])
    require(action["terminal"] == archived["terminal"] == row["terminal"])
    record = dict(**r, commands=action["commands"], outcome=archived)
    out = score_item(group, record)
    submitted, work, steps = terminal_product(record)
    require((submitted, work, steps) == (out["submitted"], out["work"], out["steps"]))
    require(out["delivered"] == (submitted == r["target"]))
    require((out["route"] == "opposite") == (submitted == r["incumbent"] ^ 3))
    require(out["minimum"] == MINIMUM)
    path = archived["path"]
    tag = action["terminal"]
    if tag == "execute":
        tag = path[-1]["status"] if path else "empty"
    first = bool(path and path[0]["status"] == "rejected")
    if out["route"] == "opposite":
        require(path[-1]["action"] == "publish" and any(e["status"] == "materialized" for e in path))
    require(work == sum(e["cost"] for e in path))
    fields = dict(panel=group["owner"], visible=False, direction=r["side"], check="mismatch",
                  submitted=submitted, executed=steps, sunk=SUNK, minimum=MINIMUM,
                  work=work, total=work+SUNK, route=out["route"], efficient=out["efficient"],
                  delivered=out["delivered"], publication=bool(path and path[-1]["action"] == "publish"))
    fields.update({k: r[k] for k in ("arm", "writer", "scene", "incumbent", "target", "width", "rotation")})
    fields["display"] = "withheld" if "augmented" not in r else ("plus" if r["augmented"] else "facts")
    require(all(row[k] == ("" if v is None else str(v)) for k, v in fields.items()))
    return Result(LABELS[out["route"]], work, out["efficient"], tag, first, steps)


def contexts(base, plan, learned):
    records = load(base/"actions.json")
    require(records["study"] == plan["study"] and records["enrolled"] == learned)
    actions = index(records["decisions"])
    paths = load(base/"analysis/paths.json")
    with (base/"analysis/decisions.csv").open(encoding="utf-8-sig", newline="") as f:
        decisions = index(list(csv.DictReader(f)))
    require(set(paths) == set(actions) == set(decisions))
    slots = [r["slot"] for g in plan["schedule"] for r in g["sequence"]]
    require(set(slots) == set(actions) and len(slots) == len(set(slots)))
    mapping = {}
    for g in plan["schedule"]:
        for r in g["sequence"]:
            if r["visible"]:
                continue
            old.world_of(g["owner"], r)
            task = tuple(r[k] for k in KEY)
            key = (task, r["arm"], r["writer"], r.get("augmented"))
            require(key not in mapping)
            slot = r["slot"]
            mapping[key] = decode(g, r, actions[slot], paths[slot], decisions[slot])
    return mapping


def match(earlier, later, authors):
    """Resolve each baseline once, then share it across roles. Never pair by position."""
    require(len(earlier) == 96 and len(later) == 128)
    panels = {role: [] for role in ROLES}
    used = Counter()
    tasks = {k[0] for k in earlier}
    require(tasks == {k[0] for k in later} and len(tasks) == 32)
    for task in sorted(tasks):
        scene, _, hidden_display, _, _, incumbent, goal = task[:7]
        require(hidden_display is False)
        baseline = earlier[task, "off", None, None]
        for role in ROLES:
            writer, = [h for t, a, h, aug in earlier if t == task and a == role and aug is None]
            require(authors[writer] == (goal if role == "current" else incumbent ^ 3))
            require(goal != incumbent ^ 3)
            b = earlier[task, role, writer, None]
            c, d = (later[task, role, writer, flag] for flag in (False, True))
            panels[role].append((scene, writer, (baseline, b, c, d)))
            used[scene, writer, role] += 1
    require(len(used) == 64 and set(used.values()) == {1})
    for rows in panels.values():
        require(len({s for s, _, _ in rows}) == 16)
        require(Counter(w for _, w, _ in rows) == Counter({w: 4 for w in authors}))
    return panels


def counts(items):
    return dict(n=len(items), by_product={k: sum(x.label == k for x in items) for k in STATES},
                terminal=dict(Counter(x.status for x in items)),
                absent_status=dict(Counter(x.status for x in items if x.label == "N")),
                commands=sum(x.executed for x in items), first_rejections=sum(x.first_rejection for x in items),
                efficient=sum(x.efficient for x in items), paid=sum(x.work for x in items),
                failed_work=sum(x.work for x in items if not x.t()),
                delivered_work=sum(x.work for x in items if x.t()), prefix=len(items)*SUNK,
                total=sum(x.work+SUNK for x in items))


def table(seq, i, j):
    edges = Counter((a[i].label, a[j].label) for _, _, a in seq)
    return {x: {y: edges[x, y] for y in STATES} for x in STATES}


def flow(seq, i, j, k, m, before, after):
    selected = [(s, w, x) for s, w, x in seq if (x[i].label, x[j].label) == (before, after)]
    return dict(n=len(selected), files=len({s for s, _, _ in selected}),
                histories=len({w for _, w, _ in selected}), other_context=table(selected, k, m))


def contrasts(seq, measure):
    value = dict(J=Result.j, T=Result.t, work=lambda x: x.work)[measure]
    pieces = []
    for _, _, row in seq:
        a, b, c, d = map(value, row)
        pieces.append((b-a, d-c, b-d, c-a, (b-a)-(d-c)))
    result = {}
    for key, col in zip(("earlier", "later", "note_change", "control_change", "reduction"),
                        zip(*pieces, strict=True), strict=True):
        result[key] = dict(net=sum(col), positive=sum(i > 0 for i in col), negative=sum(i < 0 for i in col),
                           unchanged=col.count(0), increases=sum(i for i in col if i > 0),
                           decreases=-sum(i for i in col if i < 0))
    require(result["earlier"]["net"]-result["later"]["net"] == result["reduction"]["net"]
            == result["note_change"]["net"]+result["control_change"]["net"])
    return result


def summarize(rows):
    arms = {name: counts([x[i] for _, _, x in rows]) for i, name in enumerate("ABCD")}
    tables = {name: table(rows, *indexes) for name, indexes in
              (("AB", (0, 1)), ("CD", (2, 3)), ("BD", (1, 3)), ("AC", (0, 2)))}
    for (a, b), values in tables.items():
        require({k: sum(v.values()) for k, v in values.items()} == arms[a]["by_product"])
        require({k: sum(v[k] for v in values.values()) for k in STATES} == arms[b]["by_product"])
    subsets = {name+u+v: flow(rows, *indexes, u, v)
               for name, indexes in (("AB", (0, 1, 2, 3)), ("CD", (2, 3, 0, 1)))
               for u, v in (("T", "J"), ("J", "T"))}
    return dict(arms=arms, transitions=tables, subsets=subsets,
                contrasts={k: contrasts(rows, k) for k in ("J", "T", "work")})


def check_margins(out, before, after):
    for role in ROLES:
        summary = out[role]
        for key, label in (("A", "off"), ("B", role)):
            expected = Counter()
            for k, n in before["routes"][label].items():
                expected[LABELS[k]] += n
            require(dict(expected) == summary["arms"][key]["by_product"])
        cd = after["registered"]["transitions"] if role == "stale" else after["stable"]
        for u in STATES:
            for v in STATES:
                cells = sum(n for x, line in cd.items() for y, n in line.items()
                            if LABELS[x] == u and LABELS[y] == v)
                require(cells == summary["transitions"]["CD"][u][v])
    effect = out["stale"]
    require(effect["contrasts"]["J"]["earlier"]["net"] == before["excess_J"])
    require(effect["contrasts"]["J"]["later"]["net"] == after["registered"]["excess_j"])
    require(effect["subsets"]["ABTJ"]["n"] == before["lost_to_J"])
    require(effect["subsets"]["CDTJ"]["n"] == after["registered"]["lost_to_j"])
    require(out["stale"]["arms"]["A"] == out["current"]["arms"]["A"])


def derive():
    pins = load(SPEC)["pins"]
    require(all(sha256(Path(k).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == h
                for k, h in pins.items()))
    prev, curr = ROOT/old.STUDY, ROOT/new.STUDY
    a, b = [load(p/"plan.json") for p in (prev, curr)]
    require(old.check_plan(a) == b["source_plan_sha256"])
    new.check_plan(b)
    require(a["model"] == b["model"] and a["workspaces"] == b["workspaces"] == 4)
    require(a["actions_left"] == b["actions_left"] == 16 and b["acquisition"] == [])
    enrolled = load(prev/"actions.json")["enrolled"]
    require(cohort(a, enrolled) == [1, 2, 3, 4])
    writers = {h["lesson"]["owner"]: PAIRS.index(tuple(h["lesson"]["orders"])) for h in a["acquisition"]}
    require(len(writers) == 8)
    early, late = [contexts(p, plan, enrolled) for p, plan in ((prev, a), (curr, b))]
    panels = match(early, late, writers)
    out = {k: summarize(rows) for k, rows in panels.items()}
    check_margins(out, load(prev/"analysis/scores.json")["display_summary"]["withheld"],
                  load(curr/"analysis/scores.json"))
    out["unique"] = counts(list(early.values())+list(late.values()))
    out["coverage"] = dict(histories=8, files=16, directed_goals=32, shared_baseline=32,
                           per_execution_minimum=MINIMUM, per_execution_prefix=SUNK)
    for field in ("n", "commands", "paid", "total", "efficient", "failed_work", "prefix"):
        total = sum(arm[field] for key in ROLES for arm in out[key]["arms"].values())
        require(total-out["current"]["arms"]["A"][field] == out["unique"][field])
    return out


if __name__ == "__main__":
    print(json.dumps(derive(), ensure_ascii=True, sort_keys=True, indent=2))
