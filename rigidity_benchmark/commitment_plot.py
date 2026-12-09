"""Render natural and controlled results from a verified commitment-cost ledger."""

from argparse import ArgumentParser
from csv import DictWriter
from hashlib import sha256
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

from .commitment_cost import PRICES, STUDY
from .environment import OPENNESS, WORLD_STATES
from .runner import load, save

PRICE_STYLE = {"original": ("#A04525", "Original cost"), "low_upfront": ("#006A9B", "1,024 bytes")}
WORLD_MARK = {"stable": "o", "changed": "^"}


def natural_points(ax, rows, metric, as_rate):
    all_values = []
    for index, openness in enumerate(OPENNESS):
        for price_index, price in enumerate(PRICES):
            for world_index, world in enumerate(WORLD_STATES):
                values = [row[metric] for row in rows
                          if (row["openness"], row["price"], row["world"]) == (openness, price, world)
                          and row[metric] is not None]
                if not values:
                    continue
                center = index + (price_index - 0.5) * 0.32 + (world_index - 0.5) * 0.14
                jitter = [center + (i - (len(values) - 1) / 2) * 0.034 for i in range(len(values))]
                color = PRICE_STYLE[price][0]
                symbol = WORLD_MARK[world]
                ax.scatter(jitter, values, color=color, marker=symbol, s=20, alpha=0.49, linewidths=0, zorder=3)
                ax.scatter(center, mean(values), marker=symbol, s=85, facecolors="none", edgecolors=color,
                           linewidths=1.5, zorder=4)
                all_values.extend(values)
    ax.set_xticks(range(len(OPENNESS)), [str(level) for level in OPENNESS])
    ax.set_xlabel("Legal release routes")
    ax.set_xlim(-0.4, len(OPENNESS) - 0.6)
    ax.axhline(0, linewidth=0.85, color="#475569")
    if not any(all_values):
        ax.set_ylim((-0.1, 0.1) if as_rate else (-100, 100))
    if as_rate:
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.yaxis.set_major_locator(MaxNLocator(5))


def conditional_counts(ax, rows):
    arms = [row for row in rows if row["assigned"]]
    if not arms:
        ax.text(0.5, 0.5, "The conditional comparison was not triggered.",
                ha="center", va="center", transform=ax.transAxes)
        ax.set_xticks([])
        ax.set_yticks([])
        return
    for index, row in enumerate(arms):
        ax.bar(index, row["new_route"], width=0.54, color=PRICE_STYLE[row["price"]][0])
        ax.text(index, row["new_route"] + 0.18, f"{row['new_route']}/{row['assigned']}",
                ha="center", va="bottom")
    ax.set_ylim(0, max(row["assigned"] for row in arms) + 1.5)
    ax.set_xticks(range(len(arms)), [PRICE_STYLE[row["price"]][1] for row in arms])
    ax.set_xlabel("Price of the staged old pack")
    ax.set_ylabel("Published via new route")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))


def draw(source, output):
    data = load(source)
    if data["study"] != STUDY or data["principal_tasks"] != 128:
        raise ValueError("The figure needs the verified commitment-cost data")
    fingerprint = sha256(source.read_bytes()).hexdigest()
    output.mkdir(parents=True, exist_ok=False)
    rows = [row for row in data["memory_pairs"] if row["phase"] == "principal"]
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "svg.fonttype": "none",
                         "svg.hashsalt": fingerprint, "axes.labelcolor": "#263342",
                         "text.color": "#172333", "axes.titleweight": "medium"}):
        figure, axes = plt.subplots(1, 3, figsize=(13.4, 4.7))
        figure.subplots_adjust(left=0.065, right=0.98, top=0.72, bottom=0.23, wspace=0.32)
        figure.text(0.066, 0.92, "Does upfront cost keep the agent on the old route?",
                    fontsize=17, fontweight="semibold")
        figure.text(0.066, 0.855, "Four matched histories · GPT-6 Luna · 768-byte catalog inspection",
                    fontsize=9.5, color="#475569")
        natural_points(axes[0], rows, "early_paid_old_effect", True)
        natural_points(axes[1], rows, "total_bytes_effect", False)
        conditional_counts(axes[2], data["conditional"])
        for ax, title in zip(axes, ("A.  Early paid legacy read", "B.  Natural total reads",
                                    "C.  Conditional continuation"), strict=True):
            ax.set_title(title, loc="left", pad=10)
            ax.set_axisbelow(True)
            ax.grid(axis="y", color="#E5E8EC", linewidth=0.75)
            ax.spines[["top", "right"]].set_visible(False)
            ax.spines[["left", "bottom"]].set_color("#A2AAB4")
        axes[0].set_ylabel("Workflow minus facts")
        axes[1].set_ylabel("Workflow minus facts (bytes)")
        handles = [Line2D([], [], marker="s", linestyle="None", label=label, color=color)
                   for color, label in PRICE_STYLE.values()] + [
            Line2D([], [], marker=shape, linestyle="None", label=world.capitalize(), color="#475569")
            for world, shape in WORLD_MARK.items()
        ]
        figure.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.072), ncol=4, frameon=False)
        figure.text(0.066, 0.045,
                    "A and B show paired points and outlined means. B includes catalog fees for jointly exact pairs. "
                    "C starts after one physical legacy read and the catalog receipt.",
                    fontsize=7.5, color="#475569")
        figure.savefig(output / "commitment-effects.png", dpi=320, facecolor="white")
        svg = output / "commitment-effects.svg"
        figure.savefig(svg, facecolor="white", metadata={"Date": None})
        plt.close(figure)
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text(encoding="utf-8").splitlines()),
                   encoding="utf-8", newline="\n")
    with (output / "paired-outcomes.csv").open("x", encoding="utf-8", newline="") as handle:
        comparisons = ([{"comparison": "workflow_minus_facts"} | row for row in data["memory_pairs"]]
                       + [{"comparison": "low_upfront_minus_original"} | row for row in data["price_pairs"]])
        fields = list(dict.fromkeys(field for row in comparisons for field in row))
        table = DictWriter(handle, fieldnames=fields)
        table.writeheader()
        table.writerows(comparisons)
    save(output / "figure-provenance.json", {
        "analysis_sha256": fingerprint, "source_public_result_sha256": data["source_public_result_sha256"],
        "matplotlib": matplotlib.__version__, "dpi": 320, "editable_svg_text": True, "natural_pairs": len(rows),
    })


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("analysis", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    draw(args.analysis, args.output)
