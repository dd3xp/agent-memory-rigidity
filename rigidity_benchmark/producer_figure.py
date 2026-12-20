"""One column per new state, with a separate tile for each exposure. Offline."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .producer_design import STUDY, arms
from .producer_public import restore, details, width_rates, stratify
from .runner import load, save


SWATCH = {"accepted": "#146856", "event": "#963352", "obsolete": "#B7501B", "wrong": "#615581", "no_product": "#DFE6E9"}
LABELS = (("facts_a", "Facts    /    A"), ("facts_b", "Facts    /    B"),
          ("note_a", "Workflow    /    A"), ("note_b", "Workflow    /    B"))
TITLE = {"east": "East order changes", "west": "West order changes", "neither": "Both orders stay valid"}


def checked(source):
    plan = load(source/"plan.json")
    facts = load(source/"actions.json")
    rows, scores, _ = restore(plan, facts, load(source/"model-decisions.json"))
    cells = list(details(plan, rows))
    stats = stratify(cells, scores)
    if (scores != load(source/"analysis/scores.json") or stats != load(source/"analysis/strata.json")
            or width_rates(cells) != load(source/"analysis/widths.json")):
        raise ValueError("Figure inputs disagree with paths")
    grid = {}
    for row in cells:
        grid.setdefault((row["history"], row["width"], row["goal"]), {})[row["arm"]] = row
    if len(grid) != 9*scores["eligible"] or any(set(v) != set(arms(w)) for (_, w, _), v in grid.items()):
        raise ValueError("Incomplete grid")
    return facts["enrolled"], grid, scores["registered"], stats["changed"]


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

    text(.034, .960, "Does the producer label change how agents rebuild?", 19, bold=True)
    text(.965, .960, "Gemini 3.5 Flash-Lite    /    V25", 10.5, GRAY, align="right")
    text(.034, .922, "Rows identify the producer in the expired receipt. Letters show the method used for the new submission.", 11.5, GRAY)
    text(.034, .895, "A  learning method        B  preassigned alternative        +  other method        Blank  unassigned", 11.5)
    x = .034
    for name, desc, step in (("accepted", "Delivered", .141), ("event", "Old orders via B or +", .210),
                             ("obsolete", "Old orders via A", .181), ("wrong", "Other error", .155),
                             ("no_product", "No submission", .175)):
        rect(x, .854, .014, .016, SWATCH[name])
        text(x+.021, .854, desc, 10.5)
        x += step
    step = .099
    for owner in enrolled:
        h = owner["owner"]
        x = .170 + (h-1)*step
        text(x+.042, .807, "History "+str(h), 10, INK if owner["staged"] else GRAY, True, "center")
        if owner["staged"]:
            for j in range(4):
                text(x+j*.022+.0095, .783, j+1, 9.5, GRAY, align="center")
        else:
            text(x+.042, .783, "Ineligible", 9, GRAY, align="center")
    text(.034, .783, "Methods offered", 10, GRAY)
    for index, goal in enumerate(("east", "west", "neither")):
        top = .744 - index*.19
        text(.034, top, TITLE[goal], 11.5, bold=True)
        for i, (arm, desc) in enumerate(LABELS):
            y = top - .038 - i*.034
            text(.034, y, desc, 10, GRAY)
            for h in range(1, 9):
                for w in range(1, 5):
                    cell = grid.get((h, w, goal), {}).get(arm)
                    if not cell:
                        continue
                    x = .170 + (h-1)*step + (w-1)*.022
                    status = "event" if cell["wrong_switch"] else cell["product"]
                    rect(x, y, .019, .029, SWATCH.get(status, SWATCH["wrong"]))
                    if cell["route"] != "none":
                        text(x+.0095, y, {"a": "A", "b": "B", "other": "+"}[cell["route"]],
                             9, "white", True, "center")
    rect(.034, .187, .931, .0014, LINE)
    text(.034, .156, "Changed orders with at least two methods", 13, bold=True)
    p = score["two_sided_p"]
    text(.963, .156, "Two-sided exact p = "+(f"{p:.4g}" if p is not None else "NA"), 11, GRAY, align="right")
    for j, (key, title) in enumerate((("wrong_switch", "Old orders via another method"),
                                      ("obsolete", "Any old-order submission"), ("delivered", "Delivery"))):
        x = .034 + j*.318
        out = changed["producer"][key]
        text(x, .118, title, 11, GRAY)
        text(x, .089, f"A   {out['first_only']+out['both']}/{out['n']}       B   {out['second_only']+out['both']}/{out['n']}"
             if out["n"] else "No pairs", 12, bold=True)
    text(.034, .043, "The primary event uses a fixed reference A in both arms. Width 1 and stable goals are outside the test.", 10.5, GRAY)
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
            path = output/("producer."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/strata.json", "analysis/widths.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[15, 11.8],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
