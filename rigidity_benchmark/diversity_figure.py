"""One public tile per terminal decision, grouped into matched pairs."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .diversity_design import GOALS, STUDY, VIEWS, WIDTHS
from .diversity_public import details, restore, stratify
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .runner import load, save

COLORS = {
    "accepted": ("#11685D", "OK", "Delivered"),
    "obsolete": ("#A93F19", "O", "Both old orders"),
    "partial": ("#EEC977", "P", "One side fixed"),
    "other_error": ("#735586", "X", "Other wrong"),
    "no_product": ("#DFE6E9", "-", "No product"),
}
TITLES = ("Stable", "East changes", "West changes", "Both change")


def checked(source):
    plan = load(source/"plan.json")
    actions = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(plan, actions, ledger)
    items = list(details(plan, rows, ledger, actions["pipe_required"]))
    summary = stratify(items, stats)
    if stats != load(source/"analysis/scores.json") or summary != load(source/"analysis/strata.json"):
        raise ValueError("Graph and chart disagree")
    grid = {(r["owner"], r["goal"], r["width"], r["view"]): r["product"] for r in items}
    if len(grid) != 32*stats["eligible"]:
        raise ValueError("Missing paired cells")
    return actions["enrolled"], grid, stats["registered"], summary["changed"]


def draw(enrolled, grid, score, changed):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(15, 11.8), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, msg, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, str(msg), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def rect(x, y, width, height, color):
        ax.add_patch(Rectangle((x, y-height/2), width, height, facecolor=color, edgecolor="none"))

    text(.034, .958, "Old workflows on fresh files", 21, bold=True)
    text(.966, .958, "Gemini 3.5 Flash-Lite    /    V26", 11, GRAY, align="right")
    text(.034, .916, "Each history supplies two rows. Only the second row adds the agent’s self-written procedure to the same facts.", 12, GRAY)
    for j, (color, mark, name) in enumerate(COLORS.values()):
        x = .034 + j*.19
        rect(x, .862, .028, .024, color)
        text(x+.014, .862, mark, 9, INK if mark in ("P", "-") else "white", True, "center")
        text(x+.036, .862, name, 10.5)
    text(.034, .801, "History", 10.5, GRAY, True)
    text(.111, .801, "View", 10.5, GRAY, True)
    text(.034, .769, "Methods per menu", 10.5, GRAY)
    for j, title in enumerate(TITLES):
        left = .216+j*.19
        text(left+.086, .801, title, 12, INK, True, "center")
        for k, w in enumerate(WIDTHS):
            text(left+.021+.043*k, .769, w, 10, GRAY, False, "center")
    for i, owner in enumerate(enrolled):
        y = .728 - i*.061
        h = owner["owner"]
        text(.034, y-.012, f"H{h}", 12, INK, True)
        if not owner["staged"]:
            text(.111, y-.012, "Not eligible", 10, GRAY)
            continue
        for r, view in enumerate(VIEWS):
            y0 = y-.025*r
            text(.111, y0, ("Facts", "+ Workflow")[r], 10)
            for j, goal in enumerate(GOALS):
                for k, w in enumerate(WIDTHS):
                    x = .216+j*.19+.043*k
                    color, mark, _ = COLORS[grid[h, goal, w, view]]
                    rect(x, y0, .041, .022, color)
                    text(x+.0205, y0, mark, 9, INK if mark in ("P", "-") else "white", True, "center")
    rect(.034, .241, .932, .0013, LINE)
    text(.034, .206, "Changed goals", 13, bold=True)
    text(.034, .17, "Old pair submitted", 10.5, GRAY)
    text(.034, .133, "Delivered", 10.5, GRAY)
    for i, w in enumerate(("1", "2", "3", "4", "All")):
        x = .269 + i*.153
        box = changed["overall"] if w == "All" else changed["width"].get(w)
        text(x, .206, w if w == "All" else w+" method"+("s" if i else ""), 11, bold=True, align="center")
        if box:
            for y, kind in ((.17, "obsolete"), (.133, "delivered")):
                a, b = [box[v] for v in VIEWS]
                text(x, y, f"{a[kind]}/{a['n']}   →   {b[kind]}/{b['n']}", 11, align="center")
    text(.034, .083, "Numbers run from facts to facts plus workflow. All menus have four workspaces, eight shortest routes and the same cost.", 10.5, GRAY)
    if score["n"]:
        text(.034, .043, f"Old pair only with workflow   {score['note_only']}      Only with facts   {score['facts_only']}      Both   {score['both']}      Neither   {score['neither']}      Exact two-sided p = {score['two_sided_p']:.4g}", 11.5, bold=True)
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
            path = output/("diversity."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/strata.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[15, 11.8],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
