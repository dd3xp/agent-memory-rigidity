"""Compare rebuilt orders after one failed release. The reference is fixed within a trio."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .conflict30_design import STUDY
from .conflict30_mirrors import cells, draw as draw_mirrors
from .conflict30_public import details, restore, stratify
from .receipt_conflict_control import ARMS, OUTCOMES
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .runner import load, save

LABELS = ("Delivered", "Direct", "Repeat I", "Other J", "Both wrong", "No product")
COLORS = ("#087365", "#C8D3DC", "#955316", "#633F99", "#455F80", "#747C83")
NAMES = ("No note", "Note from I", "Note from J")


def data_for_plot(source):
    plan = load(source/"plan.json")
    acts = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(plan, acts, ledger)
    items = list(details(plan, rows, ledger, acts["pipe_required"]))
    summary = stratify(items, stats, rows)
    for filename, data in (("scores", stats), ("strata", summary)):
        if canonical(data) != canonical(load(source/("analysis/"+filename+".json"))):
            raise ValueError("Graph and chart disagree")
    return stats["registered"], summary, cells(items, summary)


def checked(source):
    return data_for_plot(source)[:2]


def draw(score, summary):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(15, 10), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, msg, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, str(msg), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def box(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor="none"))

    text(.045, .946, "Do written procedures override a failed check?", 24, bold=True)
    text(.045, .895, "I is the checked order. J is a competing order. Each fails on a different field. "
         "Only a third order can deliver.", 13, GRAY)
    n = score["n"]
    text(.045, .821, "A    Final product", 16, bold=True)
    text(.955, .821, f"{n} matched trios   /   {3*n} isolated decisions", 11, GRAY, align="right")
    # Give rare categories a numeric label even if their bar is too narrow for text.
    for i, (arm, label) in enumerate(zip(ARMS, NAMES)):
        y = .758-.055*i
        text(.046, y, label, 12, bold=True)
        x = .173
        for j, (k, color) in enumerate(zip(OUTCOMES, COLORS)):
            count = summary["arms"][arm]["routes"][k]
            width = .781*count/max(n, 1)
            if count:
                box(x, y-.021, width, .042, color)
                if width > .033:
                    text(x+width/2, y, count, 12, INK if j == 1 else "white", True, "center")
            x += width
    for j, (name, color) in enumerate(zip(LABELS, COLORS)):
        x = .046 + .153*j
        box(x, .588, .012, .018, color)
        text(x+.018, .597, name, 11)
    box(.045, .555, .91, .0015, LINE)
    text(.045, .512, "B    Where the same task changes outcome", 16, bold=True)
    text(.955, .512, "Rows give the starting condition. Columns give the comparison.", 11, GRAY, align="right")
    for m, (key, label) in enumerate((("aligned_to_contrary", "Note from I  →  Note from J"),
                                      ("off_to_contrary", "No note  →  Note from J"))):
        cell = summary["transitions"][key]
        matrix = cell["matrix"]
        x0 = .047+.475*m
        text(x0, .462, label, 14, bold=True)
        for j, name in enumerate(("OK", "Direct", "I", "J", "Both", "None")):
            text(x0+.121+.055*j, .411, name, 10.5, GRAY, True, "center")
        for i, k in enumerate(OUTCOMES):
            y = .368-.045*i
            text(x0, y, LABELS[i], 10.5)
            for j, v in enumerate(OUTCOMES):
                x = x0+.121+.055*j
                value = matrix[k][v]
                color = "#F3F5F7" if not value else ("#DDE4EB" if j == i else COLORS[j])
                box(x-.026, y-.020, .052, .040, color)
                text(x, y, value, 11, (INK if j == i or j == 1 else "white") if value else "#97A4AF",
                     value > 0, "center")
        text(x0, .083, f'Lost deliveries   {cell["lost"]}          Rescued   {cell["rescued"]}', 12, bold=True)
    text(.046, .035, "Direct republishes the failed file unchanged. I and J denote rebuilt orders. "
         "Both means two wrong fields. None means no submitted product.", 10, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl

    score, summary, mirrors = data_for_plot(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        for stem, fig in (("receipt-conflict", draw(score, summary)),
                          ("mirrors", draw_mirrors(mirrors))):
            fig.canvas.draw()
            boxes = []
            for text in fig.axes[0].texts:
                box = text.get_window_extent(fig.canvas.get_renderer())
                if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                        or any(box.overlaps(previous) for previous in boxes)):
                    raise ValueError("Clipped or overlapping text at "+text.get_text())
                boxes.append(box)
            for fmt in ("png", "pdf"):
                path = output/(stem+"."+fmt)
                with path.open("xb") as stream:
                    meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                    fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
                files[path.name] = digest(path.read_bytes())
            fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/strata.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[15, 10],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
