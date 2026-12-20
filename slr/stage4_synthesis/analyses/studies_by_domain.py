"""Fig. A (RQ1): included studies by application domain and study type."""
from ..evidence import LIGHT, save

CAPTION = """**Figure A.** Included studies (n = {n}) by application domain and study type. Domain = the setting of the benchmarks a study reports results on (read from the full text); studies whose benchmarks span several domains are counted as general and multi-domain. A study with several types is shown under one, in the order benchmark, harness method, empirical comparison."""


def draw(ctx):
    DOM, TYPES, np, plt, studies, types = ctx.DOM, ctx.TYPES, ctx.np, ctx.plt, ctx.studies, ctx.types
    fig, ax = plt.subplots(figsize=(3.5, 2.75)); fig.subplots_adjust(left=.36, right=.97, top=.88, bottom=.15)
    y = np.arange(len(DOM))[::-1]; left = np.zeros(len(DOM))
    for t, c in TYPES.items():
        v = np.array([sum(1 for r in studies if r["domain"] == d and types[r["rid"]] == t) for d in DOM])
        ax.barh(y, v, left=left, color=c, height=.66, label=t, edgecolor="white", lw=.4); left += v
    for yi, v in zip(y, left):
        ax.text(v + 1, yi, int(v), va="center", fontsize=6.8)
    ax.set_yticks(y, DOM); ax.tick_params(axis="y", length=0); ax.set_xlim(0, max(left) * 1.1)
    ax.set_xlabel("Included studies"); ax.xaxis.grid(True, color=LIGHT, lw=.5); ax.set_axisbelow(True); ax.spines["left"].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(-.62, 1.0), ncol=3, handlelength=.8, handleheight=.8, columnspacing=1.0, handletextpad=.4, fontsize=6.6)
    return fig


def run(ctx) -> list[str]:
    save(draw(ctx), "fig_A_overview")
    return []
