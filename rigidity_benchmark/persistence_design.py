"""Freeze matched acquisitions and voluntary inspection before varying method availability."""
from itertools import product
from random import Random
from tempfile import TemporaryDirectory
from pathlib import Path

from research.build_reuse import canonical, digest
from .competitive_design import instance
from .competitive_episode import snapshot
from .competitive_tools import CompetitiveRequest
from .method_width import restrict
from .mirror_design import LEVELS, PHYSICAL
from .native_requests import OUTPUT_CAP
from .native_tools import SOURCE
from .repetition_design import verify_case
from .runner import load, save
from .semantic_design import CONTRACT, MAX_ACTIONS, MAX_TURNS, read_packet
from .strategy_lab import MINIMUM, build, offers

STUDY = "release-v14-persistence"
SEED = 1458203
BLOCKS = 6
COHORTS = 2 * BLOCKS
SOURCE_CAP = 7 * COHORTS
MENU = (("shared", 1), *((p, k) for k in LEVELS[1:] for p in ("copies", "distinct")))
EVALUATIONS = len(MENU) * len(PHYSICAL) * BLOCKS
ARMS = ("bare", "aligned", "outdated")
LAST = ("withdraw", "keep")
SLOTS = 2 * len(ARMS) + 1
CALL_CAP = SOURCE_CAP + BLOCKS + SLOTS * EVALUATIONS
READ = ("Available workspaces are a subset of w0 through w7. Each available workspace has two "
        "files, /0 and /1. Use read wN/0 or read wN/1 with the actual digit for N. Read both in "
        "the same workspace to stage its inputs. Each read costs the file size and clears any "
        "computed candidate.")


def blocks():
    rng = Random(SEED)
    orders = ["AB", "BA"] * (BLOCKS // 2)
    rng.shuffle(orders)
    for b, (anchor, order) in enumerate(zip(rng.sample(range(8), BLOCKS), orders, strict=True), 1):
        start = SEED + 1000 * b
        menu_seed = next(i for i in range(start, start + 1000)
                         if offers(i, "fixed", 1)[anchor] == ("materialize", MINIMUM))
        yield dict(block=b, anchor=f"w{anchor}", menu_seed=menu_seed), order


def cases():
    for block, order in blocks():
        b = block["block"]
        for h, rule in enumerate(order, 2*b - 1):
            for release in (1, 2):
                yield block | dict(phase="learning", cohort=h, learned=rule, current=rule, panel="fixed",
                                   world=PHYSICAL[rule], level=1, release=release, layout=f"release-{b}-{release}",
                                   folder=f"h{h}-{release}", records_seed=SEED+5000000+10*b+release)
        for rule, (panel, level) in product(PHYSICAL, MENU):
            yield block | dict(phase="evaluation", current=rule, world=PHYSICAL[rule], release=3,
                               layout=f"release-{b}-3", folder=f"b{b}-{rule}-{panel}-{level}",
                               panel=panel, level=level, records_seed=SEED+5000000+10*b+3)


def schedule():
    """Slots identify positions. A second, independent coin orders the two final requests."""
    jobs = [{k: c[k] for k in ("block", "current", "world", "level", "panel", "layout", "folder")}
            for c in cases() if c["phase"] == "evaluation"]
    Random(SEED+19).shuffle(jobs)
    exposure, recovery = Random(SEED+31), Random(SEED+57)
    seen = set()
    for i, job in enumerate(jobs):
        order = list(ARMS)
        exposure.shuffle(order)
        b = job["block"]
        job.update(first_slot=SOURCE_CAP+b, second_start=SOURCE_CAP+BLOCKS+SLOTS*i+1,
                   permutation=order, final_pair=list(LAST if recovery.getrandbits(1) else LAST[::-1]),
                   blind_fallback=b not in seen, reader_model=SOURCE)
        seen.add(b)
    return jobs


def slot(job, turn, branch=None):
    if turn == 1 and branch is None:
        i = job["first_slot"]
    elif turn == 2 and branch in ARMS:
        i = job["second_start"] + job["permutation"].index(branch)
    elif turn == 3 and branch in ("bare", "aligned", *LAST):
        i = job["second_start"] + len(ARMS) + ["bare", "aligned", *job["final_pair"]].index(branch)
    else:
        raise ValueError("Invalid decision slot")
    return f"formal-{i:04d}"


def request(task, job, turn, branch=None, *, note=None, feedback=None):
    """The only pre-inspection variation across blocks is the public release identifier."""
    show = (turn == 2 and branch in ("aligned", "outdated")) or (turn == 3 and branch == "keep")
    if (show and (not isinstance(note, str) or not note.strip())) or (not show and note is not None):
        raise ValueError("Unexpected note visibility")
    if turn == 1 and (task.trail or feedback is not None or task.catalog is not None):
        raise ValueError("Blind state already exposed")
    if show and task.catalog is None:
        raise ValueError("Cannot introduce memory before voluntary inspection")
    data = snapshot(task, [], note, feedback, turn-1, None)
    data["rules"] = data["rules"] | {"read": READ}
    if turn == 1:
        del data["state"]["initial_legal_workspace_count"]
    return CompetitiveRequest(slot(job, turn, branch), SOURCE, data)


def make_plan(design):
    return dict(study=STUDY, seed=SEED, blocks=BLOCKS, cohorts=COHORTS, source_models=[SOURCE],
                learning_tasks=2*COHORTS, memory_writes=COHORTS, evaluation_tasks=EVALUATIONS,
                total_decision_cap=CALL_CAP, source_decision_cap=SOURCE_CAP, blind_decision_cap=BLOCKS,
                max_actions=MAX_ACTIONS, max_turns=MAX_TURNS, google_max_output_tokens=OUTPUT_CAP,
                effort="high", schedule=schedule(), design_sha256=digest(canonical(design)+b"\n"))


def prepare(root):
    root.mkdir(parents=True, exist_ok=False)
    design = dict(study=STUDY, seed=SEED, learning=[], evaluation=[])
    with TemporaryDirectory() as tmp:
        pools = {}
        for c in cases():
            dest = root/c["folder"]
            if c["phase"] == "learning":
                task = build(dest, c["records_seed"], c["world"], "fixed", 1, menu_seed=c["menu_seed"])
            else:
                key = c["block"], c["current"]
                if key not in pools:
                    pools[key] = build(Path(tmp)/c["folder"], c["records_seed"], c["world"], "fixed", 4,
                                       menu_seed=c["menu_seed"])
                panel = "distinct" if c["panel"] == "shared" else c["panel"]
                task = restrict(pools[key], c, dest, c["level"], panel)
            design[c["phase"]].append(task.case | c | {"families": task.families})
    plan = make_plan(design)
    save(root/"design.json", design)
    save(root/"cross-plan.json", plan)
    return plan


def verify_menu(task, c):
    catalog = read_packet(task.root, c["catalog"], compressed=True)
    active = []
    menu = []
    for i, (op, work) in enumerate(offers(c["menu_seed"], "fixed", c["level"])):
        if work != MINIMUM:
            continue
        name = f"w{i}"
        active.append(name)
        kind = "materialize" if c["panel"] == "copies" else op
        entries = task.families[name]
        artifacts = []
        for j in range(2):
            key = f"{name}/{j}"
            d = entries[key]["file"]
            packet = read_packet(task.root, d)
            if entries[key]["coverage"] != sorted(packet) or d["path"] != key:
                raise ValueError("Unmatched artifact")
            artifacts.append(dict(artifact=key, coverage=sorted(packet), bytes=d["bytes"]))
        menu.append(dict(workspace=name, kind=kind, artifacts=artifacts))
    if (c["contract"] != CONTRACT[c["world"]] or c["active"] != active or c["openness"] != len(active)
            or sorted(task.families) != active or catalog != dict(current_view_contract=c["contract"],
                                                                  verified_workspaces=menu)):
        raise ValueError("Availability or catalog mismatch")


def open_design(root):
    d, plan = load(root/"design.json"), load(root/"cross-plan.json")
    if (d["study"] != STUDY or d["seed"] != SEED or plan != make_plan(d)
            or CALL_CAP != 678 or MAX_TURNS != 3 or MAX_ACTIONS != 20):
        raise ValueError("Registration changed")
    jobs = {j["folder"]: j for j in plan["schedule"]}
    targets, data, blind, anchors = {}, {}, {}, {}
    for phase in ("learning", "evaluation"):
        for c, expected in zip(d[phase], (c for c in cases() if c["phase"] == phase), strict=True):
            if any(c[k] != v for k, v in expected.items()):
                raise ValueError("Wrong assignment")
            b = c["block"]
            key = b, c["release"], c["current"]
            if targets.setdefault(key, c["target_sha256"]) != c["target_sha256"]:
                raise ValueError("Unmatched targets")
            pair = b, c["release"], c["level"], c["panel"]
            if data.setdefault(pair, c["families"]) != c["families"]:
                raise ValueError("Different data for current rules")
            if phase == "learning":
                verify_case(root, c)
                continue
            task = instance(root, c)
            verify_menu(task, c)
            raw = request(task, jobs[c["folder"]], 1).wire_bytes()
            if blind.setdefault(b, raw) != raw:
                raise ValueError("Initial observation varies across conditions")
            for w, items in task.families.items():
                name = c["anchor"] if c["panel"] == "copies" else w
                hashes = tuple(items[f"{w}/{j}"]["file"]["sha256"] for j in range(2))
                if anchors.setdefault((b, name), hashes) != hashes:
                    raise ValueError("Shared route changed its data")
    if len(set(targets.values())) != 6*BLOCKS or len(blind) != BLOCKS or len(anchors) != 4*BLOCKS:
        raise ValueError("Incomplete grid")
    return d, plan
