"""Signed delivery gains and incompatible product differences at fixed route counts."""
from argparse import ArgumentParser
from math import ceil
from pathlib import Path

from research.build_reuse import digest
from .crossed_mirrors import derive
from .post_catalog_figure import GRAY, INK, DPI
from .runner import load, save

SERIES = {"stable_gain": ("#00766C", "o", "Compatible note"),
          "changed_gain": ("#BB4B21", "s", "Incompatible note"),
          "old_delta": ("#694B94", "D", "Incompatible minus compatible")}


def value(cell, key):
    return 100*cell[key]/cell["n"]


def coordinates(series, key):
    output = []
    for i in range(1, 5):
        group = series[str(i)]
        center = value(group["all"], key)
        omitted = [value(d, key) for d in group["omit"].values()]
        output.append((center, min(omitted, default=center), max(omitted, default=center)))
    return output


def draw(series):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(12, 6), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    fig.text(.056, .91, "Self-written procedures across four method counts", color=INK, size=18, weight="bold")
    if not series:
        fig.text(.056, .50, "No history pairs qualified.", color=GRAY, size=14)
        return fig
    n, = {s["all"]["n"] for s in series.values()}
    fig.text(.056, .84, f"Gemini 3.5 Flash-Lite     /     {n} tasks per method count     /     Four sites and eight shortest routes throughout",
             color=GRAY, size=10.5)
    extent = max(abs(x) for k in SERIES for triple in coordinates(series, k) for x in triple)
    bound = min(100, max(20, 20*ceil(extent/20)))
    for j, keys in enumerate((("stable_gain", "changed_gain"), ("old_delta",))):
        ax = fig.add_axes([.088+.476*j, .232, .37, .452])
        title = ("Delivery vs. no history", "Incompatible product submissions")[j]
        ax.set_title(title, loc="center", color=INK, weight="bold", fontsize=12, pad=34)
        ax.set(xlim=(.55, 4.45), ylim=(-bound*1.09, bound*1.09))
        ax.set_xticks([1, 2, 3, 4])
        ax.set_yticks([-bound, -bound/2, 0, bound/2, bound])
        ax.set_xlabel("Distinct processing methods", color=GRAY, labelpad=8)
        ax.set_ylabel("Difference (percentage points)", color=GRAY)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.tick_params(colors=GRAY, length=0, pad=6)
        ax.grid(axis="y", color="#E3E8EA", lw=.8)
        ax.axhline(0, lw=1.1, color="#6F828B")
        for pos, key in enumerate(keys):
            color, marker, caption = SERIES[key]
            offset = (pos-(len(keys)-1)/2)*.15
            points = coordinates(series, key)
            x = [i+offset for i in range(1, 5)]
            y, a, b = zip(*points)
            ax.vlines(x, a, b, color=color, lw=4.5, alpha=.38, zorder=3)
            ax.plot(x, y, color=color, marker=marker, lw=1.6, ms=7, mec="white", mew=.8, label=caption, zorder=4)
        ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.01), borderaxespad=0,
                  labelcolor=INK, fontsize=9, ncol=len(keys), columnspacing=1.3, handlelength=1.8)
    fig.text(.056, .055, "Vertical bars span the estimates after dropping one history pair at a time. They show sensitivity to individual pairs.",
             size=10, color=GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl
    mirrors = derive(source)
    if mirrors != load(source/"analysis/mirrors.json"):
        raise ValueError("Mismatched inputs")
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(mirrors["by_width"])
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        boxes = [t.get_window_extent(renderer) for t in fig.texts]
        for a in fig.axes:
            boxes.append(a.get_tightbbox(renderer))
            if a.get_legend().get_window_extent(renderer).overlaps(a.title.get_window_extent(renderer)):
                raise ValueError("Overlapping title")
        for i, b in enumerate(boxes):
            if (not fig.bbox.contains(b.x0, b.y0) or not fig.bbox.contains(b.x1, b.y1)
                    or any(b.overlaps(other) for other in boxes[:i])):
                raise ValueError("Overlapping axes")
        for fmt in ("png", "pdf"):
            path = output/("methods."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    save(output/"methods.json", dict(files=files, mirrors=digest((source/"analysis/mirrors.json").read_bytes()),
                                     raster_dpi=DPI, inches=[12, 6], matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
