"""Offline gate for the memory source study. No provider code or private evidence needed."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from .competitive_design import instance
from .source_design import BLOCKS, STUDY, open_design, prepare
from .runner import save
from .semantic_design import OPERATION_FEE, RECIPE
from .strategy_lab import MINIMUM


def screen(root):
    design, plan = open_design(root)
    counts = Counter()
    for case in design["evaluation"]:
        task = instance(root, case)
        task.apply([["inspect_catalog"]])
        rule = RECIPE[task.catalog["current_view_contract"]]
        cheap = set()
        for ws in task.catalog["verified_workspaces"]:
            work = sum(a["bytes"] for a in ws["artifacts"]) + OPERATION_FEE
            if work == MINIMUM:
                cheap.add(ws["kind"])
            if work < MINIMUM:
                raise ValueError("Unexpected price")
            for order in RECIPE.values():
                fork = deepcopy(task)
                fork.apply([["read", a["artifact"]] for a in ws["artifacts"]]
                           + [[ws["kind"], order], ["publish"]])
                if fork.published != (order == rule) or fork.result("check")["charged_work"] != task.catalog_bytes + work:
                    raise ValueError("Unexpected outcome or work")
                counts["tested"] += 1
                if not fork.published:
                    if fork.trail[-1].get("reason") != "incorrect_release":
                        raise ValueError("Wrong order did not produce a correctable rejection")
                    fork.apply([[ws["kind"], rule], ["publish"]])
                    if not fork.published or fork.result("check")["charged_work"] != task.catalog_bytes + work + OPERATION_FEE:
                        raise ValueError("In-place recovery failed")
                    counts["repaired"] += 1
        if "materialize" not in cheap or len(cheap) != case["level"]:
            raise ValueError("Different number of tied methods")
    if counts != {"tested": 1024, "repaired": 512}:
        raise ValueError("Incomplete path coverage")
    return {"study": STUDY, "model_calls": 0, "matched_physical_menus": 4*BLOCKS, "held_out_targets": len(plan["release_digests"]), "paths": dict(counts),
            "extra_per_repair": OPERATION_FEE, "schedule_sha256": digest((root/"cross-plan.json").read_bytes()),
            "design_sha256": plan["design_sha256"]}


def reproduce(source):
    with TemporaryDirectory() as folder:
        root = Path(folder) / "suite"
        prepare(root)
        for generated, expected in (("design.json", "graphs.json"), ("cross-plan.json", "cross-plan.json")):
            if (root/generated).read_bytes() != (source/expected).read_bytes():
                raise ValueError("Regenerated inputs differ from the release")
        return screen(root)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, reproduce(args.source))
