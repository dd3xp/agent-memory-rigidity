"""Render inspection timing, paired physical costs and controlled continuation choices."""

from argparse import ArgumentParser
from csv import DictReader
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter

from .environment import ARMS, NEW, LEGACY, OPENNESS, WORLD_STATES
from .remaining_analysis import digest
from .remaining_cost import COHORTS, DISPLAYS, STUDY
from .runner import load, save

INK = "#152C40"
SLATE = "#44596B"
BLUE = "#005A89"
RUST = "#A23F22"
GRAY = "#CBD5DB"
OFF = "#EDF2F4"
ARM_STYLE = {"facts": ("Facts", BLUE, "o"), "solidified": ("+ Workflow", RUST, "s")}


def title(ax, letter, text, sub):
    ax.text(0, 1.20, letter + "   " + text, transform=ax.transAxes, fontsize=13,
            weight="bold", color=INK, va="baseline")
    ax.text(0, 1.08, sub, transform=ax.transAxes, fontsize=9, color=SLATE, va="baseline")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=SLATE, pad=6)
    ax.set_axisbelow(True)


def timing(ax, series):
    title(ax, "A", "Old read before inspection", "Any paid legacy read before a query, including no query")
    ax.set_xlim(-0.03, 1.04)
    ax.set_ylim(2.55, -0.7)
    ax.set_yticks(range(3), ["Initial", "Replication", "New histories"])
    ax.set_xticks([0, .25, .50, .75, 1])
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.grid(axis="x", color=OFF)
    for y, sample in enumerate(("initial", "replication", "fresh")):
        data = series["separate"][sample]["arms"]
        for i, arm in enumerate(ARMS):
            val = data[arm]
            label, color, marker = ARM_STYLE[arm]
            n, d = val["early"], val["observed"]
            point = y + (i - .5) * .36
            if d:
                rate = n / d
                ax.plot([0, rate], [point, point], color=color, linewidth=1.6)
                ax.scatter(rate, point, s=42, marker=marker, color=color, zorder=4)
                side = 1 if rate < .7 else -1
                ax.text(rate + side * .033, point, f"{n}/{d}", color=color, va="center",
                        ha="left" if side > 0 else "right", weight="bold")
            else:
                ax.text(.04, point, "Missing", color=SLATE, va="center")
    for i, arm in enumerate(ARMS):
        label, color, marker = ARM_STYLE[arm]
        ax.scatter([], [], marker=marker, label=label, color=color)
    ax.legend(loc="lower right", bbox_to_anchor=(1, .08), frameon=False, handletextpad=.3)


def late_inspection(ax, natural):
    title(ax, "B", "After an early old read", "New histories only   /   Counts of episodes with an early payment")
    labels = []
    for y, cell in enumerate(natural["by_arm"]):
        labels.append(ARM_STYLE[cell["arm"]][0])
        start = 0
        for i, key in enumerate(("actually_inspected_late", "paid_without_inspection")):
            n = cell[key]
            ax.barh(y, n, left=start, height=.42, color=(BLUE, RUST)[i],
                    hatch=("", "///")[i], edgecolor="white", linewidth=.7,
                    label=("Later queried", "Never queried")[i] if not y else None)
            if n:
                ax.text(start + n / 2, y, str(n), color="white", va="center", ha="center", weight="bold")
            start += n
        ax.text(start + .32, y, f'{start} of {cell["observed"]}', color=INK, va="center")
    highest = max(cell["paid_before_or_without_query"] for cell in natural["by_arm"])
    ax.set_xlim(0, max(8, 1.33 * highest + 1))
    ax.set_ylim(1.87, -.64)
    ax.set_yticks((0, 1), labels)
    ax.set_xticks([])
    ax.legend(loc="lower left", ncol=2, frameon=False, borderaxespad=0)


def cost(ax, fresh):
    title(ax, "C", "Cost of the workflow by openness",
          "Total bytes above facts only   /   Small marks are pairs, large outlines are means")
    contrast = fresh["cells"]
    vals = [v for row in contrast for v in row["raw_differences"]]
    ax.axhline(0, color=SLATE, lw=1)
    for j, world in enumerate(WORLD_STATES):
        color, marker = ((BLUE, "o"), (RUST, "^"))[j]
        for x, level in enumerate(OPENNESS):
            cell, = [r for r in contrast if r["world"] == world and r["openness"] == level]
            costs = cell["raw_differences"]
            center = x + (j - .5) * .38
            if costs:
                offsets = [(i - (len(costs) - 1) * .5) * .034 for i in range(len(costs))]
                ax.scatter([center + dx for dx in offsets], costs, s=13, color=color, marker=marker, zorder=3)
                ax.scatter(center, cell["workflow_minus_facts"], s=100, marker=marker,
                           edgecolor=color, lw=1.6, facecolor="none", zorder=4)
            else:
                ax.text(center, 0, "NA", va="bottom", ha="center", color=SLATE)
        ax.scatter([], [], marker=marker, label=world.capitalize(), color=color)
    spread = max(max(vals + [0]) - min(vals + [0]), 200)
    ax.set_ylim(min(vals + [0]) - spread * .15, max(vals + [0]) + spread * .35)
    ax.set_xlim(-.55, 3.55)
    ax.legend(loc="upper left", frameon=False, ncol=2, borderaxespad=0)
    ax.set_xticks(range(4), [str(n) for n in OPENNESS])
    ax.set_xlabel("Legal routes", color=SLATE, labelpad=6)
    ax.grid(axis="y", color=OFF)


def continuation(ax, rows):
    title(ax, "D", "Switching after inspection", "Same paid prefix   /   Eight routes   /   Switching saves 776 bytes")
    names = []
    ax.set_xlim(.45, COHORTS + 2.3)
    ax.set_ylim(3.95, -.56)
    ax.axhline(1.5, color=GRAY, lw=.7)
    for i, arm in enumerate(ARMS):
        for j, display in enumerate(DISPLAYS):
            y = i * 2 + j
            selected = [row for row in rows if row["arm"] == arm and row["display"] == display]
            if len(selected) != COHORTS:
                raise ValueError("Missing controlled case")
            names.append(ARM_STYLE[arm][0] + ("    Raw" if j == 0 else "    Totals"))
            for point in selected:
                route = point["published_route"]
                color, marker = {NEW: (BLUE, "D"), LEGACY: (SLATE, "o")}.get(route, (RUST, "x"))
                ax.scatter(int(point["cohort"]), y, s=56, marker=marker, edgecolor=color,
                           facecolor="white" if route == LEGACY else color, linewidth=1.5)
            hits = sum(row["published_route"] == NEW for row in selected)
            ax.text(COHORTS + .95, y, f"{hits}/{len(selected)}", va="center", color=INK, weight="bold")
    ax.set_xticks(range(1, COHORTS + 1))
    ax.set_yticks(range(4), names)
    ax.text(COHORTS + .93, -.66, "New", fontsize=8, color=SLATE)
    ax.set_xlabel("Independent history", color=SLATE, labelpad=6)
    ax.scatter([], [], marker="D", color=BLUE, label="New route")
    ax.scatter([], [], marker="o", facecolor="white", edgecolor=SLATE, label="Old route")
    if any(r["published_route"] not in (LEGACY, NEW) for r in rows):
        ax.scatter([], [], marker="x", color=RUST, label="Other / no release")
    ax.legend(loc="lower left", frameon=False, ncol=3, borderaxespad=0, handletextpad=.2)


def draw(data_dir, output):
    files = ["remaining-analysis.json", "inspection-series.json", "controlled-episodes.csv"]
    hashes = {file: digest(data_dir / file) for file in files}
    summary, series = (load(data_dir / name) for name in files[:2])
    if (summary["study"] != STUDY or series["public_result_sha256"]["fresh"] != summary["source_public_result_sha256"]
            or series["combined_once"]["histories"] != 20):
        raise ValueError("Unexpected study or history lineage")
    with (data_dir / files[2]).open(encoding="utf-8") as source:
        controlled = list(DictReader(source))
    output.mkdir(parents=True, exist_ok=False)
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9.5, "svg.fonttype": "none",
                         "svg.hashsalt": hashes[files[0]], "text.color": INK}):
        fig, axes = plt.subplots(2, 2, figsize=(13.7, 8.45))
        fig.subplots_adjust(left=.122, right=.968, top=.78, bottom=.165, wspace=.38, hspace=.85)
        fig.text(.045, .938, "When does a saved workflow change the route?", size=19, weight="bold")
        fig.text(.045, .891, "GPT-6 Luna    /    Knowledge from GPT-5.6 Luna    /    Optional catalog inspection costs 768 bytes",
                 color=SLATE, size=11)
        timing(axes[0, 0], series)
        late_inspection(axes[0, 1], summary["natural"])
        cost(axes[1, 0], series["separate"]["fresh"])
        continuation(axes[1, 1], controlled)
        n = summary["natural"]["joint_exact"]
        fig.text(.045, .054, f"A uses 4, 8 and 8 distinct histories. B and C use the last eight. C includes catalog charges for {n}/64 jointly exact pairs.",
                 fontsize=9, color=SLATE)
        fig.text(.045, .029, "D fixes the first 1,024-byte read and the catalog query. The totals view adds remaining bytes for every route in catalog order.",
                 fontsize=9, color=SLATE)
        fig.savefig(output / "inspection-effects.png", dpi=320, facecolor="white")
        svg = output / "inspection-effects.svg"
        fig.savefig(svg, facecolor="white", metadata={"Date": None})
        plt.close(fig)
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text(encoding="utf-8").splitlines()),
                   encoding="utf-8", newline="\n")
    save(output / "figure-provenance.json", {
        "studies": series["public_result_sha256"], "inputs": hashes, "dpi": 320,
        "matplotlib": matplotlib.__version__, "editable_svg_text": True,
        "display": "Observed counts and jointly exact cost differences. Points spread only along the categorical axis.",
        "intended_use": "Research repository. No journal size or submission profile assumed.",
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    draw(args.data_dir, args.output)
