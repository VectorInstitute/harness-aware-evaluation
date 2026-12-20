"""Fig. G (RQ3): what the included studies report alongside their results (cost, time, variation, runs, tasks)."""
from ..evidence import LIGHT, OUT, reporting, study_types, write_csv

CAPTION = """**Figure G.** What the included studies report alongside their extracted results (n = {ng}). Bars: all studies; markers: by study type. A study counts as reporting an item if any of its extracted comparisons or result tables gives it (cost or budget columns, spread such as SD/CI/±, more than one run or a table stating several runs or seeds, the number of tasks)."""


def run(ctx) -> list[str]:
    np, plt, studies = ctx.np, ctx.plt, ctx.studies
    # ---- Fig G: what studies report, overall and by study type
    rep = [r for r in reporting(studies) if r["evidence"]]
    stype = study_types()
    items = [("money", "Cost in USD or tokens"), ("effort", "Time, steps or calls"), ("spread", "Run-to-run variation (SD, CI, ±)"), ("runs", "More than one run"),
             ("tasks", "Number of tasks")]
    fig, ax = plt.subplots(figsize=(3.5, 2.6)); fig.subplots_adjust(left=.36, right=.93, top=.84, bottom=.16)
    groups = [("Empirical comparison", "#2E3D4F", "o"), ("Harness method", "#7A8CA0", "s"), ("Benchmark", "#C8D2DC", "D")]
    for i, (k, lab) in enumerate(items):
        y = len(items) - 1 - i; v = 100 * np.mean([r[k] for r in rep])
        ax.barh(y, v, color="#e4e9ee", height=.62); ax.text(v + 1.5, y + .22, f"{v:.0f}%", fontsize=6.8, va="center", fontweight="bold")
        for g, c, m in groups:
            sub = [r[k] for r in rep if stype.get(r["rid"]) == g]
            if sub:
                ax.scatter(100 * np.mean(sub), y - .05, s=16, color=c, marker=m, edgecolor="#2E3D4F", lw=.4, zorder=3)
    ax.set_yticks(range(len(items)), [l for _, l in items][::-1]); ax.tick_params(axis="y", length=0); ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 100); ax.set_xlabel("Studies reporting it (%)"); ax.xaxis.grid(True, color=LIGHT, lw=.5); ax.set_axisbelow(True)
    for g, c, m in groups:
        ax.scatter([], [], s=16, color=c, marker=m, edgecolor="#2E3D4F", lw=.4, label=f"{g} ({sum(1 for r in rep if stype.get(r['rid']) == g)})")
    ax.legend(loc="lower left", bbox_to_anchor=(-.55, 1.0), ncol=2, fontsize=6.2, handletextpad=.2, columnspacing=.8, borderaxespad=.2)
    fig.savefig(OUT / "fig_G_reporting.png", bbox_inches="tight"); fig.savefig(OUT / "fig_G_reporting.pdf", bbox_inches="tight"); plt.close(fig)
    write_csv(OUT / "rq3_reporting_by_study.csv", rep, ["rid", "year", "evidence", "money", "effort", "spread", "runs", "tasks"])
    ctx.ng = len(rep)
    return ["Fig. G (studies with extracted results, n = %d): " % len(rep) + ", ".join(f"{lab} {100 * np.mean([r[k] for r in rep]):.0f}%" for k, lab in items)]
