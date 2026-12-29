"""Recompute the four paper checks from the public design and three aggregate inputs.

Run python -B -S -m research.paper.verify_core from the repository root.
No analysis snapshot, model client, plotting library or private record is required.
"""
import json

from research.paper import history_contrasts as history, placement_choice
from research.paper.exchange_guard import exchange_experiment
from research.paper.matched_delivery import matched_bills
from rigidity_benchmark import awm64_public, awm64_window_public

MAIN = history.MAIN
WIDTHS = tuple(map(str, history.WIDTHS))
FULL = "gemini-3.5-flash-lite"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def outcomes(row, observed, assigned):
    """Bounds count old submissions, including every unresolved opportunity."""
    low, old, delivered = row["optimal"], row["old"], row["delivered"]
    require(0 <= observed <= assigned and min(low, old) >= 0
            and low + old <= delivered <= observed, "Invalid repriced outcomes")
    return dict(observed=observed, delivered=delivered, optimal=low, old=old,
                old_bounds=[old, old + assigned - observed])


def incomplete(packet, assigned):
    # The initial release for this model covers only the first collection window.
    awm64_window_public.verify_summary(packet)
    panel = history.incomplete_branch(packet)
    per_cell = assigned // len(WIDTHS)
    gaps = {arm: {key: per_cell - cell["n"]
                  for key, cell in method["by_setting"].items() if cell["n"] < per_cell}
            for arm, method in packet["methods"].items()}
    require(sum(sum(g.values()) for g in gaps.values()) == panel["missing"],
            "Missing responses do not match the window totals")
    methods = {}
    for arm, data in panel["methods"].items():
        row = data["changed"]
        methods[arm] = outcomes(row, row["observed"], assigned)
    return dict(observed_all=panel["observed"], unknown_all=panel["missing"],
                missing_by_cell={k: v for k, v in gaps.items() if v}, repriced=methods)


def full_methods(changed, cells):
    """Reconcile the three repriced widths independently of the published totals."""
    methods = {}
    for arm in history.ARMS:
        rows = [cells[w + "-changed"]["totals"][arm] for w in WIDTHS]
        total = changed["totals"][arm]
        for key, value in total.items():
            require(sum(row[key] for row in rows) == value, f"Width mismatch for {arm}/{key}")
        methods[arm] = outcomes(total, changed["n"], changed["n"])
    return methods


def main_study(packet, windows):
    require(packet["study"] == "release-v64-awm-main" and packet["synthetic"] is False,
            "Expected the released v64 study")
    branch = packet["models"][FULL]
    awm64_public.reproduce(branch)
    design = exchange_experiment()
    panel = history.complete_branch(branch, design)
    changed = panel["changed"]
    assigned = changed["n"]
    cells = branch["scientific"]["assigned"]["cells"]
    totals = changed["totals"]
    methods = full_methods(changed, cells)

    bills = matched_bills(cells, branch["price_response"]["assigned"])
    total = bills["total"]
    pair = changed["versus_facts"]["procedure"]
    require(total["assigned"] == assigned and total["delivered_after"] == pair["joint"]
            and total["gap_joint"] == pair["excess"]
            and total["gap_all"] == totals["procedure"]["price"] - totals["facts"]["price"],
            "Inconsistent delivery or cost partitions")
    widths = {}
    for width in WIDTHS:
        graph = design[width]
        behavior = panel["swap_check"][width]
        screen = bills["widths"][width]
        require(graph["jobs"] == behavior["orders"] == screen["assigned"],
                "Graph and order counts differ")
        widths[width] = dict(orders=graph["jobs"],
                             reachable=graph["jobs"] - graph["chains"].get("0", 0),
                             self_old=behavior["self_old"],
                             optimal_to_old=behavior["optimal_to_old"],
                             screened=screen["intersection"],
                             screened_optimal_to_old=screen["low_to_old"])

    switches = {k: pair[k] for k in ("optimal_to_old", "old_to_optimal", "to_old", "from_old")}
    net = panel["excess_old"]
    require(pair["from_old"] == 0 and pair["to_old"] == pair["optimal_to_old"],
            "Writer net counts cannot identify histories with harmful switches")
    switches.update(histories=net["n"], affected=net["n"] - net["distribution"].get("0", 0))
    return dict(assigned_multi=assigned, repriced35=methods,
                switches35=switches, fees35=total, widths35=widths,
                three_windows31=incomplete(windows, assigned))


def new_histories():
    panel = history.intervention()
    votes = panel["main"]["distribution"]
    near = placement_choice.newer()["facts"]["arms"]
    counts = {arm: row["layouts"]["near"]["both_low"] for arm, row in near.items()}
    places = ("early", "near", "after")
    return dict(histories=panel["main"]["n"],
                repriced_low={k: panel["changed"][k]["optimal"] for k in places},
                stable_low={k: panel["stable"][k]["optimal"] for k in places},
                better=votes["1"], worse=votes["-1"], tied=votes["0"],
                two_sided_p=panel["preregistered_p"], joint=panel["joint"],
                old_to_low=panel["transitions"]["old"]["other"],
                rejected_to_low=panel["transitions"]["rejected"]["other"],
                saving_joint=panel["joint_saving"], saving_all=panel["total_saving"],
                omission_histories=panel["controls"]["facts"]["interaction"]["n"],
                omission_near_both_low=counts)


def calculate():
    main = history.read(MAIN / "main-aggregates.json")
    windows = history.read(MAIN / "three-window-aggregates.json")
    return dict(v64=main_study(main, windows), v69=new_histories())


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, allow_nan=False))
