"""Render the count cue, within-history interaction and paired physical costs."""

from argparse import ArgumentParser
from csv import DictReader
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from .count_analysis import HISTORIES, digest
from .count_disclosure import CONDITIONS, OPENNESS, STUDY, VISIBILITY, WORLD_STATES
from .runner import load, save

INK = "#162F43"
SLATE = "#455E71"
FOG = "#E8EFF3"
RUST = "#A63F19"
BLUE = "#005C87"
GREEN = "#00675E"
HEADINGS = ("Facts", "+ Workflow", "Facts", "+ Workflow")
LEVELS = [str(k) for k in OPENNESS]


def style(ax, name, subtitle):
    ax.text(0, 1.20, name, fontsize=13, weight="bold", transform=ax.transAxes)
    ax.text(0, 1.07, subtitle, fontsize=9.2, color=SLATE, transform=ax.transAxes)
    ax.tick_params(length=0, pad=6, colors=SLATE)
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)


def attempts(ax, rows, *, histories=HISTORIES):
    style(ax, "A   Old route tried before inspection", "Each cell shows stable above changed, histories increase from left to right")
    ax.set_xlim(-.52, 3.62)
    ax.set_ylim(3.65, -.54)
    ax.set_xticks(range(4), LEVELS)
    ax.set_xlabel("Legal routes", color=SLATE, labelpad=4)
    ax.set_yticks(range(4), HEADINGS)
    for row, cue in ((.5, "Hidden"), (2.5, "Shown")):
        ax.text(-.315, row, cue, transform=ax.get_yaxis_transform(),
                va="center", weight="bold", color=INK)
    index = {(r["visibility"], r["arm"], r["world"], int(r["openness"]), int(r["cohort"])): r for r in rows}
    ax.axhline(1.5, lw=1, color="#BACBD3")
    for y, (cue, arm) in enumerate(CONDITIONS):
        for x, n in enumerate(OPENNESS):
            early = total = 0
            for j, world in enumerate(WORLD_STATES):
                for position, history in enumerate(histories):
                    row = index[cue, arm, world, n, history]
                    if row["observed"] != "True":
                        mark, color, size = "x", SLATE, 27
                    else:
                        total += 1
                        if row["early_attempt"] == "True":
                            early += 1
                            mark, color, size = ("s", RUST, 32) if row["early_paid"] == "True" else ("^", BLUE, 38)
                        else:
                            mark, color, size = "o", "#B2C6D3", 15
                    ax.scatter(x - .34 + position * (.306 / max(len(histories) - 1, 1)), y + (j - .5) * .29,
                               marker=mark, color=color, s=size, linewidths=1)
            ax.text(x + .12, y, f"{early}/{total}" if total else "NA", va="center",
                    weight="bold" if early else "normal", color=INK if early else SLATE)
    for marker, color, label in (("s", RUST, "Paid"), ("^", BLUE, "No charge"), ("o", "#B2C6D3", "No early attempt")):
        ax.scatter([], [], marker=marker, color=color, label=label, s=30)
    if any(r["observed"] != "True" for r in rows):
        ax.scatter([], [], marker="x", color=SLATE, label="Missing", s=30)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.20), frameon=False, ncol=4, columnspacing=1.2, handletextpad=.3)


def interactions(ax, result):
    style(ax, "B   Effect of showing the count", "Change in the workflow gap in early attempts, in percentage points")
    columns = ["interaction_" + k for k in LEVELS] + ["eight_minus_two"]
    ax.set_xlim(-.5, 4.53)
    ax.set_xticks(range(5), LEVELS + ["8 minus 2"])
    ax.axvspan(3.54, 4.46, color="#EFF5F5", zorder=-3)
    ax.axhline(0, color=SLATE, linewidth=1)
    ax.grid(axis="y", color=FOG)
    values = []
    for x, key in enumerate(columns):
        estimates = result["estimates"][key]
        for j, row in enumerate(result["by_history"]):
            value = row[key]
            offset = x + (j - (len(result["by_history"]) - 1) / 2) * (.345 / max(len(result["by_history"]) - 1, 1))
            if value is None:
                ax.text(offset, 0, "×", color=SLATE, ha="center", va="bottom")
            else:
                values.append(100 * value)
                ax.scatter(offset, 100 * value, marker="o", s=24, color=BLUE, zorder=3)
        if estimates["mean"] is not None:
            ax.hlines(estimates["mean"] * 100, x - .26, x + .26, color=GREEN, linewidth=2.5, zorder=2)
    cap = max([60] + [abs(v) * 1.21 for v in values])
    ax.set_ylim(-cap, cap)
    ax.yaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 2.5, 5, 10]))
    ax.set_xlabel("Legal routes", color=SLATE, labelpad=4)
    ax.scatter([], [], s=24, color=BLUE, label="Individual history")
    ax.plot([], [], color=GREEN, linewidth=2.5, label="Mean")
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.20), frameon=False, ncol=2, handletextpad=.7)


def charges(ax, rows, cue, heading, limits):
    style(ax, heading, "Physical bytes with workflow minus facts, including catalog reads")
    ax.set_xlim(-.56, 3.56)
    ax.set_ylim(*limits)
    ax.set_xticks(range(4), LEVELS)
    ax.set_xlabel("Legal routes", color=SLATE, labelpad=5)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.yaxis.set_major_locator(MaxNLocator(6, integer=True))
    ax.grid(axis="y", color=FOG)
    ax.axhline(0, color=SLATE, lw=1)
    for j, world in enumerate(WORLD_STATES):
        color, shape = ((BLUE, "o"), (RUST, "^"))[j]
        for i, level in enumerate(OPENNESS):
            center = i + (j - .5) * .43
            costs = []
            for r in rows:
                if (r["visibility"], r["world"], int(r["openness"])) != (cue, world, level):
                    continue
                n = max(int(item["cohort"]) for item in rows)
                x = center + (int(r["cohort"]) - (n + 1) / 2) * (.204 / max(n - 1, 1))
                if r["joint_exact"] != "True":
                    ax.text(x, .018, "×", transform=ax.get_xaxis_transform(), color=SLATE, ha="center")
                    continue
                cost = int(r["total_read_bytes"])
                costs.append(cost)
                ax.scatter(x, cost, s=20, color=color, marker=shape, zorder=3)
            if costs:
                ax.scatter(center, mean(costs), s=140, facecolor="none", edgecolor=color, marker=shape,
                           linewidth=1.7, zorder=4)
        ax.scatter([], [], marker=shape, color=color, s=27, label=world.capitalize())
    ax.legend(loc="upper left", ncol=2, frameon=True, framealpha=1, edgecolor="none",
              borderaxespad=0, handletextpad=.4)


def draw(source, output, *, study=STUDY, histories=HISTORIES, caption=None):
    summary = load(source / "count-analysis.json")
    if summary["study"] != study:
        raise ValueError("Wrong study")
    with (source / "episodes.csv").open(encoding="utf-8", newline="") as f:
        data = list(DictReader(f))
    with (source / "memory-pairs.csv").open(encoding="utf-8", newline="") as f:
        pairs = list(DictReader(f))
    if {int(row["cohort"]) for row in data} != set(histories):
        raise ValueError("The figure history set differs from the source")
    raw_costs = [float(p["total_read_bytes"]) for p in pairs if p["joint_exact"] == "True"]
    low, high = min(raw_costs + [0]), max(raw_costs + [0])
    span = max(high - low, 300)
    limits = (low - .15 * span, high + .33 * span)
    hashes = {name: digest(source / name) for name in ("count-analysis.json", "episodes.csv", "memory-pairs.csv")}
    output.mkdir(parents=True, exist_ok=False)
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9.5, "text.color": INK,
                         "svg.fonttype": "none", "svg.hashsalt": hashes["episodes.csv"]}):
        fig, grid = plt.subplots(2, 2, figsize=(14.8, 9.6))
        fig.subplots_adjust(left=.154, right=.973, bottom=.156, top=.795, hspace=1.02, wspace=.26)
        fig.text(.033, .944, "Does knowing how many routes exist change the first move?", fontsize=19, weight="bold")
        fig.text(.033, .902, caption or f"GPT-6 Luna   /   Facts alone or the same facts plus a workflow learned by GPT-5.6 Luna   /   {len(histories)} independent histories",
                 color=SLATE, fontsize=11)
        attempts(grid[0, 0], data, histories=histories)
        interactions(grid[0, 1], summary["primary"])
        for ax, cue, name in zip(grid[1], VISIBILITY, ("C   Count hidden", "D   Count shown"), strict=True):
            charges(ax, pairs, cue, name, limits)
        fig.text(.033, .058, "B shows how the count changes the workflow gap, averaged over both worlds. The last column compares eight routes with two.",
                 fontsize=9.5, color=SLATE)
        fig.text(.033, .031, f"C and D show {len(raw_costs)}/{len(pairs)} jointly exact pairs. Small marks follow history order. Outlines show means. A cross marks an excluded pair.",
                 fontsize=9.5, color=SLATE)
        fig.savefig(output / "count-effects.png", dpi=320, facecolor="white")
        svg = output / "count-effects.svg"
        fig.savefig(svg, facecolor="white", metadata={"Date": None})
        plt.close(fig)
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text(encoding="utf-8").splitlines()),
                   encoding="utf-8", newline="\n")
    save(output / "figure-provenance.json", {
        "input_sha256": hashes, "dpi": 320, "matplotlib": matplotlib.__version__, "editable_svg_text": True,
        "display": "Within each level only the categorical coordinates separate overlapping observations.",
        "purpose": "Public research repository figure."})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--study", default=STUDY)
    parser.add_argument("--histories", type=int, default=len(HISTORIES))
    args = parser.parse_args()
    if args.histories < 1:
        parser.error("Supply a positive number of histories")
    draw(args.source, args.output, study=args.study, histories=tuple(range(1, args.histories + 1)))
