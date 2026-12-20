"""Plot the first realized order, delivery and all paired sites for v15."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .localization_design import SITES, STUDY
from .localization_report import load_rows, table_summary
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save


def checked(source):
    manifest = load(source/"manifest.json")
    names = {"summary.json", "sites.csv", "decisions.csv", "usage.json"}
    if (manifest["study"] != STUDY or set(manifest["outputs"]) != names
            or any(digest((source/n).read_bytes()) != manifest["outputs"][n] for n in names)):
        raise ValueError("Changed analysis files")
    stats = table_summary(load_rows(source/"sites.csv"))
    if stats != load(source/"summary.json"):
        raise ValueError("Paired counts differ")
    return stats


def draw(s):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(13, 8.6), dpi=DPI)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def label(x, y, txt, size=10, color=INK, bold=False, align="left"):
        ax.text(x, y, txt, va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def line(y):
        ax.plot([.04, .96], [y, y], color=LINE, lw=1)

    label(.04, .947, "Can a check on the inputs change the next operation?", 19, bold=True)
    label(.04, .9, "Gemini 3.5 Flash-Lite    /    60 rejected states from 6 blocks    /    "
          "One fresh decision per condition and state", 11, GRAY)
    line(.865)
    label(.04, .82, "A    First operation after rejection", 13, bold=True)
    label(.04, .765, "Old note", color=GRAY)
    label(.166, .765, "Feedback", color=GRAY)
    xs = (.57, .643, .712, .788, .863, .94)
    titles = ("Repeat", "Switch", "None", "Moved", "Sent", "Work")
    for x, title, color in zip(xs, titles, (ORANGE, BLUE, GRAY, INK, INK, INK)):
        label(x, .765, title, 10, color, True, "center")
    for i, arm in enumerate(("keep", "withdraw")):
        for j, feedback in enumerate(("receipt", "verified")):
            state = s["all_sites"][arm]
            row = state["totals"][feedback]
            y = .709 - i*.126 - j*.053
            label(.04, y, ("Visible", "Removed")[i], 11, bold=j == 0)
            label(.166, y, ("Receipt", "Verified")[j], 11)
            left = .27
            for m, color in zip(("repeat", "switch", "none"), (ORANGE, BLUE, GRAY)):
                w = .244 * row[m]/SITES
                ax.add_patch(Rectangle((left, y-.013), w, .026, fc=color, ec="none"))
                left += w
            for x, m, color in zip(xs, ("repeat", "switch", "none", "changed_workspace", "delivery", "work"),
                                   (ORANGE, BLUE, GRAY, INK, INK, INK)):
                val = f'{row[m]/SITES:,.0f}' if m == "work" else str(row[m])
                label(x, y, val, 11, color, True, "center")
    label(.04, .469, "All counts out of 60. Moved = first operation in another workspace. "
          "Sent = accepted delivery. Work = mean new cost, including failures.", 9.5, GRAY)
    line(.427)
    label(.04, .382, "B    Same state, note visible", 12, bold=True)
    label(.04, .336, "Rows: receipt     /     Columns: verified", 10, GRAY)
    names = ("Repeat", "Switch", "None")
    for i, name in enumerate(names):
        label(.17+.086*i, .282, name, 10, GRAY, align="center")
        label(.04, .222-.063*i, name, 10, GRAY)
    matrix = s["all_sites"]["keep"]["receipt_to_verified"]
    keys = ("repeat", "switch", "none")
    for i, a in enumerate(keys):
        for j, b in enumerate(keys):
            x, y = .17+.086*j, .222-.063*i
            fill = {(0, 1): "#D4EBF3", (1, 0): "#FCE4D2"}.get((i, j), "#EDF1F4")
            ax.add_patch(Rectangle((x-.041, y-.029), .082, .058, fc=fill, ec="none"))
            label(x, y, str(matrix[a][b]), 11, INK, True, "center")

    label(.465, .382, "C    Repeated order by block, note visible", 12, bold=True)
    label(.465, .336, "Receipt above, verification below. Bars show fractions of n.", 10, GRAY)
    for i in range(6):
        c = s["by_block"][str(i+1)]["keep"]
        x = .501+.083*i
        label(x, .282, f'B{i+1}', 10, INK, True, "center")
        for j, kind in enumerate(("receipt", "verified")):
            k = c["totals"][kind]["repeat"]
            y = .148 - j*.024
            ax.add_patch(Rectangle((x-.032, y), .064, .012, fc=LINE, ec="none"))
            ax.add_patch(Rectangle((x-.032, y), .064*k/c["n"], .012,
                                   fc=(INK, "#527B81")[j], ec="none"))
        pair = [str(c["totals"][k]["repeat"]) for k in ("receipt", "verified")]
        label(x, .226, " / ".join(pair), 11, INK, True, "center")
        label(x, .09, f'n = {c["n"]}', 9, GRAY, align="center")
    p = s["primary"]
    label(.04, .032, f'Visible note: receipt minus verified repetition = {p["reduction"]*100:+.1f} pp.   '
          f'Paired two-sided exact p = {p["p_two_sided"]:.4g}.   '
          'Blocks reuse histories. Only the pooled contrast was tested.', 10, GRAY)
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
            path = output / ("localization."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    save(output/"manifest.json", {
        "study": STUDY, "files": files, "raster_dpi": DPI,
        "sources": {n: digest((source/n).read_bytes()) for n in ("summary.json", "sites.csv", "decisions.csv")},
        "matplotlib": mpl.__version__, "unit": "Counts of decisions and paired rejection states",
        "scales": "Panel A bars show shares of 60. Panel C top receipt and bottom verified bars show within-block rates.",
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
