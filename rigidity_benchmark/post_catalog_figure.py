"""Paired immediate decisions and later deliveries from the v11 public export."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_analysis import world_summary
from .post_catalog_design import COHORTS, LEVELS, STUDY, WORLDS
from .post_catalog_score import contrast
from .runner import load, save

INK, GRAY, BLUE, ORANGE, LINE = "#162D40", "#405568", "#005881", "#9F3E06", "#D7E0E6"
DPI = 180


def checked_data(source):
    summary = load(source/"summary.json")
    rows = load(source/"assignments.json")
    keys = {(r["cohort"], r["world"], r["level"]) for r in rows}
    if (len(keys) != len(rows) or summary["study"] != STUDY or summary["primary"] != contrast(rows)
            or keys != {(h, w, n) for h in range(1, COHORTS + 1) for w in WORLDS for n in LEVELS}):
        raise ValueError("Incomplete or mismatched data")
    complete = {h["cohort"]: h["common_levels"] for h in summary["primary"]["by_history"]}
    if any(r["matched"] != (r["level"] in complete[r["cohort"]]) for r in rows):
        raise ValueError("Mismatched eligibility")
    for world in WORLDS:
        if summary["worlds"][world] != world_summary([r for r in rows if r["world"] == world]):
            raise ValueError("Inconsistent pairing or costs")
    for metric, item in summary["secondary"].items():
        if item != contrast(rows, metric):
            raise ValueError("Inconsistent secondary endpoint")
    return rows, summary


def plot(rows, summary):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(11.2, 7.45), dpi=DPI)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def txt(x, y, value, color=INK, size=10, align="left", bold=False):
        ax.text(x, y, value, va="center", ha=align, color=color, fontsize=size,
                weight="bold" if bold else "normal")

    def line(x, x2, y):
        ax.plot([x, x2], [y, y], color=LINE, linewidth=.9)

    def tile(x, y, data):
        (symbol, bg, color) = data
        ax.add_patch(Rectangle((x-.018, y-.015), .036, .030, facecolor=bg, edgecolor="none"))
        txt(x, y, symbol, color, 9, "center", True)

    legend = {
        (1, 0): ("F", BLUE, "white"), (0, 1): ("N", ORANGE, "white"),
        (1, 1): ("2", "#50667A", "white"), (0, 0): ("0", "#DCE5EB", INK),
        None: ("–", "#F2F4F6", GRAY),
    }
    p = summary["primary"]
    txt(.04, .94, "Who delivered immediately after checking the catalog?", size=18.4, bold=True)
    txt(.04, .89, f'{p["common_strata"]} of 64 matched history–level pairs   /   '
        f'{p["histories"]} of 16 histories   /   Each cell compares two independent decisions in the same state', GRAY)
    line(.04, .96, .855)
    txt(.04, .758, "History", GRAY, 9)
    for w, x in (("Stable rule", .204), ("Changed rule", .398)):
        txt(x, .81, w, align="center", bold=True, size=11)
        for k in LEVELS:
            txt(x + (k-2.5)*.041, .758, str(k), GRAY, 9, "center")
    for r in rows:
        y = .717 - (r["cohort"]-1)*.034
        x = (.204 if r["world"] == "stable" else .398) + (r["level"] - 2.5) * .041
        if r["level"] == 1 and r["world"] == "stable":
            txt(.065, y, f'{r["cohort"]:02d}', GRAY, 9.5, "center")
        key = (r["facts"]["immediate"], r["procedure"]["immediate"]) if r["matched"] else None
        tile(x, y, legend[key])
    txt(.04, .143, "Columns 1–4 count distinct methods tied for lowest cost.", GRAY, 9)
    labels = ("Only facts", "Only with note", "Both", "Neither", "Unmatched")
    for i, data in enumerate(legend.values()):
        x = [.056, .211, .385, .056, .211][i]
        y = .094 if i < 3 else .05
        tile(x, y, data)
        txt(x+.026, y, labels[i], size=9.4)

    txt(.53, .81, "What changed when the note appeared?", size=11, bold=True)
    txt(.53, .758, "Note minus facts, percentage points per history", GRAY, 9)
    txt(.53, .722, "Each history with a matched pair has equal weight.", GRAY, 9)
    endpoints = {"immediate": p, **summary["secondary"]}
    for i, (m, label) in enumerate((("immediate", "Immediate delivery"), ("wrong", "Wrong first order"),
                                     ("no_operation", "No processing"), ("exact", "Final delivery"))):
        means = endpoints[m]["history_mean"]
        y = .623 - i*.055
        txt(.53, y, label, bold=i == 0, size=9.6)
        for w, x in (("stable", .82), ("changed", .92)):
            if i == 0:
                txt(x, .675, w.capitalize(), GRAY, 9.4, "center", True)
            value = means[w]
            txt(x, y, f"{value*100:+.1f}" if value is not None else "—", INK, 10, "center", i == 0)
    line(.53, .96, .415)
    txt(.53, .366, "Immediate delivery by number of low-cost methods", size=10, bold=True)
    txt(.53, .325, "Number delivered with facts alone / with added note", GRAY, 9)
    for x, label in ((.567, "Level"), (.655, "Pairs"), (.784, "Stable"), (.91, "Changed")):
        txt(x, .266, label, GRAY, 9, "center", True)
    for k in LEVELS:
        y = .219 - (k-1)*.05
        txt(.567, y, str(k), align="center")
        for w, x in (("stable", .784), ("changed", .91)):
            group = summary["worlds"][w]["levels"][str(k)]["matched"]
            if w == "stable":
                txt(.655, y, str(group["n"]), align="center")
            values = [group["totals"][a]["immediate"] for a in ("facts", "procedure")]
            txt(x, y, f"{values[0]} / {values[1]}" if group["n"] else "—", align="center")
    return fig


def render(source, output):
    import matplotlib as mpl
    rows, summary = checked_data(source)
    output.mkdir(exist_ok=False, parents=True)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42,
                         "text.color": INK, "axes.labelcolor": GRAY, "axes.spines.left": False,
                         "axes.spines.bottom": False, "axes.spines.top": False, "axes.spines.right": False,
                         "xtick.color": GRAY, "ytick.color": GRAY}):
        for stem, fig in (("catalog", plot(rows, summary)),):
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
        "unit": "16 independent acquisition histories", "raster_dpi": DPI, "matplotlib": mpl.__version__,
        "sources": {n: digest((source/n).read_bytes()) for n in ("summary.json", "assignments.json")},
        "transform": "Matched inspections only. Each included history gets equal weight in differences.",
        "files": files,
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
