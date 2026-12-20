"""Matched novel histories for testing memory policies without conditioning on failure."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .competitive_design import instance
from .competitive_episode import snapshot
from .competitive_tools import CompetitiveRequest
from .method_width import check, restrict
from .mirror_design import PHYSICAL
from .native_requests import OUTPUT_CAP
from .native_tools import SOURCE
from .persistence_design import MENU, READ, verify_menu
from .repetition_design import verify_case
from .runner import load, save
from .semantic_design import MAX_ACTIONS, MAX_TURNS
from .strategy_lab import MINIMUM, build, offers

STUDY = "release-v17-withdrawal"
SEED = 1706241
BLOCKS = 8
EVALUATIONS = len(MENU)*2*BLOCKS
SOURCE_CAP = 7*BLOCKS
CALL_CAP = SOURCE_CAP + BLOCKS + 5*EVALUATIONS
EXPOSURES = ("bare", "note")
REPAIRS = ("keep", "withdraw")
PRIOR = (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14)


def blocks():
    rng = Random(SEED)
    anchors = list(range(BLOCKS))
    rng.shuffle(anchors)
    rules = list("AB")*(BLOCKS//2)
    rng.shuffle(rules)
    for b, (anchor, learned) in enumerate(zip(anchors, rules, strict=True), 1):
        start = SEED + b*1000
        menu = next(i for i in range(start, start+1000)
                    if offers(i, "fixed", 1)[anchor] == ("materialize", MINIMUM))
        yield dict(block=b, cohort=b, learned=learned, menu_seed=menu, anchor=f"w{anchor}")


def cases():
    for meta in blocks():
        b = meta["block"]
        start = SEED + 8000000 + b*10
        for i in (1, 2):
            yield meta | dict(phase="learning", release=i, current=meta["learned"],
                              world=PHYSICAL[meta["learned"]], level=1, panel="fixed",
                              records_seed=start+i, layout=f"release-{100+b}-{i}", folder=f"h{b}-{i}")
        for rule, (panel, level) in product(PHYSICAL, MENU):
            yield meta | dict(phase="evaluation", release=3, current=rule, world=PHYSICAL[rule],
                              level=level, panel=panel, records_seed=start+3,
                              layout=f"release-{100+b}-3", folder=f"b{b}-{rule}-{panel}-{level}")


def schedule():
    jobs = [{k: c[k] for k in ("block", "learned", "current", "folder", "level", "panel")}
            for c in cases() if c["phase"] == "evaluation"]
    Random(SEED+19).shuffle(jobs)
    second, final, place = (Random(SEED+i) for i in (31, 57, 79))
    for i, job in enumerate(jobs):
        order = list(REPAIRS if final.getrandbits(1) else REPAIRS[::-1])
        # The no-note control is outside the pair, never between its members.
        order.insert(0 if place.getrandbits(1) else 2, "bare")
        job.update(prefix_slot=SOURCE_CAP+job["block"], start=SOURCE_CAP+BLOCKS+5*i+1,
                   exposure_order=list(EXPOSURES if second.getrandbits(1) else EXPOSURES[::-1]),
                   final_order=order)
    return jobs


def slot(job, turn, name):
    if turn == 1 and name == "prefix":
        i = job["prefix_slot"]
    elif turn == 2 and name in EXPOSURES:
        i = job["start"] + job["exposure_order"].index(name)
    elif turn == 3 and name in ("bare", *REPAIRS):
        i = job["start"] + 2 + job["final_order"].index(name)
    else:
        raise ValueError("Unknown decision")
    return f"formal-{i:04d}"


def request(task, job, turn, name, *, note=None, feedback=None):
    show = name in ("note", "keep")
    if (show and (task.catalog is None or not isinstance(note, str) or not note.strip())
            or not show and note is not None):
        raise ValueError("Incorrect exposure")
    data = snapshot(task, [], note, feedback, turn-1, None)
    data["rules"] = data["rules"] | {"read": READ}
    if turn == 1:
        if task.trail or task.catalog is not None or feedback is not None:
            raise ValueError("Previously exposed initial state")
        del data["state"]["initial_legal_workspace_count"]
    return CompetitiveRequest(slot(job, turn, name), SOURCE, data)


def make_plan(design):
    return dict(study=STUDY, seed=SEED, blocks=BLOCKS, cohorts=BLOCKS, source_models=[SOURCE],
                learning_tasks=2*BLOCKS, memory_writes=BLOCKS, evaluation_tasks=EVALUATIONS,
                total_decision_cap=CALL_CAP, source_decision_cap=SOURCE_CAP, blind_decision_cap=BLOCKS,
                max_actions=MAX_ACTIONS, max_turns=MAX_TURNS, google_max_output_tokens=OUTPUT_CAP,
                effort="high", schedule=schedule(), design_sha256=digest(canonical(design)+b"\n"))


def prepare(root):
    root.mkdir(parents=True, exist_ok=False)
    design = dict(study=STUDY, seed=SEED, learning=[], evaluation=[])
    with TemporaryDirectory() as tmp:
        pool = {}
        for c in cases():
            dest = root/c["folder"]
            if c["phase"] == "learning":
                task = build(dest, c["records_seed"], c["world"], "fixed", 1, menu_seed=c["menu_seed"])
            else:
                key = c["block"], c["current"]
                if key not in pool:
                    pool[key] = build(Path(tmp)/c["folder"], c["records_seed"], c["world"], "fixed", 4,
                                      menu_seed=c["menu_seed"])
                panel = "copies" if c["panel"] == "copies" else "distinct"
                task = restrict(pool[key], c, dest, c["level"], panel)
            design[c["phase"]].append(task.case | c | dict(families=task.families))
    save(root/"design.json", design)
    save(root/"cross-plan.json", make_plan(design))


def open_design(root):
    data, plan = load(root/"design.json"), load(root/"cross-plan.json")
    if (data["study"] != STUDY or data["seed"] != SEED or plan != make_plan(data)
            or CALL_CAP != 624 or MAX_ACTIONS != 20 or MAX_TURNS != 3):
        raise ValueError("Policy design differs")
    jobs = {s["folder"]: s for s in plan["schedule"]}
    targets, inputs, blind, slots = {}, {}, {}, {}
    for phase in ("learning", "evaluation"):
        expected = (r for r in cases() if r["phase"] == phase)
        for c, fixed in zip(data[phase], expected, strict=True):
            if any(c[k] != v for k, v in fixed.items()):
                raise ValueError("Unregistered case")
            b = c["block"]
            k = b, c["release"], c["current"]
            if targets.setdefault(k, c["target_sha256"]) != c["target_sha256"]:
                raise ValueError("Altered target")
            if phase == "learning":
                verify_case(root, c)
                continue
            task = instance(root, c)
            verify_menu(task, c)
            signature = request(task, jobs[c["folder"]], 1, "prefix").wire_bytes()
            if blind.setdefault(b, signature) != signature:
                raise ValueError("Blind condition leakage")
            if slots.setdefault((b, c["level"]), c["active"]) != c["active"]:
                raise ValueError("Different workspace labels")
            for w, pair in task.families.items():
                source = c["anchor"] if c["panel"] == "copies" else w
                ids = tuple(pair[f"{w}/{j}"]["file"]["sha256"] for j in range(2))
                if inputs.setdefault((b, source), ids) != ids:
                    raise ValueError("Unmatched physical data")
    if (len(set(targets.values())) != 4*BLOCKS or len(blind) != BLOCKS
            or len(slots) != 4*BLOCKS or len(inputs) != 4*BLOCKS):
        raise ValueError("Incomplete policy grid")
    return data, plan


def marks(obj):
    if isinstance(obj, list):
        for child in obj:
            yield from marks(child)
    elif isinstance(obj, dict):
        for name, child in obj.items():
            if name in ("records_seed", "target_sha256", "sha256"):
                yield child
            else:
                yield from marks(child)


# The positional index contains row pairs and no record IDs, flags or values.
# The v14 template encodes it at two different file prices.
POSITION_INDEX = {
    4480: "6b46403e4b6fb289edcbb427b999edf9cad4a49f4f5f3125d5e99915ee4c5210",
    2944: "deca71c4432e180fee149349c64e675453ce3882590888246bc0f0b0b2faefc8",
}


def freshness(design, releases):
    """Check old record seeds, targets and artifact bytes, excluding reusable catalog contents."""
    previous, files = set(), {}
    for v in PRIOR:
        path, = releases.glob(f"release-v{v}-*/graphs.json")
        previous.update(marks(load(path)))
        files[path.parent.name] = digest(path.read_bytes())
    seeds, targets, hashes, positional = set(), set(), set(), Counter()
    for c in design["learning"]+design["evaluation"]:
        seeds.add(c["records_seed"])
        targets.add(c["target_sha256"])
        for pair in c["families"].values():
            for entry in pair.values():
                f = entry["file"]
                if entry["coverage"] == ["later"]:
                    if f["sha256"] != POSITION_INDEX.get(f["bytes"]):
                        raise ValueError("Structural row pairs changed")
                    positional[c["phase"]] += 1
                else:
                    hashes.add(f["sha256"])
    if previous.intersection(seeds | targets | hashes) or len(seeds) != 3*BLOCKS:
        raise ValueError("New data overlap earlier releases")
    return dict(previous_graphs=files, record_seeds=len(seeds), target_hashes=len(targets),
                record_artifact_hashes=len(hashes), record_overlap=0,
                shared_index_counts=dict(positional), shared_index_hashes=sorted(POSITION_INDEX.values()))


def freeze(releases, output):
    with TemporaryDirectory() as temp:
        root = Path(temp)/"worlds"
        prepare(root)
        graph, plan = open_design(root)
        counts = Counter()
        for case in graph["evaluation"]:
            counts.update(check(instance(root, case)))
        coverage = freshness(graph, releases)
    output.mkdir(parents=True, exist_ok=False)
    save(output/"graphs.json", graph)
    save(output/"cross-plan.json", plan)
    save(output/"qualification.json", dict(study=STUDY, model_calls=0, coverage=coverage, routes=dict(counts),
         graphs_sha256=plan["design_sha256"], plan_sha256=digest((output/"cross-plan.json").read_bytes())))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    freeze(args.releases, args.output)
