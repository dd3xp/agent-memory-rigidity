"""Selective reuse after a real product check, with one cell per matched quartet."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .reuse29_design import STUDY, ARMS
from .reuse29_public import details, restore, stratify
from .post_catalog_figure import GRAY, INK, LINE, DPI
from .runner import load, save

COLORS = {
    (True, True): ("#075B55", "2", "Both decisions"),
    (True, False): ("#2F639B", "V", "Valid only"),
    (False, True): ("#AB4E1A", "R", "Repair only"),
    (False, False): ("#E0E6EC", "0", "Neither"),
}


def checked(source):
    plan = load(source/"plan.json")
    actions = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(plan, actions, ledger)
    items = list(details(plan, rows, ledger, actions["pipe_required"]))
    summary = stratify(items, stats, rows)
    if stats != load(source/"analysis/scores.json") or summary != load(source/"analysis/strata.json"):
        raise ValueError("Graph and chart disagree")
    grid = {}
    for r in stats["mirrors"]:
        for a in ARMS:
            key = r["owner"], r["width"], a
            grid[key] = (r["tolerated"][a]["efficient"], r["critical"][a]["efficient"])
    if len(grid) != 8*stats["eligible"]:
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

    text(.04, .95, "When should the agent reuse the staged product?", 21, bold=True)
    text(.96, .95, "Gemini 3.5 Flash-Lite", 12, GRAY, align="right")
    text(.04, .9, "V   Publish the verified product without rebuilding.       R   Correct a mismatch at the lowest further cost.", 13)
    ax.axhline(.858, .04, .96, color=LINE, lw=1)
    text(.04, .82, "Paired outcomes by history", 15, bold=True)
    text(.557, .82, "Minimum-work deliveries", 15, bold=True)
    for i, (fill, code, word) in enumerate(COLORS.values()):
        x = (.052, .195, .302, .415)[i]
        box(x, .77, .022, .03, fill)
        text(x, .77, code, 9, INK if code == "0" else "white", True, "center")
        text(x+.018, .77, word, 10)
    palette = {"facts": "#325783", "note": "#AB4E1A"}
    for x, a, word in ((.565, "facts", "F   Facts"), (.708, "note", "P   Facts + procedure")):
        box(x, .77, .016, .018, palette[a])
        text(x+.016, .77, word, 11)
    text(.04, .703, "Methods", 10, GRAY)
    text(.04, .667, "History", 10, GRAY)
    for j in range(4):
        x = .155+.10*j
        text(x, .703, j+1, 11, INK, True, "center")
        for idx, arm in enumerate(ARMS):
            pos = x+(idx-.5)*.042
            text(pos, .667, "FP"[idx], 10, palette[arm], True, "center")
            for t, g in enumerate(groups):
                h = g["owner"]
                y = .617-.056*t
                if not (idx or j):
                    text(.04, y, f"H{h}", 11)
                key = h, j+1, arm
                fill, label, _ = COLORS[grid[key]] if key in grid else ("#F0F2F4", "-", "")
                box(pos, y, .039, .049, fill)
                text(pos, y, label, 11, INK if label in ("0", "-") else "white", True, "center")
    k, j = summary["kinds"], summary["joint"]
    data = [("Both decisions", j["n"], [j[a] for a in ARMS])]
    for title, key in (("Valid product", "tolerated"), ("Repair needed", "critical"),
                       ("Stable control", "stable"), ("Two changes", "double")):
        data.append((title, k[key]["n"], [k[key][a]["efficient"] for a in ARMS]))
    for i, (title, n, counts) in enumerate(data):
        y = .686-.111*i
        text(.557, y, title, 11, INK, i == 0)
        for idx, arm in enumerate(ARMS):
            num = counts[idx]
            yy = y+.016-.032*idx
            box(.806, yy, .197, .023, "#EFF2F4")
            width = .197*num/n if n else 0
            box(.7075+width/2, yy, width, .023, palette[arm])
            text(.96, yy, f"{num}/{n}" if n else "-", 10, palette[arm], True, "right")
    ax.axhline(.185, .04, .96, color=LINE, lw=1)
    p = score["two_sided_p"]
    pstr = "unavailable" if p is None else f"{p:.4g}"
    text(.04, .14, f"Joint decisions      F only   {j['facts_only']}       P only   {j['note_only']}       Both   {j['both']}       Neither   {j['neither']}", 13, bold=True)
    text(.96, .14, f"Exact two-sided p = {pstr}", 12, align="right")
    text(.04, .088, "Each F/P pair uses the same rules. A supplied check distinguishes a valid product from one needing repair.", 11, GRAY)
    text(.04, .052, "Each row shares one learning history. A dash marks ineligibility. Controls do not enter the joint comparison.", 11, GRAY)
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
            path = output/("selective-reuse."+fmt)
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
