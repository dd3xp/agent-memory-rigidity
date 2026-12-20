"""Each indexed square represents one decision, aligned across all three views."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .crossed_design import STUDY, VIEWS
from .crossed_public import details, restore, stratify
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .runner import load, save

COLORS = {
    "accepted": ("#11685D", "Y", "Delivered"),
    "obsolete": ("#AF461B", "I", "Incompatible product"),
    "other_error": ("#705484", "X", "Other wrong product"),
    "no_product": ("#DFE6E9", "-", "No submission"),
}
TITLES = ("No history", "Compatible note", "Incompatible note")


def checked(source):
    plan = load(source/"plan.json")
    actions = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(plan, actions, ledger)
    items = list(details(plan, rows, ledger, actions["pipe_required"]))
    summary = stratify(items, stats)
    if stats != load(source/"analysis/scores.json") or summary != load(source/"analysis/strata.json"):
        raise ValueError("Graph and chart disagree")
    grid = {(r["block"], r["target"], r["width"], r["view"]): r["product"] for r in items}
    if len(grid) != 24*stats["eligible"]:
        raise ValueError("Missing paired cells")
    return plan["schedule"], grid, stats["registered"], summary


def draw(groups, grid, score, summary):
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

    text(.035, .957, "One task, two old procedures", 22, bold=True)
    text(.963, .955, "Gemini 3.5 Flash-Lite     /     V27", 11, GRAY, align="right")
    text(.035, .916, "Read each cell at the same position across panels. Each row swaps which of two old contracts is required on the same files.", 11, GRAY)
    for x, (color, mark, name) in zip((.036, .248, .533, .789), COLORS.values()):
        rect(x, .867, .022, .026, color)
        text(x+.011, .867, mark, 9, INK if mark == "-" else "white", True, "center")
        text(x+.03, .867, name, 10)
    rect(.035, .828, .929, .0009, LINE)
    text(.035, .780, "Pair", 10, GRAY, True)
    text(.035, .739, "Target", 10, GRAY)
    for j, view in enumerate(VIEWS):
        x0 = .107+j*.296
        text(x0, .780, TITLES[j], 13, bold=True)
        for offset, l in ((0, "A"), (4, "B")):
            text(x0+.064+offset*.033, .739, l+"  /  methods", 9, GRAY, True, "center")
        for col in range(8):
            text(x0+.015+col*.033, .707, col%4+1, 9, GRAY, align="center")
        for row, group in enumerate(groups):
            y = .668-row*.046
            if j == 0:
                text(.037, y, "P"+str(row+1), 11, INK, True)
            for col in range(8):
                key = row+1, group["edge"][col//4], col%4+1, view
                x = x0+col*.033
                if key not in grid:
                    rect(x, y, .030, .039, "#F5F6F8")
                    continue
                color, mark, _ = COLORS[grid[key]]
                rect(x, y, .030, .039, color)
                text(x+.015, y, mark, 10, INK if mark == "-" else "white", True, "center")
        tally = summary["all"]["views"][view]
        text(x0, .293, str(tally["accepted"])+" of "+str(score["n"])+" delivered", 12, COLORS["accepted"][0], True)
        text(x0, .258, str(tally["obsolete"])+" incompatible submissions", 11, COLORS["obsolete"][0])
    rect(.035, .215, .929, .0009, LINE)
    text(.035, .172, "Paired incompatible submissions", 13, bold=True)
    p = "undefined" if score["two_sided_p"] is None else format(score["two_sided_p"], ".4g")
    msg = (f'Incompatible note only   {score["stale_only"]}       Compatible note only   {score["matched_only"]}'
           f'       Both   {score["both"]}       Neither   {score["neither"]}       Exact two-sided p = {p}')
    text(.035, .132, msg, 11)
    text(.035, .084, "A and B identify the two targets within a pair. The same note changes role when the target switches. Blank rows indicate ineligible pairs.", 10, GRAY)
    text(.035, .052, "Each column offers four sites and eight minimum-work routes. The number of distinct processing methods varies from one to four.", 10, GRAY)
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
            path = output/("crossed."+fmt)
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
