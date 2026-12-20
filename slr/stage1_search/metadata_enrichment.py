"""Fill missing abstracts and years before the canonical filter.

A record is looked up when its abstract is shorter than enrich.min_abstract_chars or its year is missing: the
two fields the query and the period check depend on. Missing DOIs or arXiv ids alone are not looked up
(dedupe also matches on normalized titles). Lookups, cheapest first, each only filling EMPTY fields:

  1. arXiv API by arXiv id (100 ids per call)                                    free
  2. Crossref title search (query.bibliographic), accepted only if the normalized    free
     titles match (similarity >= enrich.title_match) and years agree within 1
  3. Semantic Scholar: by DOI / arXiv id (500 per call), else title match           free
     (same acceptance rule). Optional key: SEMANTIC_SCHOLAR_API_KEY
  4. OpenAlex by DOI or arXiv DOI (50 per call)                                   paid, about $0.001 a call
  5. OpenAlex title search, same acceptance rule                                  paid, $0.001 a record

Records found through OpenAlex itself skip steps 4-5 (OpenAlex would return the same record), and arXiv
records skip step 1. `enrich --free-only` (used by run.sh since 2026-11-28) stops after step 3: the OpenAlex
steps would have added at most ~585 lookups for records that, almost all, do not match the query anyway.
Every filled field is recorded in `enriched_from` (e.g. "crossref:doi,year").
All responses are cached in slr_data/02_enrichment/cache/enrich.jsonl, so a re-run (for example after the daily OpenAlex budget
ran out during steps 4-5) makes no repeat calls. Only records whose title has an agent, LLM or harness term
are looked up (q.title_signal): a record without an abstract and without such a title term is not kept by
`filter` anyway.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from ..core import (ENRICH, FIELDS, Stop, append_jsonl, arxiv_id, clean, config, contact_email, enriched_csv, get, log, norm_doi,
                   read_csv, read_jsonl, say, session, title_similarity, write_csv)
from .boolean_query import canonical
from .database_search import OPENALEX, openalex_lookup, openalex_params, openalex_record, parse_atom

CACHE = ENRICH / "cache" / "enrich.jsonl"
FILL = ("abstract", "year", "date", "doi", "arxiv_id", "venue", "openalex_id", "authors",
        "type", "language", "cited_by", "peer_reviewed")


class Cache:
    def __init__(self):
        self.d = {r["key"]: r["value"] for r in read_jsonl(CACHE)}

    def get(self, key):
        return self.d.get(key)

    def put(self, key, value):
        self.d[key] = value
        append_jsonl(CACHE, [{"key": key, "value": value}])


def needs(r: dict) -> bool:
    return len(r.get("abstract", "")) < config()["enrich"]["min_abstract_chars"] or not r.get("year")


def fill(r: dict, found: dict, via: str) -> None:
    got = [k for k in FILL if found.get(k) not in (None, "") and not r.get(k)]
    if found.get("peer_reviewed") == "yes" and r.get("peer_reviewed") == "no":
        got.append("peer_reviewed")                  # a preprint whose published version is known
    if "abstract" in got and len(found["abstract"]) < config()["enrich"]["min_abstract_chars"]:
        got.remove("abstract")
    if len(r.get("abstract", "")) < config()["enrich"]["min_abstract_chars"] and \
            len(found.get("abstract") or "") >= config()["enrich"]["min_abstract_chars"] and "abstract" not in got:
        got.append("abstract")                       # replace a stub abstract ("N/A", a sentence) with a real one
    for k in got:
        r[k] = clean(found[k])
    if "cited_by" in found and r.get("cited_by") in ("", None):
        r["cited_by"] = clean(found["cited_by"])
    if got:
        r["enriched_from"] = ";".join(x for x in (r.get("enriched_from"), f"{via}:{','.join(got)}") if x)


def accept(r: dict, title: str, year) -> bool:
    if title_similarity(r["title"], title) < config()["enrich"]["title_match"]:
        return False
    try:
        return not (r.get("year") and year) or abs(int(str(r["year"])[:4]) - int(str(year)[:4])) <= 1
    except ValueError:
        return True


def _crossref_fields(it: dict) -> dict:
    parts = (it.get("issued") or it.get("published") or {}).get("date-parts") or [[None]]
    y = parts[0][0] if parts and parts[0] else None
    return {"title": (it.get("title") or [""])[0], "doi": it.get("DOI", ""), "year": str(y or ""),
            "abstract": re.sub(r"<[^>]+>", " ", it.get("abstract") or ""),
            "venue": (it.get("container-title") or [""])[0],
            "authors": "; ".join(f"{a.get('given', '')} {a.get('family', '')}".strip() for a in it.get("author") or [])}


def _oa_doi(s, cache: Cache, dois: list[str]) -> None:
    dois = sorted({d for d in dois if d and cache.get(f"oa:{d}") is None})
    if dois:
        found = openalex_lookup(s, dois, "doi")
        for d in dois:
            w = found.get(d)
            cache.put(f"oa:{d}", {k: v for k, v in openalex_record(w).items() if k in FILL} if w else {})


def _dois(r: dict) -> list[str]:
    return [d for d in (norm_doi(r.get("doi")), f"10.48550/arxiv.{r['arxiv_id']}" if r.get("arxiv_id") else "") if d]


S2 = "https://api.semanticscholar.org/graph/v1/paper"
S2_FIELDS = "title,abstract,year,externalIds,venue,publicationDate"


def _s2_fields(p: dict | None) -> dict:
    if not p:
        return {}
    ext = p.get("externalIds") or {}
    return {"title": p.get("title") or "", "abstract": p.get("abstract") or "", "year": str(p.get("year") or ""),
            "date": p.get("publicationDate") or "", "doi": (ext.get("DOI") or "").lower(),
            "arxiv_id": ext.get("ArXiv") or "", "venue": p.get("venue") or ""}


def _s2_ids(r: dict) -> list[str]:
    ids = [f"DOI:{norm_doi(r['doi'])}"] if r.get("doi") else []
    return ids + ([f"ARXIV:{r['arxiv_id']}"] if r.get("arxiv_id") else [])


def semantic_scholar(s, cache: Cache, recs: list[dict]) -> None:
    """Free abstracts from Semantic Scholar: batch by DOI/arXiv id, then title match for records without ids.
    Best effort: Semantic Scholar throttles anonymous use, so if it keeps refusing, the rest of this step is
    skipped with a note (those records keep no abstract and are screened on their title)."""
    try:
        _semantic_scholar(s, cache, recs)
    except Stop as e:
        say(f"  Semantic Scholar unavailable, step skipped for the remaining records ({str(e)[:120]})")
    for r in recs:
        for x in _s2_ids(r):
            fill(r, cache.get(f"s2:{x}") or {}, "semanticscholar")
        if not _s2_ids(r):
            fill(r, cache.get(f"s2t:{r['title'].lower()}") or {}, "semanticscholar-title")


def _semantic_scholar(s, cache: Cache, recs: list[dict]) -> None:
    key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    hdr = {"x-api-key": key} if key else None
    ids = sorted({i for r in recs for i in _s2_ids(r)} - {k[3:] for k in cache.d if k.startswith("s2:")})
    for n, i in enumerate(range(0, len(ids), 500)):
        chunk = ids[i:i + 500]
        resp = get(s, f"{S2}/batch", {"fields": S2_FIELDS}, tries=5, pause=1.1, json_body={"ids": chunk}, headers=hdr)
        papers = resp.json() if resp else []
        if not isinstance(papers, list) or len(papers) != len(chunk):
            raise Stop(f"Semantic Scholar batch returned an unexpected answer: {str(papers)[:200]}")
        for x, p in zip(chunk, papers):
            cache.put(f"s2:{x}", _s2_fields(p))
        found = sum(1 for p in papers if p)
        with_abs = sum(1 for p in papers if p and p.get("abstract"))
        say(f"  Semantic Scholar batch {n + 1}: {len(chunk)} ids, {found} found, {with_abs} with abstract")
    for r in recs:
        for x in _s2_ids(r):
            fill(r, cache.get(f"s2:{x}") or {}, "semanticscholar")
    for n, r in enumerate([r for r in recs if needs(r) and not _s2_ids(r)], 1):
        k = f"s2t:{r['title'].lower()}"
        hit = cache.get(k)
        if hit is None:
            resp = get(s, f"{S2}/search/match", {"query": r["title"][:300], "fields": S2_FIELDS}, tries=4, pause=1.1,
                       headers=hdr)
            cands = [_s2_fields(p) for p in ((resp.json().get("data") if resp else None) or [])]
            hit = next((c for c in cands if accept(r, c["title"], c["year"])), {})
            cache.put(k, hit)
            if n % 100 == 0:
                say(f"  Semantic Scholar: {n} titles matched")


def enrich_records(recs: list[dict], s=None, gate: bool = True, paid: bool = True) -> dict:
    """gate=False looks up every record that needs it (used for the ref set, whose titles need not match).
    paid=False runs only the free lookups (arXiv, Crossref)."""
    cfg, q, cache = config()["enrich"], canonical(), Cache()
    todo = [r for r in recs if needs(r) and (not gate or q.title_signal(r["title"]))]
    s = s or session()
    stats = {"needed": len(todo)}
    left = lambda: [r for r in todo if needs(r) and r.get("title")]          # noqa: E731

    if cfg.get("arxiv"):                                               # 1. arXiv by id
        mine = [r for r in todo if r.get("arxiv_id") and r.get("source") != "arxiv"]
        ids = sorted({r["arxiv_id"] for r in mine} - {k[6:] for k in cache.d if k.startswith("arxiv:")})
        for i in range(0, len(ids), 100):
            _, entries = parse_atom(get(s, "https://export.arxiv.org/api/query",
                                        {"id_list": ",".join(ids[i:i + 100]), "max_results": 100}, pause=3.1).text)
            got = {e["arxiv_id"]: {k: e[k] for k in FILL} for e in entries}
            for a in ids[i:i + 100]:
                cache.put(f"arxiv:{a}", got.get(a, {}))
        for r in mine:
            fill(r, cache.get(f"arxiv:{r['arxiv_id']}") or {}, "arxiv")

    if cfg.get("crossref"):                                            # 2. Crossref title search
        for n, r in enumerate(left(), 1):
            key = f"cr:{r['title'].lower()}"
            hit = cache.get(key)
            if hit is None:
                resp = get(s, "https://api.crossref.org/works",
                           {"query.bibliographic": r["title"][:300], "rows": 5, "mailto": contact_email() or None,
                            "select": "DOI,title,abstract,issued,published,container-title,author"}, pause=0.2)
                items = [_crossref_fields(it) for it in (resp.json()["message"]["items"] if resp else [])]
                hit = next((it for it in items if accept(r, it["title"], it["year"])), {})
                cache.put(key, hit)
                if n % 500 == 0:
                    say(f"  Crossref: {n} titles looked up")
            fill(r, hit, "crossref")

    if cfg.get("semantic_scholar"):                                    # 3. Semantic Scholar
        semantic_scholar(s, cache, left())

    if cfg.get("openalex") and paid:                                   # 4-5. OpenAlex (paid)
        rest = [r for r in left() if r.get("source") != "openalex"]
        _oa_doi(s, cache, [d for r in rest for d in _dois(r)])        # 4. OpenAlex by DOI
        for r in rest:
            for d in _dois(r):
                fill(r, cache.get(f"oa:{d}") or {}, "openalex")
        for r in [r for r in rest if needs(r)]:                        # 5. OpenAlex title search
            key = f"oat:{r['title'].lower()}"
            hit = cache.get(key)
            if hit is None:
                res = get(s, OPENALEX, openalex_params(**{"search.title": r["title"][:250], "per-page": 5})).json()
                cands = [openalex_record(w) for w in res.get("results", [])]
                best = next((c for c in cands if accept(r, c["title"], c["year"])), None)
                hit = {k: v for k, v in best.items() if k in FILL} if best else {}
                cache.put(key, hit)
            fill(r, hit, "openalex-title")

    for r in todo:
        if not r.get("arxiv_id") and r.get("doi"):
            r["arxiv_id"] = arxiv_id(r["doi"])
    stats["filled"] = sum(1 for r in todo if r.get("enriched_from"))
    stats["still_missing_abstract"] = sum(1 for r in todo if len(r.get("abstract", "")) < cfg["min_abstract_chars"])
    return stats


def enrich_run(path: Path, paid: bool = True) -> Path:
    recs = read_csv(path)
    stats = enrich_records(recs, paid=paid)
    stats["openalex_lookups"] = bool(paid and config()["enrich"].get("openalex"))
    out = write_csv(enriched_csv(path), recs, FIELDS)
    log("enrich", run=path.stem, **stats)
    say(f"[enrich] {path.stem}: {stats}")
    return out
