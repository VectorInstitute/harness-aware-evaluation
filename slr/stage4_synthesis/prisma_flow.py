"""PRISMA 2020 counts and flow figure, read from the data files (nothing typed by hand).

  python3 -m slr prisma   (also run by `python3 -m slr results`)
  -> results/prisma_counts.json, fig_prisma.svg
"""
from __future__ import annotations

import csv
import html
import json
from collections import Counter

from ..core import RESULTS, DECISIONS, DEDUPE, SCREEN, log, read_csv, say

OUT = RESULTS
SOURCES = {"openalex": "OpenAlex", "arxiv": "arXiv", "scopus": "Scopus", "ieee_xplore": "IEEE Xplore", "acl": "ACL Anthology",
           "openreview": "OpenReview", "acm_dl": "ACM Digital Library"}


def counts() -> dict:
    from ..stage2_screening.full_text_screening import FULLTEXT, _bad_text
    d = json.loads((DEDUPE / "dedupe_summary.json").read_text())
    auto = Counter(r["auto_code"] for r in read_csv(DEDUPE / "auto_excluded.csv"))
    ta = read_csv(SCREEN / "ta_final.csv")
    ft = read_csv(FULLTEXT / "fulltext.csv")
    assessed = [r for r in ft if r["retrieved"] == "yes" and not _bad_text(r)]
    code = Counter(r["code"] if r["decision"] == "exclude" else ("" if r["decision"] == "include" else "unresolved") for r in assessed)
    final = Counter(r["final"] for r in csv.DictReader(open(DECISIONS / "fulltext_review" / "final_decisions.csv")))
    c = {
        "identified": d["database_records"], "by_source": {SOURCES.get(k, k): v for k, v in sorted(d["records_per_source"].items(), key=lambda x: -x[1])},
        "duplicates": d["database_duplicates"], "auto_rules": d["database_auto_excluded"],
        "not_english": auto["A1"], "not_article": auto["A2"], "low_citation_preprint": auto["A3"],
        "screened": len(ta), "ta_excluded": sum(r["ta_decision"] != "include" for r in ta),
        "sought": len(ft), "not_retrieved": len(ft) - len(assessed), "assessed": len(assessed),
        "excl_not_agentic": code["E1"], "excl_no_results": code["E2"], "excl_method_only": code["E8"],
        "excl_not_identifiable": code["E3"], "excl_period_language": code["E6"], "excl_secondary": code["E7"],
        "excl_not_usable": code["E5"] + code["unresolved"] + code["E4"],
        "eligible": code[""], "below_quality": sum(1 for r in assessed if r["decision"] == "include" and r["candidate"] != "yes"),
        "candidates": sum(1 for r in ft if r["candidate"] == "yes"),
        "reviewer_excluded": final["exclude"], "included": final["include"],
    }
    c["fulltext_excluded"] = c["assessed"] - c["eligible"]
    # consistency: every step adds up
    problems = []
    if c["identified"] - c["duplicates"] - c["auto_rules"] != c["screened"]: problems.append("identified - removed != screened")
    if c["screened"] - c["ta_excluded"] != c["sought"]: problems.append("screened - excluded != sought")
    if c["eligible"] - c["below_quality"] != c["candidates"]: problems.append("eligible - below quality != candidates")
    if c["candidates"] - c["reviewer_excluded"] != c["included"]: problems.append("candidates - reviewer excluded != included")
    c["problems"] = problems
    return c


def figure(c: dict) -> None:
    n = lambda k: f"{c[k]:,}"
    W, H = 1000, 1190
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Arial, Helvetica, sans-serif">',
           '<rect width="100%" height="100%" fill="#fff"/>',
           '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
           '<path d="M0,0 L10,5 L0,10 z" fill="#000"/></marker></defs>']

    def box(x, y, w, h, lines, size=13):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="#000" stroke-width="1.2"/>')
        lh = size * 1.35; ty = y + (h - lh * len(lines)) / 2 + size
        for i, l in enumerate(lines):
            ind = len(l) - len(l.lstrip(" "))
            out.append(f'<text x="{x + 10 + ind * 6}" y="{ty + i * lh:.1f}" font-size="{size}">{html.escape(l.strip())}</text>')

    def arrow(x1, y1, x2, y2):
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#000" stroke-width="1.2" marker-end="url(#a)"/>')

    def side(y, h, label):
        out.append(f'<rect x="20" y="{y}" width="44" height="{h}" rx="8" fill="#9DC3E6" stroke="#5B9BD5"/>')
        cx, cy = 42, y + h / 2
        out.append(f'<text x="{cx}" y="{cy}" font-size="15" font-weight="bold" text-anchor="middle" transform="rotate(-90 {cx} {cy})" '
                   f'dominant-baseline="middle">{label}</text>')

    out.append('<rect x="84" y="20" width="896" height="40" rx="8" fill="#FFC000" stroke="#BF9000"/>')
    out.append('<text x="532" y="46" font-size="16" font-weight="bold" text-anchor="middle">Identification of studies via databases</text>')
    L, LW, R, RW = 84, 420, 560, 420
    side(80, 250, "Identification")
    box(L, 80, LW, 250, ["Records identified from databases", f"(n = {n('identified')}):"] + [f"  {s} (n = {v:,})" for s, v in c["by_source"].items()])
    box(R, 80, RW, 250, ["Records removed before screening:", f"  Duplicate records removed (n = {n('duplicates')})", "  Records marked as ineligible by",
                         f"    automatic rules (n = {n('auto_rules')}):", f"      not in English (n = {n('not_english')})",
                         f"      not a research article (n = {n('not_article')})", f"      low-citation preprintᵃ (n = {n('low_citation_preprint')})"])
    arrow(L + LW, 205, R, 205)
    side(350, 590, "Screening")
    box(L, 370, LW, 70, ["Records screened", f"(n = {n('screened')})"]); box(R, 370, RW, 70, [f"Records excluded (n = {n('ta_excluded')})"])
    arrow(L + LW, 405, R, 405); arrow(L + LW / 2, 330, L + LW / 2, 370)
    box(L, 470, LW, 60, ["Reports sought for retrieval", f"(n = {n('sought')})"]); box(R, 470, RW, 60, [f"Reports not retrieved (n = {n('not_retrieved')})"])
    arrow(L + LW / 2, 440, L + LW / 2, 470); arrow(L + LW, 500, R, 500)
    box(L, 560, LW, 60, ["Full-text eligibility", f"(n = {n('assessed')})"])
    b = c["excl_no_results"] + c["excl_method_only"]
    box(R, 560, RW, 200, [f"Reports excluded (n = {n('fulltext_excluded')}):", f"  (a) not an agentic LLM system (n = {n('excl_not_agentic')})",
                          f"  (b) no extractable evaluation evidence (n = {b:,}):", f"      no empirical results (n = {n('excl_no_results')})",
                          f"      method or application only (n = {n('excl_method_only')})",
                          f"  (c) model or harness not identifiable (n = {n('excl_not_identifiable')})",
                          f"  outside scope: period or language (n = {n('excl_period_language')}),",
                          f"      secondary study (n = {n('excl_secondary')}), full text not usable (n = {n('excl_not_usable')})"], size=12.5)
    arrow(L + LW / 2, 530, L + LW / 2, 560); arrow(L + LW, 590, R, 590)
    box(L, 780, LW, 60, ["Quality appraisal", f"(n = {n('eligible')})"]); box(R, 780, RW, 60, ["Excluded at quality appraisal", f"(n = {n('below_quality')})"])
    arrow(L + LW / 2, 620, L + LW / 2, 780); arrow(L + LW, 810, R, 810)
    box(L, 870, LW, 60, ["Reviewer verification (two reviewers)", f"(n = {n('candidates')})"]); box(R, 870, RW, 60, [f"Reports excluded (n = {n('reviewer_excluded')})"])
    arrow(L + LW / 2, 840, L + LW / 2, 870); arrow(L + LW, 900, R, 900)
    side(960, 70, "Included")
    box(L, 960, LW, 70, [f"Studies included in review (n = {n('included')})"], size=14); arrow(L + LW / 2, 930, L + LW / 2, 960)
    notes = ["ᵃ Preprints posted at least 12 months before the search with fewer than 20 citations, or more recently with fewer than 5."]
    for k, s in enumerate(notes):
        out.append(f'<text x="84" y="{1056 + k * 17}" font-size="11.5" fill="#333" xml:space="preserve">{html.escape(s)}</text>')
    out.append("</svg>")
    (OUT / "fig_prisma.svg").write_text("\n".join(out), encoding="utf-8")


def figure_pdf(c: dict) -> None:
    """PRISMA 2020 flow in the standard layout (yellow header, blue phase bars, main boxes left, exclusions right),
    drawn at two-column width so the text stays readable. -> results/fig_prisma.pdf/.png"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Rectangle
    from .evidence import style
    style()
    n = lambda k: f"{c[k]:,}"
    W, H = 7.16, 4.95; FS = 8.6
    fig = plt.figure(figsize=(W, H)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(-1.0, H); ax.axis("off")
    LX, LW, RX, RW = .5, 3.15, 3.95, 3.15
    lh = FS / 72 * 1.3; BH = lh + .17                     # one-line box height

    def box(x, y, w, h, lines):                                  # y = top edge
        ax.add_patch(Rectangle((x, y - h), w, h, fc="white", ec="black", lw=.7))
        ty = y - h / 2 + (len(lines) - 1) * lh / 2
        for i, l in enumerate(lines):
            if l.startswith("  "):
                lab, num = l.strip().rsplit(" ", 1)
                ax.text(x + (.42 if l.startswith("    ") else .22), ty - i * lh, lab, ha="left", va="center", fontsize=FS - .4)
                ax.text(x + w - .12, ty - i * lh, num, ha="right", va="center", fontsize=FS - .4)
            else:
                ax.text(x + .1, ty - i * lh, l, ha="left", va="center", fontsize=FS)

    def arrow(x1, y1, x2, y2):
        ax.annotate("", (x2, y2), (x1, y1), arrowprops=dict(arrowstyle="-|>", lw=.7, color="black", mutation_scale=7, shrinkA=0, shrinkB=0))

    def bar(y_top, y_bot, label):
        ax.add_patch(FancyBboxPatch((.06, y_bot), .3, y_top - y_bot, boxstyle="round,pad=0,rounding_size=.06", fc="#9DC3E6", ec="#5B9BD5", lw=.6))
        ax.text(.21, (y_top + y_bot) / 2, label, rotation=90, ha="center", va="center", fontsize=FS, fontweight="bold")

    ax.add_patch(FancyBboxPatch((LX, H - .33), RX + RW - LX, .26, boxstyle="round,pad=0,rounding_size=.06", fc="#FFC000", ec="#BF9000", lw=.6))
    ax.text((LX + RX + RW) / 2, H - .2, "Identification of studies via databases", ha="center", va="center", fontsize=FS + 1, fontweight="bold")
    y = H - .45
    # identification
    src = [f"  {s} {v:,}" for s, v in c["by_source"].items()]
    h1 = lh * (len(src) + 1) + .14
    box(LX, y, LW, h1, [f"Records identified from databases (n = {n('identified')}):"] + src)
    box(RX, y, RW, h1, ["Records removed before screening:", f"  Duplicate records removed {n('duplicates')}",
                        f"  Removed by automatic rules {n('auto_rules')}", f"    not in English {n('not_english')}",
                        f"    not a research article {n('not_article')}", f"    low-citation preprintᵃ {n('low_citation_preprint')}"])
    arrow(LX + LW, y - h1 / 2, RX, y - h1 / 2); bar(y, y - h1, "Identification")
    y_id_bottom = y - h1
    # screening rows
    b = c["excl_no_results"] + c["excl_method_only"]
    other = c["excl_period_language"] + c["excl_secondary"] + c["excl_not_usable"]
    rows = [([f"Records screened (n = {n('screened')})"], [f"Records excluded (n = {n('ta_excluded')})"]),
            ([f"Reports sought for retrieval (n = {n('sought')})"], [f"Reports not retrieved (n = {n('not_retrieved')})"]),
            ([f"Reports assessed for eligibility (n = {n('assessed')})"],
             [f"Reports excluded (n = {n('fulltext_excluded')}):", f"  not an agentic LLM system {n('excl_not_agentic')}",
              f"  no extractable evaluation evidence {b:,}", f"  model or harness not identifiable {n('excl_not_identifiable')}",
              f"  outside scope {other:,}"]),
            ([f"Reports assessed for quality (n = {n('eligible')})"], [f"Reports excluded at quality appraisal (n = {n('below_quality')})"]),
            ([f"Reports verified by two reviewers (n = {n('candidates')})"], [f"Reports excluded (n = {n('reviewer_excluded')})"])]
    y = y_id_bottom - .22; y_scr_top = y; prev = (LX + LW / 2, y_id_bottom)
    for left, right in rows:
        h = max(BH, lh * len(right) + .14)
        arrow(prev[0], prev[1], LX + LW / 2, y - (h - BH) / 2)
        box(LX, y - (h - BH) / 2, LW, BH, left); box(RX, y, RW, h, right)
        arrow(LX + LW, y - h / 2, RX, y - h / 2)
        prev = (LX + LW / 2, y - (h - BH) / 2 - BH); y -= h + .16
    bar(y_scr_top, y + .16, "Screening")
    y -= .06
    arrow(prev[0], prev[1], LX + LW / 2, y)
    box(LX, y, LW, .7, [f"Studies included in review (n = {n('included')})"])
    bar(y, y - .7, "Included")
    ax.text(LX, y - .86, "ᵃ Preprints posted at least 12 months before the search with fewer than 20 citations, or more recently with fewer than 5.",
            fontsize=FS - 1.6, color="#333333", va="center")
    fig.savefig(OUT / "fig_prisma.pdf", bbox_inches="tight", pad_inches=.02); fig.savefig(OUT / "fig_prisma.png", dpi=220, bbox_inches="tight", pad_inches=.02)
    plt.close(fig)

def prisma() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    c = counts()
    (OUT / "prisma_counts.json").write_text(json.dumps(c, indent=1), encoding="utf-8")
    figure(c)
    figure_pdf(c)
    log("prisma", **{k: v for k, v in c.items() if k != "by_source"})
    msg = (f"PRISMA: {c['identified']:,} identified -> {c['screened']:,} screened -> {c['sought']:,} sought -> {c['assessed']:,} assessed -> "
           f"{c['eligible']:,} eligible -> {c['candidates']:,} candidates -> {c['included']:,} included -> results/fig_prisma.svg")
    say(msg + ("" if not c["problems"] else "\nWARNING " + "; ".join(c["problems"])))
    return c
