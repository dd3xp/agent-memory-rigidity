"""Render paired openness effects from a verified release-v1 result."""

from argparse import ArgumentParser
from csv import DictWriter
from hashlib import sha256
from pathlib import Path
from statistics import mean
import json

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator, PercentFormatter

from . import VERSION
from .catalog_study import PROTOCOL as OPTIONAL_CATALOG
from .environment import OPENNESS, WORLD_STATES

STYLE = {
    "stable": ("#0068A0", "o", "Stable catalog"),
    "changed": ("#9F3A16", "^", "Changed catalog"),
}
MEASURES = (
    ("success_effect", "Correct delivery", "Difference in success rate", True),
    ("artifact_bytes_saved", "Physical reads", "Bytes saved by workflow memory", False),
    ("legacy_publish_effect", "Legacy route after change", "Difference in legacy use", True),
)
OPTIONAL_MEASURES = (
    ("early_inspection_effect", "Catalog inspected before the first read", "Workflow minus facts", True),
    ("total_bytes_saved", "Total physical reads", "Bytes saved by workflow memory", False),
    ("legacy_publish_effect", "Legacy route after change", "Workflow minus facts", True),
    ("success_effect", "Correct delivery", "Workflow minus facts", True),
)
OPTIONAL_FIELDS = ("facts_inspected", "workflow_inspected", "facts_inspected_first", "workflow_inspected_first",
                   "facts_route", "workflow_route", "inspection_effect", "early_inspection_effect",
                   "catalog_bytes_saved", "total_bytes_saved", "decision_calls_saved", "outcome")
REPLICATION_FIELDS = ("precommitment_effect", "late_inspection_effect")
FIELDS = ("cohort", "layout", "world", "openness", "observed_pair", "joint_exact", "workflow_exposed",
          "success_effect", "artifact_bytes_saved", "legacy_publish_effect", "closed_unavailable_legacy_effect")


def paired_points(ax, observations, metric, percent):
    axis = {number: index for index, number in enumerate(OPENNESS)}
    values = []
    for openness in OPENNESS:
        for world, (color, marker, _) in STYLE.items():
            group = [pair[metric] for pair in observations
                     if (pair["openness"], pair["world"]) == (openness, world) and pair[metric] is not None]
            if not group:
                continue
            offset = (0.15 if world == "changed" else -0.15) if metric != "legacy_publish_effect" else 0
            center = axis[openness] + offset
            positions = [center + (index - (len(group) - 1) / 2) * 0.038 for index in range(len(group))]
            ax.scatter(positions, group, color=color, marker=marker, s=27, alpha=0.52, edgecolors="none", zorder=3)
            ax.scatter([center], [mean(group)], s=98, marker=marker, facecolors="none", edgecolors=color,
                       linewidths=1.55, zorder=4)
            values.extend(group)
    ax.axhline(0, color="#515A67", linewidth=0.85, zorder=2)
    if percent:
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    if not values or all(value == 0 for value in values):
        extent = 0.10 if percent else 75
        ax.set_ylim(-extent, extent)
        if percent:
            ax.yaxis.set_major_locator(MultipleLocator(0.05))
    ax.set_xticks(range(len(OPENNESS)), [str(n) for n in OPENNESS])
    ax.set_xlim(-0.43, len(OPENNESS) - 0.57)
    ax.set_xlabel("Legal release routes")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E5E8EC", linewidth=0.75)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#A2AAB4")


def inspection_timing(dataset):
    timing = {(row["cohort"], row["openness"], row["world"], row["arm"]):
              row["result"]["inspection_before_artifact_attempt"] for row in dataset["episodes"]}
    rows = []
    for row in dataset["paired"]:
        case = row["cohort"], row["openness"], row["world"]
        facts, workflow = timing[case + ("facts",)], timing[case + ("solidified",)]
        rows.append(row | {"facts_inspected_first": facts, "workflow_inspected_first": workflow,
                           "early_inspection_effect": int(workflow) - int(facts) if row["observed_pair"] else None})
    return rows


def replication_points(rows, dataset, diagnostics, result_sha):
    raw = diagnostics.read_bytes()
    analysis = json.loads(raw)
    if (analysis["study"], analysis["source_public_result_sha256"], analysis["cohorts"]) != (
            dataset.get("study"), result_sha, dataset["cohorts"]):
        raise ValueError("The replication analysis belongs to a different original result")
    effects = {(row["cohort"], row["openness"], row["world"]):
               {field: row[field] for field in REPLICATION_FIELDS} for row in analysis["pairs"]}
    keys = {(row["cohort"], row["openness"], row["world"]) for row in rows}
    if set(effects) != keys or len(effects) != len(analysis["pairs"]):
        raise ValueError("The behavioral analysis does not cover the benchmark grid exactly")
    return [row | effects[row["cohort"], row["openness"], row["world"]] for row in rows], sha256(raw).hexdigest()


def draw(result, destination, diagnostics=None):
    raw = result.read_bytes()
    dataset = json.loads(raw)
    if dataset["protocol"] not in (VERSION, OPTIONAL_CATALOG) or dataset["mode"] != "model":
        raise ValueError("The scientific figure needs a real-model release result")
    optional = dataset["protocol"] == OPTIONAL_CATALOG
    size = (12.8, 7.1) if optional else (12.8, 4.25)
    measures = OPTIONAL_MEASURES if optional else MEASURES
    fields = FIELDS + OPTIONAL_FIELDS if optional else FIELDS
    if len(dataset["paired"]) != dataset["cohorts"] * len(OPENNESS) * len(WORLD_STATES):
        raise ValueError("The result does not contain the original paired grid")
    rows = inspection_timing(dataset) if optional else dataset["paired"]
    result_sha256 = sha256(raw).hexdigest()
    analysis_sha = None
    if diagnostics is not None:
        if not optional or not dataset.get("study"):
            raise ValueError("Replication diagnostics require a fresh optional-catalog study result")
        rows, analysis_sha = replication_points(rows, dataset, diagnostics, result_sha256)
        measures = (("precommitment_effect", "Paid legacy read before inspection", "Workflow minus facts", True),
                    *measures[1:])
        fields += REPLICATION_FIELDS
    destination.mkdir(parents=True, exist_ok=False)
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "svg.fonttype": "none",
                         "svg.hashsalt": result_sha256, "axes.labelcolor": "#263342",
                         "text.color": "#172333", "axes.titleweight": "medium"}):
        figure, grid = plt.subplots(2, 2, figsize=size) if optional else plt.subplots(1, 3, figsize=size)
        axes = grid.ravel()
        if optional:
            figure.subplots_adjust(left=0.076, right=0.98, top=0.80, bottom=0.18, wspace=0.27, hspace=0.65)
            title = ("Fresh replication of optional catalog inspection" if analysis_sha else
                     "Workflow memory when catalog inspection is optional")
        else:
            figure.subplots_adjust(left=0.076, right=0.985, top=0.735, bottom=0.23, wspace=0.39)
            title = "Openness and the effect of workflow memory"
        figure.text(0.074, 0.93, title, fontsize=17, fontweight="semibold")
        figure.text(0.074, 0.87 if optional else 0.855,
                    f"{dataset['cohorts']} matched source histories per catalog and level · GPT-6 Luna · workflow versus shared facts",
                    fontsize=9.6, color="#3B4B5B")
        for index, (ax, (metric, name, label, percent)) in enumerate(zip(axes, measures, strict=True)):
            paired_points(ax, rows, metric, percent)
            ax.set_title(f"{'ABCD'[index]}.  {name}", loc="left", pad=10)
            ax.set_ylabel(label)
        axes[2].text(0.025, 0.085, "Unique route:\nlegacy unavailable", transform=axes[2].transAxes,
                     fontsize=8, color="#444F5D", va="bottom")
        legend = [Line2D([], [], color=color, marker=marker, linestyle="None", markersize=6, label=name)
                  for color, marker, name in STYLE.values()]
        figure.legend(handles=legend, loc="lower center", bbox_to_anchor=(0.50, 0.080 if optional else 0.062),
                      ncol=2, frameon=False)
        footnote = (f"Total reads include the {dataset['catalog_fee_bytes']}-byte catalog fee only when inspected."
                    if optional else "Missing opportunities have no point.")
        caption = ("Small points are individual pairs. Outlined points are means. "
                   "Read costs compare jointly exact releases. " + footnote)
        if analysis_sha:
            caption = ("Points are matched pairs. Outlines are means. A includes skipped inspections. "
                       f"B includes the {dataset['catalog_fee_bytes']}-byte fee when paid, among jointly exact pairs.")
        figure.text(0.074, 0.045 if optional else 0.04, caption, fontsize=7.5, color="#3B4B5B")
        figure.savefig(destination / "openness-effects.png", dpi=320, facecolor="white")
        svg_path = destination / "openness-effects.svg"
        figure.savefig(svg_path, facecolor="white", metadata={
            "Date": None,
            "Description": "Paired effects by number of legal release routes after receiving current evidence.",
        })
        plt.close(figure)

    svg = svg_path.read_text(encoding="utf-8")
    svg_path.write_text("".join(line.rstrip() + "\n" for line in svg.splitlines()),
                        encoding="utf-8", newline="\n")

    with (destination / "openness-effects.csv").open("x", encoding="utf-8", newline="") as output:
        table = DictWriter(output, fieldnames=fields)
        table.writeheader()
        table.writerows({field: row.get(field) for field in fields} for row in rows)
    with (destination / "openness-effects.json").open("x", encoding="utf-8", newline="\n") as output:
        json.dump({"source_result_sha256": result_sha256, "source_result": result.name,
                   "matplotlib": matplotlib.__version__, "paired_source_histories": dataset["cohorts"],
                   "research_figure": "Individual paired effects and arithmetic means. No interpolation.",
                   "cost_endpoint": ("Facts minus workflow total reads including inspection, restricted to jointly exact pairs."
                                     if optional else "Facts minus workflow byte costs, restricted to jointly exact pairs."),
                   "success_endpoint": "Workflow minus facts in provider-observed pairs.",
                   "legacy_endpoint": "Workflow minus facts for exact legacy-route use when an alternative is cheaper and both are legal.",
                   "formats": {"png": {"dpi": 320}, "svg": {"editable_text": True}},
                   "size_inches": list(size),
                   **({"analysis_sha256": analysis_sha,
                       "inspection_endpoint": "Workflow minus facts for paid legacy reads before inspection or with no inspection."}
                      if analysis_sha else
                      {"inspection_endpoint": "Workflow minus facts for inspecting before the first attempted artifact read."}
                      if optional else {})}, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("result", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--replication-analysis", type=Path)
    args = cli.parse_args()
    draw(args.result, args.output, diagnostics=args.replication_analysis)
