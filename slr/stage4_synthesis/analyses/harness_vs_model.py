"""Fig. F (RQ2): harness against model in studies that cross both: score ranges, variance shares, rank changes."""
import statistics as st
from collections import defaultdict

from ..evidence import MID, OUT, PART_COL, crossed_grids, grid_stats, write_csv

CAPTION = """**Figure F.** Harness against model within the {nf} studies whose result tables cross at least two models with at least two harness configurations (success-type metrics, largest complete model × harness grid per result column). Left (how much scores move): per study, the median range of scores across harness configurations (same model) against the median range across models (same harness), each taken over the study's result columns; dashed line: equal range; above it the harness moves scores more. Middle (what the differences come from): share of score variance explained by the model, the harness and their interaction (two-way decomposition without replication, median over each study's columns); circle = median, bar = interquartile range. Right (does the ranking of models change?): share of studies in which the best-scoring model differs between harness configurations, and share of model pairs whose order flips between at least two configurations."""


def run(ctx) -> list[str]:
    np, plt = ctx.np, ctx.plt
    grids = crossed_grids()
    for g in grids:
        g.update(grid_stats(g["g"]))
    write_csv(OUT / "rq2_crossed_grids.csv", [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in g.items() if k not in ("g", "models", "configs")}
              | {"n_models": len(g["models"]), "n_configs": len(g["configs"])} for g in grids],
              ["rid", "item_id", "column", "n_models", "n_configs", "model_spread", "harness_spread", "share_model", "share_harness", "share_inter",
               "top_changes", "pairs", "flips"])
    per = defaultdict(list)
    for g in grids:
        per[g["rid"]].append(g)
    S = [{"rid": r, "model_spread": st.median(x["model_spread"] for x in gs), "harness_spread": st.median(x["harness_spread"] for x in gs),
          "share_model": st.median(x["share_model"] for x in gs), "share_harness": st.median(x["share_harness"] for x in gs),
          "share_inter": st.median(x["share_inter"] for x in gs), "top_changes": any(x["top_changes"] for x in gs),
          "pairs": sum(x["pairs"] for x in gs), "flips": sum(x["flips"] for x in gs)} for r, gs in per.items()]
    SL = "#2E3D4F"
    # ---- Fig F
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.55), gridspec_kw={"width_ratios": [1.05, 1.15, 1.0]})
    fig.subplots_adjust(left=.07, right=.97, top=.95, bottom=.2, wspace=.45)
    ax = axs[0]; xm = np.array([s["model_spread"] for s in S]); xh = np.array([s["harness_spread"] for s in S]); hi = max(xm.max(), xh.max()) * 1.05
    ax.plot([0, hi], [0, hi], color="#999999", lw=.6, ls=(0, (3, 2))); ax.scatter(xm, xh, s=10, color=SL, alpha=.7, lw=0)
    above = (xh > xm).mean()
    ax.text(.04, .96, "harness moves\nscores more", transform=ax.transAxes, fontsize=6.2, va="top", color=MID)
    ax.text(.96, .04, "model moves\nscores more", transform=ax.transAxes, fontsize=6.2, va="bottom", ha="right", color=MID)
    ax.set_xlim(0, hi); ax.set_ylim(0, hi); ax.set_aspect("equal")
    ax.set_xlabel("Score range when the model changes (points)", fontsize=6.8); ax.set_ylabel("Score range when the harness changes (points)", fontsize=6.8)

    ax = axs[1]; names = [("Model", "share_model"), ("Harness", "share_harness"), ("Both together", "share_inter")]
    cols = {"Model": "#555555", "Harness": PART_COL["Whole harness"], "Both together": "#9aa7b5"}; rng = np.random.default_rng(2)
    for i, (n, k) in enumerate(names):
        v = np.array([s[k] for s in S]) * 100; y = len(names) - 1 - i
        ax.scatter(v, y + rng.uniform(-.16, .16, len(v)), s=5, color=cols[n], alpha=.35, lw=0)
        q1, q3 = np.percentile(v, [25, 75]); md = np.median(v)
        ax.plot([q1, q3], [y, y], color=cols[n], lw=2.4, solid_capstyle="round"); ax.scatter(md, y, s=24, color="white", edgecolor=cols[n], lw=1.4, zorder=4)
        ax.text(103, y, f"{md:.0f}%", va="center", fontsize=6.8, fontweight="bold")
    ax.set_yticks(range(len(names)), [n for n, _ in names][::-1]); ax.tick_params(axis="y", length=0); ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 100); ax.set_xlabel("Share of the score differences (%)")
    ax = axs[2]
    n_top = sum(bool(s["top_changes"]) for s in S); n_pairs = sum(s["pairs"] for s in S); n_flip = sum(s["flips"] for s in S)
    vals = [("Does the best model change?", n_top, len(S), "studies"),
            ("Do two models swap places?", n_flip, n_pairs, "model pairs")]
    hc = PART_COL["Whole harness"]
    for i, (lab, k, n, unit) in enumerate(vals):
        y = 1 - i; v = 100 * k / max(1, n)
        ax.barh(y, v, color=hc, height=.36); ax.barh(y, 100 - v, left=v, color="#e6e6e6", height=.36)
        ax.text(0, y + .28, lab, fontsize=7, va="bottom", ha="left", fontweight="bold")
        ax.text(v / 2, y, f"{v:.0f}%", va="center", ha="center", fontsize=6.8, color="white", fontweight="bold")
        ax.text(v + (100 - v) / 2, y, f"{100 - v:.0f}%", va="center", ha="center", fontsize=6.8, color="#555555")
        ax.text(0, y - .26, f"{k:,} of {n:,} {unit}", fontsize=6.2, va="top", ha="left", color=MID)
    ax.text(0, 1.8, "Same models, only the harness changes", fontsize=6.4, ha="left", va="bottom", color=MID, style="italic")
    for x0, c, t in [(0, hc, "Yes"), (16, "#e6e6e6", "No")]:
        ax.add_patch(plt.Rectangle((x0, 1.64), 3.5, .1, color=c, clip_on=False)); ax.text(x0 + 5, 1.69, t, fontsize=6.2, va="center", color=MID)
    ax.set_yticks([]); ax.set_xticks([]); ax.spines["left"].set_visible(False); ax.spines["bottom"].set_visible(False)
    ax.set_ylim(-.6, 1.98); ax.set_xlim(0, 100)
    fig.savefig(OUT / "fig_F_harness_vs_model.png", bbox_inches="tight"); fig.savefig(OUT / "fig_F_harness_vs_model.pdf", bbox_inches="tight"); plt.close(fig)

    tc = np.mean([s["top_changes"] for s in S]); fl = sum(s["flips"] for s in S) / max(1, sum(s["pairs"] for s in S))
    ctx.nf = len({g["rid"] for g in grids})
    return [f"Fig. F: {len(S)} studies / {len(grids)} crossed result columns. Harness spread > model spread in {above:.0%} of studies; "
            f"median variance share: model {np.median([s['share_model'] for s in S]):.0%}, harness {np.median([s['share_harness'] for s in S]):.0%}, "
            f"interaction {np.median([s['share_inter'] for s in S]):.0%}. Best model changes with the harness in {tc:.0%} of studies; {fl:.0%} of model pairs flip order."]
