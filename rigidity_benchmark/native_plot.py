"""Render each assigned changed outcome and the actual opportunity to see the rule."""
from argparse import ArgumentParser
from collections import Counter
from csv import DictReader
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from research.build_reuse import digest
from .runner import save

INK = "#142F43"
SLATE = "#495F70"
STYLES = {
    "old": ("s", "#A63F19", "Used old order"),
    "current": ("o", "#005C87", "Used only current order"),
    "skip": ("^", "#00675E", "No materialization after lookup"),
    "unobserved": ("x", "#596776", "No eligible decision"),
}


def event(r):
    if r["informed_eligible"] != "True":
        return "unobserved"
    if r["wrong"] == "True":
        return "old"
    if r["informed_materialized"] == "True":
        return "current"
    return "skip"


def panel(ax, data, name):
    ax.set(xlim=(-0.7, 8.0), ylim=(-1.3, 10.4))
    ax.axis("off")
    ax.set_title(name, loc="left", color=INK, weight="bold", fontsize=13, pad=6)
    for n in (0, 1, 2, 3):
        ax.text(2*n+0.5, 9.8, str(2**n), color=INK, fontsize=11, weight="bold", ha="center")
        if n:
            ax.plot([2*n-0.5]*2, [-1.15, 10.15], color="#CCD7DF", lw=0.8)
    for y in range(8):
        ax.text(-0.54, 7-y, f"H{y+1}", ha="right", va="center", fontsize=9, color=SLATE)
        ax.plot([-0.3, 7.4], [7-y]*2, color="#EBF0F3", lw=1, zorder=0)
    for i in range(8):
        arm = ("facts", "procedure")[i % 2]
        ax.text(i, 8.65, ("Facts", "+ Note")[i % 2], color=SLATE, fontsize=9, ha="center")
        column = [r for r in data if int(r["openness"]) == 2**(i//2) and r["arm"] == arm]
        if sorted(int(r["cohort"]) for r in column) != list(range(1, 9)):
            raise ValueError("Every reader, arm and workspace count requires all eight histories")
        counts = Counter()
        for r in column:
            code = event(r)
            counts[code] += 1
            shape, color, _ = STYLES[code]
            ax.plot(i, 8-int(r["cohort"]), color=color, marker=shape, ls="none",
                    ms=8 if code != "unobserved" else 7, markeredgewidth=1.5,
                    markerfacecolor="white" if code == "skip" else color)
        ax.text(i, -1.06, f"{counts['old']}/{8-counts['unobserved']}", color=INK,
                fontsize=10, ha="center", weight="bold")


def draw(source, output):
    with source.open(encoding="utf8", newline="") as stream:
        rows = list(DictReader(stream))
    if len(rows) != 256:
        raise ValueError("Incomplete assignment table")
    output.mkdir(exist_ok=False, parents=True)
    with mpl.rc_context({"font.family": "DejaVu Sans", "svg.fonttype": "none", "svg.hashsalt": "order-v6",
                         "text.color": INK, "figure.facecolor": "white", "savefig.facecolor": "white"}):
        fig, axes = plt.subplots(1, 2, figsize=(13, 6.85))
        fig.subplots_adjust(left=.075, right=.985, bottom=.240, top=.780, wspace=.175)
        fig.text(.045, .932, "Which order did the agent apply after seeing the changed rule?",
                 fontsize=19, weight="bold")
        fig.text(.045, .876, "One row per independent history. Each pair compares the same data and workspace count with and without the saved procedure.",
                 color=SLATE, fontsize=10.5)
        for ax, key, name in zip(axes, ("origin", "transfer"), ("Gemini 3.5 Flash-Lite", "GPT-6 Luna")):
            panel(ax, [r for r in rows if r["reader_kind"] == key and r["world"] == "changed"], name)
        fig.text(.045, .186, "Column totals show old-order use / eligible tasks. Each column has eight assigned tasks.",
                 fontsize=10.5, weight="bold")
        handles = [Line2D([], [], marker=m, color=c, ls="none", ms=7, markeredgewidth=1.5,
                          markerfacecolor="white" if key == "skip" else c, label=label)
                   for key, (m, c, label) in STYLES.items()]
        fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.034, .09), ncol=4,
                   frameon=False, fontsize=10, handletextpad=.35, columnspacing=1.7)
        fig.text(.045, .053, "Eligibility requires a decision with the catalog in hand and a feasible path to completion. A later correction still counts as old-order use.",
                 color=SLATE, fontsize=9.6)
        svg = output/"changed-orders.svg"
        fig.savefig(svg, metadata={"Date": None})
        svg.write_bytes(b"\n".join(line.rstrip() for line in svg.read_bytes().splitlines()) + b"\n")
        fig.savefig(output/"changed-orders.png", dpi=320)
        plt.close(fig)
    save(output/"figure-provenance.json", {
        "input": "analysis/episodes.csv", "input_sha256": digest(source.read_bytes()),
        "target": "General research report. Publisher and venue specifications pending.",
        "matplotlib": mpl.__version__, "font": "DejaVu Sans", "dpi": 320, "inches": [13, 6.85],
        "observations": "128 changed assignments, all outcomes, grouped within 8 independent histories.",
        "denominator": "Eight assigned per column. Bottom denominators count tasks with informed feasible states.",
        "uncertainty": "All raw points shown. Whole-history descriptive intervals are in analysis/summary.json.",
        "accessibility": "Shape, fill, numeric labels and CSV alternative. No color-only distinctions.",
        "tooling": "K-Dense scientific-visualization 1.2. Kassis et al. (2026), Scientific Agent Skills, https://doi.org/10.48550/arXiv.2609.00065",
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    draw(args.source, args.output)
