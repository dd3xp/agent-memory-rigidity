"""Contrast fully observed pilot decisions with all compatible completions of the stopped study."""
from argparse import ArgumentParser
import json
from pathlib import Path

from .price_figure import CHEAP, DIM, INK, OFF, OVER, summaries
from .rebuild import PRICED, REPLICATION, ROOT, require
from .stopped_prices import summarize


def views(root):
    pilot, levels = summaries(root/PRICED)
    data = json.loads((root/REPLICATION/"stopped-groups.json").read_bytes())
    followup = summarize(data)
    prices = [row for row in data["profile"] if row["schedule"] == "reversed"
              and row["ledger"] == "growing" and row["width"] > 1]
    prices.sort(key=lambda row: row["width"])
    require(len(prices) == 3 and all(r["planned"] == 6 for r in prices), "Unexpected widths")
    items = []
    for arm in ("note", "off"):
        items.append([(x[arm+"_costly_old"], x["pairs"]) for x in levels])
        items.append([(x[arm+"_old"], x[arm+"_observed"]) for x in prices])
    ref = pilot["reversed_multiple"]
    require(ref["both_deliver"] == ref["pairs"] == 18, "Incomplete pilot")
    point = ref["note_only_old"]-ref["off_only_old"]
    ratios = followup["old_limits"]["net_counts"]
    require(ratios == list(range(min(ratios), max(ratios)+1)), "Unreported gap in integer set")
    return items, [(point, [min(ratios), max(ratios)]),
                   (ref["joint_excess_difference"], followup["summed_joint_cost_limits"])]


def signed(x):
    return str(x) if x == 0 else f"{x:+d}".replace("-", "−")


def render(destination, root=ROOT):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    items, limits = views(root)
    gray = "#D9DFE5"
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = Figure(figsize=(12.5, 5.2))

        def txt(x, y, text, color=INK, size=12.5, align="left", weight="normal"):
            fig.text(x, y, str(text), fontsize=size, color=color, ha=align, va="center", weight=weight)

        txt(.012, .93, "A    Costly choices by opportunity", size=16.5, weight="bold")
        txt(.012, .84, "Six histories per width in each study", DIM)
        txt(.56, .93, "B    Bounds for all 18 planned pairs", size=16.5, weight="bold")
        txt(.56, .84, "Workflow minus no history", DIM)

        for i, label in enumerate(("2 plans", "3 plans", "4 plans")):
            txt(.216+.125*i, .713, label, DIM, 12, "center", "bold")
        for i, (label, row) in enumerate(zip(("Pilot", "Follow-up", "Pilot", "Follow-up"), items, strict=True)):
            y = (.517, .412, .192, .087)[i]
            if i in (0, 2):
                txt(.012, y+.105, "With workflow" if i == 0 else "No history", weight="bold")
            txt(.015, y, label)
            for j, (old, observed) in enumerate(row):
                x = .216+.125*j
                ax = fig.add_axes([x-.05, y-.031, .100, .062])
                ax.set_xlim(-.5, 5.5)
                ax.set_ylim(-.5, .5)
                ax.axis("off")
                for k in range(6):
                    filled = k < old
                    missing = k >= observed
                    ax.plot(k, 0, marker="x" if missing else "o", linestyle="none", markersize=9,
                            markeredgewidth=1.7, color=DIM if missing else OVER if filled else gray,
                            markerfacecolor=OVER if filled else "white")
        for y, title, (pilot, pair), width in zip((.57, .17),
                ("Net number of old choices", "Total charge difference on joint deliveries"),
                limits, (18, 216), strict=True):
            txt(.56, y+.14, title, weight="bold")
            ax = fig.add_axes([.648, y-.087, .209, .194])
            ax.set_xlim(-1.05*width, 1.05*width)
            ax.set_ylim(-.59, 1.55)
            ax.axvline(0, ymin=.17, color=DIM, lw=1, ls="--")
            ax.axis("off")
            for n, ((lo, hi), label, color) in enumerate(((pair, "Follow-up", OFF),
                                                          ((pilot, pilot), "Pilot", CHEAP))):
                ax.plot([-width, width], [n, n], color=gray, lw=1)
                ax.plot([lo, hi], [n, n], linewidth=3, color=color,
                        marker="o" if lo == hi else "|", ms=9, mew=2)
                y0 = y-.087+.194*(n+.59)/2.14
                txt(.56, y0, label, size=11.8)
                interval = signed(lo) if lo == hi else signed(lo)+" to "+signed(hi)
                txt(.987, y0, interval, color, 11.7, "right", "bold")
            for x in (-width, 0, width):
                ax.text(x, -.43, signed(x), color=DIM, ha="center", va="top", fontsize=10.5)
        destination.mkdir(parents=True, exist_ok=True)
        for ext in ("png", "pdf"):
            metadata = {"CreationDate": None, "ModDate": None} if ext == "pdf" else None
            with (destination/("replication."+ext)).open("xb") as f:
                fig.savefig(f, format=ext, dpi=145, facecolor="white", metadata=metadata)
        fig.clear()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    render(parser.parse_args().destination)
