"""Provisional research figures with denominators, raw points and explicit provenance."""
from argparse import ArgumentParser
from csv import DictReader
from hashlib import sha256
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator

from .runner import load,save

INK="#162F43"
SLATE="#455E71"
BLUE="#005C87"
ORANGE="#A63F19"
GREEN="#00675E"


def style(ax,title,subtitle):
    ax.text(0,1.40,title,transform=ax.transAxes,fontsize=12.7,weight="bold",color=INK)
    ax.text(0,1.22,subtitle,transform=ax.transAxes,fontsize=8.7,color=SLATE)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0,pad=6,colors=SLATE)
    ax.grid(axis="y",color="#E8EFF3")
    ax.set_axisbelow(True)


def accuracy(ax,data,world,title):
    style(ax,title,"Exact deliveries / 8 source histories per point")
    for i,(reader,color,marker) in enumerate((("origin",BLUE,"o"),("transfer",ORANGE,"s"))):
        for j,arm in enumerate(("facts","procedure")):
            values=[]
            for n in (1,2,4,8):
                cell=next(c for c in data["cells"] if (c["reader_kind"],c["world"],c["openness"])==(reader,world,n))
                row=cell["arms"][arm]
                values.append(100*row["exact"]/row["assigned"])
            name=("Original Gemini" if reader=="origin" else "GPT-6 Luna")+(" · facts" if arm=="facts" else " · + procedure")
            x=[k+(i*2+j-1.5)*.048 for k in range(4)]
            ax.plot(x,values,color=color,marker=marker,markersize=4.5,
                    markerfacecolor="white" if arm=="facts" else color,
                    linestyle="--" if arm=="facts" else "-",linewidth=1.25,label=name,zorder=4-i)
    ax.set_xticks(range(4),["1 (closed)","2","4","8"])
    ax.set_ylim(-4,108);ax.set_yticks([0,25,50,75,100])
    ax.set_ylabel("Exact delivery (%)",color=SLATE)
    ax.set_xlabel("Available workspaces",color=SLATE)
    ax.legend(frameon=False,ncol=2,fontsize=8.2,loc="lower left",bbox_to_anchor=(-.02,1.005),columnspacing=1.0)


def contrasts(ax,data):
    style(ax,"C   Effects across independent histories","Procedure minus facts; percentage points")
    specs=(("origin_stable",BLUE,"o","Original · stable"),
           ("transfer_changed",ORANGE,"s","Transfer · changed"),
           ("changed_minus_stable_transfer_gap",GREEN,"^","Transfer interaction"))
    extent=15
    for j,(key,color,marker,label) in enumerate(specs):
        values=[100*r[key] for r in data["_history_rows"]]
        extent=max(extent,max(abs(v) for v in values)*1.25)
        ax.scatter([h+(j-1)*.16 for h in range(1,9)],values,c=color,marker=marker,s=26,label=label,zorder=4)
        ax.axhline(100*data["primary"][key]["mean"],color=color,linestyle="--",linewidth=.8)
    ax.axhline(0,color=SLATE,linewidth=.65)
    ax.set_xlim(.5,8.5);ax.set_ylim(-extent,extent)
    ax.set_xticks(range(1,9));ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.set_xlabel("Independent source history",color=SLATE)
    ax.legend(frameon=False,ncol=3,fontsize=7.8,loc="lower left",bbox_to_anchor=(-.02,1.01),handletextpad=.35,columnspacing=.8)


def costs(ax,pairs):
    style(ax,"D   Additional environment work","Only jointly exact pairs; dots are matched tasks, bars are means")
    labels=[]
    for j,(reader,world) in enumerate((("origin","stable"),("origin","changed"),("transfer","stable"),("transfer","changed"))):
        rows=[p for p in pairs if p["reader_kind"]==reader and p["world"]==world]
        good=[p for p in rows if p["joint_exact"]=="True"]
        color=BLUE if reader=="origin" else ORANGE
        values=[float(p["charged_work_difference"]) for p in good]
        if values:
            ax.scatter([j+((i%9)-4)*.024 for i in range(len(values))],values,
                       color=color,alpha=.55,s=14,marker="o" if reader=="origin" else "s")
            average=sum(values)/len(values)
            ax.plot([j-.2,j+.2],[average,average],color=INK,linewidth=2.0,zorder=5)
        else:ax.text(j,.04,"unknown",transform=ax.get_xaxis_transform(),ha="center",fontsize=8,color=SLATE)
        ax.text(j,1.025,f'n={len(good)}/{len(rows)}',transform=ax.get_xaxis_transform(),ha="center",fontsize=8,color=SLATE)
        labels.append(("Original" if reader=="origin" else "Transfer")+"\n"+world)
    ax.axhline(0,color=SLATE,linewidth=.8)
    plotted=[float(p["charged_work_difference"]) for p in pairs if p["joint_exact"]=="True"]
    if plotted and all(v==0 for v in plotted):
        ax.set_ylim(-1,1)
    ax.set_xticks(range(4),labels);ax.set_xlim(-.5,3.5)
    ax.set_ylabel("Procedure − facts (declared work units)",color=SLATE)
    ax.yaxis.set_major_locator(MaxNLocator(5))


def draw(source,output):
    data=load(source/"cross-analysis.json")
    with (source/"history-contrasts.csv").open(encoding="utf8",newline="") as f:
        histories=list(DictReader(f))
    data["_history_rows"]=[{k:float(v) if k not in ("cohort","source_model") else v for k,v in r.items()} for r in histories]
    with (source/"memory-pairs.csv").open(encoding="utf8",newline="") as f:pairs=list(DictReader(f))
    hashes={n:sha256((source/n).read_bytes()).hexdigest() for n in
            ("cross-analysis.json","episodes.csv","history-contrasts.csv","memory-pairs.csv")}
    output.mkdir(parents=True,exist_ok=False)
    with plt.rc_context({"font.family":"DejaVu Sans","font.size":9.8,"text.color":INK,
                         "svg.fonttype":"none","svg.hashsalt":hashes["episodes.csv"],
                         "pdf.fonttype":42}):
        fig,axes=plt.subplots(2,2,figsize=(14.8,10.0))
        fig.subplots_adjust(left=.075,right=.965,bottom=.145,top=.79,hspace=.72,wspace=.26)
        fig.text(.04,.952,"Does the same experience help its author and hinder another reader?",fontsize=18.5,weight="bold")
        fig.text(.04,.912,"8 independent histories · 4 per Gemini source model · original reader and GPT-6 Luna · matched stable and changed tasks",
                 fontsize=10,color=SLATE)
        accuracy(axes[0,0],data,"stable","A   Stable current contract")
        accuracy(axes[0,1],data,"changed","B   Changed current contract")
        contrasts(axes[1,0],data)
        costs(axes[1,1],pairs)
        fig.text(.04,.074,"A–C retain every assigned outcome. C shows all 8 source histories; source-stratified whole-history intervals and leave-one-out checks are in the report.",
                 fontsize=8.5,color=SLATE)
        fig.text(.04,.048,"D excludes failed cost pairs only; their outcomes and costs remain in the full ledger. Work units combine physical read bytes and declared operation fees.",
                 fontsize=8.5,color=SLATE)
        fig.text(.04,.022,"Provisional research figure; no openness threshold or journal-compliance claim. Exact tables and transformations accompany the editable SVG and native PNG.",
                 fontsize=8,color=SLATE)
        fig.savefig(output/"transfer-effects.png",dpi=320,facecolor="white")
        fig.savefig(output/"transfer-effects.svg",facecolor="white",metadata={"Date":None})
        plt.close(fig)
    svg=output/"transfer-effects.svg"
    svg.write_text("".join(line.rstrip()+"\n" for line in svg.read_text("utf8").splitlines()),encoding="utf8",newline="\n")
    save(output/"figure-provenance.json",{
       "input_sha256":hashes,"matplotlib":matplotlib.__version__,"physical_inches":[14.8,10.0],"raster_dpi":320,
       "svg_text_editable":True,"font":"DejaVu Sans","background":"white",
       "aggregation":"A/B exact/assigned at each count; C each predeclared history endpoint with equal-source-model means; D all jointly exact paired task costs and unweighted paired means.",
       "missing_values":"Unknowns stay unknown; failed task cost pairs are omitted only from D with explicit joint-exact denominators.",
       "uncertainty":"Descriptive source-stratified 10000-resample whole-history intervals are tabulated in the analysis, not per-task error bars.",
       "target":"General research report; publisher requirements have not been selected or claimed.",
       "visualization_guidance":{"skill":"scientific-visualization","skill_version":"1.2",
          "reference":"Kassis, T., Agarwal, V., He, Y., Patel, D., and Brueckner, A. M. (2026). Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents.",
          "doi":"https://doi.org/10.48550/arXiv.2609.00065","metadata_verified_utc_date":"2026-12-14","current_arxiv_version_at_check":2}})


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__);parser.add_argument("source",type=Path);parser.add_argument("output",type=Path)
    args=parser.parse_args();draw(args.source,args.output)
