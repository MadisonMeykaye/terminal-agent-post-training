"""Generate standalone figures directly from the released per-task records."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from summarize_results import summarize
ROOT=Path(__file__).resolve().parents[1]

def main():
    rs=json.loads((ROOT/'results/tblite/records.json').read_text(encoding='utf-8'))['records']
    summary=summarize(rs);models=['Base','SFT78','DPO57'];names=['Base','SFT step78','SFT+DPO step57']
    colors=['#64748b','#2563eb','#0d9488'];fig,axes=plt.subplots(1,3,figsize=(13,4.4))
    panels=[('mean_score','Mean task score (%)',100),('mechanical','Single-output mechanical repetition',1),('cross_any','Cross-turn loops',1)]
    for ax,(key,title,scale) in zip(axes,panels):
        vals=[summary[m]['mean'][key]*scale for m in models]
        bars=ax.bar(names,vals,color=colors,width=.6)
        for i,m in enumerate(models):
            ax.scatter([i-.08,i+.08],[r[key]*scale for r in summary[m]['rounds']],color='#0f172a',s=22,zorder=4)
        for bar,val in zip(bars,vals):ax.annotate(f'{val:.2f}' if scale==100 else f'{val:g}',(bar.get_x()+bar.get_width()/2,bar.get_height()),xytext=(0,7),textcoords='offset points',ha='center',fontsize=11)
        ax.set_title(title,fontsize=11);ax.set_ylim(0,max(vals)*1.3);ax.spines[['top','right']].set_visible(False);ax.tick_params(axis='x',labelsize=9)
        ax.set_ylabel('Score, 0–100' if scale==100 else 'Tasks per 100 (two-round mean)')
    fig.suptitle('Qwen3-4B Terminal Agent: SFT and SFT+DPO',fontsize=15,fontweight='bold')
    fig.text(.5,.015,'Same TBLite100; 2 attempts per model. Dots show individual rounds. Loop counts are audited behavior labels.',ha='center',fontsize=9,color='#475569')
    fig.tight_layout(rect=[0,.05,1,.92]);out=ROOT/'assets';out.mkdir(exist_ok=True)
    fig.savefig(out/'results.png',dpi=180);fig.savefig(out/'results.svg');plt.close(fig)

if __name__=='__main__':main()
