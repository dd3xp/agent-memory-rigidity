"""Draw a paired view of successful correction, attempted changes and access loss."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .repair_access_design import SITES, STUDY
from .repair_access_report import load_rows, table_summary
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
    return stats, load_rows(source/"sites.csv")


def draw(s, rows):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(13.5, 9.15), dpi=DPI)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def label(x, y, txt, size=10.5, color=INK, bold=False, align="left"):
        ax.text(x, y, txt, va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def rule(y):
        ax.plot([.04, .96], [y, y], color=LINE, lw=1)

    def block(x, y, w, h, fill):
        ax.add_patch(Rectangle((x, y-h/2), w, h, facecolor=fill, ec="none"))

    p = s["primary"]
    label(.04, .947, "Can limiting workspace changes help an agent correct an error?", 18, bold=True)
    label(.04, .904, "Gemini 3.5 Flash-Lite     /     54 rejected states     /     11 shared histories"
          "     /     One decision per state and condition", 11, GRAY)
    rule(.869)
    label(.04, .831, "A    First operation and delivery after rejection", 13, bold=True)
    label(.04, .786, "Old note", color=GRAY)
    label(.156, .786, "Read access", color=GRAY)
    cols = (.601, .686, .759, .833, .930)
    titles = ("Corrected", "Repeat", "Other", "Moved", "Work")
    colors = (BLUE, ORANGE, GRAY, INK, INK)
    for x, name, color in zip(cols, titles, colors):
        label(x, .786, name, 10, color, True, "center")
    for i, note in enumerate(("keep", "withdraw")):
        for j, mode in enumerate(("open", "local")):
            r = s["totals"][note+"_"+mode]
            y = .742 - i*.108 - j*.043
            if j == 0:
                label(.04, y-.021, ("Visible", "Removed")[i], 11, bold=True)
            label(.156, y, ("All", "Current only")[j], 10.5)
            a, b = r["correct_delivery"], r["repeat"]
            counts = [a, b, SITES-a-b]
            left = .292
            for k, color in zip(counts, (BLUE, ORANGE, "#B5C3CD")):
                block(left, y, k*.255/SITES, .026, color)
                left += k*.255/SITES
            for x, text, color in zip(cols, [*counts, r["moved"], f'{r["work"]/SITES:,.0f}'], colors):
                label(x, y, str(text), 11, color, True, "center")
    label(.04, .544, "Corrected = switched order at first execution and delivered. Repeat = used the rejected order first."
          " Other includes no operation.", 9.8, GRAY)
    label(.04, .514, "Moved = first operation in a different workspace. Work = mean added cost across all 54 decisions,"
          " including failed deliveries.", 9.8, GRAY)
    rule(.483)
    label(.04, .445, "B    Paired corrections by block", 13, bold=True)
    palette = {(1, 0): BLUE, (0, 1): ORANGE, (1, 1): "#B4D6DB", (0, 0): "#E0E6EB"}
    legend = ("Current only wins", "All wins", "Both correct", "Neither corrects")
    for i, (color, text) in enumerate(zip(palette.values(), legend)):
        x = (.04, .292, .454, .661)[i]
        block(x, .398, .014, .019, color)
        label(x+.022, .398, text, 10)
    left, width = .16, .76
    offset = 0
    for group in range(1, 7):
        section = sorted((r for r in rows if r["block"] == group), key=lambda r: r["folder"])
        start = left+width*offset/SITES + .009*(group-1)
        mid = start+width*len(section)/SITES/2
        label(mid, .35, f'B{group}', 10, GRAY, True, "center")
        for i, note in enumerate(("keep", "withdraw")):
            y = .309-.043*i
            if group == 1:
                label(.04, y, ("Visible", "Removed")[i], 10.5, bold=True)
            for j, r in enumerate(section):
                pair = tuple(r[note+"_"+a]["correct_delivery"] for a in ("local", "open"))
                block(start+width*j/SITES, y, width/SITES-.00125, .033, palette[pair])
        offset += len(section)
    label(.04, .22, "Each column is the same rejected state across both rows. A win means only that access setting"
          " led to a successful first correction.", 9.8, GRAY)
    rule(.189)
    label(.04, .151, "C    Why the counts differ", 13, bold=True)
    dec = s["decomposition"]["keep"]
    label(.04, .106, f'Note visible     /     Difference on a common open graph  {dec["common_open_graph_difference"]:+d}'
          f'      minus      losses to denied reads  {dec["blocked_correct_deliveries"]}'
          f'      =      observed difference  {dec["actual_difference"]:+d}', 11)
    label(.04, .053, f'Current only minus all, note visible    {p["difference"]*100:+.1f} percentage points'
          f'      /      Exact two-sided p = {p["p_two_sided"]:.4g}      /      27 randomized pairs of states', 10.5, BLUE, True)
    return fig


def render(source, output):
    import matplotlib as mpl
    summary, rows = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(summary, rows)
        fig.canvas.draw()
        for text in fig.findobj(mpl.text.Text):
            if not text.get_visible() or not text.get_text():
                continue
            box = text.get_window_extent(fig.canvas.get_renderer())
            if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width+1 or box.y1 > fig.bbox.height+1:
                raise ValueError("Label outside figure")
        for fmt in ("png", "pdf"):
            path = output / ("repair-access."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    save(output/"manifest.json", {
        "study": STUDY, "files": files, "raster_dpi": DPI,
        "sources": {n: digest((source/n).read_bytes()) for n in ("summary.json", "sites.csv", "decisions.csv")},
        "matplotlib": mpl.__version__, "unit": "Counts of decisions and paired rejection states",
        "scales": "Bars show shares of 54. Paired sites are sorted by block and folder. Differences use counts or pp as indicated.",
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.analysis, args.output)
