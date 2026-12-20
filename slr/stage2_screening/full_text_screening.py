"""Full-text screening, full text: get PDFs, extract the sections that decide eligibility, screen them with the LLM, check the
ref gate, and list the exclusions a human must sign off.

  fulltext prepare   one row per title/abstract include -> slr_data/06_full_text_screening/fulltext.csv (work already entered is kept)
  fulltext download  open PDFs: arXiv, OpenReview, ACL Anthology, Unpaywall (by DOI) -> slr_data/06_full_text_screening/pdfs/<rid>.pdf;
                     the rest -> slr_data/06_full_text_screening/missing.csv (save those by hand as slr_data/06_full_text_screening/pdfs/<rid>.pdf)
  fulltext pilot     test three PDF libraries on 100 PDFs (pdf_to_text.py)
  fulltext extract   PDF -> full text + excerpt + checks (pdf_to_text.py)
  fulltext screen    LLM decision per paper (protocol/prompts/fulltext.md) -> slr_data/06_full_text_screening/fulltext_decisions.jsonl
  fulltext validate  ref gate on full text, then sheet update + slr_data/06_full_text_screening/fulltext_signoff.csv
  fulltext summarize included.csv, counts, reasons
"""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path

from ..core import (FULLTEXT, ref_includes, PROMPTS, SCREEN, Stop, VALID, append_jsonl, arxiv_id, config, contact_email, fmt_ci, log,
                   read_csv, read_jsonl, rel, say, session, sha256, wilson, write_csv, write_json)

SHEET = FULLTEXT / "fulltext.csv"
PDFS = FULLTEXT / "pdfs"
from .pdf_to_text import EXCERPT, FULL, plain, sections  # noqa: E402,F401  (sections re-exported for tests)
FULL_CHARS = 60000     # second pass: the first 60k characters of the paper (~15k tokens)
DECISIONS = FULLTEXT / "fulltext_decisions.jsonl"
MECHS = ["WHOLE", "LOOP", "STOP", "TOOL", "ERR", "CTX", "PROMPT", "CHECK", "ENV", "GOV", "BUDGET", "SAMPLE", "OTHER"]
# Quality (protocol/prompts/fulltext.md, protocol/quality_rubric.md): common quality items, quality items by I2 type, and RQ-fit items.
COMMON = ["C1", "C2", "C3"]
BY_TYPE = {"a": ["B1", "B2", "B3"], "b": ["P1", "P2"], "c": ["K1", "K2"], "d": ["K1", "K2"]}
FIT = ["R1", "R2", "R3"]
QUALITY = COMMON + ["B1", "B2", "B3", "P1", "P2", "K1", "K2"] + FIT
UNKNOWN_OK = {"C2": ("NA",)}   # release info is often outside the excerpt: unknown is left out of the score, not 0
FIELDS = ["rid", "title", "authors", "year", "venue", "arxiv_id", "doi", "url", "arm", "sources", "members",
          "retrieved", "pdf", "pdf_source", "text_status", "text_chars",
          "llm_decision", "llm_code", "llm_i2", "llm_model", "llm_mechanisms", "llm_unsure", "llm_reason",
          "llm_quality", "llm_r1", "llm_r2", "llm_r3", "quality_score", "candidate", "ref_set", "screened_on",
          "needs_signoff", "human_decision", "human_code", "human_name",
          "decision", "code", "superseded_by", "notes"]
REASONS = {"E1": "No agentic execution", "E2": "No empirical result", "E3": "Configuration unidentifiable",
           "E4": "Superseded version or duplicate", "E5": "No usable full text (not retrieved, or PDF unreadable)", "E6": "Out of period or non-English",
           "E7": "Secondary study", "E8": "Method or application only"}


def _not_retrieved(r) -> bool:
    return (r["retrieved"] == "no" or r["code"] == "E5") and not _bad_text(r)     # bad PDFs are counted separately


def _bad_text(r) -> bool:
    """PDF retrieved but its text is not usable (unreadable, low_text, garbled): treated as not retrieved (E5)."""
    return r["retrieved"] == "yes" and r.get("text_status") in ("unreadable", "low_text", "garbled")


# ------------------------------------------------------------------ sheet
def prepare() -> None:
    """One row per title/abstract include (slr_data/05_title_abstract_screening/ta_final.csv). Work already entered is kept."""
    old = {r["rid"]: r for r in read_csv(SHEET)}
    rows = []
    for r in (x for x in read_csv(SCREEN / "ta_final.csv") if x["ta_decision"] == "include"):
        row = {k: r.get(k, "") for k in FIELDS}
        row["arxiv_id"] = row["arxiv_id"] or arxiv_id(row["doi"]) or ""
        row.update({k: v for k, v in old.get(r["rid"], {}).items() if v})
        rows.append(row)
    write_csv(SHEET, rows, FIELDS)
    say(f"{len(rows)} reports -> {rel(SHEET)}. Next: fulltext download")


# ------------------------------------------------------------------ PDFs
_OA_LINKS: dict | None = None


def oa_links() -> dict[str, list[tuple[str, str]]]:
    """Extra open-access PDF links found by hand or via OpenAlex locations: slr_data/06_full_text_screening/oa_links.csv
    (rid, source, url). Only links to openly available copies belong there."""
    global _OA_LINKS
    if _OA_LINKS is None:
        _OA_LINKS = {}
        for x in read_csv(FULLTEXT / "oa_links.csv"):
            _OA_LINKS.setdefault(x["rid"], []).append((x["source"] or "oa_link", x["url"]))
    return _OA_LINKS


def pdf_candidates(r: dict) -> list[tuple[str, str]]:
    """Open-access URLs to try, best first: arXiv, OpenReview, ACL Anthology, then oa_links.csv. Unpaywall is asked
    separately."""
    out, ax = [], r["arxiv_id"] or arxiv_id(r["doi"]) or arxiv_id(r["url"]) or ""
    if ax:
        out.append(("arxiv", f"https://arxiv.org/pdf/{ax}"))
    for m in r.get("members", "").split(";"):
        if m.startswith("openreview:"):
            out.append(("openreview", f"https://openreview.net/pdf?id={m.split(':', 1)[1]}"))
    if "aclanthology.org/" in r["url"]:
        out.append(("acl", r["url"].rstrip("/") + ".pdf"))
    elif r["doi"].lower().startswith("10.18653/"):
        out.append(("acl", "https://aclanthology.org/" + re.sub(r"^10\.18653/(v1/)?", "", r["doi"], flags=re.I) + ".pdf"))
    return out + oa_links().get(r.get("rid", ""), [])


_META_PDF = re.compile(r'<meta[^>]+name=["\']citation_pdf_url["\'][^>]+content=["\']([^"\']+)["\']'
                       r'|<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']citation_pdf_url["\']', re.I)


def landing_pdf(s, doi: str) -> str:
    """The PDF link a publisher's landing page declares for indexers (<meta name="citation_pdf_url">), as Google
    Scholar and Zotero use it. Only openly served PDFs pass _fetch_pdf; paywalled ones return a login page."""
    try:
        resp = s.get(f"https://doi.org/{doi}", timeout=60, allow_redirects=True)
    except Exception:
        return ""
    if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
        return ""
    m = _META_PDF.search(resp.text[:300000])
    if not m:
        return ""
    from urllib.parse import urljoin
    return urljoin(resp.url, (m.group(1) or m.group(2)).replace("&amp;", "&"))


def _fetch_pdf(s, url: str):
    try:
        resp = s.get(url, timeout=120, allow_redirects=True)
    except Exception:
        return None
    return resp.content if resp.status_code == 200 and resp.content[:4] == b"%PDF" else None


def download(limit: int = 0) -> None:
    """Fetch open PDFs (never bypasses paywalls). PDFs saved by hand as slr_data/06_full_text_screening/pdfs/<rid>.pdf are picked up."""
    rows, s, email = read_csv(SHEET), session(), contact_email()
    if not rows:
        raise Stop("no full-text sheet; run `fulltext prepare` first.")
    PDFS.mkdir(parents=True, exist_ok=True)
    got, n = Counter(), 0
    for r in rows:
        path = PDFS / f"{r['rid']}.pdf"
        if path.exists():
            r.update(retrieved="yes", pdf=rel(path), pdf_source=r["pdf_source"] or "manual")
            continue
        if limit and n >= limit:
            continue
        n += 1
        tries = pdf_candidates(r)
        if r["doi"] and email:
            try:
                u = s.get(f"https://api.unpaywall.org/v2/{r['doi']}", params={"email": email}, timeout=60)
                loc = (u.json().get("best_oa_location") or {}) if u.status_code == 200 else {}
                if loc.get("url_for_pdf"):
                    tries.append(("unpaywall", loc["url_for_pdf"]))
            except Exception:
                pass
        for src, url in tries:
            pdf = _fetch_pdf(s, url)
            time.sleep(3.1 if src == "arxiv" else 1.0)
            if pdf:
                path.write_bytes(pdf)
                r.update(retrieved="yes", pdf=rel(path), pdf_source=src)
                got[src] += 1
                break
        else:
            url = landing_pdf(s, r["doi"]) if r["doi"] else ""
            pdf = _fetch_pdf(s, url) if url else None
            time.sleep(1.0)
            if pdf:
                path.write_bytes(pdf)
                r.update(retrieved="yes", pdf=rel(path), pdf_source="publisher page (citation_pdf_url)")
                got["publisher page"] += 1
    write_csv(SHEET, rows, FIELDS)
    missing = [{k: r[k] for k in ("rid", "title", "year", "venue", "doi", "url")} | {"save_as": rel(PDFS / f"{r['rid']}.pdf")}
               for r in rows if r["retrieved"] != "yes"]
    write_csv(FULLTEXT / "missing.csv", missing, ["rid", "title", "year", "venue", "doi", "url", "save_as"])
    log("fulltext_download", new=dict(got), have=sum(r["retrieved"] == "yes" for r in rows), missing=len(missing))
    say(f"PDFs: {sum(r['retrieved'] == 'yes' for r in rows)}/{len(rows)} (new {dict(got)}); "
        f"{len(missing)} missing -> {rel(FULLTEXT / 'missing.csv')} (save by hand as {rel(PDFS)}/<rid>.pdf, re-run)")


# ------------------------------------------------------------------ LLM screening
def prompt() -> tuple[str, str]:
    """The full-text screening prompt (self-contained) and its SHA-256."""
    text = (PROMPTS / "fulltext.md").read_text(encoding="utf-8")
    return text, sha256(text, is_text=True)


def check(d: dict) -> str:
    """'' if a full-text decision is well-formed, else the problem."""
    if d.get("decision") not in ("include", "exclude"):
        return f"decision must be include|exclude, got {d.get('decision')!r}"
    if d["decision"] == "exclude" and not re.fullmatch(r"E[1-8]", d.get("code", "")):
        return f"an exclusion needs one code E1-E8, got {d.get('code')!r}"
    m = d.get("mechanisms") or {}
    if set(m) != set(MECHS) or not set(m.values()) <= {"described", "varied", "absent"}:
        return "mechanisms must give described|varied|absent for each of the 12 codes"
    if d["decision"] == "include" and not (d.get("model") and any(v != "absent" for v in m.values())):
        return "an include needs a named model and at least one described or varied mechanism (I3)"
    if d["decision"] == "include":
        q, need = d.get("quality") or {}, applicable(d)
        if set(q) != set(QUALITY):
            return f"an include needs quality for every item {QUALITY}"
        if not types(d):
            return "an include needs its I2 type (letters a-d)"
        bad = [k for k in QUALITY if (q[k] not in (0, 1, 2, *UNKNOWN_OK.get(k, ())) if k in need else q[k] != "NA")]
        if bad:
            return f"quality: 0|1|2 for items that apply to type {''.join(sorted(types(d)))}, NA for the rest; wrong: {bad}"
    return "" if d.get("rid") and d.get("reason") else "rid and reason are required"


def types(d: dict) -> set[str]:
    return set(re.sub(r"[^a-d]", "", str(d.get("i2", ""))))


def applicable(d: dict) -> list[str]:
    """Quality items that apply to this paper: common + those of its I2 types + RQ fit."""
    extra = {k for x in types(d) for k in BY_TYPE[x]}
    return COMMON + [k for k in QUALITY if k in extra] + FIT


def normalize(d: dict) -> dict:
    """Items that do not apply to the paper's type are set to NA (the screener sometimes scores them anyway).
    Applicable items are left as given, so an applicable item marked NA still fails check().
    A mechanism code the screener left out, or answered with something other than described|varied, is 'absent'."""
    m = d.get("mechanisms") if isinstance(d.get("mechanisms"), dict) else {}
    d = {**d, "mechanisms": {k: (str(m.get(k, "")).lower() if str(m.get(k, "")).lower() in ("described", "varied") else "absent")
                             for k in MECHS}}
    q = d.get("quality")
    if isinstance(q, dict) and q and d.get("decision") == "include":
        need = set(applicable(d))
        d = {**d, "quality": {k: (v if k in need else "NA") for k, v in q.items()}}
    return d


def quality_score(d: dict) -> float | None:
    """Quality score: share of the applicable maximum (common + type items; RQ-relevance items are not rigour)."""
    q = d.get("quality") or {}
    items = [k for k in applicable(d) if k not in FIT and q.get(k) in (0, 1, 2)]
    if not q or not items:
        return None
    return round(sum(q[k] for k in items) / (2 * len(items)), 3)


def final_decisions(digest: str) -> dict[str, dict]:
    """rid -> decision under this prompt; a second-pass decision on the full text replaces the excerpt one."""
    out = {}
    for d in read_jsonl(DECISIONS):
        if d.get("prompt_sha256") == digest and (d["rid"] not in out or d.get("input") == "fulltext"):
            out[d["rid"]] = d
    return out


def needs_signoff(d: dict) -> bool:
    """A human signs off an exclusion when the screener is unsure or gives no quoted evidence."""
    return d["decision"] == "exclude" and (bool(d.get("unsure")) or not any(e.get("quote") for e in d.get("evidence") or []))


def screen(max_batches: int = 0, subset: str = "all", workers: int = 6) -> None:
    """Screen the extracted texts through the Anthropic API. subset 'ref' screens ref papers first (for the gate)."""
    import anthropic
    from ..stage1_search.search_recall import Index
    cfg = config()["screening"]
    text, digest = prompt()
    system = [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]
    rows = [r for r in read_csv(SHEET) if r.get("text_status") == "ok" and (EXCERPT / f"{r['rid']}.txt").exists()]
    done = {d["rid"] for d in read_jsonl(DECISIONS) if d.get("prompt_sha256") == digest}
    if subset.startswith("ref"):
        ref = ref_includes()
        if not ref:
            raise Stop("the 'ref' subset needs a reference set (decisions/reference_set.csv).")
        ix = Index(rows)
        want = {ix.find(g) for g in ref} - {""}
        rows = [r for r in rows if r["rid"] in want]
    elif subset.startswith("test"):
        want = {t["rid"] for t in read_csv(TEST)}
        rows = [r for r in rows if r["rid"] in want]
    full = subset.endswith("unsure")      # second pass: unsure exclusions re-read on the full text
    if full:
        dec = final_decisions(digest)
        rows = [r for r in rows if r["rid"] in dec and needs_signoff(dec[r["rid"]]) and dec[r["rid"]].get("input") != "fulltext"
                and (FULL / f"{r['rid']}.txt").exists()]
        done = set()
    todo = [r for r in rows if r["rid"] not in done]
    bs, client = (2 if full else cfg.get("fulltext_batch_size", 4)), anthropic.Anthropic()
    batches = [todo[i:i + bs] for i in range(0, len(todo), bs)]
    if max_batches:
        batches = batches[:max_batches]

    def call(rs: list[dict]) -> tuple[list[dict], str, list[dict]]:
        """One batch, up to 3 attempts. Returns (decisions, problem, usage records); runs in a worker thread."""
        batch = [{"rid": r["rid"], "title": r["title"], "year": r["year"], "venue": r["venue"],
                  "text": (plain((FULL / f"{r['rid']}.txt").read_text(encoding="utf-8"))[:FULL_CHARS] if full
                           else (EXCERPT / f"{r['rid']}.txt").read_text(encoding="utf-8"))} for r in rs]
        want, problem, usage = sorted(b["rid"] for b in batch), "no attempt", []
        for _ in range(3):
            try:
                msg = client.messages.create(model=cfg["model"], max_tokens=16000, system=system,
                                             messages=[{"role": "user", "content": json.dumps(batch, ensure_ascii=False)}])
            except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
                problem = f"API error: {getattr(e, 'status_code', '')} {e}"[:300]
                time.sleep(5)
                continue
            u = msg.usage
            usage.append(dict(n=len(batch), model=msg.model, stop=msg.stop_reason, input=u.input_tokens,
                              output=u.output_tokens, cache_read=u.cache_read_input_tokens or 0))
            out = "".join(getattr(b, "text", "") for b in msg.content)
            m = re.search(r"\[.*\]", out, re.S)
            try:
                ans = json.loads(m.group(0)) if m else []
            except json.JSONDecodeError as e:
                problem = f"bad JSON: {e}"
                continue
            ans = [normalize(d) for d in ans]
            bad = [f"{d.get('rid')}: {check(d)}" for d in ans if check(d)]
            problem = "rids do not match the batch" if sorted(d.get("rid", "") for d in ans) != want else "; ".join(bad[:3])
            if not problem:      # 'model' stays the evaluated model(s); the screener is recorded separately
                return [{**d, "screener_model": msg.model, "prompt_sha256": digest, "input": "fulltext" if full else "excerpt",
                         "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
                        for d in ans], "", usage
        return [], problem, usage

    from concurrent.futures import ThreadPoolExecutor, as_completed
    say(f"{len(todo)} papers in {len(batches)} calls, {workers} at a time")
    ok, failed = 0, []
    for rnd, todo_b in enumerate((batches, None)):
        if rnd == 1:          # a failed batch is retried one paper per call, so one paper (e.g. a refusal) can't block the rest
            todo_b = [[r] for b in failed for r in b if len(b) > 1]
            if not todo_b:
                break
            say(f"retrying {len(todo_b)} papers from failed batches one at a time")
        with ThreadPoolExecutor(workers) as pool:
            futs = {pool.submit(call, b): b for b in todo_b}
            for k, f in enumerate(as_completed(futs), 1):
                recs, problem, usage = f.result()
                for u in usage:
                    log("fulltext_api_call", **u)
                if recs:
                    append_jsonl(DECISIONS, recs)          # written only from this (main) thread
                    ok += 1
                rids = [r["rid"] for r in futs[f]]
                if problem:
                    failed.append(futs[f])
                    log("fulltext_call_failed", rids=rids, problem=problem[:500])
                say(f"  [{k}/{len(todo_b)}] {rids[0]}..: {'ok' if not problem else 'FAILED ' + problem}")
    say(f"done: {ok} calls ok")


# ------------------------------------------------------------------ pipeline test: 50 ref + 50 random
TEST = VALID / "fulltext_test_set.csv"


def test_set(n_ref: int = 50, n_random: int = 50, seed: int = 20261130) -> None:
    """slr_data/00_validation/fulltext_test_set.csv: up to 50 ref includes and 50 random non-ref papers, all with usable
    text. Screen them with `fulltext screen --test`, then read the result with `fulltext test`."""
    import random
    from ..stage1_search.search_recall import Index
    rows = [r for r in read_csv(SHEET) if r.get("text_status") == "ok"]
    ix = Index(rows)
    ref = sorted({ix.find(g) for g in ref_includes()} - {""})
    rng = random.Random(seed)
    g = rng.sample(ref, min(n_ref, len(ref)))
    others = sorted(r["rid"] for r in rows if r["rid"] not in set(ref))
    pick = [(x, "ref") for x in g] + [(x, "random") for x in rng.sample(others, n_random)]
    title = {r["rid"]: r["title"] for r in rows}
    write_csv(TEST, [{"rid": x, "group": grp, "title": title[x]} for x, grp in pick], ["rid", "group", "title"])
    say(f"test set: {len(g)} ref + {n_random} random -> {rel(TEST)}. Next: fulltext screen --test")


def test_report() -> dict:
    """Reference set vs random papers after filter 1 (eligibility) and filter 2 (quality score cut), with a table
    of cuts. Bar set by the authors: reference papers kept at filter 1 >= 80%."""
    from .title_abstract_screening import kept_for_ref
    _, digest = prompt()
    dec = final_decisions(digest)
    groups = {}
    for t in read_csv(TEST):
        if t["rid"] in dec:
            groups.setdefault(t["group"], []).append((t, dec[t["rid"]]))
    f1 = lambda d: kept_for_ref({"decision": d["decision"], "criterion": d.get("code", "")})
    lines = ["# Full-text pipeline test (50 reference-set + 50 random papers)", "", f"prompt {digest[:12]}", "",
             "| group | screened | filter 1 eligible [95% CI] | waiting for sign-off |", "|---|---|---|---|"]
    res = {}
    for grp in ("ref", "random"):
        ds = [d for _, d in groups.get(grp, [])]
        k1 = sum(map(f1, ds))
        ci = wilson(k1, len(ds)) if ds else (0, 0, 0)
        res[grp] = {"screened": len(ds), "filter1": k1, "share1": ci}
        lines.append(f"| {grp} | {len(ds)} | {k1} = {fmt_ci(ci)} | {sum(map(needs_signoff, ds))} |")
    n_all = sum(1 for r in read_csv(SHEET) if r.get("text_status") == "ok")
    lines += ["", f"## Filter 2: quality score cut (projection = random share x {n_all:,})", "",
              "| quality >= | ref kept | random kept | projected candidates |", "|---|---|---|---|"]
    nr = max(1, len(groups.get("random", [])))
    for c in range(5, 10):
        g = sum(1 for _, d in groups.get("ref", []) if d["decision"] == "include" and (quality_score(d) or 0) >= c / 10)
        rr = sum(1 for _, d in groups.get("random", []) if d["decision"] == "include" and (quality_score(d) or 0) >= c / 10)
        lines.append(f"| {c / 10:.1f} | {g} | {rr} | ~{round(n_all * rr / nr):,} |")
    lines += ["", "## Reference-set papers excluded at filter 1", ""] + [
        f"- {t['title'][:100]}: {d.get('code', '')} ({d.get('input', 'excerpt')}) {d['reason']}" for t, d in groups.get("ref", []) if not f1(d)]
    (VALID / "fulltext_test.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log("fulltext_test", **{k: {**v, "share1": list(v["share1"])} for k, v in res.items()})
    say("\n".join(lines))
    return res


# ------------------------------------------------------------------ gate, sheet, sign-off
def validate() -> dict:
    """Reference-set check on full text (same rule as stage 5), then write LLM decisions into the sheet and list sign-offs.
    Final decision per row: human sign-off if given, else the LLM; no PDF = E5."""
    from ..stage1_search.search_recall import Index
    from .title_abstract_screening import kept_for_ref
    cfg, (_, digest) = config()["screening"], prompt()
    dec = final_decisions(digest)
    rows = read_csv(SHEET)
    not_eligible = cfg.get("gate_not_eligible") or {}
    ref = [g for g in ref_includes() if g["bib_key"] not in not_eligible]
    ix = Index(rows)
    ref_rids = {ix.find(g) for g in ref_includes()} - {""}
    screened = [(g, rid) for g, rid in ((g, ix.find(g)) for g in ref) if rid in dec]
    k = sum(kept_for_ref({"decision": dec[rid]["decision"], "criterion": dec[rid].get("code", "")}) for _, rid in screened)
    sens = wilson(k, len(screened))
    gate = None if not ref else len(screened) > 0 and sens[1] >= cfg["sensitivity_lower_bound"]
    for r in rows:
        d = dec.get(r["rid"])
        if d:
            r.update(llm_decision=d["decision"], llm_code=d.get("code", ""), llm_i2=d.get("i2", ""), llm_model=d.get("model", ""),
                     llm_mechanisms=";".join(f"{c}:{v[0]}" for c, v in d["mechanisms"].items() if v != "absent"),
                     llm_unsure="yes" if d.get("unsure") else "", llm_reason=d["reason"],
                     needs_signoff="yes" if needs_signoff(d) else "")
            q, rp = d.get("quality") or {}, quality_score(d)
            r.update(llm_quality=";".join(f"{k}:{q[k]}" for k in QUALITY if k in q), llm_r1=str(q.get("R1", "")),
                     llm_r2=str(q.get("R2", "")), llm_r3=str(q.get("R3", "")), quality_score="" if rp is None else str(rp),
                     screened_on=d.get("input", "excerpt"))
        if r["retrieved"] != "yes" or _bad_text(r):
            r.update(decision="exclude", code="E5")
        elif r["human_decision"] in ("include", "exclude"):
            r.update(decision=r["human_decision"], code=r["human_code"] if r["human_decision"] == "exclude" else "")
        elif d:
            r.update(decision=d["decision"], code=d.get("code", ""))
        r["ref_set"] = "yes" if r["rid"] in ref_rids else ""
        r["candidate"] = "yes" if r["decision"] == "include" and r.get("quality_score") and \
            float(r["quality_score"]) >= cfg["quality_cut"] else ""
    write_csv(SHEET, rows, FIELDS)
    sign = [r for r in rows if r["needs_signoff"] == "yes" and not r["human_decision"]]
    write_csv(FULLTEXT / "fulltext_signoff.csv", sign, ["rid", "title", "year", "url", "pdf", "llm_code", "llm_reason",
                                                      "human_decision", "human_code", "human_name"])
    missed = [f"- {g['bib_key']}: {dec[rid].get('code', '')} {dec[rid]['reason']}" for g, rid in screened
              if not kept_for_ref({"decision": dec[rid]["decision"], "criterion": dec[rid].get("code", "")})]
    lines = ["# Full-text validation", "", f"Reference-set check: {k}/{len(screened)} kept = {fmt_ci(sens)} "
             f"(lower bound >= {cfg['sensitivity_lower_bound']}): **{'skipped (no reference set)' if gate is None else 'PASS' if gate else 'FAIL'}**", ""] + missed + \
            ["", f"Decided by the LLM: {len(dec)} · no PDF (E5): {sum(r['retrieved'] != 'yes' for r in rows)} · "
                 f"waiting for human sign-off: {len(sign)}"]
    (VALID).mkdir(parents=True, exist_ok=True)
    (VALID / "fulltext_validation.md").write_text("\n".join(lines), encoding="utf-8")
    res = {"ref_screened": len(screened), "ref_kept": k, "sensitivity": sens, "gate": gate,
           "decided": len(dec), "signoff": len(sign)}
    log("fulltext_validate", **res)
    say("\n".join(lines))
    return res


def summarize() -> dict:
    """slr_data/06_full_text_screening/included.csv and the counts for the PRISMA full-text boxes."""
    rows = read_csv(SHEET)
    open_rows = [r["rid"] for r in rows if r["decision"] not in ("include", "exclude")]
    if open_rows:
        say(f"WARNING {len(open_rows)} rows have no decision yet (e.g. {open_rows[:3]}).")
    inc = [r for r in rows if r["decision"] == "include"]
    write_csv(FULLTEXT / "included.csv", inc, FIELDS)
    from .title_abstract_screening import surveys
    surveys()
    summary = {"sought": len(rows), "not_retrieved": sum(_not_retrieved(r) for r in rows), "pdf_unusable": sum(_bad_text(r) for r in rows), "included": len(inc),
               "excluded": dict(Counter(r["code"] for r in rows if r["decision"] == "exclude")),
               "human_signoffs": sum(bool(r["human_decision"]) for r in rows), "undecided": len(open_rows)}
    cut = config()["screening"]["quality_cut"]
    cand = sorted((r for r in inc if r.get("candidate") == "yes"),
                  key=lambda r: (-sum(int(r[k] or 0) for k in ("llm_r1", "llm_r2", "llm_r3")),   # relevance to RQ1-RQ3 first
                                 -int(r["llm_r3"] or 0), -float(r["quality_score"]), r["title"].lower()))
    write_csv(FULLTEXT / "candidates.csv", cand, FIELDS)          # ranked for human review
    summary |= {"quality_cut": cut, "candidates": len(cand), "candidates_ref_set": sum(r.get("ref_set") == "yes" for r in cand),
                "included_at_quality_score": {f">={c / 10:.1f}": sum(float(r["quality_score"] or 0) >= c / 10 for r in inc)
                                              for c in range(4, 10)}}
    write_json(FULLTEXT / "fulltext_summary.json", summary)
    log("fulltext", **summary)
    say(summary)
    return summary


# ------------------------------------------------------------------ paywalled PDFs: a page to fetch them by hand
def publisher(r: dict) -> str:
    d, u = r["doi"].lower(), r["url"].lower()
    for pre, name in (("10.1109", "IEEE"), ("10.1145", "ACM"), ("10.1016", "Elsevier"), ("10.1007", "Springer"),
                      ("10.3390", "MDPI"), ("10.18653", "ACL")):
        if d.startswith(pre):
            return name
    return "OpenReview" if "openreview.net" in u else ("other (DOI)" if d else "no DOI")


def links() -> None:
    """slr_data/06_full_text_screening/missing_pdfs.html: every missing PDF with a library link (EZproxy + DOI), a Google Scholar search,
    the file name to save it under, and a done tick (kept in the browser). Re-run `fulltext download` afterwards."""
    import html
    from urllib.parse import quote
    proxy = config()["screening"].get("library_proxy", "")
    rows = [r for r in read_csv(SHEET) if r["retrieved"] != "yes"]
    items = []
    for r in rows:
        main = (proxy + "https://doi.org/" + r["doi"]) if r["doi"] else (r["url"] if "openreview.net" in r["url"] or "arxiv.org" in r["url"]
                                                                       else (proxy + r["url"] if r["url"] else ""))
        items.append({"rid": r["rid"], "t": r["title"], "y": r["year"], "v": r["venue"], "p": publisher(r), "doi": r["doi"],
                      "main": main, "gs": "https://scholar.google.com/scholar?q=" + quote('"' + r["title"] + '"')})
    folder = str(PDFS.resolve())
    page = (Path(__file__).with_name("missing_pdfs.template.html")).read_text(encoding="utf-8")
    page = page.replace("__DATA__", json.dumps(items, ensure_ascii=False).replace("</", "<\\/")).replace("__FOLDER__", html.escape(folder))
    out = FULLTEXT / "missing_pdfs.html"
    out.write_text(page, encoding="utf-8")
    say(f"{len(items)} missing PDFs -> {rel(out)} (open it in Chrome; save each PDF into {folder})")
