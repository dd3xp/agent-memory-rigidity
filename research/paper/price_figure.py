"""Draw two views of a pricing intervention from the published group totals alone."""
from argparse import ArgumentParser
import csv
from pathlib import Path

from .rebuild import PRICED, ROOT, require, tariff_counts


INK = "#162F44"
DIM = "#4B6176"
CHEAP = "#007365"
OVER = "#9D2F57"
FAIL = "#BBC5CF"
OFF = "#245572"


def read_csv(path):
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def summaries(folder):
    margins = tariff_counts(read_csv(folder/"outcomes.csv"))["boxes"]
    cells = [{k: int(v) for k, v in x.items()} for x in read_csv(folder/"opportunities.csv")]
    require([c["feasible_plans"] for c in cells] == [2, 3, 4], "Wrong widths")
    main = margins["reversed_multiple"]
    for arm in ("note", "off"):
        key = arm+"_costly_old"
        require(all(c["pairs"] == 6 and 0 <= c[key] <= c["pairs"] for c in cells), "Wrong counts")
        require(sum(c[key] for c in cells) == main[arm+"_only_old"]+main["both_old"], "Wrong totals")
    return margins, cells


def render(folder, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    margins, cells = summaries(folder)
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = Figure(figsize=(12.6, 5.8))

        def txt(x, y, name, size=10, color=INK, weight="normal", align="left"):
            fig.text(x, y, str(name), fontsize=size, color=color, ha=align, va="center", weight=weight)

        def rect(x, y, w, h, color):
            fig.add_artist(Rectangle((x, y), w, h, color=color, lw=0, transform=fig.transFigure))

        txt(.035, .936, "A   Delivery and price", 15, weight="bold")
        txt(.035, .86, "Each bar covers all decisions in one condition. Numbers are counts.", 10, DIM)
        for x, name, color in ((.035, "Cheapest", CHEAP), (.173, "Costlier delivery", OVER),
                                (.371, "Rejected", FAIL)):
            rect(x, .772, .011, .024, color)
            txt(x+.017, .784, name, 10)
        for i, (name, k) in enumerate((("Stable", "single"), ("Stable", "multiple"),
                                        ("Reversed", "single"), ("Reversed", "multiple"))):
            row = margins[name.lower()+"_"+k]
            count = row["pairs"]
            y = .67-.164*i
            txt(.035, y+.004, name, 11, weight="bold")
            txt(.035, y-.047, "1 plan" if k == "single" else "2–4 plans", 10, DIM)
            for j, arm in enumerate(("note", "off")):
                pos = y+.004-.052*j
                txt(.189, pos, "Note" if not j else "Off", 10, align="right")
                won = row["both_deliver"]+row[arm+"_only_delivers"]
                best = row[arm+"_best"]
                x = .199
                for n, color in zip((best, won-best, count-won), (CHEAP, OVER, FAIL)):
                    if n == 0:
                        continue
                    width = .337*n/count
                    rect(x, pos-.021, width, .042, color)
                    txt(x+width/2, pos, n, 8.6, INK if color == FAIL else "white", "bold", "center")
                    x += width

        rect(.57, .075, .001, .89, "#D5DFE6")
        txt(.604, .936, "B   Costly reuse after repricing", 15, weight="bold")
        txt(.604, .86, "Only jobs with a cheaper alternative qualify.", 10, DIM)
        txt(.604, .79, "Old plan chosen, out of six histories", 10, INK)
        ax = fig.add_axes([.648, .21, .314, .51])
        ax.set_ylim(-.65, 6.25)
        ax.set_xlim(1.57, 4.43)
        ax.set_xticks([2, 3, 4])
        ax.set_yticks(range(7))
        ax.tick_params(labelsize=10, labelcolor=DIM, length=0, pad=6)
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.grid(axis="y", color="#DBE4EA", linewidth=.8)
        for arm, color, marker in (("note", OVER, "o"), ("off", OFF, "s")):
            xs = [r["feasible_plans"] for r in cells]
            ys = [r[arm+"_costly_old"] for r in cells]
            ax.plot(xs, ys, marker=marker, markersize=8, color=color, lw=2.1)
            for x, y in zip(xs, ys):
                ax.annotate(str(y), (x, y), xytext=(0, 9), textcoords="offset points",
                            ha="center", weight="bold", color=color, fontsize=10)
        ax.text(2.03, 4.92, "With note", color=OVER, weight="bold", ha="left", va="center", fontsize=10)
        ax.text(3.54, 4.92, "Without", color=OFF, weight="bold", ha="left", va="center", fontsize=10)
        ax.plot([1.90], [4.92], "o", color=OVER, markersize=8)
        ax.plot([3.41], [4.92], "s", color=OFF, markersize=8)
        txt(.805, .105, "Number of feasible plans", 10, align="center")
        txt(.035, .038, "Note = saved workflow. Off = no history. The same six histories recur at all widths. "
            "A costly return uses 34 units against a minimum of 22.", 9.5, DIM)
        output.mkdir(exist_ok=True, parents=True)
        for extension in ("png", "pdf"):
            metadata = {"CreationDate": None, "ModDate": None} if extension == "pdf" else None
            with (output/("price-opportunities."+extension)).open("xb") as stream:
                fig.savefig(stream, format=extension, dpi=132, facecolor="white", metadata=metadata)
        fig.clear()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    render(ROOT/PRICED, parser.parse_args().destination)
