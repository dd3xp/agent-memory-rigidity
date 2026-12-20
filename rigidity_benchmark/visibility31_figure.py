"""Rendered counts from the failed-recipe visibility experiment."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .visibility31_design import STUDY
from .visibility31_public import details, restore, stratify
from .visibility31_mirrors import mirrors
from .receipt_visibility_control import ARMS
from .receipt_conflict_control import OUTCOMES
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .runner import load, save

LABELS = ("Delivered", "Direct", "Repeat I", "Other J", "Both wrong", "No product")
COLORS = ("#087365", "#C8D3DC", "#955316", "#633F99", "#455F80", "#747C83")
NAMES = ("No note", "Compatible note", "Stale note")


def checked(source):
    plan = load(source/"plan.json")
    acts = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(plan, acts, ledger)
    items = list(details(plan, rows, ledger, acts["pipe_required"]))
    summary = stratify(items, stats, rows)
    for filename, data in (("scores", stats), ("strata", summary)):
        if canonical(data) != canonical(load(source/("analysis/"+filename+".json"))):
            raise ValueError("Graph and chart disagree")
    view = mirrors(items)
    if canonical(view) != canonical(load(source/"analysis/mirrors.json")):
        raise ValueError("Mirrored orders disagree")
    return stats["registered"], summary, view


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

    n = score["pairs"]
    text(.04, .946, "What happens when the failed order is hidden?", 23, bold=True)
    text(.04, .897, "All decisions retain the failed product, mismatch verdict and new contract. "
         "The two failed arguments are either visible or withheld.", 12, GRAY)
    text(.04, .821, "A    Published products", 15, bold=True)
    text(.956, .821, f"{n} matched goals per row     /     {6*n} isolated decisions", 11, GRAY, align="right")
    centers = (.589, .659, .728, .796, .867, .941)
    for x, label, color in zip(centers, ("OK", "Direct", "Repeat I", "Other J", "Both", "None"), COLORS):
        text(x, .763, label, 10, GRAY, bold=True, align="center")
        box(x-.025, .741, .05, .005, color)
    for i, arm in enumerate(ARMS):
        y = .71-.103*i
        text(.04, y-.02, NAMES[i], 12, bold=True)
        for j, display in enumerate(("shown", "withheld")):
            y1 = y-.041*j
            cell = summary["cells"][arm+"_"+display]
            text(.176, y1, display.capitalize(), 11, GRAY)
            left = .258
            for x, label, color in zip(centers, OUTCOMES, COLORS):
                count = cell["routes"][label]
                width = count * .269 / max(n, 1)
                box(left, y1-.012, width, .024, color)
                left += width
                text(x, y1, count, 12, INK if count else GRAY, bold=bool(count), align="center")
    text(.04, .405, "I repeats the failed order after rebuilding. J fails on the other field. "
         "Direct resubmits unchanged. Both fields can be wrong.", 10, GRAY)
    box(.04, .367, .92, .001, LINE)
    text(.04, .325, "B    Paired changes after hiding", 15, bold=True)
    text(.56, .325, "C    No note, by method count", 15, bold=True)
    for x, label in zip((.22, .287, .375, .452), ("I removed", "I added", "Gained", "Lost")):
        text(x, .267, label, 10, GRAY, bold=True, align="center")
    for i, arm in enumerate(ARMS):
        y = .222-.053*i
        text(.04, y, NAMES[i], 11, bold=True)
        change = summary["contrasts"][arm]
        for x, k in zip((.22, .287, .375, .452), ("shown_only", "withheld_only",
                         "delivery_gained_by_hiding", "delivery_lost_by_hiding")):
            text(x, y, change[k], 12, bold=True, align="center")
    for x, label in zip((.59, .70, .805, .919), ("Methods", "Pairs", "I shown", "I withheld")):
        text(x, .267, label, 10, GRAY, bold=True, align="center")
    for i, (k, cells) in enumerate(summary["strata"]["width"].items()):
        group = cells["off"]
        for x, val in zip((.59, .70, .805, .919), (k, group["pairs"], group["shown"], group["withheld"])):
            text(x, .225-.041*i, val, 11, bold=True, align="center")
    text(.04, .039, "Gains and losses count deliveries. Only the no-note contrast on repeat I was designated primary. "
         "The same files support two goals.", 10, GRAY)
    return fig


def draw_mirrors(view):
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

    text(.04, .947, "Two goals on the same files", 23, bold=True)
    text(.04, .895, "Each pair reads left to right in the listed goal order. The same writer appears under both goals "
         "and both displays.", 12, GRAY)
    records = view["records"]
    rows = [records[i:i+3] for i in range(0, len(records), 3)]
    for x, label in ((.057, "Set"), (.142, "Methods"), (.243, "Goals")):
        text(x, .8, label, 11, GRAY, True, "center")
    for i, label in enumerate(("No note", "Author of first goal", "Author of second goal")):
        x = .405+i*.22
        text(x, .825, label, 13, INK, True, "center")
        for shift, d in ((-.053, "Shown"), (.053, "Withheld")):
            text(x+shift, .787, d, 10, GRAY, True, "center")
    for i, row in enumerate(rows):
        ref = row[0]
        targets = ref["shown"]["targets"]
        idx = ref["scene"]
        y = .738-i*.036
        if i and idx//4 != rows[i-1][0]["scene"]//4:
            box(.035, y+.0176, .92, .001, LINE)
        text(.057, y, idx, 11, GRAY, align="center")
        text(.142, y, idx%4+1, 11, align="center")
        text(.243, y, " / ".join(format(t, "02b") for t in targets), 11, bold=True, align="center")
        if ([cell["shown"]["origin"] for cell in row] != [None, *targets]
                or [cell["withheld"]["origin"] for cell in row] != [None, *targets]):
            raise ValueError("Unordered writer pair")
        for j, record in enumerate(row):
            for shift, d in ((-.053, "shown"), (.053, "withheld")):
                r = record[d]
                for k, route in enumerate(r["routes"]):
                    x = .405+.22*j+shift+.046*(k-.5)
                    value = r["submitted"][k]
                    lab = "D" if route == "direct" else ("-" if value is None else format(value, "02b"))
                    box(x-.022, y-.014, .044, .028, COLORS[OUTCOMES.index(route)])
                    text(x, y, lab, 10, INK if route == "direct" else "white", True, "center")
    for i, label in enumerate(LABELS):
        x = .04+.151*i
        box(x, .11, .014, .02, COLORS[i])
        text(x+.021, .12, label, 10, bold=True)
    text(.04, .058, "Digits identify the submitted East and West orders. D is direct publication. "
         "The dash denotes no publication. Set numbers follow the frozen schedule.", 10, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl

    score, summary, view = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        for stem, fig in (("visibility", draw(score, summary)), ("orders", draw_mirrors(view))):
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
    sources = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json",
               "analysis/strata.json", "analysis/mirrors.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[15, 10],
         sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
