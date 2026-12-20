"""Plot the complete paired v19 main grid from finite actions alone."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save
from .selective_design import STUDY
from .selective_public import restore, table

COLS = [(1, "tie")] + [(w, p) for w in (2, 3, 4) for p in ("old", "other")]
TYPES = ("First right + delivered", "Submitted old product", "Other unsuccessful path")


def data(source):
    plan = load(source/"plan.json")
    rows, stats = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    scores = load(source/"analysis/scores.json")
    if scores["joint"] != stats["joint"] or scores["registered"] != stats["registered"]:
        raise ValueError("Inconsistent registered result")
    owners = sorted({s["owner"] for s in scores["joint"]})
    if len(owners) != 2:
        raise ValueError("This figure describes the realized two-history cohort")
    grid, stable = {}, Counter()
    for row in table(plan, rows):
        if row["panel"] == "copies":
            continue
        if row["goal"] == "neither":
            stable[row["arm"]] += row["delivered"]
            continue
        key = (row["history"], row["arm"], row["goal"], COLS.index((row["width"], row["price"])))
        if row["delivered"] != row["first_delivered"] or key in grid:
            raise ValueError("Figure needs a separate late-success category")
        grid[key] = 0 if row["first_delivered"] else 1 if row["original_submitted"] else 2
    for s in scores["joint"]:
        for arm in ("facts", "note"):
            col = COLS.index((s["width"], s["price"]))
            if s[arm] != int(all(grid[s["owner"], arm, goal, col] == 0 for goal in ("east", "west"))):
                raise ValueError("Graph cells disagree with paired test")
    return owners, grid, stable, scores


def draw(owners, grid, stable, scores):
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

    text(.04, .951, "Selective repair after a mismatch warning", 19, bold=True)
    text(.04, .906, f'Gemini 3.5 Flash-Lite     /     {len(owners)} of {scores["enrolled"]} histories qualified     /     '
                    f'{len(scores["joint"])} paired sets     /     Current catalog visible', 11, GRAY)
    bar(.04, .873, .92, .001, LINE)
    total = scores["registered"]
    text(.04, .833, "A    Correct first repair and exact delivery on both changes", 13, bold=True)
    for j, (arm, label) in enumerate((("facts", "Facts only"), ("note", "Facts + old workflow"))):
        x = .04 + .255*j
        text(x, .772, label, 11, GRAY)
        text(x, .711, f'{sum(s[arm] for s in scores["joint"])} / {total["n"]}', 21, INK, True)
    text(.57, .771, f'{total["gains"]} facts-only win     {total["losses"]} workflow win     {total["ties"]} ties', 11, bold=True)
    text(.57, .713, f'Net difference {total["net_facts_minus_note"]}    /    Two-sided exact p = {total["two_sided_p"]:.2f}', 11, GRAY)
    bar(.04, .659, .92, .001, LINE)
    text(.04, .616, "B    What happened on each changed task?", 13, bold=True)
    colors = (BLUE, ORANGE, "#E6EDF1")
    labels = ("OK", "Old", "Other")
    for k, x in enumerate((.04, .31, .604)):
        bar(x, .569, .016, .021, colors[k])
        text(x+.023, .569, TYPES[k], 10, GRAY)
    text(.04, .505, "History", 10, GRAY)
    text(.119, .505, "Input", 10, GRAY)
    text(.244, .505, "Change", 10, GRAY)
    for i, (width, price) in enumerate(COLS):
        x = .356 + .074*i
        text(x, .518, str(width), 11, INK, True, "center")
        text(x, .49, {"tie": "Only", "old": "Old", "other": "Alt."}[price], 9, GRAY, False, "center")
    text(.902, .505, "OK", 10, GRAY, True, "center")
    for j, owner in enumerate(owners):
        start = .449 - j*.186
        text(.04, start-.061, f"H{owner}", 12, bold=True)
        for a, arm in enumerate(("facts", "note")):
            y = start - .086*a
            text(.119, y-.019, ("Facts", "+ workflow")[a], 10, bold=True)
            for b, side in enumerate(("east", "west")):
                line = y - .039*b
                text(.244, line, side.capitalize(), 10, GRAY)
                cells = [grid[owner,arm,side,i] for i in range(7)]
                text(.902, line, f"{cells.count(0)} / 7", 10, INK, True, "center")
                for i, k in enumerate(cells):
                    x = .356 + .074*i
                    bar(x-.034, line, .068, .034, colors[k])
                    text(x, line, labels[k], 9, INK if k == 2 else "white", True, "center")
    bar(.04, .095, .92, .001, LINE)
    text(.04, .062, "Column headers give the method count and the cheaper route. Two OK cells in one vertical pair score one joint success.", 9.6, GRAY)
    text(.04, .029, f'Stable deliveries     Facts {stable["facts"]}/{total["n"]}     With workflow {stable["note"]}/{total["n"]}.'
                     '     Duplicate-method controls excluded. Repeated menus share histories.', 9.6, GRAY)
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
            path = output/("selective."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[12, 8.5],
        sources={n:digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
