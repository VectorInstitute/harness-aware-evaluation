"""Synthesis: Table A (mechanism map), Fig. E (mechanisms tested together) and the BibTeX file of the included studies.

Called by `python -m slr results` once slr_data/07_data_extraction/full/categories/assigned.csv exists.
- Each included study gets ONE main topic: the category holding most of its TESTED mechanisms (ties: the category of its
  first-listed tested mechanism; ties are marked for checking). Studies that test nothing go to "Fixed setup only".
- Human corrections from the checking website (categories/category_check_*.csv, verdict 'wrong' + correct_code) override
  the models' category.
- Table A: one row per category; the main-topic studies cited with \\cite{}; counts of all studies that test the category
  and of studies that only use it as setup.
Table B (effect and cost by harness part): see table_B().
Outputs in results/: table_B.tex/.csv/.md, table_A.tex, table_A.csv, table_A.md, main_topics.csv, fig_E_cooccurrence.png/.pdf;
results/included_studies.bib.
"""
from __future__ import annotations

import re
import statistics as stat
import unicodedata
from collections import Counter, defaultdict

import numpy as np
from itertools import combinations
from pathlib import Path

from ..core import RESULTS, DECISIONS, EXTRACT, FULLTEXT, bib_corrections, read_csv, write_csv

CAT = EXTRACT / "full" / "categories"
OUT = RESULTS


def corrected_assignments() -> list[dict]:
    rows = read_csv(CAT / "assigned.csv")
    fix = {}
    for f in sorted((DECISIONS / "category_checks").glob("category_check_*.csv")):
        for r in read_csv(f):
            if r.get("verdict") == "wrong" and r.get("correct_code"):
                fix[r["id"]] = r["correct_code"]
    for r in rows:
        if r["id"] in fix:
            r["code"], r["corrected"] = fix[r["id"]], "yes"
    return rows


from .evidence import comparison_labels   # one definition, shared with the effect analyses


def subtopic_rows() -> list[dict]:
    """Every (study, subtopic) observation: the paper's mechanism list (with the reviewer's corrections) plus every labelled
    comparison in its result tables or text (role 'varied'). A study tests a subtopic if either source says so."""
    rows = [dict(r, source="mechanism") for r in corrected_assignments()]
    lab = comparison_labels()
    f = CAT / "comparison_subtopics.csv"
    for r in (read_csv(f) if f.exists() else []):
        if r["id"] in lab:
            rows.append(dict(r, role="varied", source="comparison"))
    return rows


def included() -> list[dict]:
    keep = {d["rid"] for d in read_csv(DECISIONS / "fulltext_review" / "final_decisions.csv") if d["final"].strip().lower() == "include"}
    return [r for r in read_csv(FULLTEXT / "included.csv") if r["rid"] in keep]


# ------------------------------------------------------------------ BibTeX
def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _existing_bib() -> dict[str, str]:
    """title/doi (normalised) -> key, so already-cited papers keep their key: the paper's .bib if SLR_PAPER_BIB points
    to one, else the last results/included_studies.bib (keeps keys stable between rebuilds)."""
    import os
    f = Path(os.environ.get("SLR_PAPER_BIB") or RESULTS / "included_studies.bib")
    out = {}
    if f.exists():
        for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", f.read_text(encoding="utf-8", errors="replace"), re.S):
            key, body = m.group(1), m.group(2)
            for fld in ("title", "doi"):
                v = re.search(fld + r"\s*=\s*[{\"](.+?)[}\"]\s*,?\s*\n", body, re.I | re.S)
                if v:
                    out[re.sub(r"[^a-z0-9]", "", _ascii(v.group(1)).lower())] = key
    return out


def _corrected_entries() -> dict[str, str]:
    """rid -> BibTeX entry checked by hand against the published version (decisions/included_studies_corrected.bib,
    each entry preceded by a '% <rid>' line)."""
    f = DECISIONS / "included_studies_corrected.bib"
    if not f.exists():
        return {}
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^% (R[0-9a-f]{10})\n(@.*?)(?=^% R[0-9a-f]{10}\n|\Z)",
                                                                f.read_text(encoding="utf-8"), re.S | re.M)}


def bib_keys(studies: list[dict]) -> dict[str, str]:
    old, used, keys = _existing_bib(), set(), {}
    fixed = {rid: r["key"] for rid, r in bib_corrections().items() if r.get("key")}
    for s in studies:
        if s["rid"] in fixed:
            keys[s["rid"]] = fixed[s["rid"]]; used.add(fixed[s["rid"]]); continue
        hit = old.get(re.sub(r"[^a-z0-9]", "", _ascii(s["doi"]).lower())) or old.get(re.sub(r"[^a-z0-9]", "", _ascii(s["title"]).lower()))
        if hit:
            keys[s["rid"]] = hit; used.add(hit); continue
        first = (s["authors"].split(";")[0] or "anon").strip()
        last = first.split(",")[0] if "," in first else first.split()[-1] if first.split() else "anon"
        word = next((w for w in re.findall(r"[A-Za-z]+", _ascii(s["title"])) if len(w) > 3 and w.lower() not in
                     {"with", "from", "that", "this", "towards", "toward", "into", "when", "what", "your"}), "study")
        base = re.sub(r"[^a-z]", "", _ascii(last).lower()) + (s["year"] or "") + word.lower()
        k, i = base, 0
        while k in used:
            i += 1; k = base + "abcdefghij"[i - 1]
        used.add(k); keys[s["rid"]] = k
    return keys


def write_bib(studies: list[dict], keys: dict[str, str]) -> None:
    def esc(x):
        return x.replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#")
    out = ["% Included studies of the systematic review (generated by `python -m slr results`; do not edit by hand)", ""]
    corrected = _corrected_entries()
    for s in studies:
        if s["rid"] in corrected:
            out.append(corrected[s["rid"]] + "\n"); continue
        authors = " and ".join(a.strip() for a in s["authors"].split(";") if a.strip()) or "Anonymous"
        venue = s["venue"].strip()
        if s["arxiv_id"] and (not venue or venue.lower() == "arxiv"):
            typ, extra = "article", f"  journal = {{arXiv preprint arXiv:{s['arxiv_id']}}},\n"
        elif re.search(r"proceedings|conference|workshop|symposium|meeting", venue, re.I):
            typ, extra = "inproceedings", f"  booktitle = {{{esc(venue)}}},\n"
        else:
            typ, extra = "article", f"  journal = {{{esc(venue or 'Preprint')}}},\n"
        doi = f"  doi = {{{s['doi']}}},\n" if s["doi"] else ""
        out.append(f"@{typ}{{{keys[s['rid']]},\n  title = {{{{{esc(s['title'])}}}}},\n  author = {{{esc(authors)}}},\n  year = {{{s['year']}}},\n{extra}{doi}}}\n")
    (OUT / "included_studies.bib").write_text("\n".join(out), encoding="utf-8")


# ------------------------------------------------------------------ main topics + Table A
from .topic import GLOSS, SHORT   # from protocol/topic.yaml
MIN_STUDIES = 3   # gain / trade-off shown only with at least this many studies


def outcomes(tested: dict) -> dict:
    """Per subtopic, from the comparisons labelled with that subtopic only (comparison_subtopics.csv):
    accuracy change = median over studies of each study's median difference in success (percentage points, same model);
    cost change = median over studies of each study's median cost ratio (variant / baseline), as a relative change in %."""
    lab = comparison_labels()
    acc, cost = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    for u in read_csv(OUT / "rq2_deltas_used.csv"):
        c = lab.get(u.get("ckey", ""))
        if c:
            acc[c][u["rid"]].append(float(u["delta"]))
    for q in read_csv(OUT / "rq3_cost_points.csv"):
        c = lab.get(q.get("ckey", ""))
        if c:
            cost[c][q["rid"]].append(float(q["cost_ratio"]))
    out = {}
    for code in set(tested) | set(acc) | set(cost):
        a = [stat.median(v) for v in acc[code].values()]
        k = [stat.median(v) for v in cost[code].values()]
        assert set(acc[code]) <= tested.get(code, set()) and set(cost[code]) <= tested.get(code, set()), code
        out[code] = {"acc": round(stat.median(a), 1) if len(a) >= MIN_STUDIES else None, "acc_n": len(a),
                     "cost": round(100 * (stat.median(k) - 1)) if len(k) >= MIN_STUDIES else None, "cost_n": len(k)}
    return out


def main_topics(rows: list[dict], rids: list[str]) -> dict[str, dict]:
    tested = defaultdict(list)
    for r in rows:
        if r["role"] == "varied" and r["code"] not in ("NH", "OTHER"):
            tested[r["rid"]].append(r["code"])
    out = {}
    for rid in rids:
        codes = tested.get(rid, [])
        if not codes:
            out[rid] = {"codes": ["SETUP"], "code": "SETUP", "tie": ""}; continue
        c = Counter(codes); top = max(c.values()); best = [k for k in dict.fromkeys(codes) if c[k] == top]
        # a study is listed under every subtopic it tests most often (ties -> all tied)
        out[rid] = {"codes": best, "code": best[0], "tie": " / ".join(best) if len(best) > 1 else ""}
    return out


def build(plt, np, PART_COL, INK, MID, halo) -> list[str]:
    from ..stage3_extraction.mechanism_coding import codebook
    if not (CAT / "assigned.csv").exists():
        return ["Table A / Fig. E: waiting for `python -m slr categories all`."]
    book, sha = codebook()
    cats = [(p, c) for p, v in book.items() for c in v]
    studies = included(); rids = [s["rid"] for s in studies]; title = {s["rid"]: s["title"] for s in studies}
    keys = bib_keys(studies); write_bib(studies, keys)
    rows = subtopic_rows()
    tested, setup = defaultdict(set), defaultdict(set)
    for r in rows:
        if r["code"] in ("NH", "OTHER", ""):
            continue
        (tested if r["role"] == "varied" else setup)[r["code"]].add(r["rid"])
    oc = outcomes(tested)
    none_tested = sorted(r for r in rids if not any(r in v for v in tested.values()))
    A = []
    for p, c in cats:
        o = oc.get(c["code"], {"acc": None, "acc_n": 0, "cost": None, "cost_n": 0})
        tk = sorted(tested[c["code"]], key=lambda r: keys[r])
        A.append({"part": p, "code": c["code"], "category": c["category"], "what": GLOSS.get(c["code"], ""), "definition": c["definition"],
                  "tested_n": len(tk), "setup_only_n": len(setup[c["code"]] - tested[c["code"]]), "tested_keys": ",".join(keys[r] for r in tk),
                  "acc": "" if o["acc"] is None else o["acc"], "acc_n": o["acc_n"], "cost": "" if o["cost"] is None else o["cost"], "cost_n": o["cost_n"]})
    write_csv(OUT / "table_A.csv", A, ["part", "code", "category", "what", "definition", "tested_n", "setup_only_n", "acc", "acc_n", "cost", "cost_n", "tested_keys"])
    write_csv(OUT / "studies_testing_nothing.csv", [{"rid": r, "key": keys[r], "title": title[r]} for r in none_tested], ["rid", "key", "title"])

    def acc_cell(a, tex=False):
        if a["acc"] == "":
            return "--" if tex else "–"
        v = f"{a['acc']:+.1f}"
        return (v.replace("-", "$-$") if tex else v.replace("-", "−")) + f" ({a['acc_n']}/{a['tested_n']})"

    def cost_cell(a, tex=False):
        if a["cost"] == "":
            return "--" if tex else "–"
        v = f"{a['cost']:+d}" + (r"\%" if tex else "%")
        return (v.replace("-", "$-$") if tex else v.replace("-", "−")) + f" ({a['cost_n']})"
    esc = lambda s: s.replace("&", r"\&")
    # main-text table body (rows only; the frame lives in the manuscript)
    body, part = [], None
    for a in A:
        if a["part"] != part:
            body += [r"\midrule", rf"\rowcolor{{tabgroup}}\multicolumn{{6}}{{@{{}}l}}{{\textbf{{{esc(a['part'])}}}}} \\"]; part = a["part"]
        body.append(rf"{esc(a['category'])} & {a['what']} & {a['tested_n']} & {a['setup_only_n']} & {acc_cell(a, True)} & {cost_cell(a, True)} \\")
    (OUT / "table_A_main_rows.tex").write_text("\n".join(body).replace(" / ", "/") + "\n", encoding="utf-8")
    # appendix longtable body: every study that tests each subtopic
    app, part = [], None
    for a in A:
        if a["part"] != part:
            app += [r"\midrule", rf"\rowcolor{{tabgroup}}\multicolumn{{5}}{{@{{}}l}}{{\textbf{{{esc(a['part'])}}}}} \\*"]; part = a["part"]
        cite = rf"\cite{{{a['tested_keys']}}}" if a["tested_keys"] else "--"
        app.append(rf"{esc(a['category'])} & {a['what']} & {a['tested_n']} & {a['setup_only_n']} & {cite} \\")
    if none_tested:
        app += [r"\midrule", r"\rowcolor{tabgroup}\multicolumn{5}{@{}l}{\textbf{No harness category varied}} \\*",
                rf"Kept fixed only & Describe a fixed harness; vary none of it & -- & -- & \cite{{{','.join(keys[r] for r in none_tested)}}} \\"]
    (OUT / "table_A.tex").write_text("% Appendix A body (generated by `python -m slr results`)\n" + "\n".join(app).replace(" / ", "/") + "\n", encoding="utf-8")
    md = ["# Table A: harness categories (preview)", "", f"Codebook {sha}. Varied = studies whose mechanism list or result comparisons are coded to the category; "
          "Kept fixed = studies that use it without varying it. Accuracy change = median over studies of each study's median difference in task success "
          "(percentage points, same model), from the comparisons coded to that category (n/Varied). Cost change = median over studies of each study's median "
          "cost ratio, as a relative change (n = studies reporting cost). '–' = fewer than 3 studies. "
          f"{len(none_tested)} studies test no harness category.", "",
          "| Component | Category | What it is | Varied | Kept fixed | Accuracy change | Cost change |", "|---|---|---|---:|---:|---|---|"]
    part = None
    for a in A:
        md.append(f"| {a['part'] if a['part'] != part else ''} | {a['category']} | {a['what']} | {a['tested_n']} | {a['setup_only_n']} | {acc_cell(a)} | {cost_cell(a)} |"); part = a["part"]
    (OUT / "table_A.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---- Fig. E: categories tested together (studies that test both): force-directed network (VOSviewer style)
    per = defaultdict(set)
    for r in rows:
        if r["role"] == "varied" and r["code"] not in ("NH", "OTHER"):
            per[r["rid"]].add(r["code"])
    size = Counter(c for s in per.values() for c in s)
    nodes = [(p, c) for p, c in cats if size[c["code"]] >= 3]
    codes = [c["code"] for _, c in nodes]
    edge = Counter()
    for s in per.values():
        for a_, b_ in combinations(sorted(x for x in s if x in codes), 2):
            edge[(a_, b_)] += 1
    fig = fig_e_network(plt, np, PART_COL, codes, {c["code"]: p for p, c in nodes}, size, edge)
    fig.savefig(OUT / "fig_E_cooccurrence.png", bbox_inches=fig.bbox_inches); fig.savefig(OUT / "fig_E_cooccurrence.pdf", bbox_inches=fig.bbox_inches)   # fixed size = text width, no crop; plt.close(fig)
    write_csv(OUT / "fig_E_edges.csv", [{"a": a_, "b": b_, "studies": w} for (a_, b_), w in edge.most_common()], ["a", "b", "studies"])

    return [f"Table A: {len(A)} categories; tested counts from component lists + labelled comparisons; {len(none_tested)} studies test no category.",
            f"Fig. E: {len(nodes)} categories tested in >= 3 studies; {sum(1 for w in edge.values() if w >= MIN_LINK)} links shown (>= {MIN_LINK} studies).",
            f"BibTeX: {len(studies)} entries -> results/included_studies.bib ({sum(1 for s in studies if keys[s['rid']] in _existing_bib().values())} keys kept from the existing .bib)."]


MIN_LINK = 3          # Fig. E draws links between subtopics tested together in >= 3 studies


def fig_e_layout(np, codes, part_of, size, edge):
    """Fig. E node positions in [-1, 1]^2 (rows follow `codes`). Also used by the website's paper map."""
    n = len(codes); ix = {c: i for i, c in enumerate(codes)}; S = np.array([size[c] for c in codes], float)
    W = np.zeros((n, n))
    for (a, b), w in edge.items():
        W[ix[a], ix[b]] = W[ix[b], ix[a]] = w / (S[ix[a]] * S[ix[b]])
    W /= W.max() or 1
    same = np.array([[part_of[a] == part_of[b] for b in codes] for a in codes], float)
    A = W + .35 * same * (W > 0) + .08 * same
    rng = np.random.default_rng(3); X = rng.normal(size=(n, 2)); k, steps = 2.0, 1500
    for it in range(steps):
        D = X[:, None] - X[None]; d = np.linalg.norm(D, axis=2) + 1e-6
        rep = (k * k / d ** 2)[..., None] * D; np.einsum("iij->ij", rep)[:] = 0
        F = rep.sum(1) - ((A * d / k)[..., None] * D).sum(1) - .03 * X * np.array([1, 4.5]) * np.linalg.norm(X, axis=1, keepdims=True)
        L = np.linalg.norm(F, axis=1, keepdims=True); t = .1 * (1 - it / steps) + .002
        X += F / (L + 1e-9) * np.minimum(L, t * 10)
    X -= np.median(X, 0); rad = np.linalg.norm(X, axis=1); cap = 1.1 * np.percentile(rad, 85)
    X *= (np.minimum(rad, cap) / np.maximum(rad, 1e-9))[:, None]     # weakly linked nodes sit at the cluster edge, not far out
    X = 2 * (X - X.min(0)) / (X.max(0) - X.min(0)) - 1   # fill [-1, 1] on both axes (no empty band)
    return X


def fig_e_network(plt, np, PART_COL, codes, part_of, size, edge):
    """Fig. E as a VOSviewer-style map. Layout: force-directed (Fruchterman-Reingold, fixed seed) with attraction = association
    strength (studies testing both / (studies testing a x studies testing b)), plus a small pull within a harness part.
    Node size = studies testing the subtopic; link width and opacity = studies testing both; colour = harness part."""
    import matplotlib
    import matplotlib.patheffects as pe
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MPath
    from matplotlib.transforms import Bbox
    ix = {c: i for i, c in enumerate(codes)}; S = np.array([size[c] for c in codes], float)
    X = fig_e_layout(np, codes, part_of, size, edge)
    fig, ax = plt.subplots(figsize=(6.99, 3.5)); fig.subplots_adjust(0, .11, 1, 1); ax.axis("off")   # 6.99 in = IEEE Access text width
    ax.set_xlim(-1.17, 1.17); ax.set_ylim(-1.13, 1.13)
    blend = lambda c1, c2: tuple((np.array(matplotlib.colors.to_rgb(c1)) + np.array(matplotlib.colors.to_rgb(c2))) / 2)
    wmax = max(edge.values()) if edge else 1
    for (a, b), w in sorted(edge.items(), key=lambda kv: kv[1]):
        if w < MIN_LINK:
            continue
        p, q = X[ix[a]], X[ix[b]]; v = q - p; ctrl = (p + q) / 2 + .18 * np.array([-v[1], v[0]])
        within = part_of[a] == part_of[b]
        ax.add_patch(PathPatch(MPath([p, ctrl, q], [MPath.MOVETO, MPath.CURVE3, MPath.CURVE3]), fill=False, zorder=1,
                               lw=.25 + 2.6 * (w / wmax) ** 1.2, alpha=(.14 if within else .07) + .5 * w / wmax,
                               edgecolor=PART_COL[part_of[a]] if within else blend(PART_COL[part_of[a]], PART_COL[part_of[b]])))
    area = lambda c: 10 + size[c] * 7
    for c in codes:
        ax.scatter(*X[ix[c]], s=area(c), color=PART_COL[part_of[c]], edgecolor="white", lw=.6, zorder=3)
    fig.canvas.draw(); rend = fig.canvas.get_renderer(); placed = []
    for c in codes:                                          # nodes are obstacles for labels
        r = np.sqrt(area(c)) / 2 * fig.dpi / 72; px = ax.transData.transform(X[ix[c]])
        placed.append(Bbox.from_extents(px[0] - r, px[1] - r, px[0] + r, px[1] + r))
    halo = [pe.withStroke(linewidth=2.2, foreground="white", alpha=.9)]
    for c in sorted(codes, key=lambda c: -size[c]):
        fs = 7.0 + 3.4 * (size[c] / S.max()) ** .8; r = np.sqrt(area(c)) / 2 + 1.5
        spots = [(0, -r, "center", "top"), (0, r, "center", "bottom"), (r, 0, "left", "center"), (-r, 0, "right", "center"),
                 (r, -r, "left", "top"), (-r, -r, "right", "top"), (r, r, "left", "bottom"), (-r, r, "right", "bottom")]
        for dx, dy, ha, va in spots:
            tx = ax.annotate(SHORT.get(c, c), X[ix[c]], xytext=(dx, dy), textcoords="offset points", ha=ha, va=va, fontsize=fs,
                             fontweight="bold" if size[c] >= 35 else "normal", color="#1f1f1f", path_effects=halo, zorder=4)
            bb = tx.get_window_extent(rend).expanded(1.02, 1.05)
            if not any(bb.overlaps(o) for o in placed):
                placed.append(bb); break
            tx.remove()
        else:
            ax.annotate(SHORT.get(c, c), X[ix[c]], xytext=(0, -r), textcoords="offset points", ha="center", va="top", fontsize=fs,
                        color="#1f1f1f", path_effects=halo, zorder=4)
    for p in dict.fromkeys(part_of[c] for c in codes):
        ax.scatter([], [], color=PART_COL[p], s=26, label=p)
    fig.legend(loc="lower center", bbox_to_anchor=(.5, 0), ncol=4, fontsize=7.0, frameon=False, handletextpad=.3, columnspacing=1)
    return fig


REF_ROWS = ("Stronger model", "Environment change", "Evaluator change")


def table_B() -> str:
    """Table B: effect of each harness part (RQ2) and its cost (RQ3), one row per part plus model/environment/evaluator
    as reference rows. Built from the CSVs written earlier in `python -m slr results`."""
    eff = read_csv(OUT / "rq2_effects_by_row.csv")
    mp = defaultdict(lambda: {"win": [], "weak": []})
    for r in read_csv(OUT / "rq2_model_by_part.csv"):
        if r["winner_changes"] != "":
            mp[r["part"]]["win"].append(r["winner_changes"] == "True")
        if r["weak_minus_strong"] != "":
            mp[r["part"]]["weak"].append(float(r["weak_minus_strong"]) > 0)
    per = defaultdict(lambda: defaultdict(list))
    for p in read_csv(OUT / "rq3_cost_points.csv"):
        per[p["part"]][p["rid"]].append(float(p["cost_ratio"]))

    def med(xs):
        s = sorted(xs); n = len(s)
        return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2

    def pp(x):
        return f"{float(x):+.1f}".replace("-", "−")

    def kn(k, n):
        return f"{k}/{n} ({round(100 * k / n)}%)"

    B = []
    for r in eff:
        part = r["row"]; m = mp.get(part); st = per.get(part, {})
        ref = part in REF_ROWS
        n = int(r["studies"]); k = round(float(r["improving_pct"]) * n / 100)
        cr = [med(v) for v in st.values()]
        B.append({"part": part, "studies": n, "median": r["median"], "q1": r["q1"], "q3": r["q3"], "gain_k": k,
                  "winner_k": "" if ref or not m else sum(m["win"]), "winner_n": "" if ref or not m else len(m["win"]),
                  "weak_k": "" if ref or not m else sum(m["weak"]), "weak_n": "" if ref or not m else len(m["weak"]),
                  "cost_change": "" if ref or len(cr) < 3 else round(100 * (med(cr) - 1)), "cost_n": "" if ref else len(cr),
                  # IQR over studies, same percentile rule as the success column (numpy linear)
                  "cost_q1": "" if ref or len(cr) < 3 else round(100 * (float(np.percentile(cr, 25)) - 1)),
                  "cost_q3": "" if ref or len(cr) < 3 else round(100 * (float(np.percentile(cr, 75)) - 1)),
                  "lower_k": "" if ref else sum(c <= 1 for c in cr)})   # studies whose median cost ratio is <= 1
    write_csv(OUT / "table_B.csv", B, list(B[0]))
    cells = []
    for b in B:
        cells.append((b["part"], b["studies"], f"{pp(b['median'])} [{pp(b['q1'])}, {pp(b['q3'])}]",
                      kn(b["gain_k"], b["studies"]) if b["part"] != "Stronger model" else "—",   # 100% by construction (oriented to the better model)
                      kn(b["winner_k"], b["winner_n"]) if b["winner_n"] != "" and b["winner_n"] >= 3 else "—",
                      kn(b["weak_k"], b["weak_n"]) if b["weak_n"] != "" and b["weak_n"] >= 3 else "—",
                      f"{b['cost_change']:+d}% [{b['cost_q1']:+d}, {b['cost_q3']:+d}]".replace("-", "−") if b["cost_change"] != "" else "—",
                      kn(b["lower_k"], b["cost_n"]) if b["cost_change"] != "" else "—"))
    head = ["Changed", "Studies", "Median change [IQR]", "Studies with a gain", "Changes which model wins", "Helps weaker models more", "Median cost change [IQR]", "Studies with no cost increase"]
    tex = [r"% Table B rows (generated by `python -m slr results`)"]
    for c in cells:
        tex.append(" & ".join(str(x) for x in c).replace("&", r"\&", 1 if "&" in c[0] else 0).replace("−", "$-$").replace("—", "--").replace("%", r"\%") + r" \\")
    (OUT / "table_B.tex").write_text("\n".join(tex) + "\n", encoding="utf-8")
    md = ["# Table B: effect and cost by harness part (preview)", "",
          "k/n (%) = studies with the property / studies with the data it needs. Median Δ in percentage points [25th, 75th percentile across studies]. "
          "Median cost change = median over studies of each study's median cost ratio (variant/baseline), as a relative change in % [25th, 75th percentile] (USD, else tokens, time, steps, or calls). Studies with no cost increase = studies whose median cost ratio is at most 1, of those reporting cost. "
          "Stronger model: each comparison oriented from the lower- to the higher-scoring model, so its gain share is not reported (—). '—' = fewer than 3 studies.", "",
          "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    md += ["| " + " | ".join(str(x) for x in c) + " |" for c in cells]
    (OUT / "table_B.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return f"Table B: {len(B)} rows ({len(B) - len(REF_ROWS)} harness parts + {len(REF_ROWS)} reference rows) -> results/table_B.*"
