"""Rebuild the masked-record figure from the pilot's public tariff grid and totals."""
from argparse import ArgumentParser
from pathlib import Path

from .price_figure import CHEAP, DIM, INK, OFF, OVER
from .price_visibility import derive, require


def panels():
    data = derive()
    fees = tuple(range(22, 35, 2))
    histograms = data["compatible_workflow_histograms"]
    count, = data["with_individual_prices"]
    total, baseline = data["totals"]
    n = data["scenes"]
    require(baseline == n*22 and 0 < count < n, "Update the displayed invoice")
    plots = []
    for old in (count, 0):
        numbers = tuple(histograms[str(old)].get(str(f), 0) for f in fees)
        require(sum(numbers) == n and sum(f*k for f, k in zip(fees, numbers, strict=True)) == total
                and numbers[-1] == old, "Witness fails to realize the invoice")
        plots.append(numbers)
    require(plots[0][0]+plots[0][-1] == n, "Observed arm has intermediate prices")
    return data, fees, plots


def render(output):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    data, fees, plots = panels()
    total, baseline = data["totals"]
    with mpl.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}):
        fig = Figure(figsize=(12.8, 5.95))

        def label(x, y, text, size=12, color=INK, bold=False, align="left"):
            fig.text(x, y, text, ha=align, va="center", color=color, fontsize=size,
                     weight="bold" if bold else "normal")

        label(.012, .938, f"A    Two valid bills of {total} units", 17, bold=True)
        label(.012, .855, "Number of jobs at each price in the workflow arm", 12.5, DIM)
        for i, (series, name) in enumerate(zip(plots, ["Observed", "Counterexample"], strict=True)):
            ax = fig.add_axes([.03, .52-.35*i, .405, .195])
            ax.axis("off")
            ax.set_xlim(20.2, 35.8)
            ax.set_ylim(0, 13)
            ax.axhline(y=0, color=DIM, linewidth=.85, clip_on=False)
            label(.012, .778-.35*i, name, 13, bold=True)
            label(.433, .778-.35*i, f"{series[-1]} old plans", 13, OVER, True, "right")
            for price, n in zip(fees, series, strict=True):
                color = {22: CHEAP, 34: OVER}.get(price, OFF)
                ax.bar(price, n, width=1.28, color=color)
                ax.text(price, n+.6, str(n), ha="center", va="bottom", color=INK,
                        fontsize=11.7, weight="bold" if n else "normal")
                ax.text(price, -1.05, str(price), ha="center", va="top", color=color, fontsize=12)
        label(.227, .052, "Price per delivered job", 12.5, DIM, align="center")

        label(.503, .938, "B    What the record identifies", 17, bold=True)
        label(.503, .855, "Excess old-plan count, workflow minus no history", 12.5, DIM)
        info = [("Delivery and operation count", "delivery_and_steps"),
                (f"Also know the {total-baseline}-unit gap", "with_difference"),
                (f"Know both totals ({total} and {baseline})", "with_arm_totals"),
                ("Know each job’s price", "with_individual_prices")]
        ax = fig.add_axes([.511, .17, .46, .61])
        ax.set_xlim(-19, 19)
        ax.set_ylim(-.15, 3.85)
        ax.axis("off")
        for number, (name, key) in enumerate(info):
            y = 3-number
            xs = data[key]
            require(xs == list(range(xs[0], xs[-1]+1)), "Replace range label for sparse set")
            singleton = len(xs) == 1
            bounds = f"{xs[0]:+d}" if singleton else f"{xs[0]} to {xs[-1]:+d}"
            bounds = bounds.replace("-", "−")
            ax.text(-18.8, y+.55, name, fontsize=12.3, va="center", color=INK)
            ax.text(18.8, y+.55, bounds, fontsize=13.2, va="center", ha="right", color=OVER,
                    weight="bold")
            ax.plot([-18, 18], [y, y], color="#CEDBDD", linewidth=1.35, zorder=0)
            ax.scatter(xs, [y]*len(xs), marker="o", s=82 if singleton else 28,
                       c=OVER if singleton else OFF, zorder=2)
        for x in (-18, -9, 0, 9, 18):
            ax.text(x, -.34, str(x).replace("-", "−"), fontsize=11.5, color=DIM, ha="center")
        label(.741, .052, "Each dot is a feasible integer contrast.", 12.5, DIM, align="center")
        output.mkdir(exist_ok=True, parents=True)
        for ext in ("png", "pdf"):
            metadata = {"CreationDate": None, "ModDate": None} if ext == "pdf" else None
            with (output/("masked-records."+ext)).open("xb") as stream:
                fig.savefig(stream, format=ext, dpi=145, facecolor="white", metadata=metadata)
        fig.clear()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    render(parser.parse_args().destination)
