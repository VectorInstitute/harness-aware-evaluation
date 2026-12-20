"""Shared evidence for every analysis: the rules that turn extracted comparisons into effects and costs, plot
style, and `context()`, which loads the data once and writes the evidence tables every figure and table reads.

Rules:
- Delta uses success-type metrics only (success / pass / solve / resolve / accuracy / completion rate; see
  protocol/topic.yaml), in percentage points (fractions x100); variant minus baseline.
- Harness rows: pairs whose only difference is the harness, same model on both sides. Reference rows: model,
  environment, evaluator changes. Pairs that change several things are not used.
- One classification everywhere: each harness comparison is grouped by its category code (comparison_subtopics.csv,
  mapped to a component by protocol/mechanism_categories.csv), the same coding as RQ1 and Table A. Comparisons coded
  not a harness change (NH) or unclear (OTHER) are left out of every harness row.
- Each study counts once per row: its median Delta in that row. Row summary = median and IQR of the study medians.
- Cost: first available of USD, tokens, time, steps, calls; ratio variant / baseline.
- Only items whose check passed (status 'verified ...' or 'corrected ...') are used; figure readings are left out.
"""
from __future__ import annotations

import hashlib
import re
import statistics as st
from collections import Counter, defaultdict

from functools import lru_cache

from ..core import CONFIG, RESULTS, EXTRACT, SYNTH, read_csv, write_csv

CHK = EXTRACT / "full" / "checked"
CAT = EXTRACT / "full" / "categories"
OUT = RESULTS
from .topic import NOT_SUCC, ORIENT, PART_COL as PART_COL, PARTS, REFS, SUCC   # from protocol/topic.yaml (PART_COL re-exported)


def is_success(metric: str, column: str = "") -> bool:
    t = f"{metric} {column}"
    return bool(SUCC.search(t)) and not NOT_SUCC.search(t)
COSTS = ["usd", "tokens", "time", "steps", "calls"]
OK = ("verified", "corrected")


def _f(x):
    try:
        return float(str(x).replace(",", "").replace("%", ""))
    except (TypeError, ValueError):
        return None


def _points(b, v, unit):
    b, v = _f(b), _f(v)
    if b is None or v is None:
        return None
    if unit == "fraction" or (unit != "percent" and max(b, v) <= 1.0):
        b, v = b * 100, v * 100
    if not (0 <= b <= 100 and 0 <= v <= 100):
        return None
    return v - b


def row_of(factor: str, part: str) -> str | None:
    if factor == "whole harness":
        factor, part = "harness", "Whole harness"
    if factor == "harness":
        return part if part in PARTS else None
    return REFS.get(factor)


def comparison_labels() -> dict[str, str]:
    """comparison key -> category code (slr_data/07_data_extraction/full/categories/comparison_subtopics.csv; NH/OTHER dropped)."""
    f = CAT / "comparison_subtopics.csv"
    return {r["id"]: r["code"] for r in read_csv(f) if r["code"] not in ("", "NH", "OTHER")} if f.exists() else {}


@lru_cache(maxsize=1)
def _code_part() -> tuple[dict, dict]:
    part = {r["code"]: r["part"] for r in read_csv(CONFIG / "mechanism_categories.csv")}
    return comparison_labels(), part


def component_of(ckey: str) -> str | None:
    """Component of a harness comparison from its category code; None if unlabelled, not harness or unclear."""
    lab, part = _code_part()
    c = part.get(lab.get(ckey, ""))
    return c if c in PARTS else None


def ckey_table(p: dict) -> str:
    """One key per compared configuration in a result table (the model name removed, so all models share it)."""
    var = p["variant"].replace(p["model"], "").strip() if p.get("model") else p["variant"].strip()
    return "t" + hashlib.sha1("|".join([p["rid"], p["item_id"], p["mechanism"], var]).encode()).hexdigest()[:12]


def ckey_text(c: dict) -> str:
    return "c" + hashlib.sha1("|".join([c["rid"], c["item_id"]]).encode()).hexdigest()[:12]


def effects() -> tuple[dict, list[dict]]:
    """row -> {rid: [delta, ...]} from verified success-type pairs (tables + text)."""
    by, used = defaultdict(lambda: defaultdict(list)), []
    for p in read_csv(CHK / "table_pairs_checked.csv"):
        if not p["status"].startswith(OK) or p["kind"] != "score" or p["higher_is_better"] == "no":
            continue
        if not is_success(p["metric"], p["column"]) or p["unit"] not in ("percent", "fraction"):
            continue
        r = row_of(p["factor"], p["harness_part"])
        if r in PARTS:
            r = component_of(ckey_table(p))
        if not r or (p["factor"] == "harness" and p["same_model"] != "yes"):
            continue
        d = _points(p["score_baseline"], p["score_variant"], p["unit"])
        if d is not None and r in ORIENT:
            d = abs(d)
        if d is not None:
            by[r][p["rid"]].append(d); used.append({"source": "table", "row": r, "rid": p["rid"], "item_id": p["item_id"], "delta": round(d, 3), "own": p["variant_by_authors"], "ckey": ckey_table(p)})
    for c in read_csv(CHK / "comparisons_checked.csv"):
        if not c["status"].startswith(OK) or c["success_metric"] != "yes" or c["higher_is_better"] == "no" or not is_success(c["metric"], "success"):
            continue
        r = row_of(c["factor"], c["harness_part"])
        if r in PARTS:
            r = component_of(ckey_text(c))
        if not r:
            continue
        b = c["ai_score_baseline"] or c["score_baseline"]; v = c["ai_score_variant"] or c["score_variant"]
        d = _points(b, v, c["score_unit"])
        if d is not None and r in ORIENT:
            d = abs(d)
        if d is not None:
            by[r][c["rid"]].append(d); used.append({"source": "text", "row": r, "rid": c["rid"], "item_id": c["item_id"], "delta": round(d, 3), "own": c["variant_by_authors"], "ckey": ckey_text(c)})
    return by, used


def cost_points() -> list[dict]:
    groups = defaultdict(lambda: {"succ": [], "cost": {}})
    for p in read_csv(CHK / "table_pairs_checked.csv"):
        if not p["status"].startswith(OK) or p["factor"] != "harness" or p["same_model"] != "yes" or p["pairing"] != "row":
            continue
        g = groups[(p["item_id"], p["variant"], p["model"], p["baseline"])]
        g["rid"], g["ckey"] = p["rid"], ckey_table(p); g["part"] = component_of(g["ckey"])
        if p["kind"] == "score" and p["higher_is_better"] != "no" and is_success(p["metric"], p["column"]) and p["unit"] in ("percent", "fraction"):
            d = _points(p["score_baseline"], p["score_variant"], p["unit"])
            if d is not None:
                g["succ"].append(d)
        elif p["kind"] == "cost" and p["unit"] in COSTS:
            b, v = _f(p["score_baseline"]), _f(p["score_variant"])
            if b and v and b > 0 and v > 0:
                g["cost"].setdefault(p["unit"], v / b)
    out = []
    for k, g in groups.items():
        unit = next((u for u in COSTS if u in g["cost"]), None)
        if g["succ"] and unit and g.get("part") in PARTS:
            out.append({"rid": g["rid"], "part": g["part"], "item_id": k[0], "variant": k[1], "delta": round(st.median(g["succ"]), 3),
                        "cost_ratio": round(g["cost"][unit], 4), "cost_unit": unit, "ckey": g["ckey"]})
    for c in read_csv(CHK / "comparisons_checked.csv"):
        part = component_of(ckey_text(c))
        if c["status"].startswith(OK) and c["factor"] == "harness" and c["success_metric"] == "yes" and part and is_success(c["metric"], "success"):
            b, v = _f(c["cost_baseline"]), _f(c["cost_variant"])
            d = _points(c["ai_score_baseline"] or c["score_baseline"], c["ai_score_variant"] or c["score_variant"], c["score_unit"])
            if d is not None and b and v and b > 0 and v > 0:
                out.append({"rid": c["rid"], "part": part, "item_id": c["item_id"], "variant": c["variant"], "delta": round(d, 3),
                            "cost_ratio": round(v / b, 4), "cost_unit": c["cost_unit"], "ckey": ckey_text(c)})
    return out


def study_types() -> dict[str, str]:
    """One display type per study from the screener's multi-label study_type: benchmark > harness method > empirical comparison."""
    out = {}
    for r in read_csv(SYNTH / "rq1_studies.csv"):
        t = r["study_type"]
        out[r["rid"]] = "Benchmark" if "benchmark" in t else "Harness method" if "harness component" in t else "Empirical comparison"
    return out


def style():
    """Publication style: Helvetica/Arial (Liberation Sans elsewhere), 7-9 pt at print size, thin axes, editable PDF text."""
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "Liberation Sans", "DejaVu Sans"],
        "font.size": 7.5, "axes.titlesize": 8.5, "axes.labelsize": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7,
        "legend.fontsize": 7, "axes.linewidth": .6, "xtick.major.width": .6, "ytick.major.width": .6, "xtick.major.size": 2.5,
        "ytick.major.size": 2.5, "axes.edgecolor": "#555555", "xtick.color": "#555555", "ytick.color": "#222222",
        "axes.labelcolor": "#222222", "text.color": "#222222", "axes.spines.top": False, "axes.spines.right": False,
        "axes.titlelocation": "left", "axes.titleweight": "normal", "axes.titlepad": 6, "legend.frameon": False,
        "pdf.fonttype": 42, "ps.fonttype": 42, "savefig.dpi": 300, "figure.dpi": 150, "savefig.bbox": "tight", "savefig.pad_inches": .03})


INK, MID, LIGHT = "#222222", "#6b6b6b", "#e9e9e9"


def letter(ax, l, title=""):
    ax.set_title(title, loc="left", fontsize=8.5, pad=6)
    ax.text(-0.02, 1.0, l, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="right")


def _lum(rgba):
    r, g, b = rgba[:3]
    return .2126 * r + .7152 * g + .0722 * b



# ------------------------------------------------------------------ harness vs model, reporting, self vs independent
def cell_component():
    """Component of a result-table cell's configuration: its comparison key, else the single category of the other
    labelled configurations with the same study, table and mechanism; None if none, several or not harness."""
    lab, part = _code_part()
    bymech = defaultdict(set)
    for p in read_csv(CHK / "table_pairs_checked.csv"):
        k = ckey_table(p)
        if k in lab:
            bymech[(p["rid"], p["item_id"], p["mechanism"])].add(lab[k])

    def comp(c: dict) -> str | None:
        k = ckey_table({"rid": c["rid"], "item_id": c["item_id"], "mechanism": c["mechanism"], "variant": c["row"], "model": c["model"]})
        code = lab.get(k)
        if code is None:
            s = bymech.get((c["rid"], c["item_id"], c["mechanism"]), set())
            code = next(iter(s)) if len(s) == 1 else None
        x = part.get(code or "")
        return x if x in PARTS else None
    return comp


def model_by_part() -> list[dict]:
    """Per study and harness part, from result tables with >= 2 models: does changing that part change which model scores
    best (winner_changes), and does the change gain more for the weakest than for the strongest model (weak_minus_strong,
    points; weakest/strongest by baseline score). One comparison = one result column x one harness configuration vs the
    table's baseline configuration, with the same models in both."""
    cells = [c for c in read_csv(CHK / "tables_checked.csv") if c["kind"] == "score" and c["unit"] in ("percent", "fraction")
             and c["higher_is_better"] != "no" and is_success(c["metric"], c["column"]) and c["model"]]
    def cfg(c):
        x = re.sub(re.escape(c["model"]), "", c["row"], flags=re.I).strip(" -–|:+,")
        x = re.sub(r"\(\s*\)|\($|^\)", "", x).strip()
        return x or "default"
    by = defaultdict(dict); part, role = {}, defaultdict(Counter); comp = cell_component()
    for c in cells:
        v = _f(c["value"])
        if v is None:
            continue
        v = v * 100 if c["unit"] == "fraction" else v
        if not 0 <= v <= 100:
            continue
        g, h = (c["rid"], c["item_id"], c["column"]), cfg(c)
        by[g][(c["model"], h)] = v; role[(g[:2], h)][c["role"]] += 1
        pt = comp(c) if c["role"] != "baseline" else None
        if pt:
            part[(g[:2], h)] = pt
    per = defaultdict(lambda: {"win": [], "diff": []})
    for g, d in by.items():
        H = {h for _, h in d}
        base = [h for h in H if role[(g[:2], h)].most_common(1)[0][0] == "baseline"]
        if len(base) != 1:
            continue
        b = base[0]
        for h in H - {b}:
            pt = part.get((g[:2], h))
            ms = [m for m, hh in d if hh == h and (m, b) in d]
            if not pt or len(ms) < 2:
                continue
            sb = {m: d[(m, b)] for m in ms}; sv = {m: d[(m, h)] for m in ms}
            wb, wv = max(sb.values()), max(sv.values())
            if list(sb.values()).count(wb) == 1 and list(sv.values()).count(wv) == 1:
                per[(g[0], pt)]["win"].append(max(sb, key=sb.get) != max(sv, key=sv.get))
            lo, hi = min(sb, key=sb.get), max(sb, key=sb.get)
            if sb[lo] < sb[hi]:
                per[(g[0], pt)]["diff"].append((sv[lo] - sb[lo]) - (sv[hi] - sb[hi]))
    return [{"rid": r, "part": pt, "comparisons": len(v["win"]), "winner_changes": any(v["win"]) if v["win"] else "",
             "weak_minus_strong": round(st.median(v["diff"]), 2) if v["diff"] else ""} for (r, pt), v in sorted(per.items())]


def crossed_grids() -> list[dict]:
    """Result columns that cross >= 2 models with >= 2 harness configurations (complete sub-grid), success-type, in points."""
    cells = [c for c in read_csv(CHK / "tables_checked.csv") if c["kind"] == "score" and c["unit"] in ("percent", "fraction")
             and c["higher_is_better"] != "no" and is_success(c["metric"], c["column"]) and c["model"]]
    def cfg(c):
        x = re.sub(re.escape(c["model"]), "", c["row"], flags=re.I).strip(" -–|:+,")
        x = re.sub(r"\(\s*\)|\($|^\)", "", x).strip()
        return x or "default"
    by = defaultdict(dict); comp = cell_component()
    for c in cells:
        v = _f(c["value"])
        if v is None or (c["role"] != "baseline" and comp(c) is None):   # harness axis: baseline + category-coded harness changes
            continue
        v = v * 100 if c["unit"] == "fraction" else v
        if 0 <= v <= 100:
            by[(c["rid"], c["item_id"], c["column"])][(c["model"], cfg(c))] = v
    out = []
    for (rid, item, col), d in by.items():
        M = sorted({m for m, _ in d}); H = sorted({h for _, h in d})
        while True:                                                  # largest complete sub-grid, greedy
            miss_m = {m: sum((m, h) not in d for h in H) for m in M}; miss_h = {h: sum((m, h) not in d for m in M) for h in H}
            if not any(miss_m.values()) or len(M) < 2 or len(H) < 2:
                break
            wm, wh = max(miss_m, key=miss_m.get), max(miss_h, key=miss_h.get)
            if miss_m[wm] / max(len(H), 1) >= miss_h[wh] / max(len(M), 1):
                M.remove(wm)
            else:
                H.remove(wh)
        if len(M) >= 2 and len(H) >= 2:
            out.append({"rid": rid, "item_id": item, "column": col, "models": M, "configs": H, "g": [[d[(m, h)] for h in H] for m in M]})
    return out


def grid_stats(g: list[list[float]]) -> dict:
    import numpy as np
    a = np.array(g); m, h = a.shape; grand = a.mean()
    ss_m = h * ((a.mean(1) - grand) ** 2).sum(); ss_h = m * ((a.mean(0) - grand) ** 2).sum(); ss_t = ((a - grand) ** 2).sum()
    ss_i = max(ss_t - ss_m - ss_h, 0)
    best = [int(np.argmax(a[:, j])) for j in range(h) if (a[:, j] == a[:, j].max()).sum() == 1]
    pairs = flips = 0
    for i in range(m):
        for k in range(i + 1, m):
            s = np.sign(a[i] - a[k]); s = s[s != 0]
            if len(s):
                pairs += 1; flips += int((s > 0).any() and (s < 0).any())
    return {"model_spread": float(np.mean(a.max(0) - a.min(0))), "harness_spread": float(np.mean(a.max(1) - a.min(1))),
            "share_model": ss_m / ss_t if ss_t else 0, "share_harness": ss_h / ss_t if ss_t else 0, "share_inter": ss_i / ss_t if ss_t else 0,
            "top_changes": len(set(best)) > 1, "pairs": pairs, "flips": flips}


def reporting(studies: list[dict]) -> list[dict]:
    """Per study: does the extracted evidence report cost, spread, runs, tasks?"""
    rep = {r["rid"]: {"money": False, "effort": False, "spread": False, "runs": False, "tasks": False, "evidence": False} for r in studies}
    for c in read_csv(EXTRACT / "full" / "comparisons.csv"):
        x = rep.get(c["rid"])
        if not x or c["baseline"] == "----":
            continue
        x["evidence"] = True
        cu = (c["costs_all"] + " " + c["cost_unit"]).lower()
        x["money"] |= bool(re.search(r"usd|\$|cost|token|price|dollar", cu)); x["effort"] |= bool(re.search(r"time|second|minute|hour|latenc|step|turn|call|iteration", cu))
        x["spread"] |= bool(c["spread"]); x["runs"] |= bool(c["n_runs"]) and c["n_runs"] not in ("1", "1.0"); x["tasks"] |= bool(c["n_tasks"])
        x["runs"] |= bool(c["spread"])
    for c in read_csv(EXTRACT / "full" / "tables.csv"):
        x = rep.get(c["rid"])
        if not x:
            continue
        x["evidence"] = True
        if c["kind"] == "cost" and c["value"]:
            x["money"] |= c["unit"] in ("usd", "tokens"); x["effort"] |= c["unit"] in ("time", "seconds", "steps", "calls")
        x["spread"] |= bool(c["spread"])
        cap = c["caption"] + " " + c["column"]
        x["runs"] |= bool(c["spread"]) or (bool(re.search(r"\b(\d+|three|five|multiple|several)\s+(independent\s+)?(runs|seeds|trials)\b|across\s+(runs|seeds)|over\s+\d+\s+(runs|seeds)", cap, re.I))
                                           and not re.search(r"single\s+run|one\s+run|\b1\s+run", cap, re.I))
    return [dict(rid=r["rid"], year=r["year"], **rep[r["rid"]]) for r in studies]


def context():
    """Load the included studies and the checked extraction once, write the evidence tables (rq2_*, rq3_cost_*),
    and return everything the analyses draw from."""
    import types as _types

    import matplotlib
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib import patheffects as pe
    style()
    OUT.mkdir(parents=True, exist_ok=True)
    halo = [pe.withStroke(linewidth=2.2, foreground="white")]
    studies = read_csv(SYNTH / "rq1_studies.csv")
    dom_of = {r["rid"]: r["domain"] for r in studies}
    DOM = [d for d, _ in sorted(((d, sum(1 for r in studies if r["domain"] == d)) for d in {r["domain"] for r in studies}), key=lambda x: (-x[1], x[0]))]   # ties alphabetical (stable across runs)
    types = study_types()
    TYPES = {"Empirical comparison": "#2E3D4F", "Harness method": "#7A8CA0", "Benchmark": "#C8D2DC"}   # slate: not a harness-part colour
    short = {"General & multi-domain": "General &\nmulti-domain", "Software engineering": "Software\nengineering",
             "Science, health & finance": "Science, health\n& finance", "Embodied, games & 3D": "Embodied,\ngames & 3D",
             "Security & safety": "Security\n& safety", "Tools, APIs & MCP": "Tools, APIs\n& MCP",
             "Dialogue & assistants": "Dialogue &\nassistants", "Web, GUI & mobile": "Web, GUI\n& mobile"}   # full names, wrapped (match Fig. A)

    # ------------------------------------------------ data
    inc, var = defaultdict(set), defaultdict(set)              # parts from the subtopic coding (rq1_studies.csv)
    for r in studies:
        for p in filter(None, r["varied"].split(";")):
            inc[p].add(r["rid"]); var[p].add(r["rid"])
        for p in filter(None, r["described"].split(";")):
            inc[p].add(r["rid"])
    N = np.array([[sum(1 for r in inc[p] if dom_of.get(r) == d) for d in DOM] for p in PARTS])
    V = np.array([[(sum(1 for r in var[p] if dom_of.get(r) == d) / n) if n else 0 for d, n in zip(DOM, N[i])] for i, p in enumerate(PARTS)])
    by, used = effects()
    rows = []
    for r in PARTS + list(REFS.values()):
        meds = [st.median(v) for v in by.get(r, {}).values()]
        if meds:
            q = np.percentile(meds, [25, 75])
            rows.append({"row": r, "studies": len(meds), "pairs": sum(len(v) for v in by[r].values()), "median": round(st.median(meds), 2),
                         "q1": round(q[0], 2), "q3": round(q[1], 2), "improving_pct": round(100 * sum(m > 0 for m in meds) / len(meds), 1), "meds": meds})
    write_csv(OUT / "rq2_effects_by_row.csv", [{k: v for k, v in r.items() if k != "meds"} for r in rows],
              ["row", "studies", "pairs", "median", "q1", "q3", "improving_pct"])
    write_csv(OUT / "rq2_deltas_used.csv", used, ["source", "row", "rid", "item_id", "delta", "own", "ckey"])
    pts = cost_points()
    write_csv(OUT / "rq3_cost_points.csv", pts, ["rid", "part", "item_id", "variant", "delta", "cost_ratio", "cost_unit", "ckey"])
    xs = np.array([p["cost_ratio"] for p in pts]); ys = np.array([p["delta"] for p in pts])
    quad = {"better & cheaper": ((xs <= 1) & (ys > 0)).mean(), "better, costlier": ((xs > 1) & (ys > 0)).mean(),
            "not better": (ys <= 0).mean()}
    agg = []
    for part in PARTS:
        per = defaultdict(lambda: ([], []))
        for p in pts:
            if p["part"] == part:
                per[p["rid"]][0].append(p["cost_ratio"]); per[p["rid"]][1].append(p["delta"])
        if per:
            cr = [st.median(v[0]) for v in per.values()]; dl = [st.median(v[1]) for v in per.values()]
            agg.append({"part": part, "studies": len(per), "comparisons": sum(len(v[0]) for v in per.values()), "cost": st.median(cr),
                        "c1": float(np.percentile(cr, 25)), "c3": float(np.percentile(cr, 75)), "delta": st.median(dl),
                        "d1": float(np.percentile(dl, 25)), "d3": float(np.percentile(dl, 75))})
    write_csv(OUT / "rq3_cost_by_part.csv", [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in a.items()} for a in agg],
              ["part", "studies", "comparisons", "cost", "c1", "c3", "delta", "d1", "d3"])
    write_csv(OUT / "rq2_model_by_part.csv", model_by_part(), ["rid", "part", "comparisons", "winner_changes", "weak_minus_strong"])
    # ---- authors' own method vs other variants (Table B column; no figure)
    H = []
    for part in PARTS:
        own, oth = defaultdict(list), defaultdict(list)
        for u in used:
            if u["row"] == part:
                (own if u["own"] == "yes" else oth)[u["rid"]].append(u["delta"])
        if len(own) >= 3 and len(oth) >= 3:
            H.append({"part": part, "own": st.median(st.median(v) for v in own.values()), "n_own": len(own),
                      "other": st.median(st.median(v) for v in oth.values()), "n_other": len(oth)})
    write_csv(OUT / "rq2_own_vs_other.csv", [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in h.items()} for h in H],
              ["part", "own", "n_own", "other", "n_other"])
    # Fig. H removed (authors' own method always wins, uninformative); numbers kept for Table B only
    own_line = ("Own vs other, Table B (median of study medians, own / other): "
                + "; ".join(f"{h['part']} {h['own']:+.1f} / {h['other']:+.1f} (n {h['n_own']}/{h['n_other']})" for h in H))
    return _types.SimpleNamespace(
        plt=plt, np=np, matplotlib=matplotlib, halo=halo, studies=studies, dom_of=dom_of, DOM=DOM, types=types, TYPES=TYPES,
        short=short, N=N, V=V, by=by, used=used, rows=rows, pts=pts, quad=quad, agg=agg, own_line=own_line,
        n=len(studies), npts=len(pts), nst=len({p["rid"] for p in pts}), bc=f"{quad['better & cheaper']:.1%}",
        bx=f"{quad['better, costlier']:.1%}", nb=f"{quad['not better']:.1%}")


def save(fig, name: str) -> None:
    """PNG + PDF into results/."""
    import matplotlib.pyplot as plt
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight"); fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight"); plt.close(fig)
