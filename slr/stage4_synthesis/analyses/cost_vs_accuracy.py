"""Fig. D (RQ3): accuracy against cost of harness changes, one point per component."""
from ..evidence import INK, MID, PART_COL, PARTS, save

CAPTION = """**Figure D.** Accuracy against cost for harness changes ({npts} comparisons: {bc} better at the same or lower cost, {bx} better but costlier, {nb} not better). Each point is a harness component at the median over studies of the cost ratio (variant / baseline; USD where reported, otherwise tokens, time, steps or calls) and the change in success. Filled points: three or more studies (size proportional to studies); open points: fewer than three studies. {d_missing}Of all {npts} comparisons with cost reported for both sides ({nst} studies), {bc} improved success at the same or lower cost, {bx} improved it at higher cost and {nb} did not improve it."""


def draw(ctx):
    agg, halo, plt = ctx.agg, ctx.halo, ctx.plt
    fig, ax = plt.subplots(figsize=(3.5, 3.0)); fig.subplots_adjust(left=.16, right=.97, top=.97, bottom=.15)
    cs = [a["cost"] for a in agg]; ds = [a["delta"] for a in agg]
    xr = (min(min(cs) / 1.3, .75), max(max(cs) * 1.3, 1.3)); yr = (min(min(ds) - 1.5, -1.2), max(ds) + 1.6)
    ax.set_xscale("log"); ax.set_xlim(*xr); ax.set_ylim(*yr)
    ax.axvspan(xr[0], 1, color="#f2f7f3", zorder=0); ax.axvline(1, color="#999999", lw=.6); ax.axhline(0, color="#999999", lw=.6)
    size = lambda a: 14 if a["studies"] < 3 else 22 + a["studies"] * 4.5
    for a in agg:
        c, few = PART_COL[a["part"]], a["studies"] < 3
        ax.scatter(a["cost"], a["delta"], s=size(a), facecolor="white" if few else c, edgecolor=c, lw=1.1 if few else .7, zorder=4)
    fig.canvas.draw(); rend = fig.canvas.get_renderer(); axbb = ax.get_window_extent(rend)
    dots = [(ax.transData.transform((a["cost"], a["delta"])), (size(a) ** .5 / 2 + 1) * fig.dpi / 72) for a in agg]
    placed = []
    def free(bb):
        return not (any(bb.overlaps(q) for q in placed) or any(((bb.x0 - rr <= x <= bb.x1 + rr) and (bb.y0 - rr <= yv <= bb.y1 + rr)) for (x, yv), rr in dots)
                    or bb.x0 < axbb.x0 or bb.x1 > axbb.x1 or bb.y0 < axbb.y0 or bb.y1 > axbb.y1)
    for a in sorted(agg, key=lambda a: -a["studies"]):
        r = (size(a) ** .5 / 2 + 2) ; text = a["part"] + (f" (n = {a['studies']})" if a["studies"] < 3 else "")
        done = False
        for k in (1, 1.8, 2.8, 4, 5.5, 7):
            for dx, dy, ha, va in [(r, 0, "left", "center"), (-r, 0, "right", "center"), (0, r, "center", "bottom"), (0, -r, "center", "top"),
                                   (r * .7, r * .7, "left", "bottom"), (r * .7, -r * .7, "left", "top"),
                                   (-r * .7, r * .7, "right", "bottom"), (-r * .7, -r * .7, "right", "top")]:
                t = ax.annotate(text, (a["cost"], a["delta"]), xytext=(dx * k, dy * k), textcoords="offset points", ha=ha, va=va,
                                fontsize=6.4, color=INK, path_effects=halo, zorder=5,
                                arrowprops=dict(arrowstyle="-", lw=.4, color="#999999", shrinkA=0, shrinkB=r * .9) if k > 1 else None)
                bb = t.get_window_extent(rend).expanded(1.03, 1.12)
                if free(bb):
                    placed.append(bb); done = True; break
                t.remove()
            if done:
                break
        if not done:                                             # last resort: above, with a leader line
            ax.annotate(text, (a["cost"], a["delta"]), xytext=(0, r * 3), textcoords="offset points", ha="center", va="bottom",
                        fontsize=6.4, path_effects=halo, zorder=5, arrowprops=dict(arrowstyle="-", lw=.4, color="#999999", shrinkB=r * .9))
    ticks = [t for t in [.5, .6, .7, .8, .9, 1, 1.2, 1.5, 2, 3] if xr[0] <= t <= xr[1]]
    ax.set_xticks(ticks, [f"{t:g}×" for t in ticks]); ax.minorticks_off()
    ax.set_xlabel("Cost of the change (variant / baseline, log)"); ax.set_ylabel("Change in task success (percentage points)")
    ax.text(.03, .97, "cheaper", transform=ax.transAxes, fontsize=6.3, color=MID, va="top")
    ax.text(.97, .97, "costlier", transform=ax.transAxes, fontsize=6.3, color=MID, va="top", ha="right")
    return fig


def run(ctx) -> list[str]:
    shown = {a["part"] for a in ctx.agg}
    miss = [p for p in PARTS if p not in shown]
    ctx.d_missing = (" and ".join(miss) + (" is" if len(miss) == 1 else " are") + " not shown: no comparison reports both a success-type score and a cost. ") if miss else ""
    save(draw(ctx), "fig_D_cost")
    return [f"Fig. D: {len(ctx.pts)} harness comparisons with cost on both sides ({len({p['rid'] for p in ctx.pts})} studies): "
            + ", ".join(f"{k} {v:.0%}" for k, v in ctx.quad.items()) + "."]
