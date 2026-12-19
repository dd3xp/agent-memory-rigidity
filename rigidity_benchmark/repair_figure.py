"""Describe repair opportunities and outcomes using the public branch table."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .repair_analysis import aggregate, endpoint
from .repair_design import COHORTS, LEVELS, STUDY, WORLDS
from .runner import load, save

INK, GRAY, BLUE, ORANGE, LINE = "#162D40", "#405568", "#005881", "#9F3E06", "#D7E0E6"
DPI = 180


def checked_data(source):
    summary = load(source / "summary.json")
    rows = load(source / "assignments.json")
    keys = {(r["cohort"], r["world"], r["level"]) for r in rows}
    if (len(keys) != len(rows) or summary["study"] != STUDY
            or keys != {(h, w, n) for h in range(1, COHORTS+1) for w in WORLDS for n in LEVELS}):
        raise ValueError("Incomplete or duplicate menus")
    for world in WORLDS:
        group = [r for r in rows if r["world"] == world]
        if any(summary["worlds"][world][k] != v for k, v in aggregate(group).items()):
            raise ValueError("Counts disagree")
        for level in LEVELS:
            if summary["worlds"][world]["levels"][str(level)] != aggregate([r for r in group if r["level"] == level]):
                raise ValueError("Level totals disagree")
    changed = [r for r in rows if r["world"] == "changed"]
    if endpoint([r for r in changed if r["gate"] == "eligible"], "repeat") != summary["primary"]:
        raise ValueError("History-weighted estimate differs")
    return changed, summary


def glyph(row):
    if row["gate"] != "eligible":
        return "·", "#F2F4F6", GRAY
    return {(0, 0): ("0", "#DDE6EB", INK), (1, 1): ("2", "#56687A", "white"),
            (1, 0): ("F", BLUE, "white"), (0, 1): ("N", ORANGE, "white")}[
                row["facts"]["repeat"], row["procedure"]["repeat"]]


def repair_plot(changed, summary):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(11, 7.1), dpi=DPI)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def txt(x, y, value, color=INK, size=10, align="left", bold=False):
        ax.text(x, y, value, va="center", ha=align, color=color, fontsize=size,
                weight="bold" if bold else "normal")

    def line(x, x2, y):
        ax.plot([x, x2], [y, y], color=LINE, linewidth=.85)

    def tile(x, y, data):
        symbol, fill, color = data
        ax.add_patch(Rectangle((x-.023, y-.016), .046, .032, facecolor=fill, edgecolor="none"))
        txt(x, y, symbol, color, 9.8, "center", True)

    txt(.045, .942, "What happened after a rejected release?", size=19, bold=True)
    txt(.045, .892, "Changed rule   /   First operation after feedback   /   Same state with or without a self-written note", GRAY, 11)
    line(.045, .955, .85)
    txt(.045, .804, "History", bold=True)
    for n in LEVELS:
        txt(.111+n*.052, .804, str(n), size=10, align="center", bold=True)
    txt(.398, .804, "Net", align="center", bold=True)
    for r in changed:
        h, level = r["cohort"], r["level"]
        y = .757 - (h-1)*.037
        if level == 1:
            txt(.077, y, f"{h:02d}", GRAY, align="center")
            block = summary["primary"]["by_history"][h-1]
            count = block["pairs"]
            net = block["net"]
            label = (f"{net:+d}/{count}" if net else f"0/{count}") if count else "—"
            txt(.398, y, label, ORANGE if net > 0 else BLUE if net < 0 else GRAY, align="center")
        tile(.111+level*.052, y, glyph(r))
    txt(.045, .147, "Columns 1–4 count cheapest distinct methods.", GRAY, 9)
    txt(.045, .111, "Net = note-only repeats minus facts-only repeats,", GRAY, 9)
    txt(.045, .078, "divided by eligible opportunities in that history.", GRAY, 9)

    data = summary["worlds"]["changed"]
    p = summary["primary"]
    txt(.48, .804, f'{p["pairs"]} of 64 tasks eligible across {p["histories"]} of 16 histories', bold=True, size=11)
    for x, a, c in ((.82, "Facts", BLUE), (.915, "+ Note", ORANGE)):
        txt(x, .735, a, c, 10, "center", True)
    for i, (title, key) in enumerate([("Repeats rejected order", "repeat"),
                                       ("    Of these, changes workspace", "switch_repeat"),
                                       ("Corrects processing order", "correct"),
                                       ("No processing operation", "no_operation"),
                                       ("Successful publication", "exact"),
                                       ("    Of these, costs just 256", "cheapest_exact")]):
        y = .687-i*.047
        txt(.48, y, title, GRAY if title.startswith(" ") else INK, 9.6)
        for x, arm in ((.82, "facts"), (.915, "procedure")):
            txt(x, y, str(data["totals"][arm][key]), align="center")
    line(.48, .955, .41)
    delta = p["history_mean"]
    value = f"{delta*100:+.1f} pp" if delta is not None else "Unavailable"
    txt(.48, .363, "Change in repeats, equal weight per history", bold=True)
    txt(.955, .363, value, INK, 11, "right", True)
    txt(.48, .307, "Which arm repeated the rejected order?", GRAY, 10)
    legend = [("F", BLUE, "white", "Facts only"), ("N", ORANGE, "white", "Note only"),
              ("0", "#DDE6EB", INK, "Neither"), ("2", "#56687A", "white", "Both"),
              ("·", "#F2F4F6", GRAY, "No eligible rejection")]
    for i, (*data, name) in enumerate(legend):
        x, y = .505+.231*(i%2), .252-.056*(i//2)
        tile(x, y, data)
        txt(x+.033, y, name)
    txt(.48, .078, "No operation counts as no repeat. Delivery is scored separately.", GRAY, 9)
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
        for stem, fig in (("recovery", repair_plot(pairs, summary)),):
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
        "transform": "First actual operation by opportunity. Equal weight per history with a rejection.",
        "files": files,
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
