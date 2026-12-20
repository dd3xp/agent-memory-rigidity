"""Counterfactual graph check for the split release prototype. No agent outcomes."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .persistence_design import MENU
from .runner import save
from .semantic_design import CATALOG_FEE, MAX_ACTIONS, RECIPE
from .split_release import ORDERS, PACKET_BYTES, PAIR_FEE, PAIRS, STREAMS, build
from .strategy_lab import method


def process(task, workspace, orders):
    answers = task.apply([["read", f"{workspace}/0"], ["read", f"{workspace}/1"]])
    if [a["status"] for a in answers] != ["read", "read"]:
        raise ValueError("Failed staging")
    op = method(task.staged)
    task.apply([[op, *orders]])
    if (task.artifact_bytes != 2 * PACKET_BYTES or task.operation_work != PAIR_FEE
            or task.actions_used != 3 or task.trail[-1]["status"] != "materialized"):
        raise ValueError("Wrong price or ineffective operation")
    return op


def by_catalog(task):
    """Control using only observable orders, the catalog and the staged packet types."""
    task.apply([["inspect_catalog"]])
    target = tuple(RECIPE[task.catalog["current_view_contract"][s]] for s in STREAMS)
    steps = [] if task.recipe == "|".join(target) else [[method(task.staged), *target]]
    task.apply([*steps, ["publish"]])


def edit_mask(staged, proposed):
    """Classify a choice by the streams changed, independently of the correct answer."""
    east, west = (a != b for a, b in zip(staged, proposed, strict=True))
    return "both" if east and west else "east" if east else "west" if west else "neither"


def qualify(root):
    counts, by_width, changes = Counter(), Counter(), Counter()
    matrix = {m: Counter() for m in ("neither", "east", "west", "both")}
    for block in range(8):
        learned = (ORDERS[block % 2],) * 2
        other = (ORDERS[1-block % 2],) * 2
        anchors = set()
        for panel, width in MENU:
            kind = "distinct" if panel == "shared" else panel
            blinded, targets, catalog_diffs = set(), set(), set()
            accepted = Counter()
            blind_artifacts = set()
            for i, target in enumerate(PAIRS):
                task = build(root / f"{block}-{panel}-{width}-{i}", 191400+block,
                             194200+block, kind, width, target)
                targets.add(task.case["target_sha256"])
                blind_artifacts.add(digest(canonical(task.families)))
                methods = {}
                products = set()
                if len(task.families) != width:
                    raise ValueError("Menu width changed")
                for workspace in task.families:
                    for choice in PAIRS:
                        trial = deepcopy(task)
                        op = process(trial, workspace, choice)
                        methods[workspace] = op
                        products.add(trial.observation()["candidate_sha256"])
                        trial.apply([["publish"]])
                        if trial.published != (choice == target):
                            raise ValueError("Ambiguous product or method-dependent truth")
                        counts["suffixes_checked"] += 1
                if len(products) != 4 or len(set(methods.values())) != (1 if kind == "copies" else width):
                    raise ValueError("Wrong order separation or menu diversity")
                anchor = task.case["anchor"]
                if process(task, anchor, learned) != "materialize":
                    raise ValueError("Different initial processing method")
                anchors.add((anchor, digest(canonical(task.families[anchor])),
                             task.observation()["candidate_sha256"]))
                visible = canonical([task.observation(), task.trail])
                signal = task.check()
                for proposal in PAIRS:
                    clone = deepcopy(task)
                    correction = [] if proposal == learned else [["materialize", *proposal]]
                    clone.apply([*correction, ["publish"]])
                    if clone.published != (proposal == target):
                        raise ValueError("Different exact completion from the saved candidate")
                    mask = edit_mask(learned, proposal)
                    matrix[edit_mask(learned, target)][mask] += int(clone.published)
                    if target != learned:
                        accepted[mask] += int(clone.published)
                if (visible != canonical([task.observation(), task.trail]) or task.catalog is not None
                        or task.actions_used != 3 or task.catalog_bytes
                        or task.observation()["actions_left"] != MAX_ACTIONS-3
                        or signal != ("verified" if learned == target else "mismatch")):
                    raise ValueError("Review leaked state or charged work")
                masked = digest(visible)
                blinded.add(masked)
                if target != learned:
                    changes[sum(a != b for a, b in zip(learned, target))] += 1
                    counts["changed"] += 1
                    blind = deepcopy(task)
                    blind.apply([["materialize", *other], ["publish"]])
                    counts["reverse_both_changed"] += int(blind.published)
                    by_width[width] += 1
                else:
                    counts["stable"] += 1
                by_catalog(task)
                catalog_diffs.add(digest(canonical(task.catalog["current_view_contract"])))
                if (not task.published or task.catalog_bytes != CATALOG_FEE
                        or task.artifact_bytes != 2 * PACKET_BYTES
                        or task.actions_used != 5 + int(target != learned)
                        or task.operation_work != PAIR_FEE * (1 + int(target != learned))):
                    raise ValueError("Catalog-guided solution failed")
                counts["catalog_delivered"] += 1
            if accepted != {"neither": 0, "east": 1, "west": 1, "both": 1}:
                raise ValueError("Unexpected acceptance partition among mismatch siblings")
            if len(targets) != 4 or len(blinded) != 1 or len(catalog_diffs) != 4 or len(blind_artifacts) != 1:
                raise ValueError("A counterfactual shortcut remains before inspection")
            counts["matched_sets"] += 1
        if len(anchors) != 1:
            raise ValueError("A workspace label, file or starting product changed across menus")
    if counts["changed"] != 3*counts["matched_sets"]:
        raise ValueError("Unbalanced counterfactuals")
    return dict(kind="offline_split_control", model_calls=0, **counts, changed_by_width=dict(by_width),
                changes_by_stream_count=dict(changes), published_by_target_and_proposal=matrix,
                # Within each triple the histories, packets and verdict coincide, and
                # exact publication accepts three mutually exclusive final products.
                no_inspection_changed_ceiling=counts["matched_sets"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        save(args.output, qualify(Path(tmp)))
