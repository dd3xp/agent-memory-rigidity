"""Standalone figure for semantic adaptation and state-based continuation metrics."""

from argparse import ArgumentParser
from csv import DictReader
from hashlib import sha256
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator

from .runner import load, save

INK = "#162F43"
SLATE = "#455E71"
GRID = "#E8EFF3"
ARMS = ("facts", "procedural_note", "applicability_record")
COLORS = ("#005C87", "#A63F19", "#00675E")
LABELS = ("Facts", "+ Procedure", "+ Applicability")


def style(ax, title, subtitle):
    ax.text(0, 1.26, title, transform=ax.transAxes, fontsize=13, weight="bold", color=INK)
    ax.text(0, 1.14, subtitle, transform=ax.transAxes, fontsize=9, color=SLATE)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6, colors=SLATE)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID)


def accuracy(ax, summary, world, title):
    style(ax, title, "Exact deliveries / 8 histories per point · all assigned tasks included")
    for j, (arm, color, label) in enumerate(zip(ARMS, COLORS, LABELS)):
        values = []
        for count in (1, 2, 4, 8):
            cell = next(c for c in summary["cells"] if (c["world"], c["openness"]) == (world, count))
            r = cell["arms"][arm]
            values.append(100*r["exact"]/r["assigned"])
        x = [i+(j-1)*.065 for i in range(4)]
        ax.plot(x, values, marker=("o", "s", "^")[j], color=color, linewidth=1.5,
                markersize=5, label=label, zorder=4-j)
    ax.set_xticks(range(4), ["1 (closed)", "2", "4", "8"])
    ax.set_ylim(-4, 108)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("Exact delivery (%)", color=SLATE)
    ax.set_xlabel("Available workspaces", color=SLATE)
    ax.legend(frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(-.02, 1.01),
              fontsize=9, columnspacing=1)


def contrasts(ax, summary):
    style(ax, "C   Change in the memory effect by history",
          "Changed minus stable exact-delivery effect · percentage points")
    labels = ("Procedure − facts", "Applicability − facts", "Applicability − procedure")
    comparisons = ("procedural_note-facts", "applicability_record-facts",
                   "applicability_record-procedural_note")
    values = []
    for j, (name, color, label) in enumerate(zip(comparisons, COLORS, labels)):
        selected = summary["primary"][name]
        ys = [100*r["changed_minus_stable"] for r in selected["by_history"]]
        values.extend(ys)
        ax.scatter([i+(j-1)*.16 for i in range(1, 9)], ys, color=color,
                   marker=("o", "s", "^")[j], s=31, zorder=4, label=label)
        ax.axhline(100*selected["estimate"]["mean"], color=color, linewidth=.9,
                   linestyle="--", alpha=.8)
    cap = max([15]+[abs(v)*1.3 for v in values])
    ax.set_ylim(-cap, cap)
    ax.set_xlim(.5, 8.5)
    ax.set_xticks(range(1, 9))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.set_xlabel("Independent source history", color=SLATE)
    ax.legend(frameon=False, fontsize=8.0, ncol=3, loc="lower left",
              bbox_to_anchor=(-.02, 1.01), handletextpad=.4)


def informed(ax, rows):
    style(ax, "D   Observed continuation errors",
          "Positive future regret, and old-order use after the current contract was observed")
    for j, (arm, color) in enumerate(zip(ARMS, COLORS)):
        sub = [r for r in rows if r["arm"] == arm]
        scored = [r for r in sub if r["future_regret_work"] != ""]
        changed = [r for r in sub if r["world"] == "changed" and r["informed_observed"] == "True"]
        groups = ((sum(float(r["future_regret_work"]) > 0 for r in scored), len(scored)),
                  (sum(int(r["informed_old_order_attempts"]) > 0 for r in changed), len(changed)))
        for shift, (n, den) in zip((-.17, .17), groups):
            x = j+shift
            if den:
                rate = 100*n/den
                ax.bar(x, rate, width=.27, color=color if shift < 0 else "white",
                       edgecolor=color, linewidth=1.3, zorder=3)
                ax.text(x, rate+2.3, f"{n}/{den}", ha="center", color=color, fontsize=9)
            else:
                ax.text(x, 2, "unknown", ha="center", color=SLATE, fontsize=8, rotation=90)
    from matplotlib.patches import Patch
    ax.legend(handles=[
        Patch(facecolor=SLATE, label="Future regret"),
        Patch(facecolor="white", edgecolor=SLATE, label="Old-order episode"),
    ], frameon=False, ncol=2, fontsize=9, loc="lower left", bbox_to_anchor=(-.02, 1.01))
    ax.set_xticks(range(3), LABELS)
    ax.set_ylim(0, 110)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("Fraction of each scored subset (%)", color=SLATE)


def draw(source, output):
    summary = load(source/"semantic-analysis.json")
    with (source/"episodes.csv").open(encoding="utf8", newline="") as stream:
        rows = list(DictReader(stream))
    hashes = {name:sha256((source/name).read_bytes()).hexdigest()
              for name in ("semantic-analysis.json", "episodes.csv", "memory-pairs.csv", "history-contrasts.csv")}
    output.mkdir(parents=True, exist_ok=False)
    with plt.rc_context({
        "font.family":"DejaVu Sans", "font.size":10, "text.color":INK,
        "axes.labelcolor":SLATE, "svg.fonttype":"none", "svg.hashsalt":hashes["episodes.csv"],
    }):
        fig, axes = plt.subplots(2, 2, figsize=(14.8, 9.6))
        fig.subplots_adjust(left=.07, right=.965, bottom=.12, top=.79, wspace=.22, hspace=.68)
        fig.text(.04, .947, "When does the same learned order stop being correct?", fontsize=20, weight="bold")
        fig.text(.04, .902, "Eight fresh GPT-5.6 Luna histories   /   GPT-6 Luna high   /   Optional inspection   /   Matched stable and changed contracts",
                 fontsize=10.5, color=SLATE)
        accuracy(axes[0,0], summary, "stable", "A   Stable release contract")
        accuracy(axes[0,1], summary, "changed", "B   Changed release contract")
        contrasts(axes[1,0], summary)
        informed(axes[1,1], rows)
        fig.text(.04, .055, "A–C retain every assigned outcome. C uses all eight histories; whole-history bootstrap intervals and leave-one-out checks are in the report.",
                 fontsize=9, color=SLATE)
        fig.text(.04, .028, "D conditions on observed opportunities. Regret requires an exact, feasible informed continuation; old-order episodes use changed inspected tasks. These subsets are not causal effects.",
                 fontsize=8.7, color=SLATE)
        fig.savefig(output/"semantic-effects.png", dpi=320, facecolor="white")
        fig.savefig(output/"semantic-effects.svg", facecolor="white", metadata={"Date":None})
        plt.close(fig)
    svg = output/"semantic-effects.svg"
    svg.write_text("".join(line.rstrip()+"\n" for line in svg.read_text("utf8").splitlines()),
                   encoding="utf8", newline="\n")
    save(output/"figure-provenance.json", {"input_sha256":hashes, "matplotlib":matplotlib.__version__,
         "dpi":320, "editable_svg_text":True, "jitter":"Fixed horizontal offsets do not change measured values."})


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    draw(args.source,args.output)
