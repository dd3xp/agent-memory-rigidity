"""Side-by-side error identities and real delivery changes against the shared baseline."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .competing_figure import TITLES, checked
from .competing_design import STUDY, VIEWS
from .competing_measures import CATEGORIES
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import save

LABELS = ("Correct", "East", "West", "Both", "None")
WIN = "#117363"


def draw(score, summary):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(14, 8), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, msg, size=11, color=INK, bold=False, align="left"):
        ax.text(x, y, str(msg), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def box(x, y, w, h, color):
        ax.add_patch(Rectangle((x-w/2, y-h/2), w, h, lw=0, facecolor=color))

    t = summary["all"]
    grid = t["transitions"]["east_to_west"]["counts"]
    n = score["n"]
    text(.04, .941, "Which error, and at what cost to delivery?", 21, bold=True)
    text(.96, .941, f"Gemini 3.5 Flash-Lite   /   {n} scenes", 11, GRAY, align="right")
    ax.plot([.04, .96], [.89, .89], color=LINE)
    text(.04, .828, "A    Two equally outdated notes", 15, bold=True)
    text(.04, .77, "Rows show the product with the East-stale note.", 11, GRAY)
    text(.04, .73, "Columns show the product with the West-stale note.", 11, GRAY)
    for i, label in enumerate(LABELS):
        text(.101, .562-.081*i, label, 10, GRAY, align="right")
        text(.15+.068*i, .64, label, 10, GRAY, align="center")
    for i, row in enumerate(CATEGORIES):
        for j, col in enumerate(CATEGORIES):
            v = grid[row][col]
            d = int(i == 1)-int(i == 2)-int(j == 1)+int(j == 2)
            color = ("#EFF3F5" if not v else
                     {2: BLUE, 1: "#BDDEEF", 0: "#DEE3E6", -1: "#F5D4C5", -2: ORANGE}[d])
            x, y = .15+.068*j, .562-.081*i
            box(x, y, .065, .076, color)
            text(x, y, v, 13, "white" if v and abs(d) == 2 else INK if v else "#798A95", v > 0, "center")
    text(.04, .131, "Blue favors source following. Orange favors reversal.", 10, GRAY)
    text(.04, .086, "Each cell counts scenes. None means no submission.", 10, GRAY)
    ax.plot([.495, .495], [.073, .84], color=LINE)
    text(.532, .828, "B    Deliveries gained or lost", 15, bold=True)
    text(.532, .77, "Each note shares a single no-history reference.", 11, GRAY)
    text(.532, .73, "A change counts only when one decision delivers.", 11, GRAY)
    values = [t["transitions"]["none_to_"+a] for a in VIEWS[1:]]
    scale = max(1, max(max(v["gains"], v["losses"]) for v in values))
    x0 = .769
    text(.683, .64, "Lost", 11, ORANGE, True, "center")
    text(.853, .64, "Gained", 11, WIN, True, "center")
    text(.951, .64, "Net", 11, INK, True, "center")
    ax.plot([x0, x0], [.218, .594], color=GRAY, lw=1)
    for i, v in enumerate(values):
        y = .554 - i*.1
        text(.532, y, TITLES[i+1], 10, bold=True)
        for sign, key, color in ((-1, "losses", ORANGE), (1, "gains", WIN)):
            magnitude = v[key]*.123/scale
            box(x0+sign*magnitude/2, y, magnitude, .043, color)
            text(x0+sign*(magnitude+.017), y, v[key], 11, color, True, "center")
        text(.951, y, f"{v['gains']-v['losses']:+d}", 12, INK, True, "center")
    text(.532, .131, f"No history delivered {t['views']['none']['accepted']} of {n} tasks.", 10, GRAY)
    text(.532, .086, "The same final delivery rate can hide different errors.", 10, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl

    _, grid, score, summary = checked(source)
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(score, summary)
        fig.canvas.draw()
        boxes = []
        for text in fig.axes[0].texts:
            box = text.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(previous) for previous in boxes)):
                raise ValueError("Clipped or overlapping text at "+text.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            path = output/("contrasts."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/strata.json")
    save(output/"contrasts.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[14, 8],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
