"""Pipeline figure: every step of the review with its numbers (no title; the LaTeX caption names it).
Screening numbers come from prisma.counts(); extraction and coding numbers are read from the data."""
from __future__ import annotations

from ..core import RESULTS, EXTRACT, read_csv

OUT = RESULTS


def figure(plt) -> str:
    from matplotlib.patches import FancyBboxPatch
    ex = EXTRACT / "full"
    mech = [m for m in read_csv(ex / "mechanisms.csv") if m["mechanism"] not in ("", "----")]
    tables = {t["item_id"] for t in read_csv(ex / "tables.csv")}
    pairs = sum(1 for _ in open(ex / "checked" / "table_pairs_checked.csv")) - 1
    comps = sum(1 for c in read_csv(ex / "comparisons.csv") if c["baseline"] != "----")
    asg = read_csv(ex / "categories" / "assigned.csv")
    nh = sum(1 for a in asg if a["code"] == "NH")
    from .prisma_flow import counts
    c = counts()
    steps = [  # (phase, step, how, result, removed)
        ("Find", "Database search", "7 sources, one query", f"{c['identified']:,} records", ""),
        ("Find", "Deduplication and rules", "automatic", f"{c['screened']:,} records", f"−{c['duplicates']:,} duplicates, −{c['auto_rules']:,} by rules"),
        ("Find", "Title / abstract screening", "AI (Claude Haiku) + reference-set check", f"{c['sought']:,} kept", ""),
        ("Select", "Full-text retrieval", "open access + library", f"{c['assessed']:,} PDFs", f"−{c['not_retrieved']:,} not retrieved or unreadable"),
        ("Select", "Full-text eligibility", "AI", f"{c['eligible']:,} eligible", f"−{c['fulltext_excluded']:,} excluded"),
        ("Select", "Quality appraisal", "AI, cut at 0.80", f"{c['candidates']:,} candidates", f"−{c['below_quality']:,} below the cut"),
        ("Select", "Reviewer verification", "2 humans, κ = 0.71", f"{c['included']:,} included", f"−{c['reviewer_excluded']:,} excluded"),
        ("Extract", "Data extraction from PDFs", "AI (Claude Sonnet), 3 human-checked pilots",
         f"{len(mech):,} mechanisms · {len(tables):,} tables · {comps:,} quoted comparisons", ""),
        ("Extract", "Checks", "automatic + second AI reader + human",
         f"{pairs:,} baseline pairs; 94% of table values found on their page", ""),
        ("Extract", "Mechanism categories", "2 AIs (κ = 0.83) + human check (97.6%)", "35 categories within 8 harness components",
         f"−{nh} not part of the harness"),
        ("Results", "Figures and tables", "code (python -m slr results)", "Figs. A–G, Tables A–B", ""),
    ]
    human = {"Reviewer verification", "Mechanism categories"}
    fig, ax = plt.subplots(figsize=(7.0, 6.0)); ax.axis("off")
    n = len(steps); H = 1.0; y0 = n * H
    ax.set_xlim(0, 10); ax.set_ylim(-.3, y0 + .1)
    phase_col = {"Find": "#2E3D4F", "Select": "#4F6178", "Extract": "#6A3D9A", "Results": "#0072B2"}
    prev_phase = None
    for i, (ph, st, how, res, rm) in enumerate(steps):
        y = y0 - (i + 1) * H + .12
        if ph != prev_phase:
            span = sum(1 for s in steps if s[0] == ph)
            ax.add_patch(FancyBboxPatch((0.05, y - (span - 1) * H - .02), .9, span * H - .2, boxstyle="round,pad=0,rounding_size=.08",
                                        fc=phase_col[ph], ec="none"))
            ax.text(.5, y - (span - 1) * H / 2 + .36, ph, rotation=90 if span > 1 else 0, color="white", ha="center", va="center",
                    fontsize=8 if span > 1 else 6.6, fontweight="bold")
            prev_phase = ph
        hum = st in human
        ax.add_patch(FancyBboxPatch((1.15, y), 3.6, .76, boxstyle="round,pad=0,rounding_size=.1",
                                    fc="#f1f3f6" if not hum else "#fff4e5", ec="#c9d1db" if not hum else "#f0b35a", lw=.7))
        ax.text(1.3, y + .5, st, fontsize=7.6, fontweight="bold", va="center", color="#1d1d1f")
        ax.text(1.3, y + .22, how, fontsize=6.4, va="center", color="#555555")
        ax.text(5.0, y + .5, res, fontsize=7.4, va="center", color="#1d1d1f", fontweight="bold" if st == "Reviewer verification" else "normal")
        if rm:
            ax.text(5.0, y + .22, rm, fontsize=6.4, va="center", color="#8a8a8a")
        if i < n - 1:
            ax.annotate("", xy=(2.95, y - .22), xytext=(2.95, y), arrowprops=dict(arrowstyle="-|>", lw=.7, color="#9aa5b1", mutation_scale=6))
    ax.add_patch(FancyBboxPatch((1.15, -.25), .32, .18, boxstyle="round,pad=0,rounding_size=.04", fc="#fff4e5", ec="#f0b35a", lw=.7))
    ax.text(1.55, -.16, "human step", fontsize=6.4, va="center", color="#555555")
    ax.add_patch(FancyBboxPatch((2.75, -.25), .32, .18, boxstyle="round,pad=0,rounding_size=.04", fc="#f1f3f6", ec="#c9d1db", lw=.7))
    ax.text(3.15, -.16, "automatic or AI step (human-checked samples)", fontsize=6.4, va="center", color="#555555")
    fig.savefig(OUT / "fig_pipeline.png", bbox_inches="tight"); fig.savefig(OUT / "fig_pipeline.pdf", bbox_inches="tight"); plt.close(fig)
    return f"Pipeline figure: {len(steps)} steps -> results/fig_pipeline.png"
