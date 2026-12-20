"""Fig. C (RQ2): change in task success per harness component, against model, environment and evaluator changes."""
from ..evidence import LIGHT, MID, PART_COL, PARTS, save

CAPTION = """**Figure C.** Change in task success when one thing is changed, with everything else fixed. Each small dot is one study's median change (percentage points, success-type metrics only); the open circle is the median across studies and the bar the middle half of studies. The number of studies is given after each row name; Table B gives the numbers. Harness rows compare configurations that differ only in that harness part, with the same model. For comparison, the other rows change something else with the harness fixed: for Stronger model, each comparison is taken from the lower- to the higher-scoring model, so it shows the gain from switching to the better model; environment and evaluator rows keep the authors' order."""


def draw(ctx):
    """RQ2: change in success per harness part (plot only; the numbers are in Table B)."""
    np, plt, rows = ctx.np, ctx.plt, ctx.rows
    harn = [r for p in PARTS for r in rows if r["row"] == p]; refs = [r for r in rows if r["row"] not in PARTS]
    order = ["Harness component changed"] + harn + ["For comparison"] + refs
    fig, ax = plt.subplots(figsize=(4.6, 3.5)); fig.subplots_adjust(left=.36, right=.97, top=.93, bottom=.13)
    y = np.arange(len(order))[::-1]; rng = np.random.default_rng(1); lo, hi = -30, 40
    for yi, r in zip(y, order):
        if isinstance(r, str):
            ax.annotate(r, (0, yi), xycoords=("axes fraction", "data"), xytext=(-150, 0), textcoords="offset points",
                        fontsize=7, fontweight="bold", va="center", ha="left", annotation_clip=False); continue
        c = PART_COL.get(r["row"], "#333333"); m = np.clip(r["meds"], lo, hi)
        ax.scatter(m, yi + rng.uniform(-.16, .16, len(m)), s=3.5, color=c, alpha=.3, lw=0, zorder=2)
        ax.plot([r["q1"], r["q3"]], [yi, yi], color=c, lw=2.4, solid_capstyle="round", zorder=3)
        ax.scatter(r["median"], yi, s=22, color="white", edgecolor=c, lw=1.4, zorder=4)
    ax.axvline(0, color="#999999", lw=.6, ls=(0, (3, 2)), zorder=1)
    ax.set_yticks([yi for yi, r in zip(y, order) if not isinstance(r, str)],
                  [f"{r['row']} ({r['studies']})" for r in order if not isinstance(r, str)])
    ax.tick_params(axis="y", length=0); ax.set_xlim(lo, hi); ax.set_ylim(-.7, len(order) - .45); ax.spines["left"].set_visible(False)
    ax.xaxis.grid(True, color=LIGHT, lw=.5); ax.set_axisbelow(True)
    ax.set_xlabel("Change in task success (percentage points)")
    ax.text(-1, y[0], "worse", fontsize=6.3, color=MID, ha="right", va="center")
    ax.text(1, y[0], "better", fontsize=6.3, color=MID, ha="left", va="center")
    return fig


def run(ctx) -> list[str]:
    save(draw(ctx), "fig_C_effects")
    return ["| Row | Pairs (studies) | Median Δ [IQR], points | % of studies improving |", "|---|---|---|---|"] + [
        f"| {r['row']} | {r['pairs']} ({r['studies']}) | {r['median']:+.1f} [{r['q1']:+.1f}, {r['q3']:+.1f}] | {r['improving_pct']}% |"
        for r in ctx.rows]
