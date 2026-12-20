"""Extraction, automatic checks of the extraction drafts (no human input; the drafts are not changed).

  python3 -m slr verify [--ai]
  -> slr_data/07_data_extraction/full/checked/comparisons_checked.csv, table_pairs_checked.csv, tables_checked.csv,
     coverage.csv, verification.md

Checks
  1. every table value against the text of its stated page (then +-1 page);
  2. every text comparison gets a status: verified (no flag), approximate (read from a figure), two tables,
     needs check (quote/score not found), unusable (score missing or out of range);
  3. sanity: duplicates, baseline = variant, missing direction, extreme cost ratios, percent outside 0-100;
  4. coverage: studies with nothing extracted, and those the screener rated as having a controlled comparison;
  5. --ai: a second reader (protocol/prompts/verify_extraction.md) rereads the cited pages for the 'needs check' and
     'two tables' comparisons and confirms, corrects or rejects each value.
"""
from __future__ import annotations

import collections
import json
import re

from ..core import FULLTEXT, config, log, read_csv, rel, say, sha256, write_csv
from .data_extraction import PROMPTS, pages

OUT = FULLTEXT.parent / "07_data_extraction" / "full"
CHK = OUT / "checked"


def _num_forms(v: str) -> list[str]:
    """Ways a number can appear in normalised page text (see extract._norm)."""
    v = (v or "").strip().replace(",", "")
    try:
        x = float(v)
    except ValueError:
        return []
    forms = {v.lstrip("+")}
    if x == int(x):
        forms |= {str(int(x)), f"{x:.1f}"}
    forms |= {f"{x:.2f}".rstrip("0").rstrip("."), f"{x:.1f}", f"{x:.2f}"}
    if 0 < abs(x) <= 1:
        forms |= {f"{x * 100:.1f}", f"{x * 100:.0f}"}
    if abs(x) >= 1:
        forms.add(f"{x / 100:.3f}".rstrip("0"))
    return [f for f in forms if f and f not in ("0", "0.0")]


def _pages(p: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", p or "")]


def found(rid: str, value: str, page: str, pg_cache: dict) -> str:
    """'page' if on a stated page, 'near' if on a neighbouring page, '' if not found."""
    pg = pg_cache.setdefault(rid, pages(rid))
    forms = _num_forms(value)
    if not forms or not pg:
        return ""
    stated = _pages(page)
    for scope, pnums in (("page", stated), ("near", sorted({q + d for q in stated for d in (-1, 1)}))):
        text = "".join(pg.get(q, "") for q in pnums)
        if text and any(f in text for f in forms):
            return scope
    return ""


def _f(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def status(c: dict) -> str:
    fl = c.get("flags", "")
    if fl == "hand-extracted":
        return "verified (by hand)"
    if "a score is missing" in fl or "outside the range" in fl:
        return "unusable"
    if c.get("from_figure") == "yes" or "read from a figure" in fl:
        return "approximate (figure)"
    if "different tables" in fl:
        return "two tables"
    if fl:
        return "needs check"
    return "verified (text)"


def sanity(rows: list[dict], kind: str) -> list[dict]:
    """Adds a 'sanity' column."""
    key = lambda r: (r["rid"], r.get("location", ""), r.get("baseline", ""), r.get("variant", ""), r.get("metric", ""),
                     r.get("column", ""), r.get("model", ""), r.get("benchmark", ""))
    seen = collections.Counter(map(key, rows))
    for r in rows:
        s = []
        if seen[key(r)] > 1:
            s.append("duplicate")
        if r.get("baseline", "").strip().lower() == r.get("variant", "").strip().lower():
            s.append("baseline = variant")
        if not r.get("higher_is_better"):
            s.append("direction unknown")
        a, b = _f(r.get("score_baseline", "")), _f(r.get("score_variant", ""))
        unit = r.get("score_unit") or r.get("unit") or ""
        if unit == "percent" and any(v is not None and not 0 <= v <= 100 for v in (a, b)):
            s.append("percent outside 0-100")
        ca, cb = _f(r.get("cost_baseline", "")), _f(r.get("cost_variant", ""))
        if ca and cb and ca > 0 and cb > 0 and not 0.01 <= cb / ca <= 100:
            s.append("cost ratio beyond 100x")
        r["sanity"] = ";".join(s)
    return rows


def ai_check(items: list[dict], pg_cache: dict) -> dict[str, dict]:
    """Second reader for the given comparisons, grouped by study; cached in checked/ai_check.jsonl."""
    import anthropic
    text = (PROMPTS / "verify_extraction.md").read_text(encoding="utf-8")
    h = sha256(text, is_text=True)
    cache_f = CHK / "ai_check.jsonl"
    have = {}
    if cache_f.exists():
        for line in cache_f.read_text().splitlines():
            d = json.loads(line)
            if d.get("prompt_sha256") == h:
                have[d["item_id"]] = d
    by = collections.defaultdict(list)
    for c in items:
        if c["item_id"] not in have:
            by[c["rid"]].append(c)
    client, model = anthropic.Anthropic(), config()["extraction"]["model"]
    full_pages = {}
    from .data_extraction import TEXT
    for rid, cs in by.items():
        f = TEXT / f"{rid}.txt"
        if f.exists():
            parts = re.split(r"=== page (\d+) ===", f.read_text(encoding="utf-8", errors="replace"))
            full_pages[rid] = {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}
        want = sorted({q + d for c in cs for q in _pages(c["page"]) for d in (-1, 0, 1)})
        ptext = "\n".join(f"=== page {q} ===\n{full_pages.get(rid, {}).get(q, '')}" for q in want)[:120000]
        payload = {"items": [{k: c[k] for k in ("item_id", "baseline", "variant", "benchmark", "metric", "model",
                                                  "score_baseline", "score_variant", "location", "page", "quote", "flags")}
                             for c in cs], "pages": ptext}
        try:
            msg = client.messages.create(model=model, max_tokens=8000, system=text,
                                         messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}])
        except anthropic.APIError as e:
            say(f"  {rid}: API error {e}"[:200])
            continue
        log("verify_call", rid=rid, n=len(cs), input=msg.usage.input_tokens, output=msg.usage.output_tokens)
        m = re.search(r"\[.*\]", "".join(getattr(b, "text", "") for b in msg.content), re.S)
        try:
            ans = json.loads(m.group(0)) if m else []
        except json.JSONDecodeError:
            ans = []
        with cache_f.open("a") as fh:
            for a in ans:
                if a.get("item_id") in {c["item_id"] for c in cs}:
                    a["prompt_sha256"] = h
                    fh.write(json.dumps(a, ensure_ascii=False) + "\n")
                    have[a["item_id"]] = a
    return have


def run(ai: bool = False) -> None:
    CHK.mkdir(parents=True, exist_ok=True)
    pg_cache: dict = {}
    comps = read_csv(OUT / "comparisons.csv")
    cells = read_csv(OUT / "tables.csv")
    pairs = read_csv(OUT / "table_pairs.csv")

    # 1. table cells
    for c in cells:
        c["found"] = found(c["rid"], c["value"], c["page"], pg_cache)
    cell_ok = {(c["rid"], c["location"], c["row"], c["column"]): c["found"] for c in cells}
    tbl = collections.defaultdict(lambda: [0, 0])
    for c in cells:
        t = tbl[(c["rid"], c["location"])]
        t[0] += 1
        t[1] += bool(c["found"])
    write_csv(CHK / "tables_checked.csv", cells, list(cells[0]))

    # pairs: both cells found, and the table they come from is mostly found
    for p in pairs:
        a = cell_ok.get((p["rid"], p["location"], p["baseline"], p["column"]), "")
        b = cell_ok.get((p["rid"], p["location"], p["variant"], p["column"]), "")
        n, k = tbl[(p["rid"], p["location"])]
        share = k / n if n else 0
        p["table_found_share"] = f"{share:.2f}"
        p["status"] = ("verified (text)" if a and b else
                       "verified table (cell layout)" if share >= 0.8 else "needs check")
    sanity(pairs, "pairs")
    write_csv(CHK / "table_pairs_checked.csv", pairs, list(pairs[0]))

    # 2-3. comparisons
    for c in comps:
        c["status"] = status(c)
    sanity(comps, "comparisons")

    # 5. second reader
    if ai:
        todo = [c for c in comps if c["status"] in ("needs check", "two tables")]
        say(f"second reader: {len(todo)} comparisons")
        res = ai_check(todo, pg_cache)
        for c in comps:
            a = res.get(c["item_id"])
            if not a:
                continue
            c["ai_verdict"], c["ai_note"] = a.get("verdict", ""), a.get("note", "")
            c["ai_same_setting"] = a.get("same_setting", "")
            if a.get("verdict") == "corrected":
                c["ai_score_baseline"], c["ai_score_variant"] = a.get("score_baseline"), a.get("score_variant")
            if c["status"] == "needs check":
                c["status"] = {"confirmed": "verified (second reader)", "corrected": "corrected (second reader)",
                               "not_found": "unusable"}.get(a.get("verdict"), c["status"])
            elif c["status"] == "two tables":
                c["status"] = {"yes": "verified (second reader, same setting)", "no": "unusable"}.get(
                    a.get("same_setting"), "two tables, setting unclear")
                if a.get("verdict") == "corrected":
                    c["status"] = "corrected (second reader)"
    fields = list(comps[0]) + [k for k in ("ai_verdict", "ai_score_baseline", "ai_score_variant", "ai_same_setting", "ai_note")
                               if k not in comps[0]]
    write_csv(CHK / "comparisons_checked.csv", comps, fields)

    # 4. coverage
    studies = read_csv(OUT / "studies.csv")
    sheet = {r["rid"]: r for r in read_csv(FULLTEXT / "fulltext.csv")}
    nc = collections.Counter(c["rid"] for c in comps)
    npairs = collections.Counter(p["rid"] for p in pairs)
    cov = [{"rid": s["rid"], "title": sheet.get(s["rid"], {}).get("title", s.get("title", "")),
            "comparisons": nc[s["rid"]], "table_pairs": npairs[s["rid"]],
            "screener_controlled_comparison": sheet.get(s["rid"], {}).get("llm_r2", ""),
            "screener_cost": sheet.get(s["rid"], {}).get("llm_r3", "")} for s in studies]
    write_csv(CHK / "coverage.csv", cov, list(cov[0]))

    # report
    cs = collections.Counter(c["status"] for c in comps)
    ps = collections.Counter(p["status"] for p in pairs)
    san_c = collections.Counter(x for c in comps for x in c["sanity"].split(";") if x)
    san_p = collections.Counter(x for p in pairs for x in p["sanity"].split(";") if x)
    empty = [r for r in cov if not r["comparisons"] and not r["table_pairs"]]
    empty_r2 = [r for r in empty if r["screener_controlled_comparison"] == "2"]
    cells_found = sum(bool(c["found"]) for c in cells)
    with_cost_c = sum(bool(c.get("cost_baseline") and c.get("cost_variant")) for c in comps)
    L = ["# Extraction: automatic checks", "",
         f"{len(studies)} studies · {len(comps)} text comparisons · {len(pairs)} table pairs · {len(cells)} table values", "",
         "## 1. Table values found in the text of the stated page", "",
         f"{cells_found:,} of {len(cells):,} ({cells_found / len(cells):.0%}); tables with >= 80% of values found: "
         f"{sum(1 for n, k in tbl.values() if n and k / n >= 0.8)} of {len(tbl)}", "",
         "## 2. Text comparisons by status", "", "| status | n |", "|---|---|"] + \
        [f"| {k} | {v} |" for k, v in cs.most_common()] + \
        ["", f"Comparisons with cost on both sides: {with_cost_c}", "",
         "## Table pairs by status", "", "| status | n |", "|---|---|"] + [f"| {k} | {v} |" for k, v in ps.most_common()] + \
        ["", "## 3. Sanity flags", "", "| flag | comparisons | table pairs |", "|---|---|---|"] + \
        [f"| {k} | {san_c[k]} | {san_p[k]} |" for k in sorted(set(san_c) | set(san_p))] + \
        ["", "## 4. Coverage", "",
         f"Studies with nothing extracted: {len(empty)} (of which the screener rated {len(empty_r2)} as having a controlled comparison)", ""] + \
        [f"- {r['rid']} {r['title'][:100]}" for r in empty] + \
        ["", "Use for synthesis: 'verified …' and 'corrected …' for effect sizes; 'approximate (figure)' and 'two tables, "
             "setting unclear' for direction only; 'unusable' and 'needs check' not used until checked by hand."]
    (CHK / "verification.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    log("extraction_verify", comparisons=dict(cs), pairs=dict(ps), cells_found=cells_found, cells=len(cells), empty=len(empty))
    say("\n".join(L[:40]))
    say(f"-> {rel(CHK)}")
