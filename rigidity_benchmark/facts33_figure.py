"""Visualize paired outcomes and the four paired decisions for each writer."""
from argparse import ArgumentParser
from pathlib import Path

from research.build_reuse import canonical, digest
from .facts33_design import STUDY
from .facts33_effects import tabulate
from .facts33_public import details, restore
from .receipt_conflict_control import OUTCOMES
from .runner import load, save

INK = "#172e42"
GRAY = "#506275"
LINE = "#d9e1e6"
ACCENT = "#006958"
ALERT = "#913a20"
LABELS = ("Delivered", "Direct I", "Rebuilt I", "Rebuilt J", "Both wrong", "No product")
DPI = 158


def checked(source):
    plan = load(source/"plan.json")
    acts = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, scores = restore(plan, acts, ledger)
    items = list(details(plan, rows, ledger, acts["pipe_required"]))
    effects = tabulate(rows, items, scores)
    if (canonical(scores) != canonical(load(source/"analysis/scores.json"))
            or canonical(effects) != canonical(load(source/"analysis/effects.json"))):
        raise ValueError("Stale figure inputs")
    return scores, effects


def matrix(ax, table):
    from matplotlib.patches import Rectangle

    ax.set(xlim=(-.5, 6.5), ylim=(6.5, -.5))
    ax.axis("off")
    for i, key in enumerate(OUTCOMES):
        ax.text(-.69, i, LABELS[i], ha="right", va="center", fontsize=10)
        ax.text(i, -.88, LABELS[i].replace(" ", "\n"), ha="center", va="center", fontsize=9)
        for j, dest in enumerate(OUTCOMES):
            n = table[key][dest]
            color = INK if i == j else (ALERT if i == 0 else (ACCENT if j == 0 else GRAY))
            alpha = 0.03 if not n else .16 + .8*(n/32)**.52
            ax.add_patch(Rectangle((j-.485, i-.47), .97, .94, color=color, alpha=alpha, lw=0))
            ax.text(j, i, str(n), ha="center", va="center", fontsize=12,
                    weight="bold" if n else "normal", color="white" if alpha >= .68 else (color if n else "#8c9ba6"))
        ax.text(6, i, str(sum(table[key].values())), ha="center", va="center", weight="bold")
        ax.text(i, 6, str(sum(table[v][key] for v in OUTCOMES)), ha="center", va="center", weight="bold")
    ax.text(-.69, 6, "With note", ha="right", va="center", weight="bold")
    ax.text(6, -.88, "Facts", ha="center", va="center", weight="bold")
    ax.text(6, 6, "32", ha="center", va="center", weight="bold")
    ax.axvline(5.5, color=LINE, lw=1)
    ax.axhline(5.5, color=LINE, lw=1)


def author_plot(ax, profile, field):
    groups = profile["strata"]["writer"]
    labels = [f"A{i}" for i in range(1, 9)]
    ax.set(xlim=(.25, 8.75), ylim=(-5.1, 5.1), xticks=range(1, 9), xticklabels=labels,
           yticks=[-4, -2, 0, 2, 4])
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, labelsize=10, colors=GRAY, pad=5)
    for y in (-4, -2, 0, 2, 4):
        ax.axhline(y, lw=1, color=LINE if y else GRAY, zorder=0)
    for i in range(1, 9):
        group = groups[str(i)]
        if group["n"] != 4:
            raise ValueError("Each writer must have four goals in each role")
        d = group[field]
        color = GRAY if not d else ACCENT if (d > 0) == (field == "delta_t") else ALERT
        ax.bar(i, d, color=color, width=.56)
        ax.text(i, d+(.62 if d >= 0 else -.62), f"{d:+}" if d else "0",
                ha="center", va="center", weight="bold", color=color, fontsize=11)


def render(source, output):
    import matplotlib as mpl
    from matplotlib.figure import Figure

    stats, effects = checked(source)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    width, height = 14, 9.6
    with mpl.rc_context({"font.family": "DejaVu Sans", "text.color": INK,
                         "pdf.fonttype": 42, "pdf.compression": 6, "text.usetex": False}):
        fig = Figure(figsize=(width, height))
        fig.text(.05, .946, "What changes when the writer’s note is added?", weight="bold", fontsize=21)
        fig.text(.05, .906, "Rows show the outcome with two old episode records. Columns show the outcome with the same records and the note.",
                 fontsize=12, color=GRAY)
        for x, arm, title, table in ((.05, "current", "A    Compatible goal", stats["stable"]),
                                     (.545, "stale", "B    Changed goal", stats["registered"]["transitions"])):
            info = effects[arm]["total"]
            fig.text(x, .843, title, weight="bold", fontsize=14)
            fig.text(x, .811, f'Delivered {info["facts_t"]} → {info["plus_t"]} of 32'
                     f'      Lost {info["loss"]["total"]}      Rescued {info["rescue"]["total"]}', color=GRAY, fontsize=11)
            matrix(fig.add_axes((x+.077, .465, .334, .285)), table)
        fig.text(.05, .415, "I is the rejected product. J is the alternative goal on the same files. On changed goals J is the writer’s old answer.",
                 color=GRAY, fontsize=11)
        fig.text(.05, .357, "Changed goals by writer", weight="bold", fontsize=15)
        fig.text(.05, .325, "Each bar is the count with the note minus the count with facts alone, over four matched goals per writer.",
                 color=GRAY, fontsize=11)
        for x, field, label in ((.05, "delta_t", "C    Deliveries"), (.545, "delta_j", "D    Rebuilt and published J")):
            fig.text(x, .27, label, weight="bold", fontsize=13)
            author_plot(fig.add_axes((x+.02, .091, .395, .161)), effects["stale"], field)
        r = stats["registered"]
        fig.text(.05, .026, f'Changed goals     J only with note  {r["note_only_j"]}     J only with facts  {r["facts_only_j"]}'
                 f'     Tied  {r["ties"]}     Two-sided randomization p = {r["two_sided_p"]:.5g}', fontsize=10.5, color=INK)
        for fmt in ("png", "pdf"):
            target = output/f"paired-changes.{fmt}"
            with target.open("xb") as f:
                meta = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else {}
                fig.savefig(f, format=fmt, dpi=DPI, facecolor="white", metadata=meta)
            files[target.name] = digest(target.read_bytes())
        fig.clear()
    inputs = ("plan.json", "actions.json", "model-decisions.json", "analysis/scores.json", "analysis/effects.json")
    save(output/"manifest.json", dict(study=STUDY, files=files, raster_dpi=DPI, inches=[width, height],
         sources={n: digest((source/n).read_bytes()) for n in inputs}, matplotlib=mpl.__version__))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
