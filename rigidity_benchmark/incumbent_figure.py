"""A paired heat map of every eligible v21 task, keeping all eight acquisition rows."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save
from .incumbent_design import ARMS, STUDY
from .incumbent_public import restore

GOALS = ("neither", "east", "west")
CODES = (("D", "Direct success", "#006D62"), ("R", "Other success", BLUE),
         ("X", "Direct rejection", ORANGE), ("F", "Other failure", "#DFE5EB"))


def data(source):
    plan = load(source/"plan.json")
    public = load(source/"actions.json")
    _, scores, _ = restore(plan, public, load(source/"model-decisions.json"))
    if scores != load(source/"analysis/scores.json"):
        raise ValueError("Changed results")
    grid = {(p["owner"], p["width"], p["goal"]): p for p in scores["stable"] + scores["changed"]}
    if len(grid) != 12*scores["eligible"]:
        raise ValueError("Unbalanced grid")
    return public["enrolled"], grid, scores["registered"]


def code(arm):
    return CODES[2 * int(not arm["delivered"]) + int(not arm["direct"])]


def draw(enrolled, grid, primary):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(12, 8.5), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, s, size=10.5, color=INK, bold=False, align="left"):
        ax.text(x, y, str(s), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def bar(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y-h/2), w, h, facecolor=color, edgecolor="none"))

    text(.04, .948, "Submitting an unchanged product after verification", 18, bold=True)
    text(.04, .904, "Gemini 3.5 Flash-Lite     /     Each tile is one matched pair. Read facts on the left, facts + own workflow on the right.", 11, GRAY)
    bar(.04, .87, .92, .0015, LINE)
    for j, (letter, label, color) in enumerate(CODES):
        x = (.04, .247, .45, .68)[j]
        bar(x, .83, .023, .031, color)
        text(x+.0115, .83, letter, 9, INK if letter == "F" else "white", True, "center")
        text(x+.032, .83, label)
    text(.04, .758, "History", 10, bold=True)
    text(.123, .758, "Old wins", 10, bold=True)
    text(.123, .716, "out of 2", 9.5, GRAY)
    for j, title in enumerate(("Stable", "East changed", "West changed")):
        x = .214+.251*j
        text(x+.117, .758, title, 11, bold=True, align="center")
        for k in range(4):
            text(x+.03+.058*k, .716, str(k+1), 10, GRAY, align="center")
    for i, history in enumerate(enrolled):
        y = .671-.052*i
        person = history["owner"]
        text(.04, y, "H"+str(person), 11, bold=True)
        text(.155, y, str(history["deliveries"]), 11, align="center")
        if not history["staged"]:
            bar(.214, y, .734, .042, "#F4F6F8")
            text(.228, y, "No eligible workflow and success pair", 9.5, GRAY)
            continue
        for j, goal in enumerate(GOALS):
            for k in range(4):
                result = grid[person, k+1, goal]
                x = .214+.251*j+.058*k
                for a, arm in enumerate(ARMS):
                    letter, _, color = code(result[arm])
                    shift = .004+.026*a
                    bar(x+shift, y, .025, .042, color)
                    text(x+shift+.0125, y, letter, 10.2, INK if letter == "F" else "white", True, "center")
    text(.04, .248, "Columns 1 to 4 show the number of equal-cost methods. Each history uses the same held-out input across columns.", 10, GRAY)
    bar(.04, .216, .92, .0015, LINE)
    text(.04, .17, f'Changed pairs   /   {primary["n"]} total', 12, bold=True)
    p = primary["two_sided_p"]
    prob = "undefined" if p is None else f"{p:.4g}"
    text(.96, .17, "Two-sided exact p = "+prob, 12, bold=True, align="right")
    for j, (arm, title) in enumerate((("note", "Facts succeed, workflow directly fails"),
                                      ("facts", "Workflow succeeds, facts directly fail"))):
        x = .04+j*.47
        text(x, .11, primary[arm+"_failed_direct"], 15, ORANGE if not j else BLUE, True)
        text(x+.048, .11, title, 10.7)
    text(.04, .045, "Both failing contributes zero. The paired endpoint measures a particular error, not the overall delivery difference.", 10, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl
    checked = data(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(*checked)
        fig.canvas.draw()
        boxes = []
        for text in fig.axes[0].texts:
            box = text.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(previous) for previous in boxes)):
                raise ValueError("Clipped or overlapping text at "+text.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            path = output/("incumbent."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[12, 8.5],
        sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
