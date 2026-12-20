"""Synthesis: corpus figures for the 231 included studies, in the style of Figs A-G (replace the paper's old
fig_corpus_timeline, fig_venue_types and fig_topic_shift, which were drawn from the 111 survey references).

  run by `python3 -m slr results`
  -> results/fig_corpus_timeline.png/.pdf   studies per quarter, by study type
     results/fig_venue_types.png/.pdf       studies per quarter, by publication status
     results/fig_topic_shift.png/.pdf       share of studies testing each harness part, earlier vs later half
     results/corpus_by_study.csv            the per-study values behind all three
Dates and venues come from the merged search record (slr_data/05_title_abstract_screening/ta_final.csv); study type and tested harness
parts from slr_data/08_synthesis/rq1_studies.csv (the same sources as Figs A and B).
"""
from __future__ import annotations

import re
from collections import Counter

from ..core import RESULTS, SYNTH, DECISIONS, FULLTEXT, SCREEN, bib_corrections, read_csv, write_csv

OUT = RESULTS
MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
STATUS = {"Conference": "#2E3D4F", "Journal": "#5A6B80", "Workshop": "#93A2B3", "Preprint only": "#D3DAE2"}   # slate, as Fig. A
SPLIT = (2026, 6)          # earlier half = up to June 2026, later half = July 2026 on (about half the studies each)


def _month(r: dict) -> tuple[int, int] | None:
    d = (r.get("date") or "").strip()
    m = re.match(r"(\d{4})-(\d{2})", d)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d{1,2})?\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{4})", d)
    if m and m.group(2).lower() in MONTHS:
        return int(m.group(3)), MONTHS[m.group(2).lower()]
    return None


def _status(r: dict, fix: dict | None = None) -> str:
    if fix and fix.get("status"):
        return fix["status"]     # checked by hand against the cited version (decisions/bibliographic_corrections.csv)
    v = r.get("venue", "").lower()
    if r.get("peer_reviewed") != "yes":
        return "Preprint only"
    if "workshop" in v:
        return "Workshop"
    if re.search(r"journal|transactions|trans\.|ieee access|expert systems|proc\. acm softw", v) and "conference" not in v:
        return "Journal"
    return "Conference"          # conference proceedings, OpenReview/ACL-accepted papers whose merged record shows arXiv


def corpus(plt, np, PART_COL, PARTS, TYPES, study_type, INK, MID, LIGHT) -> list[str]:
    keep = {r["rid"] for r in read_csv(DECISIONS / "fulltext_review" / "final_decisions.csv") if r["final"] == "include"}
    meta = {r["rid"]: r for r in read_csv(SCREEN / "ta_final.csv") if r["rid"] in keep}
    stud = {r["rid"]: r for r in read_csv(SYNTH / "rq1_studies.csv")}
    dates = {r["rid"]: r["date"] for r in read_csv(DECISIONS / "publication_dates.csv")}
    fixes = bib_corrections()   # months looked up by hand for records without one
    rows = []
    for rid in sorted(keep):
        m, s = meta.get(rid, {}), stud.get(rid, {})
        ym = _month(m) or _month({"date": dates.get(rid, "")})
        rows.append({"rid": rid, "year": m.get("year", ""), "month": f"{ym[0]}-{ym[1]:02d}" if ym else "",
                     "quarter": f"{ym[0]} Q{(ym[1] - 1) // 3 + 1}" if ym else "", "study_type": study_type.get(rid, ""),
                     "status": _status(m, fixes.get(rid)), "venue": fixes.get(rid, {}).get("venue") or m.get("venue", ""), "tested": s.get("varied", ""),
                     "half": "" if not ym else ("earlier" if ym <= SPLIT else "later")})
    write_csv(OUT / "corpus_by_study.csv", rows, list(rows[0]))
    dated = [r for r in rows if r["quarter"]]
    q0 = min(r["quarter"] for r in dated); q1 = max(r["quarter"] for r in dated)
    Q = []
    y, q = int(q0[:4]), int(q0[-1])
    while f"{y} Q{q}" <= q1:
        Q.append(f"{y} Q{q}"); y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    labels = [s.replace(" ", "\n") for s in Q]

    def stacked(key, groups, fname):
        fig, ax = plt.subplots(figsize=(3.5, 2.5))
        x = np.arange(len(Q)); bottom = np.zeros(len(Q))
        for g, c in groups.items():
            v = np.array([sum(1 for r in dated if r["quarter"] == qq and r[key] == g) for qq in Q])
            ax.bar(x, v, bottom=bottom, color=c, width=.72, label=g, edgecolor="white", lw=.4); bottom += v
        for xi, t in zip(x, bottom):
            if t:
                ax.text(xi, t + 1.2, int(t), ha="center", va="bottom", fontsize=6.2, color=INK)
        ax.set_xticks(x, labels, fontsize=5.8); ax.set_ylabel("Included studies")
        ax.set_ylim(0, bottom.max() * 1.15); ax.yaxis.grid(True, color=LIGHT, lw=.5); ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False); ax.tick_params(axis="both", length=0)
        ax.legend(loc="upper left", fontsize=6.2, frameon=False, handlelength=.8, handleheight=.8, ncol=1)
        fig.savefig(OUT / f"{fname}.png", bbox_inches="tight"); fig.savefig(OUT / f"{fname}.pdf", bbox_inches="tight"); plt.close(fig)

    stacked("study_type", TYPES, "fig_corpus_timeline")

    # review stages by publication year: is the 2026 skew the field's or the review's?
    ta = read_csv(SCREEN / "ta_final.csv"); ft = read_csv(FULLTEXT / "fulltext.csv")
    year_of = {r["rid"]: r["year"] for r in ta}
    stages = {"Screened": [r["year"] for r in ta], "Eligible": [r["year"] for r in ft if r["decision"] == "include"],
              "Candidates": [r["year"] for r in ft if r["candidate"] == "yes"], "Included": [year_of.get(r, "") for r in keep]}
    years = ["2023", "2024", "2025", "2026"]
    shades = dict(zip(stages, ["#D3DAE2", "#93A2B3", "#5A6B80", "#2E3D4F"]))
    yrows = [{"stage": s, **{y: v.count(y) for y in years}, "other_years": sum(1 for x in v if x not in years), "total": len(v)} for s, v in stages.items()]
    write_csv(OUT / "review_stages_by_year.csv", yrows, ["stage", *years, "other_years", "total"])
    fig, ax = plt.subplots(figsize=(3.5, 2.5)); x = np.arange(len(years)); w = .2
    for i, s in enumerate(stages):
        v = [stages[s].count(y) for y in years]
        bars = ax.bar(x + (i - 1.5) * w, v, width=w * .92, color=shades[s], label=f"{s} (n = {len(stages[s]):,})")
        for b, n in zip(bars, v):
            if n:
                ax.text(b.get_x() + b.get_width() / 2, n * 1.15, f"{n:,}", ha="center", va="bottom", fontsize=4.6, rotation=90, color=INK)
    ax.set_yscale("log"); ax.set_ylim(.8, 60000); ax.set_xticks(x, years); ax.set_ylabel("Records (log scale)")
    ax.yaxis.grid(True, color=LIGHT, lw=.5); ax.set_axisbelow(True); ax.spines["left"].set_visible(False); ax.tick_params(axis="both", length=0)
    ax.legend(loc="upper left", fontsize=5.8, frameon=False, handlelength=.8, handleheight=.8)
    fig.savefig(OUT / "fig_review_years.png", bbox_inches="tight"); fig.savefig(OUT / "fig_review_years.pdf", bbox_inches="tight"); plt.close(fig)

    # trend: included studies per publication year by study type (2023 -> 2026); lines use the Fig. A slate shades
    ty_year = {r["rid"]: (r["year"], r["study_type"]) for r in rows}
    lines = {t: np.array([sum(1 for y0, t0 in ty_year.values() if y0 == y and t0 == t) for y in years]) for t in TYPES}
    lcol = {**TYPES, "Benchmark": "#A3B1BF"}; mk = {"Benchmark": "s", "Harness method": "o", "Empirical comparison": "^"}
    fig, ax = plt.subplots(figsize=(3.5, 2.5)); x = np.arange(len(years))
    for t in ("Harness method", "Benchmark", "Empirical comparison"):
        v = lines[t]
        ax.plot(x, v, color=lcol[t], lw=2, marker=mk[t], ms=4.5, zorder=3, label=t)
        ax.text(x[-1] + .1, v[-1], f"{v[-1]}", va="center", fontsize=6.5, color=INK)
    tot = sum(lines.values()); hm, bm = lines["Harness method"], lines["Benchmark"]
    ax.text(x[-2] - .1, max(hm[-2], bm[-2]) + 4, f"{tot[-2]} studies", ha="right", va="bottom", fontsize=6.2, color=MID)
    cross = next((i for i in range(1, len(years)) if hm[i] > bm[i] and hm[i - 1] <= bm[i - 1]), None)
    if cross is not None and tot[cross - 1]:
        ax.text(x[cross] - .3, hm[cross] * .97, f"{tot[cross]} studies (\u00d7{tot[cross] / tot[cross - 1]:.0f});\nharness methods\novertake benchmarks",
                ha="right", va="top", fontsize=6.2, color=MID, linespacing=1.15)
    ax.set_xticks(x, years); ax.set_ylabel("Included studies per year"); ax.set_ylim(0, max(v.max() for v in lines.values()) * 1.12)
    ax.set_xlim(-.3, len(years) - .55); ax.yaxis.grid(True, color=LIGHT, lw=.5); ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False); ax.tick_params(axis="both", length=0)
    ax.legend(loc="upper left", fontsize=6.2, frameon=False, handlelength=1.6, borderaxespad=0)
    fig.savefig(OUT / "fig_type_trend.png", bbox_inches="tight"); fig.savefig(OUT / "fig_type_trend.pdf", bbox_inches="tight"); plt.close(fig)
    trend_rows = [{"year": y, **{t: int(lines[t][i]) for t in TYPES}} for i, y in enumerate(years)]
    write_csv(OUT / "type_trend_by_year.csv", trend_rows, ["year", *TYPES])
    stacked("status", STATUS, "fig_venue_types")

    # topic shift: share of studies testing each harness part, earlier vs later half (dumbbell)
    halves = {h: [r for r in rows if r["half"] == h] for h in ("earlier", "later")}
    share = {h: {p: sum(p in r["tested"].split(";") for r in rs) / max(len(rs), 1) for p in PARTS} for h, rs in halves.items()}
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    for i, p in enumerate(PARTS):
        yi = len(PARTS) - 1 - i; a, b = 100 * share["earlier"][p], 100 * share["later"][p]; c = PART_COL[p]
        ax.plot([a, b], [yi, yi], color=c, lw=1.6, alpha=.55, solid_capstyle="round", zorder=1)
        ax.scatter(a, yi, s=24, facecolor="white", edgecolor=c, lw=1.3, zorder=3)
        ax.scatter(b, yi, s=24, color=c, zorder=3)
        ax.text(max(a, b) + 2, yi, f"{b - a:+.0f}", va="center", fontsize=6.2, color=MID)
    ax.set_yticks(range(len(PARTS)), PARTS[::-1]); ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Studies varying the component (%)"); ax.set_xlim(0, 100)
    ax.xaxis.grid(True, color=LIGHT, lw=.5); ax.set_axisbelow(True); ax.spines["left"].set_visible(False)
    ne, nl = len(halves["earlier"]), len(halves["later"])
    ax.scatter([], [], s=22, facecolor="white", edgecolor="#555555", lw=1.2, label=f"up to June 2026 (n = {ne})")
    ax.scatter([], [], s=22, color="#555555", label=f"July 2026 on (n = {nl})")
    ax.legend(loc="lower left", bbox_to_anchor=(-.02, 1.0), ncol=2, fontsize=6.2, frameon=False, handletextpad=.3, borderaxespad=0)
    fig.savefig(OUT / "fig_topic_shift.png", bbox_inches="tight"); fig.savefig(OUT / "fig_topic_shift.pdf", bbox_inches="tight"); plt.close(fig)

    st = Counter(r["status"] for r in rows); yr = Counter(r["year"] for r in rows)
    moves = sorted(PARTS, key=lambda p: share["later"][p] - share["earlier"][p])
    share26 = {r["stage"]: round(100 * r["2026"] / r["total"]) for r in yrows}
    return ["Review stages by year: share from 2026 " + ", ".join(f"{k} {v}%" for k, v in share26.items()) + " -> fig_review_years",
            f"Corpus: {len(rows)} studies; by year " + ", ".join(f"{k} {v}" for k, v in sorted(yr.items())) +
            f"; {len(rows) - len(dated)} without a month (left out of the quarterly bars); status " +
            ", ".join(f"{k} {v}" for k, v in st.most_common()) +
            f". Topic shift (earlier n={ne} -> later n={nl}): largest rise {moves[-1]} "
            f"{100 * (share['later'][moves[-1]] - share['earlier'][moves[-1]]):+.0f} pts, largest fall {moves[0]} "
            f"{100 * (share['later'][moves[0]] - share['earlier'][moves[0]]):+.0f} pts."]
