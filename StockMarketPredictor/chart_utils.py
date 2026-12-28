import io,base64
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from threading import Lock
LOCK=Lock()
def chart(bars,f):
    with LOCK:
        fig,ax=plt.subplots(figsize=(9,3.6)); fig.patch.set_facecolor("#101d2b"); ax.set_facecolor("#101d2b")
        x=range(min(80,len(bars))); y=bars.close.tail(80); n=len(y)
        ax.plot(x,y,color="#67e8bd",lw=2,label="Observed close"); ax.plot([n-1,n],[y.iloc[-1],f["projected_close"]],color="#93b9ff",ls="--",label="Next session estimate")
        ax.errorbar(n,f["projected_close"],yerr=[[f["projected_close"]-f["lower_close"]],[f["upper_close"]-f["projected_close"]]],color="#93b9ff",fmt="o",capsize=6,label="Nominal 90% interval")
        ax.spines[["top","right"]].set_visible(False)
        for spine in ax.spines.values(): spine.set_color("#426073")
        ax.tick_params(colors="#c3d7e2"); ax.grid(alpha=.15); ax.set_ylabel("Price units",color="#c3d7e2"); ax.set_xlabel("Most recent sessions (last point = next session)",color="#c3d7e2"); ax.legend(facecolor="#101d2b",labelcolor="white",fontsize=8)
        fig.tight_layout(); b=io.BytesIO(); fig.savefig(b,format="png",dpi=125); plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()
