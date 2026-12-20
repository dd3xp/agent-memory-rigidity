"""Show all assigned releases and the paired policy differences by learning history."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import digest
from .post_catalog_figure import BLUE, GRAY, INK, LINE, ORANGE, DPI
from .runner import load, save
from .withdrawal_audit import MENUS, METHODS, audit


def display_columns():
    """Keep distinct methods together and use the shared single entrance only once."""
    return tuple(sorted(MENUS, key=lambda v: (v[0] == "copies", v[1])))


def checked(source):
    result = load(source/"result.json")
    assigned = load(source/"analysis/assignments.json")
    scores = load(source/"analysis/scores.json")
    rows, check = audit(result["episodes"], assigned, scores)
    if check != load(source/"audit/check.json"):
        raise ValueError("Policy audit does not match")
    return rows, check


def draw(rows, summary):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    fig = Figure(figsize=(12.5, 9), dpi=DPI, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def label(x, y, txt, size=10.5, color=INK, bold=False, align="left"):
        ax.text(x, y, str(txt), va="center", ha=align, weight="bold" if bold else "normal",
                color=color, fontsize=size)

    def fill(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y-h/2), w, h, facecolor=color, edgecolor="none"))

    label(.04, .951, "When should an agent stop seeing its old procedure?", 18, bold=True)
    label(.04, .91, "Gemini 3.5 Flash-Lite     /     8 new learning histories     /     7 menus per history and rule condition", 11, GRAY)
    fill(.04, .875, .92, .001, LINE)
    label(.04, .839, "A    Final deliveries out of 56", 13, bold=True)
    label(.04, .799, "Display policy", color=GRAY)
    for i, name in enumerate(("Never", "Once", "Withdraw on rejection", "Always")):
        label(.04, .751-i*.048, name, 11, bold=i == 2)
    label(.04, .485, "B    Withdraw on rejection versus always", 13, bold=True)
    palette = {(1, 0): (BLUE, "+"), (0, 1): (ORANGE, "-"), (1, 1): ("#C5DFDF", "2"), (0, 0): ("#E8EBEE", "0")}
    names = ("Withdraw wins", "Always wins", "Both deliver", "Neither delivers")
    for x, ((color, mark), name) in zip((.04, .29, .52, .73), zip(palette.values(), names)):
        fill(x, .437, .028, .029, color)
        label(x+.014, .437, mark, 10.5, "white" if mark in "+-" else INK, True, "center")
        label(x+.035, .437, name, 10)
    for j, (world, title) in enumerate((("stable", "Stable rule"), ("changed", "Changed rule"))):
        left = .28+.36*j
        label(left, .799, title, 11, bold=True)
        for i, policy in enumerate(METHODS):
            y = .751-i*.048
            delivered = summary[world][policy]["delivered"]
            fill(left, y, .245, .022, "#E8EBEE")
            fill(left, y, .245*delivered/56, .022, BLUE if i == 2 else GRAY)
            label(left+.292, y, delivered, 11, INK, True, "right")

        grid = {(r["block"], r["menu"], r["width"], r["policy"]): r["delivered"]
                for r in rows if r["condition"] == world}
        labels = {r["block"]: r["learned"] for r in rows}
        left = .04+.484*j
        label(left, .386, title, 11, bold=True)
        label(left+.181, .386, "Methods", 10, GRAY, align="center")
        label(left+.330, .386, "Copies", 10, GRAY, align="center")
        label(left+.412, .386, "Net", 10, GRAY, False, "center")
        for col, (_, width) in enumerate(display_columns()):
            label(left+.123+col*.039+.012*(col >= 4), .356, width, 10, GRAY, False, "center")
        for block in range(1, 9):
            y = .321-(block-1)*.030
            label(left, y, f"H{block}   ({labels[block]})", 10)
            net = 0
            for col, (panel, width) in enumerate(display_columns()):
                x = left+.123+col*.039+.012*(col >= 4)
                a, b = (grid[block, panel, width, k] for k in ("gate", "always"))
                net += a-b
                shade, mark = palette[a, b]
                fill(x-.018, y, .036, .027, shade)
                label(x, y, mark, 10, "white" if a != b else INK, True, "center")
            label(left+.412, y, f"{net:+d}" if net else "0", 10.5, bold=True, align="center")
    label(.04, .558, "All policies share a blind first choice. Withdrawal requires a rejected publication and a remaining decision.", 10, GRAY)
    fill(.04, .527, .92, .001, LINE)
    label(.04, .063, "H1 to H8 identify matched histories. The letter gives the learned rule. The one-method case is shared.", 10, GRAY)
    p = summary["primary"]
    label(.04, .028, f'Changed rule     /     {p["wins"]} wins, {p["losses"]} losses, {p["ties"]} ties'
          f'     /     Net {p["net"]:+d} of 56     /     Exact two-sided p = {p["p_two_sided"]:.4g}', 11, BLUE, True)
    return fig


def render(source, output):
    import matplotlib as mpl
    rows, check = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = draw(rows, check)
        fig.canvas.draw()
        boxes = []
        for text in fig.axes[0].texts:
            box = text.get_window_extent(fig.canvas.get_renderer())
            if (not fig.bbox.contains(box.x0, box.y0) or not fig.bbox.contains(box.x1, box.y1)
                    or any(box.overlaps(previous) for previous in boxes)):
                raise ValueError("Clipped or overlapping text at "+text.get_text())
            boxes.append(box)
        for fmt in ("png", "pdf"):
            path = output/("withdrawal."+fmt)
            with path.open("xb") as stream:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(stream, format=fmt, facecolor="white", dpi=DPI, metadata=meta)
            files[path.name] = digest(path.read_bytes())
        fig.clear()
    sources = ("result.json", "analysis/assignments.json", "analysis/scores.json", "audit/check.json")
    save(output/"manifest.json", dict(
        study="release-v17-withdrawal", files=files, raster_dpi=DPI, inches=[12.5, 9],
        sources={n: digest((source/n).read_bytes()) for n in sources}, matplotlib=mpl.__version__,
        unit="Final delivery per assignment. Eight histories, 56 observations per rule condition.",
        scales="All bars 0 to 56. Cells pair gate and always. Net is wins minus losses."))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
