"""Paired physical costs and feasible post-inspection regret for the opportunity study."""

from argparse import ArgumentParser
from csv import DictReader
from hashlib import sha256
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from .opportunity_design import COHORTS, COUNTS, MAGNITUDES, STUDY
from .runner import load,save

INK="#162F43"
SLATE="#455E71"
GRID="#E8EFF3"
COLORS=("#005C87","#00675E","#A63F19")


def style(ax,title,subtitle):
    ax.text(0,1.21,title,transform=ax.transAxes,fontsize=13,weight="bold",color=INK)
    ax.text(0,1.08,subtitle,transform=ax.transAxes,fontsize=9,color=SLATE)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0,pad=6,colors=SLATE)
    ax.set_axisbelow(True)
    ax.grid(axis="y",color=GRID)
    ax.axhline(0,color=SLATE,linewidth=.9)


def costs(ax,pairs,world,limits):
    style(ax,"A   Changed world" if world=="changed" else "B   Stable world",
          "Workflow minus facts in physical bytes · small dots are individual histories")
    ax.set_ylim(*limits)
    ax.set_xlim(450,4050)
    ax.set_xticks(MAGNITUDES,[f"{g:,}" for g in MAGNITUDES])
    ax.yaxis.set_major_locator(MaxNLocator(5,integer=True))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xlabel("Magnitude of old/snapshot price difference · bytes",color=SLATE,labelpad=7)
    for j,(count,color) in enumerate(zip(COUNTS,COLORS,strict=True)):
        xs,ys=[],[]
        for magnitude in MAGNITUDES:
            sub=[r for r in pairs if r["world"]==world and int(r["magnitude"])==magnitude and int(r["openness"])==count]
            good=[]
            for row in sub:
                x=magnitude+(j-1)*130+(int(row["cohort"])-4.5)*15
                if row["joint_exact"]=="True":
                    value=int(row["total_read_bytes"])
                    good.append(value)
                    ax.scatter(x,value,s=19,color=color,alpha=.62,zorder=3)
                else:
                    ax.text(x,.01,"×",transform=ax.get_xaxis_transform(),color=SLATE,ha="center")
            if good:
                xs.append(magnitude+(j-1)*130)
                ys.append(mean(good))
        ax.plot(xs,ys,color=color,marker="o",markersize=5,linewidth=1.5,label=f"{count} routes",zorder=4)
    ax.legend(loc="upper left",bbox_to_anchor=(-.01,1.04),ncol=3,frameon=False,
              fontsize=9,handletextpad=.5,columnspacing=1.2)


def histories(ax,summary):
    style(ax,"C   Predeclared contrast by history",
          "Cost gap at 3,600 minus 900 bytes · average over 2, 4 and 8 routes")
    values=[]
    for j,(world,color,mark) in enumerate((("changed",COLORS[0],"o"),("stable",COLORS[2],"s"))):
        result=[]
        for row in summary["primary"]["by_history"]:
            value=row[world+"_mean"]
            x=row["cohort"]+(j-.5)*.18
            if value is None:
                ax.text(x,.012,"×",transform=ax.get_xaxis_transform(),color=color,ha="center")
            else:
                result.append(value)
                values.append(value)
                ax.scatter(x,value,s=39,marker=mark,color=color,zorder=4)
        if result:ax.hlines(mean(result),.65,8.35,color=color,linewidth=1.3,linestyle="--",zorder=2)
        ax.scatter([],[],marker=mark,color=color,label=world.capitalize(),s=32)
    cap=max([70]+[abs(v)*1.25 for v in values])
    ax.set_ylim(-cap,cap)
    ax.set_xlim(.5,8.5)
    ax.set_xticks(range(1,COHORTS+1))
    ax.yaxis.set_major_locator(MaxNLocator(5,integer=True))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xlabel("Independent source history",color=SLATE,labelpad=7)
    ax.legend(loc="upper left",bbox_to_anchor=(-.01,1.04),ncol=2,frameon=False,fontsize=9)


def informed(ax,episodes):
    style(ax,"D   Unused feasible savings after inspection",
          "Changed world · positive future regret / scored exact continuations")
    groups=[]
    for j,(arm,color,name) in enumerate((("facts",COLORS[0],"Facts"),("solidified",COLORS[2],"+ Workflow"))):
        for x,magnitude in enumerate(MAGNITUDES):
            sub=[r for r in episodes if r["world"]=="changed" and int(r["magnitude"])==magnitude and
                 r["arm"]==arm and r["informed_scored"]=="True"]
            positive=sum(int(r["future_regret_bytes"])>0 for r in sub)
            groups.append((x+(j-.5)*.28,positive,len(sub),color))
        ax.scatter([],[],color=color,label=name,s=35)
    cap=max([2]+[n+1 for _,n,_,_ in groups])
    for x,n,denom,color in groups:
        if denom:
            ax.vlines(x,0,n,color=color,lw=4,alpha=.22)
            ax.scatter(x,n,color=color,s=40,zorder=3)
            ax.text(x,n+.13,f"{n}/{denom}",ha="center",va="bottom",fontsize=9,color=color)
        else:ax.text(x,.14,"NA",ha="center",color=SLATE)
    ax.set_ylim(-.15,cap)
    ax.set_xlim(-.5,2.5)
    ax.set_xticks(range(3),[f"{g:,}" for g in MAGNITUDES])
    ax.yaxis.set_major_locator(MaxNLocator(5,integer=True))
    ax.set_ylabel("Episodes with positive future regret",color=SLATE)
    ax.set_xlabel("Changed-world snapshot saving · bytes",color=SLATE,labelpad=7)
    ax.legend(loc="upper left",bbox_to_anchor=(-.01,1.04),ncol=2,frameon=False,fontsize=9)


def draw(source,output):
    summary=load(source/"opportunity-analysis.json")
    if summary["study"]!=STUDY:raise ValueError("Wrong study")
    def read(name):
        with (source/name).open(encoding="utf-8",newline="") as f:return list(DictReader(f))
    pairs,episodes=read("memory-pairs.csv"),read("episodes.csv")
    values=[int(r["total_read_bytes"]) for r in pairs if r["joint_exact"]=="True" and r["world"]!="closed"]
    lo,hi=min(values+[0]),max(values+[0])
    span=max(hi-lo,160)
    limits=lo-.14*span,hi+.21*span
    hashes={name:sha256((source/name).read_bytes()).hexdigest()
            for name in ("opportunity-analysis.json","memory-pairs.csv","episodes.csv")}
    output.mkdir(parents=True,exist_ok=False)
    with plt.rc_context({"font.family":"DejaVu Sans","font.size":9.5,"text.color":INK,
                         "svg.fonttype":"none","svg.hashsalt":hashes["episodes.csv"]}):
        fig,axes=plt.subplots(2,2,figsize=(14.8,9.6))
        fig.subplots_adjust(left=.075,right=.97,bottom=.155,top=.79,wspace=.28,hspace=1.06)
        fig.text(.035,.946,"When does an old workflow leave a better continuation unused?",fontsize=19,weight="bold")
        fig.text(.035,.902,"Eight frozen GPT-5.6 Luna histories   /   GPT-6 Luna high   /   Voluntary inspection   /   Price-only graph changes",
                 fontsize=11,color=SLATE)
        costs(axes[0,0],pairs,"changed",limits)
        costs(axes[0,1],pairs,"stable",limits)
        histories(axes[1,0],summary)
        informed(axes[1,1],episodes)
        open_pairs=[r for r in pairs if r["world"]!="closed"]
        exact=sum(r["joint_exact"]=="True" for r in open_pairs)
        fig.text(.035,.058,f"A–C use jointly correct open-task pairs ({exact}/{len(open_pairs)}). Closed controls and failure costs are in the report.",
                 fontsize=9.5,color=SLATE)
        fig.text(.035,.031,"D conditions on voluntary inspection, a feasible later decision and exact completion. Denominators differ and do not identify a causal memory effect.",
                 fontsize=9.2,color=SLATE)
        fig.savefig(output/"opportunity-effects.png",dpi=320,facecolor="white")
        fig.savefig(output/"opportunity-effects.svg",facecolor="white",metadata={"Date":None})
        plt.close(fig)
    svg=output/"opportunity-effects.svg"
    svg.write_text("".join(line.rstrip()+"\n" for line in svg.read_text(encoding="utf-8").splitlines()),encoding="utf-8",newline="\n")
    save(output/"figure-provenance.json",{"input_sha256":hashes,"matplotlib":matplotlib.__version__,
         "dpi":320,"editable_svg_text":True,"jitter":"Fixed positions separate histories and counts without changing measured values."})


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    draw(args.source,args.output)
