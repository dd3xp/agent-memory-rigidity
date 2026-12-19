"""Plot paired costly first reads for every history from the public v8 projection."""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from followup import HERE, READERS, load_json, summarize, swap_pairs

INK, MUTED, GRID = "#192f40", "#425767", "#dfe7eb"
BLUE, ORANGE = "#075d90", "#a3400b"


def histories():
    checked = summarize()
    if json.loads(json.dumps(checked)) != load_json("followup.json"):
        raise ValueError("Exploratory output differs")
    with (HERE / "analysis/episodes.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for reader in READERS:
        pairs = swap_pairs(rows, reader, range(1, 9))
        counts = [(sum(f["costly_anchor"] == "True" for k, f, _ in pairs if k == h),
                   sum(p["costly_anchor"] == "True" for k, _, p in pairs if k == h))
                  for h in range(1, 9)]
        yield counts


def panel(fig, x, title, counts):
    ax = fig.add_axes([x, .23, .364, .489])
    ax.set(xlim=(-.37, 7.20), ylim=(8.5, .5), xticks=range(7), yticks=range(1, 9))
    ax.set_yticklabels([f"H{i}" for i in range(1, 9)])
    ax.tick_params(axis="both", length=0, pad=5, labelsize=10, colors=MUTED)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.grid(axis="x", linewidth=.65, color=GRID)
    for h, (facts, note) in enumerate(counts, 1):
        ax.plot([facts, note], [h, h], color="#8399a7", lw=2, zorder=2)
        ax.plot(facts, h, marker="o", ms=10, markeredgewidth=1.6, color=BLUE, mfc="white", zorder=3)
        ax.plot(note, h, marker="s", ms=5 if note == facts else 8, color=ORANGE, zorder=4)
        diff = note - facts
        ax.text(6.97, h, f"{diff:+}" if diff else "0", ha="center", va="center",
                weight="bold" if diff else "normal", color=INK if diff else MUTED)
    ax.text(6.97, .10, "Δ", ha="center", va="center", color=MUTED, weight="bold")
    fig.text(x - .035, .803, title, weight="bold", fontsize=12.4)
    n, m = map(sum, zip(*counts))
    rises = sum(b > a for a, b in counts)
    fig.text(x - .035, .759, f"{n}/48 → {m}/48      Increase in {rises} of 8 histories", fontsize=10, color=MUTED)


def draw(output):
    with rc_context({"font.family": "DejaVu Sans", "text.color": INK, "pdf.fonttype": 42}):
        fig = Figure(figsize=(9.4, 6.05), facecolor="white", dpi=180)
        FigureCanvasAgg(fig)
        fig.text(.056, .93, "First reads of the old entry after its price rose", fontsize=16, weight="bold")
        legends = [(BLUE, "o", "Facts only", .069), (ORANGE, "s", "Facts + old procedure", .26)]
        for color, symbol, text, x in legends:
            fig.add_artist(Line2D([x], [.878], transform=fig.transFigure, marker=symbol, markersize=8,
                                  mfc="white" if symbol == "o" else color, mec=color, mew=1.5))
            fig.text(x+.017, .878, text, va="center", fontsize=10)
        fig.text(.574, .878, "Overlapping markers indicate a tie.", va="center", fontsize=9.5, color=MUTED)
        origin, transfer = histories()
        panel(fig, .095, "A    Gemini 3.5 Flash-Lite", origin)
        panel(fig, .578, "B    GPT-6 Luna", transfer)
        fig.text(.50, .132, "Events per history out of six assigned tasks", weight="bold", ha="center", fontsize=11)
        fig.text(.056, .076, "Both readers used the same eight histories. Each row covers two rules and three price swaps.", fontsize=9.4)
        fig.text(.056, .039, "An event requires a feasible first read after inspection. Δ is the change in count with the procedure.", fontsize=9.4)
        fig.canvas.draw()
        for ext in ("pdf", "png"):
            path = output / f"histories.{ext}"
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if ext == "pdf" else {}
                fig.savefig(stream, format=ext, metadata=meta, dpi=180)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    out.mkdir(exist_ok=True, parents=True)
    draw(out)
