"""Render the first-order, paired recovery and feasible-method contrasts in v14."""
from argparse import ArgumentParser
from pathlib import Path
import csv

from research.build_reuse import digest
from .persistence_design import STUDY, EVALUATIONS
from .persistence_score import OUTCOME, repair_summary
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save


def checked(source):
    summary = load(source/"summary.json")
    with (source/"recovery.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for r in rows:
        for a in ("withdraw", "keep"):
            for k in ("delivered", "work", "actions"):
                r[a+"_"+k] = int(r[a+"_"+k])
    if (summary["study"] != STUDY or summary["assigned"] != EVALUATIONS
            or summary["primary"] != repair_summary(rows)):
        raise ValueError("Public pair counts differ")
    return summary


def signed(d):
    if d is None:
        return "—"
    return f"{100*d:+.1f}" if d else "0"


def draw(s):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(13.2, 9.6), dpi=DPI)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def label(x, y, text, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, text, ha=align, va="center", color=color,
                weight="bold" if bold else "normal", fontsize=size)

    def rule(y):
        ax.plot([.04, .96], [y, y], color=LINE, lw=.9)

    p = s["primary"]
    n = p["n"]
    label(.04, .957, "An obsolete procedure before and after explicit rejection", 18, bold=True)
    label(.04, .914, f'Gemini 3.5 Flash-Lite    /    {s["blind_blocks"]} of 6 blocks inspected the catalog'
          f'    /    {s["inspected"]["assigned"]} exposed states    /    {n} eligible repairs', 11, GRAY)
    rule(.884)
    label(.04, .845, "A    First operation after inspection", 12, bold=True)
    for x, name, color in ((.04, "Correct", BLUE), (.13, "Wrong", ORANGE), (.22, "No operation", "#BBC9D2")):
        ax.add_patch(Rectangle((x, .795), .012, .016, color=color))
        label(x+.018, .803, name, 9.5, GRAY)
    label(.444, .803, "Wrong / all", 9.5, GRAY, True, "center")
    label(.534, .803, "Delivered", 9.5, GRAY, True, "center")
    for j, rule_id in enumerate(("A", "B")):
        top = .757 - j*.143
        for i, (arm, name) in enumerate((("bare", "No note"), ("aligned", "Valid note"), ("outdated", "Obsolete note"))):
            r = s["by_current"][rule_id]["outcomes"][arm]
            y = top - i*.04
            if i == 0:
                label(.04, y, "Rule "+rule_id, 10, bold=True)
            label(.106, y, name, 9.5)
            x = .226
            for key, col in zip(("correct", "wrong", "none"), (BLUE, ORANGE, "#BBC9D2")):
                width = .165 * r[key] / max(1, r["n"])
                if width:
                    ax.add_patch(Rectangle((x, y-.0115), width, .023, facecolor=col))
                x += width
            label(.444, y, f'{r["wrong"]} / {r["n"]}', 10, INK, False, "center")
            label(.534, y, str(r["immediate"]), 10, INK, True, "center")
    label(.60, .845, "B    Same rejection, two fresh decisions", 12, bold=True)
    label(.60, .803, "Note removed", 9, GRAY, True)
    label(.838, .803, "Note kept", 9, GRAY, True, "center")
    for i, loud in enumerate(("Repeat", "Switch", "No op.")):
        label(.76+.079*i, .767, loud, 9.5, INK, True, "center")
        label(.60, .721-.055*i, loud, 10)
        for j, kept in enumerate(OUTCOME):
            v = p["withdraw_to_keep"][OUTCOME[i]][kept]
            x, y = .76+.079*j, .721-.055*i
            color = ORANGE if j == 0 else BLUE if j == 1 else GRAY
            ax.add_patch(Rectangle((x-.038, y-.025), .076, .050, facecolor=color,
                                   alpha=.06+.26*v/max(1, n)))
            label(x, y, str(v), 12, INK if v else GRAY, bool(v), "center")
    label(.60, .548, f'Repeat rate change when kept    {signed(p["difference"])} pp', 10.5, bold=True)
    rule(.492)
    label(.04, .45, "C    Immediate delivery with a note minus delivery without one", 12, bold=True)
    for x, col, style, marker, text in ((.66, BLUE, "-", "o", "Different methods"), (.831, ORANGE, "--", "s", "Copies")):
        ax.plot([x, x+.032], [.45]*2, color=col, ls=style, lw=1.9)
        ax.plot(x+.016, .45, color=col, marker=marker, markersize=5)
        label(x+.04, .45, text, 9.5)
    for i, (arm, rule_id) in enumerate((("aligned", "A"), ("aligned", "B"), ("outdated", "A"), ("outdated", "B"))):
        x = .083+.231*i
        group = s["widths"][arm]["by_current"][rule_id]
        k = len(group["complete_blocks"])
        title = "Valid note" if i < 2 else "Obsolete note"
        label(x+.084, .39, f"{title}   /   Rule {rule_id}", 10.5, bold=True, align="center")
        for d in (-1, -.5, 0, .5, 1):
            y = .252 + .093*d
            ax.plot([x-.01, x+.178], [y, y], color=GRAY if not d else LINE, lw=.75)
            if not i and abs(d) != .5:
                label(x-.018, y, str(int(d*100)), 8.5, GRAY, False, "right")
        xs = [x+.056*j for j in range(4)]
        for j, xx in enumerate(xs, 1):
            label(xx, .127, str(j), 9.5, INK, False, "center")
        if k:
            for panel, col, line, marker, size in (("distinct", BLUE, "-", "o", 7.5), ("copies", ORANGE, "--", "s", 4)):
                ys = [.252+.093*z["immediate_change"] for z in group[panel]["cells"]]
                ax.plot(xs, ys, marker=marker, ms=size, lw=1.8, color=col, ls=line)
        else:
            label(x+.084, .292, "No complete blocks", 9, GRAY, align="center")
        label(x+.084, .09, f"{k} complete blocks", 9, GRAY, False, "center")
    label(.04, .034, "Percentage points by number of available workspaces. Both panels share width one. "
          "Rule A replays before selection. Rule B selects first.", 9.5, GRAY)
    return fig


def render(source, output):
    import matplotlib as mpl
    summary = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(summary)
        fig.canvas.draw()
        for text in fig.findobj(mpl.text.Text):
            if not text.get_visible() or not text.get_text():
                continue
            box = text.get_window_extent(fig.canvas.get_renderer())
            if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width+1 or box.y1 > fig.bbox.height+1:
                raise ValueError("Label outside figure")
        for fmt in ("png", "pdf"):
            path = output / ("persistence."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    save(output/"manifest.json", {
        "study": STUDY, "files": files, "raster_dpi": DPI,
        "sources": {n: digest((source/n).read_bytes()) for n in ("summary.json", "assignments.csv", "recovery.csv")},
        "matplotlib": mpl.__version__, "unit": "Counts of decisions and paired rejection states",
        "openness": "Within rule and note, same complete blocks in both panels",
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
