"""Draw provisional research figures from paired v8 assignments, with no hidden smoothing."""
from argparse import ArgumentParser
from csv import DictReader
from pathlib import Path
from statistics import mean

from research.build_reuse import digest
from .runner import save

READERS = {"origin": "Gemini 3.5 Flash-Lite", "transfer": "GPT-6 Luna"}
PANELS = (
    ("fixed", "exact", "A    Delivery", "Old route still cheapest"),
    ("fixed", "informed_wrong", "B    Wrong first order", "Old route still cheapest"),
    ("swap", "exact", "C    Delivery", "Old route now costs more"),
    ("swap", "costly_anchor", "D    Costly old entry", "Old route now costs more"),
)
WORLDS = ("stable", "changed")
COLORS = ("#075d90", "#a3400b")


def points(pairs, reader, panel, key, world, level):
    subset = [p for p in pairs if p["reader_kind"] == reader and p["probe"] == "natural"
              and p["world"] == world and p["panel"] == panel and int(p["level"]) == level]
    if sorted(int(p["cohort"]) for p in subset) != list(range(1, 9)):
        raise ValueError("Every plotted point must have exactly eight distinct paired histories")
    values = [int(p[key]) for p in sorted(subset, key=lambda p: int(p["cohort"]))]
    if set(values) - {-1, 0, 1}:
        raise ValueError("Binary event difference is out of range")
    return values


def plot(pairs, reader, output, *, synthetic=False):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    with mpl.rc_context({"font.family": "DejaVu Sans", "font.size": 10, "text.color": "#192f40",
                         "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42,
                         "axes.spines.left": False, "axes.spines.bottom": False,
                         "xtick.color": "#344c5b", "ytick.color": "#344c5b"}):
        fig = Figure(figsize=(10, 8.6), dpi=140, facecolor="white")
        FigureCanvasAgg(fig)
        title = "Scripted calibration" if synthetic else READERS[reader]
        fig.text(.06, .95, title + "   /   Adding an old procedure", weight="bold", fontsize=17)
        fig.text(.06, .916, "Procedure plus facts minus facts alone, percentage points. Each estimate uses eight paired histories.")
        fig.text(.06, .88, "Stable rule", color=COLORS[0], weight="bold")
        fig.text(.22, .88, "Changed rule", color=COLORS[1], weight="bold")
        fig.text(.44, .88, "Marks below each point show histories 1 to 8 in order.", color="#344c5b")
        for i, (panel, key, heading, label) in enumerate(PANELS):
            x = .095 + .49 * (i % 2)
            y = .578 - .373 * (i // 2)
            width = .37
            fig.text(x, y+.238, heading, weight="bold", fontsize=12)
            fig.text(x, y+.211, label, fontsize=9.5, color="#344c5b")
            ax = fig.add_axes([x, y, width, .19])
            ax.set(xlim=(.48, 4.52), ylim=(-131, 131), xticks=range(1, 5))
            ax.set_yticks([-100, -50, 0, 50, 100], ["−100", "−50", "0", "+50", "+100"])
            ax.tick_params(length=0, pad=5, labelsize=9)
            for tick in (-100, -50, 0, 50, 100):
                ax.axhline(tick, color="#728490" if not tick else "#dae1e5", lw=1.05 if not tick else .7, zorder=0)
            for side, (world, color) in enumerate(zip(WORLDS, COLORS)):
                centers, estimates = [], []
                for level in range(1, 5 if panel == "fixed" else 4):
                    values = points(pairs, reader, panel, key, world, level)
                    center = level + (-.06 if not side else .06)
                    estimate = 100 * mean(values)
                    centers.append(center)
                    estimates.append(estimate)
                    other = 100 * mean(points(pairs, reader, panel, key, WORLDS[1-side], level))
                    above = estimate > other or (estimate == other and not side)
                    ax.text(center, estimate + (9 if above else -9), f"{estimate:+g}" if estimate else "0",
                            va="bottom" if above else "top", ha="center", color=color, fontsize=8.5,
                            weight="bold", clip_on=False, zorder=5,
                            bbox=dict(facecolor="white", edgecolor="none", pad=.2, alpha=.9))
                    symbols = "".join({-1: "−", 0: "·", 1: "+"}[v] for v in values)
                    ax.text(level, -.225 - .115*side, symbols, color=color, transform=ax.get_xaxis_transform(),
                            ha="center", va="center", family="DejaVu Sans Mono", fontsize=9.6, weight="bold")
                ax.plot(centers, estimates, color=color, linewidth=1.6, marker="s" if side else "o",
                        linestyle="--" if side else "-", markersize=5.5, zorder=3)
                ax.text(.45, -.225 - .115*side, "C" if side else "S", color=color,
                        transform=ax.get_xaxis_transform(), ha="right", va="center", fontsize=9, weight="bold")
            if panel == "swap":
                ax.text(4, 0, "No swap", ha="center", va="center", fontsize=9,
                        bbox=dict(facecolor="white", edgecolor="none", pad=2))
        fig.text(.5, .097, "Number of distinct methods at the lowest price", ha="center", weight="bold", fontsize=11)
        fig.text(.06, .062, "S  Stable  (solid, circles)      C  Changed  (dashed, squares)      +  Event gained      ·  No change      −  Event lost", fontsize=9.3)
        fig.text(.06, .033, "A and C measure successful delivery. B and D require a feasible decision after inspection. No question prompts.", fontsize=9.3)
        fig.canvas.draw()
        for label in fig.findobj(mpl.text.Text):
            if label.get_visible() and label.get_text():
                box = label.get_window_extent(fig.canvas.get_renderer())
                if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width+1 or box.y1 > fig.bbox.height+1:
                    raise ValueError("Text outside figure")
        for ext in ("png", "pdf"):
            path = output / (reader + "." + ext)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if ext == "pdf" else {}
                fig.savefig(stream, format=ext, metadata=meta, dpi=180, facecolor="white")
        fig.clear()


def render(source, output, *, synthetic=False):
    import matplotlib as mpl
    with source.open(encoding="utf8", newline="") as stream:
        pairs = list(DictReader(stream))
    output.mkdir(parents=True, exist_ok=False)
    for reader in READERS:
        plot(pairs, reader, output, synthetic=synthetic)
    save(output/"manifest.json", {
        "source": source.name, "source_sha256": digest(source.read_bytes()), "matplotlib": mpl.__version__,
        "scope": "scripted example" if synthetic else "unprompted v8 assignments, separate readers",
        "summary": "paired mean in percentage points, complete 8 histories at each point, no uncertainty bands",
        "levels": {"fixed": [1, 2, 3, 4], "swap": [1, 2, 3]},
        "visual_offsets": [-.06, .06], "size_inches": [10, 8.6], "png_dpi": 180,
        "files": {p.name: digest(p.read_bytes()) for p in sorted(output.iterdir())},
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.pairs, args.output)
