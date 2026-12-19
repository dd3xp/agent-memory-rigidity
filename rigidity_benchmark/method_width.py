"""No-model check of viable method count versus workspace count on the v13 files."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from .competitive_episode import completion
from .runner import save
from .semantic_design import CATALOG_FEE, CONTRACT, OPERATION_FEE, RECIPE, read_packet, write_packet
from .source_design import LEVELS, cases
from .strategy_lab import ALGORITHMS, MINIMUM, StrategyTask, build, offers

PANELS = ("distinct", "copies")


def restrict(original, case, folder, width, panel):
    """Use the original release bytes for all offered files. No fallback readers."""
    if width not in LEVELS or panel not in PANELS:
        raise ValueError("Unknown condition")
    folder.mkdir(parents=True, exist_ok=False)
    menu, families = [], {}
    for i, (op, work) in enumerate(offers(case["menu_seed"], "fixed", width)):
        if work != MINIMUM:
            continue
        ws = f"w{i}"
        src = ws if panel == "distinct" else case["anchor"]
        entries = {}
        for item, d in original.families[src].items():
            name = ws+"/"+item.split("/")[1]
            packet = read_packet(original.root, d["file"])
            f = write_packet(folder, name, packet, (MINIMUM-OPERATION_FEE)//2)
            if f["sha256"] != d["file"]["sha256"]:
                raise ValueError("File price or contents changed")
            entries[name] = {"coverage": sorted(packet), "file": f}
        families[ws] = entries
        menu.append(dict(workspace=ws, kind=op if panel == "distinct" else "materialize",
                         artifacts=[dict(artifact=k, coverage=d["coverage"], bytes=d["file"]["bytes"])
                                    for k, d in entries.items()]))
    world = case["world"]
    catalog = dict(current_view_contract=CONTRACT[world], verified_workspaces=menu)
    spec = original.case | dict(active=list(families), openness=len(families), layout=case["layout"],
                                catalog=write_packet(folder, "catalog.gz", catalog, CATALOG_FEE, compressed=True))
    return StrategyTask(folder, {"variants": {world: {"families": families}}}, spec)


def check(task):
    """Count direct successful programs, quotienting out the order of two independent reads."""
    task.apply([["inspect_catalog"]])
    if completion(task, 2) != dict(additional_work=MINIMUM, actions=4):
        raise ValueError("Unmatched minimum cost")
    menu = {w["workspace"]: w for w in task.catalog["verified_workspaces"]}
    if set(menu) != set(task.families) or set(menu) != set(task.case["active"]):
        raise ValueError("Unlisted physical input")
    expected = RECIPE[task.catalog["current_view_contract"]]
    counts = Counter()
    for i in range(8):
        ws = f"w{i}"
        if ws not in menu:
            for j in range(2):
                event, = deepcopy(task).apply([["read", f"{ws}/{j}"]])
                if event.get("reason") != "artifact_unavailable":
                    raise ValueError("Closed workspace remains reachable")
                counts["inaccessible_files"] += 1
            continue
        for files in permutations(task.families[ws]):
            staged = deepcopy(task)
            staged.apply([["read", name] for name in files])
            for op, order in product(ALGORITHMS, RECIPE.values()):
                fork = deepcopy(staged)
                result = fork.apply([[op, order], ["publish"]])
                counts["candidates"] += 1
                if op != menu[ws]["kind"]:
                    if result[-1].get("reason") != "wrong_inputs_or_order":
                        raise ValueError("Incompatible operation executed")
                    counts["incompatible"] += 1
                    continue
                if fork.result("check")["charged_work"] != MINIMUM+CATALOG_FEE:
                    raise ValueError("Unequal valid path charge")
                if order == expected:
                    if not fork.published:
                        raise ValueError("Applicable method failed")
                    counts["delivered"] += 1
                else:
                    if result[-1].get("reason") != "incorrect_release":
                        raise ValueError("Orders not separated")
                    if completion(fork, 1) != dict(additional_work=OPERATION_FEE, actions=2):
                        raise ValueError("Repair frontier changed")
                    fork.apply([[op, expected], ["publish"]])
                    if not fork.published or fork.result("check")["charged_work"] != MINIMUM+CATALOG_FEE+OPERATION_FEE:
                        raise ValueError("Cannot repair in place")
                    counts["repaired"] += 1
    return counts


def diagnose():
    totals = Counter()
    rows = []
    inputs = {}
    with TemporaryDirectory() as d:
        root = Path(d)
        for case in cases():
            if case["level"] != 4:
                continue
            folder = root/case["folder"]
            original = build(folder/"pool", case["records_seed"], case["world"], "fixed", 4,
                             menu_seed=case["menu_seed"])
            anchor = case["anchor"]
            previous = set()
            for width in LEVELS:
                paired = {}
                for panel in PANELS:
                    t = restrict(original, case, folder/f"{panel}-{width}", width, panel)
                    key = case["block"], width, panel
                    if inputs.setdefault(key, t.families) != t.families:
                        raise ValueError("Current rules use different files")
                    if (len(t.families) != width or t.families[anchor] != original.families[anchor]
                            or not previous < set(t.families)):
                        raise ValueError("Non-nested or displaced old workspace")
                    counts = check(t)
                    types = {w["kind"] for w in t.catalog["verified_workspaces"]}
                    if len(types) != (width if panel == "distinct" else 1) or counts["delivered"] != 2*width:
                        raise ValueError("Wrong number of usable methods or entrances")
                    paired[panel] = t
                    if width == 1 and panel == "copies":
                        continue  # one shared low endpoint
                    totals.update(counts)
                    rows.append(dict(block=case["block"], current=case["current"], width=width,
                                     panel=panel if width > 1 else "shared", workspaces=sorted(t.families),
                                     methods=sorted(types), anchor=anchor, target_sha256=t.case["target_sha256"],
                                     catalog_sha256=t.case["catalog"]["sha256"], **counts))
                a, b = paired.values()
                if (set(a.families) != set(b.families) or a.case["target_sha256"] != b.case["target_sha256"]
                        or (width == 1 and a.catalog != b.catalog)):
                    raise ValueError("Control menu differs")
                previous = set(a.families)
    return dict(mode="offline_control", model_calls=0, evaluations=len(rows), inputs="v13 held-out files",
                minimum_including_inspection=MINIMUM+CATALOG_FEE, repair_fee=OPERATION_FEE,
                counts=dict(totals), cases=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    summary = diagnose()
    save(args.output, summary)
    print(summary["counts"])
