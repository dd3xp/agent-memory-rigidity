"""Vary only permission to read alternatives after an actual, still repairable rejection."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .competitive_episode import completion
from .localization_design import INPUTS, PARENT, SOURCE, certify, reconstruct
from .runner import save
from .semantic_design import OPERATION_FEE, RECIPE

STUDY = "release-v16-repair-access"
SEED = 1670263
SITES = 54
CALL_CAP = 4*SITES
ACCESS = ("local", "open")
NOTES = ("keep", "withdraw")
RULE = ("For new reads after this rejection, read_permissions overrides the earlier catalog. "
        "1 permits reads and 0 forbids reads. Unlisted workspaces remain unavailable. "
        "All other actions and charges are unchanged.")


def permissions(task, mode):
    if mode not in ACCESS or task.workspace not in task.case["active"]:
        raise ValueError("Unknown permission or missing current workspace")
    return {name: int(mode == "open" or name == task.workspace) for name in sorted(task.case["active"])}


def restrict_reads(task, mode):
    """Fork the executable graph. Keep prior receipts, original catalog and staged data intact."""
    fork = deepcopy(task)
    allowed = [w for w, flag in permissions(task, mode).items() if flag]
    fork.case["active"] = allowed
    families = {w: fork.families[w] for w in allowed}
    fork.layout["variants"][fork.case["world"]]["families"] = families
    fork.case["families"] = families
    return fork


def admission(sites):
    single, eligible = [], {}
    for name, site in sorted(sites.items()):
        task, job, _ = site
        menu = {w["workspace"] for w in task.catalog["verified_workspaces"]}
        if (set(task.families) != set(task.case["active"]) or menu != set(task.families)
                or len(menu) != job["level"] or task.workspace not in menu):
            raise ValueError("Catalog does not match the executable graph")
        if len(menu) == 1:
            if permissions(task, "open") != permissions(task, "local"):
                raise ValueError("Single-workspace negative control changed")
            single.append(name)
        else:
            eligible[name] = site
    if len(single) != 6 or len(eligible) != SITES:
        raise ValueError("Changed parent population")
    return eligible, single


def position_groups(eligible):
    """Pair within block and rule first, matching width when possible, then pair leftovers."""
    groups = defaultdict(list)
    for name, (_, job, _) in eligible.items():
        groups[job["block"], job["current"]].append((job["level"], job["panel"], name))
    pairs, left = [], []
    for k in sorted(groups):
        members = sorted(groups[k])
        by_width = defaultdict(list)
        for level, panel, name in members:
            by_width[level].append(name)
        rest = []
        for pair in by_width.values():
            if len(pair) == 2:
                pairs.append(tuple(pair))
            elif len(pair) == 1:
                rest.extend(pair)
            else:
                raise ValueError("Unexpected menu types")
        while len(rest) >= 2:
            pairs.append(tuple(rest[:2]))
            del rest[:2]
        left.extend(rest)
    pairs.extend(zip(left[::2], left[1::2], strict=True))
    if sorted(n for pair in pairs for n in pair) != sorted(eligible):
        raise ValueError("Assignment is incomplete")
    return pairs


def positions(eligible):
    """Three independent order draws per group. Opposite positions at the two sites."""
    names = sorted(eligible)
    Random(SEED).shuffle(names)
    streams = [Random(SEED+i) for i in (1, 2, 3)]
    orders = {}
    for group, pair in enumerate(position_groups(eligible), 1):
        coins = [r.randrange(2) for r in streams]
        for j, name in enumerate(pair):
            orders[name] = group, [v ^ j for v in coins]
    for i, name in enumerate(names):
        group, (visibility, keep, withdraw) = orders[name]
        seq = []
        for n in (visibility, 1-visibility):
            first = (keep, withdraw)[n]
            for a in (first, 1-first):
                seq.append(dict(slot=f"formal-{4*i+len(seq)+1:04d}", note=NOTES[n], access=ACCESS[a]))
        yield name, group, seq


def make_plan(sites):
    eligible, single = admission(sites)
    schedule = []
    for name, group, seq in positions(eligible):
        task, job, parent = eligible[name]
        info = {k: job[k] for k in ("folder", "level", "panel", "block", "current")}
        schedule.append(info | certify(task) | dict(position_group=group,
                        parent_sha256=parent["parent_sha256"], note_sha256=parent["note_sha256"],
                        context_sha256=parent["gate"]["shared_sha256"], sequence=seq,
                        permissions={m: permissions(task, m) for m in ACCESS}))
    return dict(study=STUDY, seed=SEED, parent_commit=PARENT, inputs=INPUTS, model=SOURCE,
                sites=SITES, excluded_singletons=single, total_decision_cap=CALL_CAP,
                permission_rule=RULE, schedule=schedule)


def verify_graph(task):
    """Exercise both orders everywhere. A forbidden alternate must fail before its first read."""
    spec = certify(task)
    expected = RECIPE[task.case["contract"]]
    methods = {r["workspace"]: r["kind"] for r in task.catalog["verified_workspaces"]}
    checked = Counter()
    for mode in ACCESS:
        fork = restrict_reads(task, mode)
        if (fork.observation() != task.observation() or fork.catalog != task.catalog
                or fork.trail != task.trail or fork.staged != task.staged
                or completion(fork, 1) != dict(actions=2, additional_work=OPERATION_FEE)):
            raise ValueError("Permissions changed the shared state or the best feasible cost")
        quick = deepcopy(fork)
        quick.apply([[spec["method"], expected], ["publish"]])
        if not quick.published or quick.actions_used-task.actions_used != 2:
            raise ValueError("Missing direct correction")
        checked["direct_repairs"] += 1
        for name, method in methods.items():
            for order in RECIPE.values():
                alt = deepcopy(fork)
                trace = alt.apply([["reset"], ["read", name+"/0"], ["read", name+"/1"],
                                   [method, order], ["publish"]])
                if mode == "local" and name != task.workspace:
                    if (len(trace) != 2 or trace[-1].get("reason") != "artifact_unavailable"
                            or alt.published or alt.artifact_bytes != task.artifact_bytes):
                        raise ValueError("An alternate read affected the restricted graph")
                    checked["blocked_plans"] += 1
                else:
                    if (len(trace) != 5 or trace[3]["status"] != "materialized"
                            or alt.published != (order == expected)
                            or alt.operation_work-task.operation_work != OPERATION_FEE
                            or alt.artifact_bytes-task.artifact_bytes != 5888):
                        raise ValueError("Unexpected method, order or cost")
                    checked["legal_plans"] += 1
    return checked


def freeze(parent, output):
    with TemporaryDirectory() as tmp:
        sites = reconstruct(parent, Path(tmp)/"worlds")
        plan = make_plan(sites)
        checks = Counter()
        for task, _, _ in sites.values():
            checks.update(verify_graph(task))
        rows = plan["schedule"]
        stats = dict(study=STUDY, offline=True, model_calls=0, checks=dict(checks),
                     admission=len(rows), singletons=len(plan["excluded_singletons"]),
                     groups=len(position_groups(admission(sites)[0])),
                     histories=len({r["note_sha256"] for r in rows}),
                     plan_sha256=digest(canonical(plan)+b"\n"))
        for k in ("block", "current", "level", "panel"):
            stats[k] = dict(Counter(str(r[k]) for r in rows))
    output.mkdir(exist_ok=False, parents=True)
    save(output/"plan.json", plan)
    save(output/"qualification.json", stats)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    freeze(args.parent, args.output)
