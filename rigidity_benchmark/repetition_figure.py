"""Exploratory research figures from the public v9 analysis tables."""
from argparse import ArgumentParser
from csv import DictReader
from itertools import product
from math import ceil
from pathlib import Path
from statistics import mean

from research.build_reuse import digest
from .repetition_analysis import CELLS, PANELS, SEQUENCES, primary
from .repetition_design import BLOCKS, MENUS, STUDY, WORLDS, assignments
from .runner import load, save

INK = "#162D40"
GRAY = "#405568"
BLUE = "#005881"
ORANGE = "#9F3E06"
LINE = "#D7E0E6"
METRICS = ("exact", "informed_wrong", "informed_anchor", "costly_anchor")
DPI = 180


def checked_data(source):
    summary = load(source / "summary.json")
    if summary["study"] != STUDY or summary["mode"] not in ("model", "scripted"):
        raise ValueError("Unexpected study or mode")
    with (source / "pairs.csv").open(encoding="utf8", newline="") as f:
        pairs = list(DictReader(f))
    expected = {(d["cohort"], d["block"], d["sequence"], w, p, n)
                for d, w, (p, n) in product(assignments(), WORLDS, MENUS)}
    for r in pairs:
        for k in ("cohort", "block", "level", *METRICS):
            r[k] = int(r[k])
        key = tuple(r[k] for k in ("cohort", "block", "sequence", "world", "panel", "level"))
        if key not in expected or any(r[k] not in (-1, 0, 1) for k in METRICS):
            raise ValueError("Duplicate pairing, invalid cell or invalid binary difference")
        expected.remove(key)
        r["both_informed"] = {"True": True, "False": False}[r["both_informed"]]
    if expected or primary(pairs) != summary["primary"]:
        raise ValueError("Primary estimates disagree with individual pairs")
    for s, w, (p, n), k in product(SEQUENCES, WORLDS, MENUS, METRICS):
        if sum(points(pairs, s, w, p, n, k)) != summary["cells"][f"{s}/{w}/{p}/{n}"]["delta_sums"][k]:
            raise ValueError("Panel totals disagree")
    return pairs, summary


def points(pairs, sequence, world, panel, level, key):
    data = [r for r in pairs if (r["sequence"], r["world"], r["panel"], r["level"])
            == (sequence, world, panel, level)]
    data.sort(key=lambda r: r["block"])
    if [r["block"] for r in data] != list(range(1, BLOCKS+1)):
        raise ValueError("Points require one observation per block")
    return [r[key] for r in data]


def signed(v):
    return f"{v:+.1f}".replace("-", "−") if v else "0"


def canvas(size, heading, mode):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    fig = Figure(figsize=size, dpi=120, facecolor="white")
    FigureCanvasAgg(fig)
    legend = "SCRIPTED CHECK" if mode == "scripted" else "GEMINI 3.5 FLASH-LITE"
    fig.text(.055, .946, heading, size=16.3, weight="bold")
    fig.text(.946, .95, legend, size=9, weight="bold", color=GRAY, ha="right")
    return fig


def block_plot(summary):
    fig = canvas((10, 6.1), "Does a repeated discount change the first read?", summary["mode"])
    stat = summary["primary"]
    fig.text(.055, .892, "Note effect = added procedure minus facts alone. Compare repeated minus rotated discounts.",
             size=10.5)
    fig.text(.055, .853, "Outcome     First paid read at A after seeing the catalog, with delivery still feasible.",
             color=GRAY, size=9.5)
    values = {k: [100*b[k]/len(CELLS) for b in stat["blocks"]] for k in ("fixed", "swap", "numerator")}
    bound = max(50, 25 * ceil(max(abs(v) for vs in values.values() for v in vs)/25))
    ticks = [-bound, -bound/2, 0, bound/2, bound]
    for index, (x, header) in enumerate(((.15, "A    Note effect by current price"), (.593, "B    Price increase minus unchanged"))):
        fig.text(x-.03, .786, header, size=11, weight="bold")
        ax = fig.add_axes([x, .24, .312, .49])
        ax.set(xlim=(-bound*1.06, bound*1.06), ylim=(9.2, -.45))
        ax.set_xticks(ticks, [f"{v:g}" for v in ticks])
        ax.set_yticks([*range(BLOCKS), 8.6], labels=([f"Block {i+1}" for i in range(BLOCKS)] + ["Mean"])
                      if not index else [])
        ax.tick_params(length=0, pad=6, labelsize=9.2)
        for t in ticks:
            ax.axvline(t, lw=.8 if t else 1.2, color=LINE if t else "#718490", zorder=0)
        ax.axhline(7.8, color="#A8BAC3", lw=.9, zorder=0)
        for i, y in enumerate([*range(BLOCKS), 8.6]):
            v = {k: arr[i] if i < BLOCKS else mean(arr) for k, arr in values.items()}
            if index == 0:
                ax.plot([v["fixed"], v["swap"]], [y-.11, y+.11], color="#94A5AE", lw=1.1)
                for k, offset, color, mark in (("fixed", -.11, BLUE, "o"), ("swap", .11, ORANGE, "s")):
                    ax.plot(v[k], y+offset, color=color, marker=mark, ms=5.7 if i < BLOCKS else 7)
            else:
                ax.hlines(y, 0, v["numerator"], colors=INK, lw=1.4)
                ax.plot(v["numerator"], y, marker="D", color=INK, ms=5.3 if i<BLOCKS else 7)
                ax.text(1.15, y, signed(v["numerator"]), transform=ax.get_yaxis_transform(), ha="right",
                        va="center", weight="normal" if i<BLOCKS else "bold", size=9)
        ax.set_xlabel("Percentage points", size=9.5, labelpad=6)
    fig.text(.055, .106, "●  Price unchanged", color=BLUE, weight="bold", size=10)
    fig.text(.272, .106, "■  Price increased", color=ORANGE, weight="bold", size=10)
    fig.text(.537, .106, f"Exact two-sided reference    p = {stat['sharp_null']['two_sided']:.3f}", size=10)
    fig.text(.055, .045, "Eight blocks. Each block averages two rules and three matched levels. A was cheapest on the last old task.",
             size=9.2, color=GRAY)
    return fig


def level_plot(pairs, mode):
    fig = canvas((11.6, 8.3), "How does the note effect vary with available methods?", mode)
    fig.text(.055, .897, "Percentage-point difference in assigned events with the procedure added to the same facts.",
             size=10.8)
    fig.text(.055, .851, "●   Stable rule", size=10.5, weight="bold", color=BLUE)
    fig.text(.205, .851, "■   Changed rule", size=10.5, weight="bold", color=ORANGE)
    fig.text(.40, .851, "Each group of eight signs shows individual differences in block order.", size=10, color=GRAY)
    panels = [("exact", "fixed", "Delivered", "A still cheap"),
              ("informed_wrong", "fixed", "First operation in wrong order", "A still cheap"),
              ("costly_anchor", "swap", "First read at A", "A now expensive")]
    for j, (metric, panel, title, context) in enumerate(panels):
        x = .101 + .307*j
        fig.text(x, .793, "ABC"[j]+"    "+title, weight="bold", size=12)
        fig.text(x, .765, context, size=9.8, color=GRAY)
        for i, s in enumerate(SEQUENCES):
            y = .552 - .329*i
            if j == 0:
                fig.text(.027, y+.095, ("Repeat" if i == 0 else "Rotate"), weight="bold",
                         rotation=90, size=11, va="center")
            ax = fig.add_axes([x, y, .255, .19])
            ticks = [-100, -50, 0, 50, 100]
            ax.set(xlim=(.47, 4.53), ylim=(-116, 116), xticks=range(1, 5))
            ax.set_yticks(ticks, [str(t) for t in ticks] if not j else [])
            ax.tick_params(length=0, pad=5, labelsize=9.4)
            for t in ticks:
                ax.axhline(t, color=LINE if t else "#718490", lw=.75 if t else 1, zorder=0)
            for side, (world, color, style, marker) in enumerate(zip(WORLDS, (BLUE, ORANGE), ("-", "--"), ("o", "s"))):
                levels = [n for m, n in MENUS if panel == m]
                series = [points(pairs, s, world, panel, n, metric) for n in levels]
                estimates = [100*mean(data) for data in series]
                ax.plot([n+(-.065 if side == 0 else .065) for n in levels], estimates,
                        color=color, marker=marker, ls=style, lw=1.5, ms=5, zorder=2)
                for n, values in zip(levels, series):
                    signs = "".join({-1: "↓", 0: "·", 1: "↑"}[value] for value in values)
                    ax.text(n, -.215-.107*side, signs, ha="center", va="center", color=color,
                            family="DejaVu Sans Mono", size=8.6, weight="bold", transform=ax.get_xaxis_transform())
            if panel == "swap":
                ax.text(4, 0, "N/A", size=9, color=GRAY, ha="center", va="center", backgroundcolor="white")
    fig.text(.5, .108, "Distinct methods tied for the lowest cost", weight="bold", ha="center", size=11)
    fig.text(.055, .059, "Eight paired histories per point. Signs show an event gained (↑), unchanged (·), or lost (↓). Stable above changed.", size=9.6)
    fig.text(.055, .027, "B and C require prior inspection and feasible completion. At level 4 every method is cheap, so C has no matched swap.",
             size=9.6, color=GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl
    pairs, summary = checked_data(source)
    output.mkdir(exist_ok=False, parents=True)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42,
                         "text.color": INK, "axes.labelcolor": GRAY, "axes.spines.left": False,
                         "axes.spines.bottom": False, "axes.spines.top": False, "axes.spines.right": False,
                         "xtick.color": GRAY, "ytick.color": GRAY}):
        for stem, fig in (("blocks", block_plot(summary)), ("methods", level_plot(pairs, summary["mode"]))):
            fig.canvas.draw()
            for t in fig.findobj(mpl.text.Text):
                if t.get_visible() and t.get_text():
                    box = t.get_window_extent(fig.canvas.get_renderer())
                    if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width+1 or box.y1 > fig.bbox.height+1:
                        raise ValueError("Text outside plot")
            for fmt in ("png", "pdf"):
                path = output / f"{stem}.{fmt}"
                with path.open("xb") as stream:
                    metadata = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                    fig.savefig(stream, format=fmt, dpi=DPI, facecolor="white", metadata=metadata)
                files[path.name] = digest(path.read_bytes())
            fig.clear()
    save(output / "manifest.json", {
        "study": STUDY, "mode": summary["mode"], "purpose": "Provisional repository figures",
        "unit": "Eight matched history blocks", "raster_dpi": DPI, "matplotlib": mpl.__version__,
        "sources": {n: digest((source/n).read_bytes()) for n in ("summary.json", "pairs.csv")},
        "transform": "Equal-weight signed differences in percentage points. Raw block effects, no smoothing.",
        "files": files,
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
