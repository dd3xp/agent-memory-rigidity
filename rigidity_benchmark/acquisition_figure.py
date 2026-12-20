"""Show all v20 final actions with their matched outcomes. No model access."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save
from .acquisition_design import ARMS, STUDY
from .acquisition_public import reconstruct, comparisons

LABELS = ("Original", "Phase only", "Last turn only", "Both")
LEGEND = (("Delivered", "D", BLUE), ("Wrong delivery", "W", ORANGE),
          ("Rejected action", "X", "#604068"), ("Stopped early", "S", "#D8E4E9"),
          ("Invalid tool", "I", "#6B6974"))
CODES = dict(published=0, wrong_product=1, rejected=2, ended_read=3, ended_compute=3,
             invalid_tool=4, lookup_in_final=4)


def data(source):
    plan = load(source/"plan.json")
    rows, _ = reconstruct(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    scores = load(source/"analysis/scores.json")
    if scores != comparisons(plan, rows):
        raise ValueError("Inconsistent paired results")
    by_arm = {a: {} for a in ARMS}
    for r in rows:
        key = (not r["inspected"], r["owner"], r["episode"])
        if r["terminal"] not in CODES or key in by_arm[r["arm"]]:
            raise ValueError("Unrepresented path or repeated cell")
        by_arm[r["arm"]][key] = CODES[r["terminal"]]
    keys = sorted(by_arm["legacy"])
    if len(keys) != 16 or sum(k[0] for k in keys) != 9 or any(sorted(d) != keys for d in by_arm.values()):
        raise ValueError("Unbalanced grid")
    return scores, keys, by_arm


def draw(scores, keys, by_arm):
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

    text(.04, .95, "Completing an old task before writing a workflow", 18.6, bold=True)
    text(.04, .908, "Gemini 3.5 Flash-Lite     /     16 fixed decision states     /     4 randomized variants per state", 11, GRAY)
    bar(.04, .875, .92, .001, LINE)
    text(.04, .829, "A    Where the last batch ended", 13, bold=True)
    for j, (label, code, color) in enumerate(LEGEND):
        x = (.04, .204, .41, .615, .81)[j]
        bar(x, .779, .022, .03, color)
        text(x+.011, .779, code, 9, INK if j == 3 else "white", True, "center")
        text(x+.032, .779, label, 10)
    for j, (arm, label) in enumerate(zip(ARMS, LABELS, strict=True)):
        y = .716-.061*j
        text(.04, y, label, 11, bold=j in (0, 3))
        x = .225
        counts = Counter(by_arm[arm].values())
        for k, (_, _, color) in enumerate(LEGEND):
            if counts[k]:
                w = counts[k]*.038
                bar(x, y, w-.0015, .043, color)
                text(x+w/2, y, counts[k], 10, INK if k == 3 else "white", True, "center")
                x += w
        text(.96, y, f'{counts[0]}/16 exact', 10, BLUE, True, "right")
    bar(.04, .481, .92, .001, LINE)
    text(.04, .44, "B    Same states, aligned across all four variants", 13, bold=True)
    text(.04, .393, "History / task", 9.5, GRAY)
    xs = [.225 + i*.045 + (.014 if i >= 7 else 0) for i in range(16)]
    for first, last, label in ((0, 6, "Catalog inspected"), (7, 15, "Catalog skipped")):
        x1, x2 = xs[first], xs[last]+.041
        text((x1+x2)/2, .393, label, 10, GRAY, True, "center")
        bar(x1, .37, x2-x1, .0015, LINE)
    for i, (_, h, ep) in enumerate(keys):
        text(xs[i]+.0205, .35, f"{h}.{ep}", 9.5, GRAY, align="center")
    for j, (arm, label) in enumerate(zip(ARMS, LABELS, strict=True)):
        y = .31 - .046*j
        text(.04, y, label, 10.5, bold=j in (0,3))
        for x, key in zip(xs, keys, strict=True):
            k = by_arm[arm][key]
            _, code, color = LEGEND[k]
            bar(x, y, .041, .039, color)
            text(x+.0205, y, code, 9.5, INK if k == 3 else "white", True, "center")
    bar(.04, .125, .92, .001, LINE)
    reg = scores["registered"]
    text(.04, .084, f'Both vs original     {reg["gains"]} gains     {reg["losses"]} loss     '
         f'{reg["ties"]} ties     /     Two-sided exact p = {reg["two_sided_p"]:.3f}', 11.8, bold=True)
    text(.04, .039, "Catalog choice was inherited. The randomized comparison changes wording only. No workflow was supplied.", 10, GRAY)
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
            path = output/("acquisition."+fmt)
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
