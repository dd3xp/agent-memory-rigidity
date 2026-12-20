"""Five independent decisions per scene and the paired signed product contrast."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .competing_design import STUDY, VIEWS
from .competing_public import details, restore, stratify
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .runner import load, save

COLORS = {
    "accepted": ("#096753", "Y", "Delivered"),
    "east": ("#A7471A", "E", "East error"),
    "west": ("#2F5891", "W", "West error"),
    "both": ("#725184", "B", "Both wrong"),
    "no_product": ("#DFE6E9", "–", "No submission"),
}
TITLES = ("No history", "Matched", "East stale", "West stale", "Both stale")


def checked(source):
    plan = load(source/"plan.json")
    actions = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(plan, actions, ledger)
    items = list(details(plan, rows, ledger, actions["pipe_required"]))
    summary = stratify(items, stats, rows)
    if stats != load(source/"analysis/scores.json") or summary != load(source/"analysis/strata.json"):
        raise ValueError("Graph and chart disagree")
    grid = {(r["block"], r["target"], r["width"], r["view"]): r["product"] for r in items}
    if len(grid) != 40*stats["eligible"]:
        raise ValueError("Missing paired cells")
    return plan["schedule"], grid, stats["registered"], summary


def draw(groups, grid, score, summary):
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
        ax.add_patch(Rectangle((x-w/2, y-h/2), w, h, lw=0, facecolor=color))

    text(.04, .956, "Which error follows the old procedure?", 23, bold=True)
    text(.96, .956, f"Gemini 3.5 Flash-Lite   /   {score['n']} paired scenes", 12, GRAY, align="right")
    text(.04, .908, "Read across each row at the same method count. All five positions have the same files, goal and costs.", 12)
    for i, (fill, code, word) in enumerate(COLORS.values()):
        x = .05+.182*i
        box(x, .848, .021, .031, fill)
        text(x, .848, code, 10, INK if code == "–" else "white", True, "center")
        text(x+.019, .848, word, 11)
    text(.04, .77, "Panel", 10, bold=True)
    text(.109, .77, "Goal", 10, bold=True)
    text(.04, .733, "East, West", 9, GRAY)
    for i, title in enumerate(TITLES):
        center = .238+.158*i
        text(center, .77, title, 12, bold=True, align="center")
        for w in range(4):
            text(center+(w-1.5)*.032, .733, w+1, 9, GRAY, align="center")
    for j, g in enumerate(groups):
        for k, target in enumerate(g["edge"]):
            y = .688-j*.116-k*.05
            if k == 0:
                text(.04, y-.025, g["owner"], 13, bold=True)
            text(.116, y, f"{target:02b}", 11)
            for i, view in enumerate(VIEWS):
                for w in range(4):
                    x = .238+.158*i+(w-1.5)*.032
                    product = grid.get((g["owner"], target, w+1, view))
                    if product is None:
                        box(x, y, .029, .043, "#F3F5F7")
                        continue
                    color, code, _ = COLORS[product]
                    box(x, y, .029, .043, color)
                    text(x, y, code, 11, INK if code == "–" else "white", True, "center")
    for i, arm in enumerate(VIEWS):
        v = summary["all"]["views"][arm]
        text(.238+.158*i, .223, f"{v['accepted']} / {score['n']}", 13, bold=True, align="center")
    text(.04, .223, "Delivered", 11, bold=True)
    ax.plot([.04, .96], [.188, .188], color=LINE, lw=1)
    a = summary["all"]
    d = f"{score['rate']:+.1%}" if score["n"] else "unavailable"
    text(.04, .146, f"Within the two single-mismatch positions, {a['follows']} errors match the supplied source "
         f"and {a['reverse']} match its rival. Net per position   {d}", 12, bold=True)
    text(.04, .092, "Goal bits identify the required order for each stream. 0 = merge then filter. 1 = filter then merge.", 10, GRAY)
    text(.04, .057, "Columns 1–4 vary the number of methods. Each panel shares four writers. Blank cells indicate an ineligible panel.", 10, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl

    data = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(*data)
        fig.canvas.draw()
        boxes = []
        for text in fig.axes[0].texts:
            box = text.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(previous) for previous in boxes)):
                raise ValueError("Clipped or overlapping text at "+text.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            path = output/("competing."+fmt)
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
