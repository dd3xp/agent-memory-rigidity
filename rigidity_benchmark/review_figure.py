"""Paired outcomes for a truthful review versus a masked review."""
from argparse import ArgumentParser
import csv
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .review_audit import audit
from .review_design import NOTES, STUDY
from .runner import load, save

COLUMNS = (("shared", 1), *((k, n) for k in ("distinct", "copies") for n in range(2, 5)))
CELLS = {(1, 0): (BLUE, "+"), (0, 1): (ORANGE, "−"),
         (1, 1): ("#C5DFDF", "2"), (0, 0): ("#E8EBEE", "0")}


def checked(source):
    with (source/"analysis/decisions.csv").open(encoding="utf8", newline="") as stream:
        table = list(csv.DictReader(stream))
    scores = load(source/"analysis/scores.json")
    plan = load(source/"plan.json")
    check = audit(plan, table, scores)
    if check != load(source/"audit/check.json"):
        raise ValueError("Different audited outcomes")
    return plan, scores, check


def grid(plan, check, note):
    rows = {}
    for site in plan["schedule"]:
        if site["learned"] == site["current"]:
            continue
        pos = site["block"], COLUMNS.index((site["panel"], site["level"]))
        if pos in rows:
            raise ValueError("Duplicate observation")
        branches = check["by_candidate"][site["folder"]]
        rows[pos] = (tuple(branches[note+"_"+v]["primary"] for v in ("shown", "masked"))
                     if site["candidate"] == "wrong" else None)
    tests = check["pairs"][note]["test"]
    if (set(rows) != {(b, c) for b in range(1, 9) for c in range(7)}
            or list(rows.values()).count(None) != 1
            or sum(t == (1, 0) for t in rows.values()) != tests["wins"]
            or sum(t == (0, 1) for t in rows.values()) != tests["losses"]):
        raise ValueError("Mismatched disclosures")
    return rows


def draw(plan, scores, check):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(12, 8.5), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def text(x, y, value, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, str(value), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def bar(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y-h/2), w, h, facecolor=color, edgecolor="none"))

    text(.04, .954, "Does a visible check help the agent correct its own work?", 17, bold=True)
    text(.04, .915, "Gemini 3.5 Flash-Lite     /     111 staged candidates from 8 histories     /     One decision left in every branch", 10.5, GRAY)
    bar(.04, .88, .92, .001, LINE)
    text(.04, .846, "A    First correction and delivery", 12, bold=True)
    text(.53, .846, "B    Delivery of already correct work", 12, bold=True)
    for i, (group, denom, metric) in enumerate((("wrong", 55, "corrected_and_delivered"),
                                                ("correct", 56, "delivery"))):
        x = .04+.49*i
        text(x, .809, "Old note", color=GRAY)
        text(x+.119, .809, "Check", color=GRAY)
        text(x+.218, .809, f"0 to {denom} candidates", color=GRAY)
        for j, name in enumerate(("keep_masked", "keep_shown", "withdraw_masked", "withdraw_shown")):
            y = .765-.048*j
            if j % 2 == 0:
                text(x, y, "Kept" if not j else "Removed", bold=True)
            text(x+.119, y, "Shown" if j % 2 else "Masked")
            val = scores[group][name][metric]
            bar(x+.218, y, .155, .022, "#E8EBEE")
            bar(x+.218, y, .155*val/denom, .022, BLUE if j % 2 else GRAY)
            text(x+.425, y, val, 11, bold=True, align="right")

    bar(.04, .58, .92, .001, LINE)
    text(.04, .543, "C    Each square pairs two decisions on the same wrong candidate", 12, bold=True)
    legend = ("Shown only", "Masked only", "Both", "Neither")
    for x, ((color, tag), title) in zip((.04, .21, .38, .49), zip(CELLS.values(), legend)):
        bar(x, .503, .02, .024, color)
        text(x+.01, .503, tag, 9, "white" if tag in ("+", "−") else INK, True, "center")
        text(x+.027, .503, title, 9.5)
    text(.62, .503, "Blank cell = correct before review", 9.5, GRAY)
    for i, note in enumerate(NOTES):
        x = .04+.49*i
        cells = grid(plan, check, note)
        estimates = check["pairs"][note]["test"]
        text(x, .45, "Note kept" if not i else "Note removed", 11, bold=True)
        text(x+.425, .45, f'{estimates["wins"]} gains    {estimates["losses"]} losses',
             10.5, BLUE, True, "right")
        text(x, .403, "History", 9, GRAY)
        for j, name in enumerate(("1", "D2", "D3", "D4", "C2", "C3", "C4")):
            cx = x+.087+.052*j
            text(cx, .403, name, 9.5, GRAY, False, "center")
            for b in range(1, 9):
                cy = .365-(b-1)*.035
                if not j:
                    text(x+.024, cy, b, 9.5, GRAY, False, "center")
                if cells[b, j] is None:
                    continue
                color, tag = CELLS[cells[b, j]]
                bar(cx-.024, cy, .048, .031, color)
                text(cx, cy, tag, 9.5, "white" if tag in ("+", "−") else INK, True, "center")
    text(.04, .063, "1 = one entrance. D2–D4 expose distinct methods. C2–C4 expose copies of the same inputs.", 9.5, GRAY)
    text(.04, .032, "A and C count the first executed correction only when followed by exact publication. B includes any exact publication.", 9.5, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl
    plan, scores, check = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(plan, scores, check)
        fig.canvas.draw()
        boxes = []
        for text in fig.axes[0].texts:
            box = text.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(previous) for previous in boxes)):
                raise ValueError("Clipped or overlapping text at "+text.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            path = output/("review."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("plan.json", "analysis/decisions.csv", "analysis/scores.json", "audit/check.json")
    save(output/"manifest.json", dict(
        study=STUDY, files=files, raster_dpi=DPI, inches=[12, 8.5],
        sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__,
        unit="One decision per branch. Eight histories. 55 wrong and 56 correct candidates.",
        scales="A ranges from 0 to 55, B from 0 to 56. Cells pair shown and masked decisions."))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
