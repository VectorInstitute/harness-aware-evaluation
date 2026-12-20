"""Extraction: data extraction for the 231 included studies. The AI drafts from the PDF; a human verifies.

  python -m slr extraction pilot [--n 15]   draft N random included studies -> slr_data/07_data_extraction/pilot/
  python -m slr extraction all              draft every included study      -> slr_data/07_data_extraction/full/
  python -m slr extraction review [--set pilot|full]   rebuild the verification page <set>/review/index.html

Each study is sent as a PDF (every page as text plus page image, so tables and plots are readable) with
prompts/extract.md. Every number carries a page and a verbatim quote; quotes and numbers are checked against the
paper's own text (text/full/<rid>.txt) and anything that does not check out is flagged for the reviewer.
Re-running skips studies already drafted (delete <set>/raw/<rid>.json to redo one).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import re
import shutil
from concurrent.futures import ThreadPoolExecutor

from ..core import DECISIONS, EXTRACT, FULLTEXT, PROMPTS, SYNTH, Stop, config, log, read_csv, rel, say, write_csv

PDFS, TEXT = FULLTEXT / "pdfs", FULLTEXT / "text" / "full"
PARTS = ["Context & memory", "Tool interfaces", "Planning & execution", "Coordination", "Verification & recovery",
         "Guardrails & permissions", "Prompts & instructions", "Whole harness"]
FACTORS = {"harness", "model", "environment", "evaluator"}
MAX_PAGES = 100                       # API limit per PDF below a 1M-token context window

STUDY = ["rid", "title", "year", "pages", "pages_sent", "models", "benchmarks", "n_mechanisms", "n_comparisons",
         "n_grids", "n_tables", "n_table_pairs", "notes", "model", "prompt_sha256", "input_tokens", "output_tokens", "problem"]
MECH = ["item_id", "rid", "harness_part", "mechanism", "role", "page", "quote", "flags"]
COMP = ["item_id", "rid", "factor", "harness_part", "mechanism", "baseline", "variant", "variant_by_authors",
        "benchmark", "metric", "success_metric", "higher_is_better", "model", "score_baseline", "score_variant",
        "score_unit", "n_tasks", "n_runs", "spread", "cost_baseline", "cost_variant", "cost_unit", "costs_all", "other_outcomes", "from_figure",
        "location", "page", "quote", "flags"]
GRID = ["item_id", "rid", "grid", "benchmark", "metric", "location", "page", "model", "config", "score"]
TABLE = ["item_id", "rid", "location", "page", "caption", "row", "model", "role", "authors_method", "differs_by", "harness_part",
         "mechanism", "column", "benchmark", "metric", "kind", "unit", "higher_is_better", "baseline_column", "value", "spread"]
PAIR = ["item_id", "rid", "location", "page", "pairing", "factor", "harness_part", "mechanism", "baseline", "variant", "variant_by_authors", "model",
        "same_model", "column", "benchmark", "metric", "kind", "unit", "higher_is_better", "score_baseline", "score_variant",
        "spread_baseline", "spread_variant"]


def settings() -> dict:
    cfg = config().get("extraction", {})
    return {"model": cfg.get("model", "claude-sonnet-5-5"), "pilot_n": cfg.get("pilot_n", 15),
            "workers": cfg.get("workers", 3), "max_tokens": cfg.get("max_tokens", 32000)}


def prompt() -> tuple[str, str]:
    text = (PROMPTS / "extract.md").read_text(encoding="utf-8")
    return text, hashlib.sha256(text.encode()).hexdigest()


def included() -> list[dict]:
    keep = {d["rid"] for d in read_csv(DECISIONS / "fulltext_review" / "final_decisions.csv")
            if d["final"].strip().lower() == "include"}
    return [r for r in read_csv(FULLTEXT / "included.csv") if r["rid"] in keep]


def pilot_sample(n: int, rnd: int = 1) -> list[dict]:
    """Seeded random sample; about two thirds from studies the screener marked as controlled comparisons.
    Round r > 1 leaves out every study drafted in earlier rounds."""
    seen = set()
    for f in EXTRACT.glob("pilot*/sample.csv"):
        seen |= {r["rid"] for r in read_csv(f)}
    inc = [r for r in included() if r["rid"] not in seen]
    kind = {r["rid"]: r["study_type"] for r in read_csv(SYNTH / "rq1_studies.csv")} if (SYNTH / "rq1_studies.csv").exists() else {}
    comp = [r for r in inc if "controlled comparison" in kind.get(r["rid"], "")]
    other = [r for r in inc if r not in comp]
    rng = random.Random(config()["seed"] + rnd - 1)
    k = min(len(comp), round(n * 2 / 3))
    return rng.sample(comp, k) + rng.sample(other, min(len(other), n - k))


def set_dir(which: str, rnd: int = 1):
    return EXTRACT / ("full" if which == "all" else "pilot" if rnd <= 1 else f"pilot{rnd}")


# ------------------------------------------------------------------ PDF in, JSON out
REF_HEAD = re.compile(r"^\s*(\d+\.?\s*)?(references|bibliography)\s*$", re.I | re.M)
YEARS = re.compile(r"\b(?:19|20)\d\d[a-z]?\b")


def raw_pages(rid: str) -> dict[int, str]:
    f = TEXT / f"{rid}.txt"
    if not f.exists():
        return {}
    parts = re.split(r"=== page (\d+) ===", f.read_text(encoding="utf-8", errors="replace"))
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def reference_pages(rid: str) -> list[int]:
    """Pages that hold only the reference list: the pages right after the 'References' heading page, while each still
    looks like references (>= 8 years on the page). The heading page itself and everything from the first page that
    does not look like references (appendix) are kept."""
    pg = raw_pages(rid)
    heads = [n for n in sorted(pg) if n > 3 and REF_HEAD.search(pg[n])]
    if not heads:
        return []
    drop, n = [], heads[0] + 1
    while n in pg and len(YEARS.findall(pg[n])) >= 8:
        drop.append(n); n += 1
    return drop


SHRINK_MB = 20                        # base64 size above which embedded images are downsampled (text layer kept)


def pdf_b64(rid: str) -> tuple[str, int, list[int]]:
    """Base64 PDF without its reference-list pages, cut to MAX_PAGES; large PDFs get their images downsampled so one
    request stays under the API's size limit. Returns data, total pages, kept original pages."""
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    doc = pymupdf.open(PDFS / f"{rid}.pdf")
    total = doc.page_count
    drop = set(reference_pages(rid))
    kept = [i + 1 for i in range(total) if i + 1 not in drop][:MAX_PAGES]
    data = (PDFS / f"{rid}.pdf").read_bytes()
    if len(kept) < total:
        doc.select([k - 1 for k in kept])
        data = doc.tobytes(garbage=3, deflate=True)
    if len(data) * 4 / 3 > SHRINK_MB * 1e6:
        doc.rewrite_images(dpi_threshold=160, dpi_target=130, quality=75)
        data = doc.tobytes(garbage=3, deflate=True)
    return base64.standard_b64encode(data).decode(), total, kept


def request(rid: str, system, model: str, max_tokens: int) -> tuple[dict, int, list[int]]:
    b64, total, kept = pdf_b64(rid)
    note = ("Extract the data from this paper. Return the JSON object only."
            + ("" if len(kept) == total else " (Reference-list pages were removed from this copy; give page numbers as the page position in this copy.)"))
    params = {"model": model, "max_tokens": max_tokens, "system": system,
              "messages": [{"role": "user", "content": [
                  {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}},
                  {"type": "text", "text": note}]}]}
    return params, total, kept


def record(rid: str, msg, total: int, kept: list[int]) -> dict:
    out = "".join(getattr(b, "text", "") for b in msg.content)
    if msg.stop_reason == "refusal":
        data, problem = {}, "the model declined this paper (safety filter on security content): extract by hand"
    else:
        try:
            data, problem = parse(out), ""
        except (ValueError, json.JSONDecodeError) as e:
            data, problem = {}, f"bad JSON: {e}"[:200]
        if msg.stop_reason == "max_tokens":
            problem = (problem + " | answer cut off at max_tokens").strip(" |")
    return {"rid": rid, "model": msg.model, "stop": msg.stop_reason, "input_tokens": msg.usage.input_tokens,
            "output_tokens": msg.usage.output_tokens, "pages": total, "pages_sent": len(kept), "kept_pages": kept,
            "answer": out, "data": data, "problem": problem}


def parse(text: str) -> dict:
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        raise ValueError("no JSON object in the answer")
    return json.loads(text[a:b + 1])


def draft(client, rid: str, raw_dir, system, model: str, max_tokens: int) -> str:
    """One study through the normal API (pilot); saves raw/<rid>.json. Returns '' or a problem."""
    import anthropic
    params, total, kept = request(rid, system, model, max_tokens)
    problem = "no attempt"
    for _ in range(3):
        try:
            with client.messages.stream(**params) as stream:
                msg = stream.get_final_message()
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            problem = f"API error: {getattr(e, 'status_code', '')} {e}"[:300]
            continue
        rec = record(rid, msg, total, kept); problem = rec["problem"]
        (raw_dir / f"{rid}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        log("extraction_call", rid=rid, model=msg.model, input=msg.usage.input_tokens, output=msg.usage.output_tokens, problem=problem)
        if not problem or msg.stop_reason in ("refusal", "max_tokens"):     # a retry would give the same answer
            break
    return problem


BATCH_MB = 24                         # one upload per batch; the endpoint refuses large uploads (413), so many small batches


def batch_results(client, bid: str):
    """Results of an ended batch, fetched through the client's own base URL and credentials. (The SDK follows the
    batch's results_url, which can point past an API gateway and then fails with 401 Invalid bearer token.)"""
    import types
    import requests
    from anthropic.types import Message
    url = str(client.base_url).rstrip("/") + f"/v1/messages/batches/{bid}/results"
    with requests.get(url, headers=dict(client.default_headers), timeout=600, allow_redirects=False, stream=True) as r:
        if r.status_code != 200:
            raise Stop(f"could not download results of batch {bid}: HTTP {r.status_code} {r.content[:300]!r}")
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.strip():
                continue
            d = json.loads(line); res = d.get("result") or {}
            msg = Message.model_validate(res["message"]) if res.get("type") == "succeeded" else None
            yield types.SimpleNamespace(custom_id=d["custom_id"], result=types.SimpleNamespace(type=res.get("type"), message=msg))


def run_batch(client, rids: list[str], out, system, model: str, max_tokens: int) -> None:
    """Full run through the Message Batches API (half price). Batch ids are kept in <out>/batches.json, so the command
    can be stopped and re-run: it resumes waiting, saves finished results, and resubmits only what failed."""
    import time
    raw, state_f = out / "raw", out / "batches.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else []
    pending = {r for b in state if not b.get("collected") for r in b["rids"]}
    todo = [r for r in rids if r not in pending]
    meta, chunk, size = {}, [], 0
    def submit(chunk):
        b = client.messages.batches.create(requests=[{"custom_id": r, "params": p} for r, p in chunk])
        state.append({"id": b.id, "rids": [r for r, _ in chunk], "meta": {r: meta[r] for r, _ in chunk}})
        state_f.write_text(json.dumps(state, indent=1)); log("extraction_batch", id=b.id, n=len(chunk))
        say(f"  submitted batch {b.id} ({len(chunk)} studies)")
    for rid in todo:
        params, total, kept = request(rid, system, model, max_tokens)
        meta[rid] = [total, kept]
        mb = len(params["messages"][0]["content"][0]["source"]["data"]) / 1e6
        if chunk and size + mb > BATCH_MB:
            submit(chunk); chunk, size = [], 0
        chunk.append((rid, params)); size += mb
    if chunk:
        submit(chunk)
    while any(not b.get("collected") for b in state):
        for b in state:
            if b.get("collected"):
                continue
            info = client.messages.batches.retrieve(b["id"])
            if info.processing_status != "ended":
                c = info.request_counts
                say(f"  batch {b['id']}: {c.succeeded + c.errored} of {len(b['rids'])} done, waiting...")
                continue
            for res in batch_results(client, b["id"]):
                rid = res.custom_id
                if res.result.type == "succeeded":
                    total, kept = b["meta"][rid]
                    rec = record(rid, res.result.message, total, kept)
                    (raw / f"{rid}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
                    log("extraction_call", rid=rid, batch=b["id"], input=rec["input_tokens"], output=rec["output_tokens"], problem=rec["problem"])
                else:
                    say(f"  {rid}: {res.result.type}; it will be resubmitted on the next run")
            b["collected"] = True; state_f.write_text(json.dumps(state, indent=1))
        if any(not b.get("collected") for b in state):
            time.sleep(60)


def run(which: str, n: int = 0, rnd: int = 1) -> None:
    import anthropic
    s = settings()
    out = set_dir(which, rnd)
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    if which == "pilot":
        sample_file = out / "sample.csv"
        if sample_file.exists():
            rows = read_csv(sample_file)
        else:
            rows = pilot_sample(n or s["pilot_n"], rnd)
            write_csv(sample_file, [{"rid": r["rid"], "title": r["title"]} for r in rows], ["rid", "title"])
    else:
        rows = included()
    todo = [r["rid"] for r in rows if not (raw / f"{r['rid']}.json").exists() and (PDFS / f"{r['rid']}.pdf").exists()]
    missing = [r["rid"] for r in rows if not (PDFS / f"{r['rid']}.pdf").exists()]
    if missing:
        say(f"WARNING no PDF for {len(missing)} studies: {', '.join(missing[:10])}")
    text, sha = prompt()
    system = [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]
    client = anthropic.Anthropic()
    say(f"{len(rows)} studies, {len(todo)} to draft with {s['model']} (prompt {sha[:12]}) -> {rel(out)}")
    if which == "pilot":
        with ThreadPoolExecutor(max_workers=s["workers"]) as pool:
            for rid, problem in zip(todo, pool.map(lambda r: draft(client, r, raw, system, s["model"], s["max_tokens"]), todo)):
                say(f"  {rid}: {'ok' if not problem else 'FAILED ' + problem}")
    else:
        say("Batch API (half price). Safe to stop with Ctrl-C and re-run the same command to resume.")
        run_batch(client, todo, out, system, s["model"], s["max_tokens"])
    build(out, [r["rid"] for r in rows], sha)


# ------------------------------------------------------------------ checks
def _norm(s: str) -> str:
    s = (s or "").lower().replace("ﬁ", "fi").replace("ﬂ", "fl").replace("−", "-").replace("–", "-")
    s = re.sub(r"-\s*\n\s*", "", s)
    return re.sub(r"[^a-z0-9.%]+", "", s)


def pages(rid: str) -> dict[int, str]:
    f = TEXT / f"{rid}.txt"
    if not f.exists():
        return {}
    parts = re.split(r"=== page (\d+) ===", f.read_text(encoding="utf-8", errors="replace"))
    return {int(parts[i]): _norm(parts[i + 1]) for i in range(1, len(parts) - 1, 2)}


def quote_flags(quote: str, page, pg: dict[int, str]) -> list[str]:
    if not pg:
        return ["no text file to check the quote"]
    q = _norm(quote)
    if len(q) < 12:
        return ["quote too short to check"]
    probe = [q] if len(q) <= 60 else [q[:40], q[-40:]]
    hits = {p for p, t in pg.items() if all(x in t for x in probe)}
    if not hits:
        return ["quote not found in the paper text (tables may be laid out differently: check)"]
    try:
        return [] if int(page) in hits else [f"quote is on page {min(hits)}, not page {page}"]
    except (TypeError, ValueError):
        return ["no page given"]


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def number_in(x, quote: str) -> bool:
    v = _num(x)
    if v is None:
        return False
    return any(abs(float(m) - v) < 1e-9 for m in re.findall(r"\d+(?:\.\d+)?", (quote or "").replace(",", "")))


COST_ORDER = ["usd", "tokens", "time", "seconds", "steps", "calls", "other"]


def normalise_costs(c: dict) -> None:
    """Old answers have one cost (cost_baseline/cost_variant/cost_unit); new ones a list. Keep the list, and put the
    preferred one (USD, then tokens, time, steps, calls) in the single cost columns used for the cost ratio."""
    costs = [x for x in (c.get("costs") or []) if isinstance(x, dict)]
    if not costs and (c.get("cost_baseline") is not None or c.get("cost_variant") is not None):
        costs = [{"unit": c.get("cost_unit") or "other", "what": "", "baseline": c.get("cost_baseline"), "variant": c.get("cost_variant")}]
    c["costs"] = costs
    both = [x for x in costs if _num(x.get("baseline")) is not None and _num(x.get("variant")) is not None]
    best = min(both, key=lambda x: COST_ORDER.index(x.get("unit")) if x.get("unit") in COST_ORDER else 99) if both else None
    c["cost_baseline"], c["cost_variant"], c["cost_unit"] = (best["baseline"], best["variant"], best.get("unit")) if best else (None, None, "")
    c["costs_all"] = "; ".join(f"{x.get('what') or x.get('unit')}: {x.get('baseline')} -> {x.get('variant')}" for x in costs)
    c["other_outcomes"] = "; ".join(f"{o.get('metric')} [{o.get('kind')}{', lower is better' if o.get('higher_is_better') is False else ''}]: "
                                    f"{o.get('baseline')} -> {o.get('variant')}" for o in (c.get("other_outcomes") or []) if isinstance(o, dict)) \
        if isinstance(c.get("other_outcomes"), list) else (c.get("other_outcomes") or "")


def comparison_flags(c: dict, pg) -> list[str]:
    f = []
    if c.get("factor") not in FACTORS:
        f.append(f"factor '{c.get('factor')}' not one of {sorted(FACTORS)}")
    if c.get("factor") == "harness" and c.get("harness_part") not in PARTS:
        f.append(f"harness part '{c.get('harness_part')}' not in the list")
    a, b = _num(c.get("score_baseline")), _num(c.get("score_variant"))
    if a is None or b is None:
        f.append("a score is missing")
    unit = c.get("score_unit")
    for v in (a, b):
        if v is not None and ((unit == "percent" and not 0 <= v <= 100) or (unit == "fraction" and not 0 <= v <= 1)):
            f.append("score outside the range of its unit")
            break
    if any((_num(x.get("baseline")) is None) != (_num(x.get("variant")) is None) for x in c.get("costs") or []):
        f.append("a cost is given for one side only")
    if len(set(re.findall(r"(?:table|figure|fig\.)\s*[a-z]?\d+", str(c.get("location", "")).lower()))) >= 2:
        f.append("baseline and variant come from different tables: check they are the same setting")
    if c.get("from_figure") is True:
        f.append("read from a figure: check against the plot")
    else:
        for side, v in (("baseline", a), ("variant", b)):
            if v is not None and not number_in(v, c.get("quote", "")):
                f.append(f"{side} score not in the quote")
        qf = quote_flags(c.get("quote", ""), c.get("page"), pg)
        if qf and qf[0].startswith("quote not found") and on_page(c, pg):
            qf = []                    # table cells laid out differently in the text, but both scores are on that page
        f += qf
    return f


def on_page(c: dict, pg: dict[int, str]) -> bool:
    """Both scores appear as numbers on the stated page (or the next one: tables near page breaks)."""
    try:
        n = int(c.get("page"))
    except (TypeError, ValueError):
        return False
    text = " ".join(raw_pages_cache(c["_rid"]).get(k, "") for k in (n, n + 1)) if c.get("_rid") else ""
    nums = {float(m) for m in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}
    vals = [_num(c.get("score_baseline")), _num(c.get("score_variant"))]
    return all(v is not None and any(abs(v - m) < 1e-9 for m in nums) for v in vals)


_RAW = {}


def raw_pages_cache(rid: str) -> dict[int, str]:
    if rid not in _RAW:
        _RAW[rid] = raw_pages(rid)
    return _RAW[rid]


def remap(d: dict, kept) -> None:
    """Page numbers in the answer refer to the copy sent (reference pages removed); turn them into original PDF pages."""
    if not kept:
        return
    for key in ("mechanisms", "comparisons", "grids", "tables"):
        for it in d.get(key) or []:
            try:
                n = int(it.get("page"))
                if 1 <= n <= len(kept):
                    it["page"] = kept[n - 1]
            except (TypeError, ValueError):
                pass


def table_rows(rid: str, j: int, t: dict) -> list[dict]:
    """Long format: one row per cell."""
    cols, out = [c for c in (t.get("columns") or []) if isinstance(c, dict)], []
    for r in t.get("rows") or []:
        for k, col in enumerate(cols):
            vals = r.get("values") or []
            out.append({"item_id": f"{rid}-t{j}", "rid": rid, "location": _s(t.get("location")), "page": _s(t.get("page")),
                        "caption": _s(t.get("caption")), "row": _s(r.get("label")), "model": _s(r.get("model")), "role": _s(r.get("role")),
                        "authors_method": _s(r.get("authors_method")), "differs_by": _s(r.get("differs_by")),
                        "harness_part": _s(r.get("harness_part")), "mechanism": _s(r.get("mechanism")), "column": _s(col.get("name")),
                        "benchmark": _s(col.get("benchmark")), "metric": _s(col.get("metric")), "kind": _s(col.get("kind")),
                        "unit": _s(col.get("unit")), "higher_is_better": _s(col.get("higher_is_better")),
                        "baseline_column": _s(col.get("baseline_column")), "value": _s(vals[k] if k < len(vals) else None),
                        "spread": _s((r.get("spreads") or [None] * (k + 1))[k] if k < len(r.get("spreads") or []) else None)})
    return out


def table_pairs(rid: str, j: int, t: dict) -> list[dict]:
    """Every non-baseline row against its baseline row (same model first, else the first baseline), per column; plus
    before/after layouts, where a column names its baseline column (each row is its own pair)."""
    rows = [r for r in (t.get("rows") or []) if isinstance(r, dict)]
    cols = [c for c in (t.get("columns") or []) if isinstance(c, dict)]
    idx = {c.get("name"): k for k, c in enumerate(cols)}
    cell = lambda r, k, key="values": (r.get(key) or [])[k] if k < len(r.get(key) or []) else None
    base, out = [r for r in rows if r.get("role") == "baseline"], []
    def add(pairing, b, r, k, bk):
        bv, vv = cell(b, bk), cell(r, k)
        if _num(bv) is None or _num(vv) is None:
            return
        col = cols[k]
        out.append({"item_id": f"{rid}-t{j}", "rid": rid, "location": _s(t.get("location")), "page": _s(t.get("page")), "pairing": pairing,
                    "factor": _s(r.get("differs_by")), "harness_part": _s(r.get("harness_part")), "mechanism": _s(r.get("mechanism")),
                    "baseline": _s(b.get("label")) + ("" if pairing == "row" else f" [{cols[bk].get('name')}]"),
                    "variant": _s(r.get("label")) + ("" if pairing == "row" else f" [{col.get('name')}]"),
                    "variant_by_authors": _s(r.get("authors_method")), "model": _s(r.get("model") or b.get("model")),
                    "same_model": _s((b.get("model") or "") == (r.get("model") or "")), "column": _s(col.get("name")),
                    "benchmark": _s(col.get("benchmark")), "metric": _s(col.get("metric")), "kind": _s(col.get("kind")), "unit": _s(col.get("unit")),
                    "higher_is_better": _s(col.get("higher_is_better")), "score_baseline": _s(bv), "score_variant": _s(vv),
                    "spread_baseline": _s(cell(b, bk, "spreads")), "spread_variant": _s(cell(r, k, "spreads"))})
    for k, col in enumerate(cols):                                   # before/after: within each row
        bk = idx.get(col.get("baseline_column"))
        if bk is not None and bk != k:
            for r in rows:
                add("column", r, r, k, bk)
    if base:                                                         # variant rows against the baseline row
        for r in rows:
            if r.get("role") == "baseline":
                continue
            same = [b for b in base if (b.get("model") or "") == (r.get("model") or "")]
            b = (same or base)[0]
            for k, col in enumerate(cols):
                if not col.get("baseline_column"):
                    add("row", b, r, k, k)
    return out


def table_flags(t: dict, rid: str) -> list[str]:
    f, rows = [], [r for r in (t.get("rows") or []) if isinstance(r, dict)]
    ncol = len(t.get("columns") or [])
    if not any(r.get("role") == "baseline" for r in rows) and not any(c.get("baseline_column") for c in (t.get("columns") or []) if isinstance(c, dict)):
        f.append("no baseline row or baseline column marked")
    if any(len(r.get("values") or []) != ncol for r in rows):
        f.append("some rows have a different number of values than columns")
    try:
        n = int(t.get("page"))
        pg = raw_pages_cache(rid)
        text = " ".join(pg.get(k, "") for k in (n, n + 1)).replace(",", "")
        nums = {float(m) for m in re.findall(r"\d+(?:\.\d+)?", text)}
        vals = [abs(_num(v)) for r in rows for v in (r.get("values") or []) if _num(v) is not None]   # minus signs print as many characters
        miss = [v for v in vals if not any(abs(v - m) < 1e-9 or abs(v - m * 1e6) < 1e-3 or abs(v - m * 1e3) < 1e-3 for m in nums)]
        if pg and vals and len(miss) > 0.2 * len(vals):
            f.append(f"{len(miss)} of {len(vals)} values not found on page {n}: check")
    except (TypeError, ValueError):
        f.append("no page given")
    return f


# ------------------------------------------------------------------ tables + page
def _s(v):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, list):
        return "; ".join(map(str, v))
    return "" if v is None else str(v)


def build(out, rids: list[str], sha: str = "") -> None:
    meta = {r["rid"]: r for r in read_csv(FULLTEXT / "included.csv")}
    studies, mechs, comps, grids, tables, tpairs, tflags = [], [], [], [], [], [], {}
    for rid in rids:
        f = out / "raw" / f"{rid}.json"
        if not f.exists():
            continue
        rec = json.loads(f.read_text(encoding="utf-8"))
        hand = DECISIONS / "manual_extraction" / f"{rid}.json"          # hand extraction by a reviewer replaces the model draft
        if hand.exists():
            rec = {**rec, "data": json.loads(hand.read_text(encoding="utf-8")), "problem": "", "stop": "hand",
                   "model": "hand extraction (reviewer)", "kept_pages": None}
        if rec.get("stop") == "refusal":
            rec["problem"] = "the model declined this paper (safety filter on security content): extract by hand"
        d, pg = rec.get("data") or {}, pages(rid)
        remap(d, rec.get("kept_pages"))
        if rec.get("problem") and not d:
            hand = "extract by hand: " + rec["problem"]
            mechs.append({"item_id": f"{rid}-m1", "rid": rid, **{k: "----" for k in MECH[2:-1]}, "flags": hand})
            comps.append({"item_id": f"{rid}-c1", "rid": rid, **{k: "----" for k in COMP[2:-1]}, "flags": hand})
        for i, m in enumerate(d.get("mechanisms") or [], 1):
            fl = ([] if m.get("harness_part") in PARTS else [f"harness part '{m.get('harness_part')}' not in the list"])
            fl += ([] if m.get("role") in ("varied", "described") else ["role is not varied/described"])
            fl += quote_flags(m.get("quote", ""), m.get("page"), pg) if rec.get("stop") != "hand" else ["hand-extracted"]
            mechs.append({"item_id": f"{rid}-m{i}", "rid": rid, **{k: _s(m.get(k)) for k in MECH[2:-1]}, "flags": " | ".join(fl)})
        for i, c in enumerate(d.get("comparisons") or [], 1):
            c["_rid"] = rid
            normalise_costs(c)
            if not c.get("factor") and c.get("harness_part") in PARTS:
                c["factor"] = "harness"
            comps.append({"item_id": f"{rid}-c{i}", "rid": rid, **{k: _s(c.get(k)) for k in COMP[2:-1]},
                          "flags": "hand-extracted" if rec.get("stop") == "hand" else " | ".join(comparison_flags(c, pg))})
        for j, g in enumerate(d.get("grids") or [], 1):
            for cell in g.get("cells") or []:
                grids.append({"item_id": f"{rid}-g{j}", "rid": rid, "grid": j, **{k: _s(g.get(k)) for k in ("benchmark", "metric", "location", "page")},
                              **{k: _s(cell.get(k)) for k in ("model", "config", "score")}})
        for j, t in enumerate([t for t in (d.get("tables") or []) if isinstance(t, dict)], 1):
            tables += table_rows(rid, j, t); tpairs += table_pairs(rid, j, t); tflags[f"{rid}-t{j}"] = " | ".join(table_flags(t, rid))
        studies.append({"rid": rid, "title": meta.get(rid, {}).get("title", ""), "year": meta.get(rid, {}).get("year", ""),
                        "pages": rec.get("pages"), "pages_sent": rec.get("pages_sent"), "models": _s(d.get("models")),
                        "benchmarks": _s(d.get("benchmarks")), "n_mechanisms": len(d.get("mechanisms") or []),
                        "n_comparisons": len(d.get("comparisons") or []), "n_grids": len(d.get("grids") or []),
                        "n_tables": len(d.get("tables") or []), "n_table_pairs": sum(1 for x in tpairs if x["rid"] == rid),
                        "notes": _s(d.get("notes")), "model": rec.get("model"), "prompt_sha256": sha,
                        "input_tokens": rec.get("input_tokens"), "output_tokens": rec.get("output_tokens"),
                        "problem": rec.get("problem", "")})
    write_csv(out / "studies.csv", studies, STUDY)
    write_csv(out / "mechanisms.csv", mechs, MECH)
    write_csv(out / "comparisons.csv", comps, COMP)
    write_csv(out / "grids.csv", grids, GRID)
    write_csv(out / "tables.csv", tables, TABLE)
    write_csv(out / "table_pairs.csv", tpairs, PAIR)
    tin = sum(int(s["input_tokens"] or 0) for s in studies)
    tout = sum(int(s["output_tokens"] or 0) for s in studies)
    flagged = sum(bool(c["flags"]) for c in comps)
    say(f"{len(studies)} studies: {len(mechs)} mechanisms, {len(comps)} comparisons ({flagged} flagged), "
        f"{len({g['item_id'] for g in grids})} grids, {len({t['item_id'] for t in tables})} tables ({len(tpairs)} pairs with the baseline). Tokens: {tin:,} in, {tout:,} out.")
    review_page(out, studies, mechs, comps, grids, tables, tflags)


def review_page(out, studies, mechs, comps, grids, tables=(), tflags=None) -> None:
    rv = out / "review"
    (rv / "papers").mkdir(parents=True, exist_ok=True)
    items = []
    for s in studies:
        src, dst = PDFS / f"{s['rid']}.pdf", rv / "papers" / f"{s['rid']}.pdf"
        if src.exists() and not dst.exists():
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)
        items.append({"rid": s["rid"], "t": s["title"], "y": s["year"], "notes": s["notes"], "problem": s["problem"],
                      "models": s["models"], "bench": s["benchmarks"], "pages": s["pages"], "sent": s["pages_sent"],
                      "m": [x for x in mechs if x["rid"] == s["rid"]], "c": [x for x in comps if x["rid"] == s["rid"]],
                      "g": [x for x in grids if x["rid"] == s["rid"]],
                      "tb": table_view([x for x in tables if x["rid"] == s["rid"]], tflags or {})})
    key = "slr-extraction-" + out.name
    page = PAGE.replace("__DATA__", json.dumps(items, ensure_ascii=False).replace("</", "<\\/")).replace("__KEY__", key)
    (rv / "index.html").write_text(page, encoding="utf-8")
    (rv / "README.txt").write_text(README, encoding="utf-8")
    log("extraction_review_page", set=out.name, studies=len(items))
    say(f"verification page -> {rel(rv / 'index.html')} (open it in Chrome)")


def table_view(cells: list[dict], tflags: dict) -> list[dict]:
    """Back to a compact grid per table for the review page."""
    out = {}
    for c in cells:
        t = out.setdefault(c["item_id"], {"item_id": c["item_id"], "location": c["location"], "page": c["page"], "caption": c["caption"],
                                          "flags": tflags.get(c["item_id"], ""), "cols": [], "rows": {}})
        if c["column"] not in t["cols"]:
            t["cols"].append(c["column"])
        r = t["rows"].setdefault(c["row"] + "|" + c["model"], {"label": c["row"], "model": c["model"], "role": c["role"],
                                                                "authors": c["authors_method"], "differs": c["differs_by"],
                                                                "part": c["harness_part"], "mech": c["mechanism"], "v": {}})
        r["v"][c["column"]] = c["value"]
    return [dict(t, rows=list(t["rows"].values())) for t in out.values()]


def review(which: str = "pilot") -> None:
    out = EXTRACT / which
    if not (out / "raw").exists():
        raise Stop(f"nothing drafted in {rel(out)}; run the extraction first.")
    rids = [r["rid"] for r in read_csv(out / "sample.csv")] if (out / "sample.csv").exists() else \
        sorted(p.stem for p in (out / "raw").glob("*.json"))
    build(out, rids, prompt()[1])


README = """Extraction check

1. Open index.html in Chrome (double-click). Works offline; the PDFs are in papers/.
2. Type your name at the top. Pick a paper on the left; its extracted items are shown on the right.
3. "Open PDF" opens the paper in a new tab (use Ctrl+F there). A page link (p. 7) opens it at that page.
4. Mark each item Correct, Wrong or Unsure; for Wrong/Unsure write what is right in the note.
   Orange items failed an automatic check: always check those. "Only flagged" hides the rest.
   Items shown as ---- could not be drafted (e.g. the model declined the paper): extract those by hand.
5. Progress is kept in this browser. "Save file" downloads extraction_check.csv; send it back.
"""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Extraction check</title><style>
*{box-sizing:border-box}body{margin:0;font:14px/1.5 -apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif;color:#1d1d1f;background:#fff;height:100vh;display:flex;flex-direction:column}
header{display:flex;gap:10px;align-items:center;padding:8px 16px;border-bottom:1px solid #e5e5ea;flex-wrap:wrap}
header b{font-size:15px}header input[type=text]{font:inherit;padding:5px 10px;border:1px solid #d2d2d7;border-radius:8px;width:150px}
button,a.btn{font:inherit;border:1px solid #d2d2d7;background:#fff;border-radius:8px;padding:4px 11px;cursor:pointer;color:#1d1d1f;text-decoration:none}button:hover,a.btn:hover{background:#f5f5f7}
a.btn.primary{background:#0071e3;color:#fff;border-color:#0071e3}
.prog{color:#6e6e73}label.f{color:#6e6e73;font-size:13px;display:flex;gap:5px;align-items:center}
main{flex:1;display:grid;grid-template-columns:280px minmax(0,1fr);min-height:0}
#list{overflow:auto;border-right:1px solid #e5e5ea}#list div{padding:9px 14px;border-bottom:1px solid #f2f2f2;cursor:pointer;font-size:13px}
#list div.on{background:#eef4ff}#list small{color:#6e6e73;display:block}#list .done{color:#34c759}
#side{overflow:auto;padding:16px 24px;max-width:980px}
h2{font-size:17px;margin:0 0 4px}h3{font-size:13px;color:#6e6e73;margin:18px 0 6px;font-weight:600}
.meta{color:#6e6e73;font-size:12.5px;margin-bottom:8px}.note{background:#f5f5f7;border-radius:8px;padding:6px 10px;font-size:12.5px;margin:6px 0}
.it{border:1px solid #e5e5ea;border-radius:10px;padding:9px 12px;margin:0 0 8px}.it.flag{border-color:#f5a623;background:#fffaf0}
.it.hide{display:none}.row{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}.k{color:#6e6e73;font-size:12px}
.q{font-size:12.5px;color:#3a3a3c;border-left:2px solid #d2d2d7;padding-left:8px;margin:5px 0}
.fl{color:#b26a00;font-size:12px}a.pg{color:#0071e3;text-decoration:none;font-size:12.5px}
.v{display:flex;gap:6px;margin-top:7px;align-items:center}.v button{font-size:12px;padding:2px 10px}
.v button.ok.on{background:#34c759;color:#fff;border-color:#34c759}.v button.bad.on{background:#ff3b30;color:#fff;border-color:#ff3b30}.v button.uns.on{background:#ff9500;color:#fff;border-color:#ff9500}
.v input{flex:1;font:inherit;font-size:12px;padding:3px 8px;border:1px solid #d2d2d7;border-radius:6px}
table.g{border-collapse:collapse;font-size:12px;margin:4px 0 8px}table.g td,table.g th{border:1px solid #e5e5ea;padding:2px 7px}
.sc{font-variant-numeric:tabular-nums;font-weight:600}
</style></head><body>
<header><b>Extraction check</b><input type="text" id="who" placeholder="Your name"><span class="prog" id="prog"></span>
<label class="f"><input type="checkbox" id="onlyf"> Only flagged</label>
<span style="flex:1"></span><button id="save">Save file</button><button id="loadb">Load file</button><input type="file" id="load" accept=".csv" hidden></header>
<main><div id="list"></div><div id="side"></div></main>
<script>
const D=__DATA__, KEY="__KEY__";
let V={};try{V=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
const who=document.getElementById("who");try{who.value=localStorage.getItem(KEY+"-who")||""}catch(e){}
who.oninput=()=>{try{localStorage.setItem(KEY+"-who",who.value)}catch(e){}};
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let cur=0;const onlyf=document.getElementById("onlyf");
function store(){try{localStorage.setItem(KEY,JSON.stringify(V))}catch(e){}prog()}
function items(s){return [...s.m,...s.c,...(s.g.length?[{item_id:s.rid+"-grids"}]:[]),...(s.tb||[])]}
function prog(){let n=0,d=0;D.forEach(s=>items(s).forEach(i=>{n++;if(V[i.item_id]&&V[i.item_id].v)d++}));
document.getElementById("prog").textContent=d+" of "+n+" items checked";list()}
function list(){document.getElementById("list").innerHTML=D.map((s,i)=>{const it=items(s),d=it.filter(x=>V[x.item_id]&&V[x.item_id].v).length,f=it.filter(x=>x.flags).length;
return `<div class="${i===cur?"on":""}" data-i="${i}">${esc(s.t).slice(0,90)}<small>${d===it.length?'<span class="done">✓ </span>':''}${d}/${it.length} checked · ${f} flagged</small></div>`}).join("");
document.querySelectorAll("#list div").forEach(e=>e.onclick=()=>{cur=+e.dataset.i;show()})}
const url=(s,p)=>"papers/"+s.rid+".pdf"+(p?"#page="+p:"");
function ver(id){const x=V[id]||{};return `<div class="v" data-id="${esc(id)}"><button class="ok ${x.v==="correct"?"on":""}" data-v="correct">Correct</button><button class="bad ${x.v==="wrong"?"on":""}" data-v="wrong">Wrong</button><button class="uns ${x.v==="unsure"?"on":""}" data-v="unsure">Unsure</button><input placeholder="note (what is right?)" value="${esc(x.n||"")}"></div>`}
function pg(s,p){return p&&p!=="----"?`<a class="pg" href="${url(s,p)}" target="_blank">p. ${esc(p)}</a>`:""}
function show(){const s=D[cur];let h=`<h2>${esc(s.t)}</h2><div class="meta">${esc(s.rid)} · ${esc(s.y)} · ${esc(s.pages)} pages &nbsp; <a class="btn primary" href="${url(s)}" target="_blank">Open PDF</a></div>`;
if(s.problem)h+=`<div class="note fl">${esc(s.problem)}</div>`;
if(s.notes)h+=`<div class="note">AI note: ${esc(s.notes)}</div>`;
h+=`<div class="meta">Models: ${esc(s.models)}<br>Benchmarks: ${esc(s.bench)}</div>`;
h+=`<h3>Harness mechanisms (${s.m.length})</h3>`;
s.m.forEach(m=>{h+=`<div class="it ${m.flags?"flag":""}"><div class="row"><b>${esc(m.mechanism)}</b><span class="k">${esc(m.harness_part)} · ${esc(m.role)}</span>${pg(s,m.page)}</div>${m.quote?`<div class="q">${esc(m.quote)}</div>`:""}${m.flags?`<div class="fl">${esc(m.flags)}</div>`:""}${ver(m.item_id)}</div>`});
h+=`<h3>Controlled comparisons (${s.c.length})</h3>`;
s.c.forEach(c=>{const cost=(c.costs_all?`<div class="k">cost: ${esc(c.costs_all).replace(/ -&gt; /g," → ")}</div>`:"")+(c.other_outcomes?`<div class="k">other outcomes: ${esc(c.other_outcomes).replace(/ -&gt; /g," → ")}</div>`:"");
h+=`<div class="it ${c.flags?"flag":""}"><div class="row"><b>${esc(c.factor)}${c.harness_part&&c.harness_part!=="----"?": "+esc(c.harness_part):""}</b><span class="k">${esc(c.mechanism)}</span>${pg(s,c.page)}<span class="k">${esc(c.location)}</span></div>
<div>${esc(c.baseline)} <span class="sc">${esc(c.score_baseline)}</span> → ${esc(c.variant)} <span class="sc">${esc(c.score_variant)}</span> <span class="k">${esc(c.score_unit)}</span></div>
<div class="k">${esc(c.benchmark)} · ${esc(c.metric)}${c.success_metric==="yes"?" (success)":""} · model ${esc(c.model)} · tasks ${esc(c.n_tasks)||"?"} · runs ${esc(c.n_runs)||"?"}${c.spread?" · "+esc(c.spread):""}${c.variant_by_authors==="yes"?" · authors' own method":""}</div>${cost}
${c.quote?`<div class="q">${esc(c.quote)}</div>`:""}${c.flags?`<div class="fl">${esc(c.flags)}</div>`:""}${ver(c.item_id)}</div>`});
if(s.g.length){const by={};s.g.forEach(x=>(by[x.item_id]=by[x.item_id]||[]).push(x));h+=`<h3>Results grids</h3>`;
Object.values(by).forEach(g=>{h+=`<div class="k">${esc(g[0].benchmark)} · ${esc(g[0].metric)} · ${esc(g[0].location)} ${pg(s,g[0].page)}</div><table class="g"><tr><th>model</th><th>configuration</th><th>score</th></tr>${g.map(x=>`<tr><td>${esc(x.model)}</td><td>${esc(x.config)}</td><td class="sc">${esc(x.score)}</td></tr>`).join("")}</table>`});
h+=`<div class="it">All grid cells above${ver(s.rid+"-grids")}</div>`}
if((s.tb||[]).length){h+=`<h3>Results tables (${s.tb.length}), copied in full; rows are paired with the baseline in code</h3>`;
s.tb.forEach(t=>{h+=`<div class="it ${t.flags?"flag":""}"><div class="row"><b>${esc(t.location)}</b><span class="k">${esc(t.caption)}</span>${pg(s,t.page)}</div>
<div style="overflow-x:auto"><table class="g"><tr><th>row</th><th>model</th><th>role</th><th>differs by</th>${t.cols.map(c=>`<th>${esc(c)}</th>`).join("")}</tr>
${t.rows.map(r=>`<tr${r.role==="baseline"?' style="background:#eef4ff"':''}><td>${esc(r.label)}${r.authors==="yes"?" ★":""}</td><td>${esc(r.model)}</td><td>${esc(r.role)}</td><td>${esc(r.differs)}${r.part?": "+esc(r.part):""}${r.mech?" ("+esc(r.mech)+")":""}</td>${t.cols.map(c=>`<td class="sc">${esc(r.v[c])}</td>`).join("")}</tr>`).join("")}</table></div>
<div class="k">Blue row = baseline · ★ = authors' method</div>${t.flags?`<div class="fl">${esc(t.flags)}</div>`:""}${ver(t.item_id)}</div>`})}
const side=document.getElementById("side");side.innerHTML=h;side.scrollTop=0;
side.querySelectorAll(".v").forEach(v=>{const id=v.dataset.id;v.querySelectorAll("button").forEach(b=>b.onclick=()=>{
V[id]=V[id]||{};V[id].v=V[id].v===b.dataset.v?"":b.dataset.v;v.querySelectorAll("button").forEach(x=>x.classList.toggle("on",x.dataset.v===V[id].v));store()});
v.querySelector("input").onchange=e=>{V[id]=V[id]||{};V[id].n=e.target.value;store()}});
filter();list()}
function filter(){document.querySelectorAll("#side .it").forEach(e=>e.classList.toggle("hide",onlyf.checked&&!e.classList.contains("flag")))}
onlyf.onchange=filter;
document.getElementById("save").onclick=()=>{const rows=[["item_id","rid","verdict","note","checker"]];
D.forEach(s=>items(s).forEach(i=>{const x=V[i.item_id];if(x&&(x.v||x.n))rows.push([i.item_id,s.rid,x.v||"",x.n||"",who.value])}));
const csv=rows.map(r=>r.map(c=>'"'+String(c).replace(/"/g,'""')+'"').join(",")).join("\n");
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.download="extraction_check.csv";a.click()};
document.getElementById("loadb").onclick=()=>document.getElementById("load").click();
document.getElementById("load").onchange=e=>{const r=new FileReader();r.onload=()=>{r.result.split("\n").slice(1).forEach(l=>{const m=l.match(/"((?:[^"]|"")*)"/g);if(!m)return;const c=m.map(x=>x.slice(1,-1).replace(/""/g,'"'));if(c[0])V[c[0]]={v:c[2],n:c[3]}});store();show()};r.readAsText(e.target.files[0])};
prog();show();
</script></body></html>"""
