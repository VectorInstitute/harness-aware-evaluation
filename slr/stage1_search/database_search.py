"""Database searches. Each source writes immutable raw files plus one normalized CSV of server hits.

    slr_data/01_collection/raw/<source>/<run_id>/...        exactly what the server returned
    slr_data/01_collection/runs/<run_id>.csv              normalized records (core.FIELDS), input to `enrich` and `filter`
    slr_data/logs/search_log.csv                   one row per run

Server-side queries are supersets; `filter` applies the canonical query locally to every source.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from .. import bibtex as bib
from ..core import (FIELDS, FULLTEXT, RAW, SCREEN, SNAPSHOTS, Stop, arxiv_id, clean, config, get, log, log_search,
                   new_dir, norm_doi, norm_title, now, period, read_csv, rel, run_csv, say, session, sha256,
                   write_csv, write_json)
from .boolean_query import canonical


def record(source: str, source_id: str, **kw) -> dict:
    r = {k: "" for k in FIELDS}
    r.update(record_id=f"{source}:{source_id}", source=source, source_id=source_id, retrieved_at=now())
    r.update({k: clean(v) for k, v in kw.items() if k in FIELDS})
    r["doi"] = norm_doi(r["doi"])
    r["arxiv_id"] = r["arxiv_id"] or arxiv_id(r["doi"])
    return r


def finish(source: str, run_id: str, records: list[dict], raw_dir: Path, server_query: str, filters: str = "",
           notes: str = "") -> Path:
    uniq = list({r["record_id"]: {**r, "run_id": run_id} for r in records}.values())
    out = write_csv(run_csv(run_id), uniq, FIELDS)
    start, end = period()
    log_search(run_id=run_id, source=source, date_run=now(), search_date=end, period=f"{start}..{end}",
               server_query=server_query, filters=filters, n_server=len(uniq), raw_dir=rel(raw_dir),
               raw_sha256=sha256(raw_dir), notes=notes)
    log("search", source=source, run_id=run_id, n=len(uniq))
    say(f"[{source}] {len(uniq)} records -> {rel(out)}")
    return out


def _or(terms, quote) -> str:
    return " OR ".join(quote(t) for t in terms)


# ------------------------------------------------------------------ arXiv
ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom",
        "os": "http://a9.com/-/spec/opensearch/1.1/"}


def parse_atom(text: str) -> tuple[int, list[dict]]:
    root = ET.fromstring(text)
    total = int(root.findtext("os:totalResults", "0", ATOM))
    out = []
    for e in root.findall("a:entry", ATOM):
        raw = e.findtext("a:id", "", ATOM)
        aid = arxiv_id(raw)
        if not aid:
            continue
        pub = e.findtext("a:published", "", ATOM)[:10]
        out.append(record("arxiv", aid, arxiv_id=aid, doi=e.findtext("arxiv:doi", "", ATOM),
                          title=e.findtext("a:title", "", ATOM), abstract=e.findtext("a:summary", "", ATOM),
                          authors="; ".join(clean(a.findtext("a:name", "", ATOM)) for a in e.findall("a:author", ATOM)),
                          year=pub[:4], date=pub, venue=e.findtext("arxiv:journal_ref", "", ATOM) or "arXiv",
                          url=f"https://arxiv.org/abs/{aid}", type="preprint",
                          peer_reviewed="yes" if e.findtext("arxiv:journal_ref", "", ATOM) else "no",
                          keywords="; ".join(c.get("term", "") for c in e.findall("a:category", ATOM))))
    return total, out


def search_arxiv(run_id: str | None = None, dry_run: bool = False) -> Path | None:
    """arXiv, searched locally with the canonical query, in two parts that use the same matcher:
    (1) arXiv's official metadata snapshot (Cornell University on Kaggle: every paper, with title, abstract,
        categories and version dates), downloaded once to snapshots/;
    (2) arXiv's OAI-PMH feed (oaipmh.arxiv.org, arXiv's interface for bulk metadata) for every record changed
        from a week before the newest snapshot paper until today.
    Only papers whose version 1 falls in the period are kept. The OAI-PMH part is resumable."""
    start, end = period()
    if dry_run:
        say(f"arXiv: snapshot + OAI-PMH top-up, canonical query applied locally, version-1 date in {start}..{end}")
        return None
    run_id = run_id or f"arxiv_{end}"
    if (run_csv(run_id)).exists():
        raise Stop(f"run {run_id} is finished. Raw outputs are never overwritten; use another --run-id.")
    raw = RAW / "arxiv" / run_id
    raw.mkdir(parents=True, exist_ok=True)
    cfg = config()["sources"]["arxiv"]
    rev, snap = arxiv_snapshot()
    found, stats = scan_snapshot(snap, start, end)
    say(f"  snapshot downloaded {rev}: {stats['scanned']} papers, {stats['in_period']} first posted in the period, "
        f"{len(found)} match the query; newest paper {stats['newest']}")
    lo = max(dt.date.fromisoformat(start), dt.date.fromisoformat(stats["newest"]) -
             dt.timedelta(days=cfg.get("topup_overlap_days", 7)))
    top, tstats = oai_topup(raw, lo, start, end)
    say(f"  OAI-PMH top-up from {lo}: {tstats['scanned']} records, {tstats['in_period']} first posted in the period, "
        f"{len(top)} match the query")
    write_json(raw / "snapshot_manifest.json", {"dataset": "kaggle.com/datasets/Cornell-University/arxiv",
               "downloaded": rev, "file": KAGGLE_FILE, "sha256": sha256_file(snap), "snapshot": stats,
               "oai_pmh": {"base": OAI, "from": str(lo), **tstats}})
    recs = {r["record_id"]: r for r in found}
    recs.update({r["record_id"]: r for r in top})                    # the OAI-PMH copy is newer
    return finish("arxiv", run_id, list(recs.values()), raw,
                  f"arXiv metadata snapshot (Cornell-University/arxiv, Kaggle, downloaded {rev}) + OAI-PMH records "
                  f"changed since {lo}; canonical query applied locally", "categories=all; period = date of version 1")


def _match(q, pre, st: dict, start: str, end: str, aid: str, title: str, abstract: str, authors: str,
           cats: str, jref: str, doi: str, v1: str) -> dict | None:
    """The single matcher for both arXiv parts: period by version-1 date, then the canonical query."""
    st["scanned"] += 1
    if v1 > st.get("newest", ""):
        st["newest"] = v1
    if not (start <= v1 <= end):
        return None
    st["in_period"] += 1
    title, abstract, jref = clean(title), clean(abstract), clean(jref)
    if pre is not None and not pre.search(f"{title} {abstract} {cats}"):
        return None
    kw = "; ".join((cats or "").split())
    if not q(title, abstract, kw):
        return None
    return record("arxiv", aid, arxiv_id=aid, doi=doi or "", title=title, abstract=abstract, authors=authors,
                  year=v1[:4], date=v1, venue=jref or "arXiv", url=f"https://arxiv.org/abs/{aid}", type="preprint",
                  peer_reviewed="yes" if jref else "no", keywords=kw)


OAI = "https://oaipmh.arxiv.org/oai"
OAI_NS = {"o": "http://www.openarchives.org/OAI/2.0/", "a": "http://arxiv.org/OAI/arXiv/"}


def oai_topup(raw: Path, lo: dt.date, start: str, end: str) -> tuple[list[dict], dict]:
    """ListRecords (metadataPrefix=arXiv, all sets) from `lo`, no `until` (arXiv's advice). Pages are saved as they
    arrive with the resumption token, so an interrupted run continues. 5 s between pages."""
    done, state = raw / "oai.done", raw / "oai.token"
    s = session()
    if not done.exists():
        token = state.read_text().strip() if state.exists() else ""
        n = len(list(raw.glob("oai_*.xml")))
        while True:
            params = {"verb": "ListRecords", "resumptionToken": token} if token else \
                     {"verb": "ListRecords", "metadataPrefix": "arXiv", "from": str(lo)}
            text = get(s, OAI, params, pause=5, tries=8, ok=(200,)).text
            root = ET.fromstring(text)
            err = root.find("o:error", OAI_NS)
            if err is not None and err.get("code") == "badResumptionToken":     # tokens expire daily: start again
                for f in raw.glob("oai_*.xml"):
                    f.rename(f.with_suffix(".stale"))
                token, n = "", 0
                continue
            if err is not None and err.get("code") != "noRecordsMatch":
                raise Stop(f"OAI-PMH error {err.get('code')}: {err.text}")
            (raw / f"oai_{n:05d}.xml").write_text(text, encoding="utf-8")
            n += 1
            rt = root.find(".//o:resumptionToken", OAI_NS)
            token = (rt.text or "").strip() if rt is not None else ""
            state.write_text(token)
            if n == 1 or n % 10 == 0:
                size = rt.get("completeListSize", "?") if rt is not None else "?"
                say(f"  OAI-PMH page {n}: {rt.get('cursor', '?') if rt is not None else '?'} of {size} records")
            if not token:
                break
        done.write_text(now())
    q, pre = canonical(), canonical().prefilter()
    out, st = [], {"scanned": 0, "in_period": 0}
    for f in sorted(raw.glob("oai_*.xml")):
        for rec in ET.fromstring(f.read_text(encoding="utf-8")).iter(f"{{{OAI_NS['o']}}}record"):
            h = rec.find("o:header", OAI_NS)
            m = rec.find(".//a:arXiv", OAI_NS)
            if (h is not None and h.get("status") == "deleted") or m is None:
                continue
            t = lambda tag: m.findtext(f"a:{tag}", "", OAI_NS)
            authors = "; ".join(clean(f"{a.findtext('a:forenames', '', OAI_NS)} {a.findtext('a:keyname', '', OAI_NS)}")
                                for a in m.findall("a:authors/a:author", OAI_NS))
            r = _match(q, pre, st, start, end, t("id"), t("title"), t("abstract"), authors, t("categories"),
                       t("journal-ref"), t("doi"), t("created")[:10])
            if r:
                out.append(r)
    st.pop("newest", None)
    return out, st


KAGGLE_FILE = "arxiv-metadata-oai-snapshot.json"


def arxiv_snapshot() -> tuple[str, Path]:
    """The newest downloaded copy of arXiv's official metadata dataset (Cornell University, on Kaggle:
    kaggle.com/datasets/Cornell-University/arxiv), at snapshots/kaggle-arxiv/<download date>/. Returns the
    folder name (the download date) and the file."""
    root = SNAPSHOTS / "kaggle-arxiv"
    found = sorted(root.glob(f"*/{KAGGLE_FILE}"))
    if not found:
        raise Stop(f"arXiv metadata not downloaded yet. Download it from kaggle.com/datasets/Cornell-University/arxiv "
                   f"and put {KAGGLE_FILE} in {rel(root)}/<YYYY-MM-DD>/ (see README, 'arXiv snapshot').")
    return found[-1].parent.name, found[-1]


def _v1_date(versions) -> str:
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(versions[0]["created"]).date().isoformat()
    except (TypeError, ValueError, IndexError, KeyError):
        return ""


def scan_snapshot(path: Path, start: str, end: str) -> tuple[list[dict], dict]:
    """Apply the canonical query to every snapshot paper whose version 1 falls in [start, end]."""
    q, pre = canonical(), canonical().prefilter()
    out, st = [], {"scanned": 0, "in_period": 0, "newest": start}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            authors = re.sub(r"\s*(,|\band\b)\s*", "; ", clean(row.get("authors")))
            r = _match(q, pre, st, start, end, row["id"], row.get("title"), row.get("abstract"), authors,
                       row.get("categories") or "", row.get("journal-ref"), row.get("doi"), _v1_date(row.get("versions")))
            if r:
                out.append(r)
            if st["scanned"] % 500_000 == 0:
                say(f"  scanned {st['scanned']} papers, {len(out)} matches")
    return out, st


def sha256_file(p: Path) -> str:
    """SHA-256 of one file, cached next to it (snapshot files are large and never change)."""
    import hashlib
    cache = p.with_suffix(p.suffix + ".sha256")
    if cache.exists():
        return cache.read_text().strip()
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 22), b""):
            h.update(block)
    cache.write_text(h.hexdigest())
    return h.hexdigest()


# ------------------------------------------------------------------ OpenAlex
OPENALEX = "https://api.openalex.org/works"


def openalex_params(**p) -> dict:
    key = os.environ.get("OPENALEX_API_KEY")
    if not key:
        raise Stop("export OPENALEX_API_KEY=... (free at openalex.org/settings/api; required since Feb 2026).")
    return {"api_key": key, **p}


def openalex_record(w: dict, source: str = "openalex") -> dict:
    inv = w.get("abstract_inverted_index") or {}
    words = {i: wd for wd, idx in inv.items() for i in idx}
    loc = w.get("primary_location") or {}
    oid = (w.get("id") or "").rsplit("/", 1)[-1]
    aid = arxiv_id(w.get("doi")) or next((arxiv_id(l.get("landing_page_url")) for l in w.get("locations") or []
                                          if arxiv_id(l.get("landing_page_url"))), "")
    return record(source, oid, openalex_id=oid, doi=w.get("doi"), arxiv_id=aid,
                  title=w.get("title") or w.get("display_name"),
                  abstract=" ".join(words[i] for i in sorted(words)),
                  authors="; ".join(clean((a.get("author") or {}).get("display_name")) for a in w.get("authorships") or []),
                  year=w.get("publication_year"), date=w.get("publication_date"),
                  venue=(loc.get("source") or {}).get("display_name"), url=loc.get("landing_page_url") or w.get("id"),
                  keywords="; ".join(k.get("display_name", "") for k in w.get("keywords") or []),
                  type=w.get("type"), language=w.get("language"), cited_by=w.get("cited_by_count"),
                  peer_reviewed=peer_reviewed(w))


def peer_reviewed(w: dict) -> str:
    """'yes' if any OpenAlex location is a journal or conference (published version), else 'no'."""
    for loc in [w.get("primary_location") or {}] + list(w.get("locations") or []):
        if ((loc.get("source") or {}).get("type") in ("journal", "conference")
                and loc.get("version") in (None, "publishedVersion", "acceptedVersion")):
            return "yes"
    return "no"


OPENALEX_SELECT = ("id,doi,title,display_name,publication_year,publication_date,abstract_inverted_index,authorships,"
                   "primary_location,locations,keywords,type,language,cited_by_count")


def openalex_pages(s, params: dict, raw_dir: Path, name: str):
    """All pages of one search, saved 10 pages per file as they arrive. Resumable: if the budget runs out or the
    connection drops, the next run reloads the saved files and continues from the saved cursor."""
    state = raw_dir / f"{name}.cursor"
    done = raw_dir / f"{name}.done"
    raw = [p for f in sorted(raw_dir.glob(f"{name}_*.json")) for p in json.loads(f.read_text())]
    for js in raw:
        yield from js.get("results", [])
    if done.exists():
        say(f"  branch {name}: already downloaded ({len(raw)} pages), reused")
        return
    if raw and not state.exists():
        raise Stop(f"{raw_dir} has pages for {name} but no saved cursor; cannot resume safely. Use another --run-id.")
    cursor = state.read_text().strip() if state.exists() else "*"
    if raw:
        say(f"  branch {name}: resuming after page {len(raw)}")
    chunk = []
    while cursor:
        # pause: OpenAlex allows 2 requests/s for searches with more than 5 boolean operators
        js = get(s, OPENALEX, openalex_params(**params, cursor=cursor, select=OPENALEX_SELECT,
                                              **{"per-page": 200}), pause=0.6).json()
        chunk.append(js)
        n = len(raw) + len(chunk)
        meta = js.get("meta") or {}
        if n == 1 or n % 10 == 0:
            say(f"  OpenAlex {name} page {n}: {meta.get('count', '?')} matching records in total")
        yield from js.get("results", [])
        cursor = meta.get("next_cursor") if js.get("results") else None
        if len(chunk) == 10 or not cursor:
            write_json(raw_dir / f"{name}_{len(raw):05d}.json", chunk)
            raw += chunk
            chunk = []
            state.write_text(cursor or "")
    done.write_text(now())


def openalex_branches() -> dict[str, dict]:
    """Superset of the canonical query as three OpenAlex searches (unioned). search.title_and_abstract and
    search.title are combined with AND inside one request, so each title condition needs its own request."""
    c = config()["sources"]["openalex"]
    q = lambda t: f'"{t}"' if re.search(r"[\s\-]", t) else t
    agent = f"({_or(c['agent'], q)} OR (({_or(c['llm'], q)}) AND ({_or(c['agent_word'], q)})))"
    anyterm = f"({_or(c['agent'] + c['llm'] + c['agent_word'], q)})"
    return {
        "harness": {"search.title_and_abstract": f"({_or(c['harness'], q)}) AND {anyterm}"},
        "evaluation_title": {"search.title_and_abstract": agent, "search.title": _or(c["evaluation_title"], q)},
        "factor_title": {"search.title_and_abstract": agent, "search.title": _or(c["factor_title"], q)},
    }


def search_openalex(run_id: str | None = None, dry_run: bool = False) -> Path | None:
    branches = openalex_branches()
    if dry_run:
        for k, v in branches.items():
            say(f"[{k}] " + "  &  ".join(f"{p}={x}" for p, x in v.items()))
        return None
    start, end = period()
    run_id = run_id or f"openalex_{end}"
    if (run_csv(run_id)).exists():
        raise Stop(f"run {run_id} is finished. Raw outputs are never overwritten; use another --run-id.")
    raw_dir = RAW / "openalex" / run_id                       # unfinished run: resumed, not restarted
    raw_dir.mkdir(parents=True, exist_ok=True)
    s, recs, flt = session(), {}, f"from_publication_date:{start},to_publication_date:{end}"
    for name, params in branches.items():
        if any(len(v) > 3000 for v in params.values()):
            raise Stop(f"OpenAlex branch {name} is too long for one URL; shorten its term list.")
        n = 0
        for w in openalex_pages(s, {**params, "filter": flt}, raw_dir, name):
            r = openalex_record(w)
            recs.setdefault(r["record_id"], r)
            n += 1
        say(f"  branch {name}: {n} records ({len(recs)} unique so far)")
    query = " || ".join(f"[{k}] " + " & ".join(f"{p}={x}" for p, x in v.items()) for k, v in branches.items())
    return finish("openalex", run_id, list(recs.values()), raw_dir, query, f"filter={flt}; union of 3 branches")


def openalex_lookup(s, ids: list[str], key: str = "doi") -> dict[str, dict]:
    """Batch lookup (50 per call) by doi | openalex | arXiv id. Returns {id: work}."""
    out = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        vals = [f"10.48550/arxiv.{x}" for x in chunk] if key == "arxiv" else chunk
        field = "doi" if key in ("doi", "arxiv") else "openalex"
        js = get(s, OPENALEX, openalex_params(filter=f"{field}:{'|'.join(vals)}", **{"per-page": 50})).json()
        for w in js.get("results", []):
            if key == "openalex":
                out[w["id"].rsplit("/", 1)[-1]] = w
            else:
                d = norm_doi(w.get("doi"))
                out[arxiv_id(d) if key == "arxiv" else d] = w
    return out


def snowball(start_from: str = "both", round_no: int = 1, direction: str = "both", run_id: str | None = None) -> Path:
    """Citation searching via OpenAlex: backward (reference lists) and forward (citing papers).
    Starting points: included studies, the surveys excluded with E7 (slr_data/05_title_abstract_screening/surveys.csv), or both.
    Results are saved in slr_data/01_collection/runs/snowball_*.csv and go to screening without the query filter
    (PRISMA 'other methods: citation searching')."""
    _, end = period()
    run_id = run_id or f"snowball_r{round_no}_{end}"
    files = {"included": ["included.csv"], "surveys": ["surveys.csv"], "both": ["included.csv", "surveys.csv"]}[start_from]
    inc = [r for f in files for r in read_csv((FULLTEXT if f == "included.csv" else SCREEN) / f)]
    if not inc:
        raise Stop(f"no starting papers in {' or '.join(files)}.")
    raw_dir = new_dir(RAW / "snowball" / run_id)
    s, raw, recs = session(), [], []
    by_doi = openalex_lookup(s, [norm_doi(r["doi"]) for r in inc if r.get("doi")], "doi")
    by_ax = openalex_lookup(s, [r["arxiv_id"] for r in inc if r.get("arxiv_id") and not r.get("doi")], "arxiv")
    seeds = []
    for r in inc:
        w = by_doi.get(norm_doi(r.get("doi"))) or by_ax.get(r.get("arxiv_id", ""))
        if w is None and r.get("title"):
            res = get(s, OPENALEX, openalex_params(**{"search.title": r["title"][:250], "per-page": 1})).json()["results"]
            w = res[0] if res and norm_title(res[0].get("title")) == norm_title(r["title"]) else None
        if w is None:
            say(f"WARNING unresolved in OpenAlex: {r.get('title', '')[:80]}")
            continue
        seeds.append(w)
    for w in seeds:
        oid = w["id"].rsplit("/", 1)[-1]
        if direction in ("both", "backward"):
            refs = [x.rsplit("/", 1)[-1] for x in w.get("referenced_works") or []]
            for ref in openalex_lookup(s, refs, "openalex").values():
                recs.append({**openalex_record(ref, "snowball"), "keywords": f"backward_from={oid}"})
        if direction in ("both", "forward"):
            for cit in openalex_pages(s, {"filter": f"cites:{oid}"}, raw):
                recs.append({**openalex_record(cit, "snowball"), "keywords": f"forward_from={oid}"})
    write_json(raw_dir / "seeds.json", seeds)
    for i in range(0, len(raw), 25):
        write_json(raw_dir / f"pages_{i:05d}.json", raw[i:i + 25])
    return finish("snowball", run_id, recs, raw_dir, f"{direction} citations of {len(seeds)} papers ({start_from})",
                  f"round={round_no}")


# ------------------------------------------------------------------ OpenReview
def openreview_clients():
    import openreview
    user, pw = os.environ.get("OPENREVIEW_USERNAME"), os.environ.get("OPENREVIEW_PASSWORD")
    kw = {"username": user, "password": pw} if user and pw else {}
    v2 = openreview.api.OpenReviewClient(baseurl="https://api2.openreview.net", **kw)
    try:   # reuse the v2 login so the email code is asked only once
        v1 = openreview.Client(baseurl="https://api.openreview.net", token=v2.token) if kw else \
            openreview.Client(baseurl="https://api.openreview.net")
    except Exception:
        v1 = openreview.Client(baseurl="https://api.openreview.net", **kw) if kw else None
    return v2, v1


NOT_ACCEPTED = re.compile(r"submitted to|withdrawn|desk.?reject|rejected", re.I)


def is_accepted(note) -> bool:
    """Old API-v1 venues give every submission content.venueid == venue; their `venue` text tells accepted
    ("ICLR 2022 Poster") from not accepted ("Submitted to ICLR 2022"). Applied to every venue as a safeguard."""
    c = note.content or {}
    return not NOT_ACCEPTED.search(str(_val(c, "venue") or "")) and \
        not NOT_ACCEPTED.search(str(_val(c, "venueid") or "").rsplit("/", 1)[-1].replace("_", " "))


def _val(c: dict, k: str):
    v = c.get(k)
    return v.get("value") if isinstance(v, dict) else v


def openreview_accepted(v2, v1, venue: str) -> tuple[str, list]:
    """Accepted papers carry content.venueid == venue. Old API-v1 venues fall back to Accept decisions."""
    for api, client in (("v2", v2), ("v1", v1)):
        if client is None:
            continue
        try:
            notes = client.get_all_notes(content={"venueid": venue})
        except Exception as e:
            if "ChallengeRequired" in str(e) or "429" in str(e):
                raise Stop("OpenReview is asking for a human verification challenge (anonymous API use is blocked). "
                           "Set OPENREVIEW_USERNAME and OPENREVIEW_PASSWORD (your OpenReview account) in the "
                           "terminal and wait ~15 minutes after a 429 before retrying.") from None
            say(f"WARNING {venue} [{api}]: {e}")
            notes = []
        notes = [n for n in notes if is_accepted(n)]
        if notes:
            return api, notes
    if v1 is not None:
        for inv in (f"{venue}/-/Blind_Submission", f"{venue}/-/Submission"):
            try:
                subs = v1.get_all_notes(invitation=inv, details="directReplies")
            except Exception:
                continue
            acc = [n for n in subs if any(rep.get("invitation", "").endswith("Decision") and
                                          "accept" in str((rep.get("content") or {}).get("decision", "")).lower()
                                          for rep in (n.details or {}).get("directReplies", []))]
            if acc:
                return "v1-decisions", acc
    return "none", []


def list_venues(pattern: str) -> list[str]:
    v2, _ = openreview_clients()
    return sorted(v for v in v2.get_group(id="venues").members if pattern.lower() in v.lower())


def check_venues() -> None:
    """For each configured venue: is the id an OpenReview venue, and how many accepted papers does it return?
    Unknown ids get the closest existing ids as suggestions. Output also goes to slr_data/logs/venues_check.txt."""
    from ..core import LOGS
    v2, v1 = openreview_clients()
    known = set(v2.get_group(id="venues").members)
    lines = []
    for venue in config()["sources"]["openreview"]["venues"]:
        api, notes = openreview_accepted(v2, v1, venue)
        status = "OK" if notes else ("ID EXISTS, 0 accepted" if venue in known else "UNKNOWN ID")
        line = f"{status:22s} {venue}  accepted={len(notes)} ({api})"
        if not notes:
            conf, year = venue.split("/")[0], (re.search(r"20\d\d", venue) or [""])[0]
            sugg = sorted(k for k in known if k.startswith(conf) and year in k and "Workshop" not in k)
            line += "\n" + "\n".join(f"{'':22s}   try: {k}" for k in sugg[:8])
        lines.append(line)
        say(line)
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "venues_check.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def search_openreview(run_id: str | None = None) -> Path:
    _, end = period()
    run_id = run_id or f"openreview_{end}"
    raw = new_dir(RAW / "openreview" / run_id)
    v2, v1 = openreview_clients()
    recs, counts = [], []
    for venue in config()["sources"]["openreview"]["venues"]:
        api, notes = openreview_accepted(v2, v1, venue)
        counts.append(f"{venue}={len(notes)}({api})")
        if not notes:
            say(f"WARNING 0 accepted papers for {venue}: fix the venue id (python -m slr venues ...).")
        write_json(raw / (venue.replace("/", "__") + ".json"), [n.to_json() for n in notes])
        year = (re.search(r"20\d\d", venue) or [""])[0]
        for n in notes:
            c = n.content or {}
            ts = getattr(n, "pdate", None) or getattr(n, "cdate", None)
            date = dt.datetime.fromtimestamp(ts / 1000, dt.timezone.utc).date().isoformat() if ts else ""
            a, k = _val(c, "authors") or [], _val(c, "keywords") or []
            recs.append(record("openreview", n.id, title=_val(c, "title"), abstract=_val(c, "abstract"),
                               type="article", peer_reviewed="yes",
                               authors="; ".join(a) if isinstance(a, list) else a, year=date[:4] or year, date=date,
                               venue=_val(c, "venue") or venue, url=f"https://openreview.net/forum?id={n.id}",
                               keywords="; ".join(k) if isinstance(k, list) else k))
        say(f"  {venue} [{api}]: {len(notes)}")
    return finish("openreview", run_id, recs, raw, "accepted notes (content.venueid) of configured venues",
                  "; ".join(counts))


# ------------------------------------------------------------------ ACL Anthology
ACL_DUMP = "https://aclanthology.org/anthology+abstracts.bib.gz"


def search_acl(run_id: str | None = None, bib_path: str | None = None) -> Path:
    start, end = period()
    run_id = run_id or f"acl_{end}"
    raw = new_dir(RAW / "acl" / run_id)
    dump = raw / "anthology+abstracts.bib.gz"
    if bib_path:
        src = Path(bib_path).expanduser()
        if src.suffix == ".gz":
            shutil.copyfile(src, dump)
        else:
            with open(src, "rb") as fi, gzip.open(dump, "wb") as fo:
                shutil.copyfileobj(fi, fo)
    else:
        with session().get(ACL_DUMP, stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(dump, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
    entries = bib.parse_bibtex(gzip.open(dump, "rt", encoding="utf-8", errors="replace").read())
    y0 = int(start[:4])
    recs = [record("acl", e["ID"], doi=e.get("doi"), title=e.get("title"), abstract=e.get("abstract"),
                   authors="; ".join(x.strip() for x in e.get("author", "").split(" and ") if x.strip()),
                   year=e.get("year", "")[:4], venue=e.get("booktitle") or e.get("journal"), url=e.get("url"),
                   type="article", peer_reviewed="yes",
                   arxiv_id=arxiv_id(e.get("eprint")) if "arxiv" in e.get("archiveprefix", "").lower() else "")
            for e in entries
            if e["ENTRYTYPE"] not in ("proceedings", "book") and e.get("year", "0")[:4].isdigit()
            and int(e["year"][:4]) >= y0]
    return finish("acl", run_id, recs, raw, f"full dump {bib_path or ACL_DUMP}", f"year>={y0}")


# ------------------------------------------------------------------ manual exports and grey literature
CSV_COLUMNS = {
    "title": ["Document Title", "Title", "title", "Article Title"], "abstract": ["Abstract", "abstract"],
    "authors": ["Authors", "Author full names", "authors", "Author"], "year": ["Publication Year", "Year", "year"],
    "doi": ["DOI", "doi"], "venue": ["Publication Title", "Source title", "Source Title", "venue", "Journal"],
    "keywords": ["Author Keywords", "Index Keywords", "IEEE Terms", "keywords"],
    "url": ["PDF Link", "Link", "url", "URL"], "date": ["Online Date", "date"],
}


def _rows_from_file(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace").lstrip("﻿")
    ext = path.suffix.lower()
    if ext in (".bib", ".bibtex"):
        for e in bib.parse_bibtex(text):
            yield {"title": e.get("title"), "abstract": e.get("abstract"), "year": e.get("year"), "doi": e.get("doi"),
                   "authors": "; ".join(x.strip() for x in e.get("author", "").split(" and ") if x.strip()),
                   "venue": e.get("booktitle") or e.get("journal"), "keywords": e.get("keywords"),
                   "url": e.get("url"), "arxiv_id": arxiv_id(e.get("eprint"))}
    elif ext in (".ris", ".txt"):
        for e in bib.parse_ris(text):
            yield {"title": e.get("TI") or e.get("T1"), "abstract": e.get("AB") or e.get("N2"),
                   "authors": "; ".join(e.get("AU", []) or e.get("A1", [])), "year": (e.get("PY") or e.get("Y1", ""))[:4],
                   "doi": e.get("DO"), "venue": e.get("T2") or e.get("JO") or e.get("JF"),
                   "keywords": "; ".join(e.get("KW", [])), "url": e.get("UR")}
    elif ext == ".csv":
        for row in csv.DictReader(io.StringIO(text)):
            yield {k: next((row[c] for c in cols if row.get(c)), "") for k, cols in CSV_COLUMNS.items()}
    else:
        raise Stop(f"unknown export format {path.name} (use .bib, .ris or .csv)")


def import_exports(source: str, files: list[str] | None = None, query: str | None = None, filters: str = "",
                   run_id: str | None = None) -> Path:
    """ACM DL / IEEE Xplore / Scopus exports, or the grey-literature log (source='grey').
    Default: every .ris/.csv/.bib file in exports/<source>/, with the query taken from the generated search strings.
    `query`, if given, must be the exact string typed into the database UI."""
    from .search_strings import logged_query
    from ..core import DROP, MANUAL_SOURCES
    if not files:
        folder = DROP / source
        files = sorted(str(f) for f in folder.glob("*") if f.suffix.lower() in (".ris", ".csv", ".bib", ".bibtex"))
        if not files:
            raise Stop(f"no export files in exports/{source}/ (run `python -m slr strings` and follow exports/{source}/SEARCH.md)")
    if not query:
        if source not in MANUAL_SOURCES:
            raise Stop(f"--query is required for source '{source}'")
        query = logged_query(source)
    _, end = period()
    run_id = run_id or f"{source}_{end}"
    raw = new_dir(RAW / source / run_id)
    recs = []
    for f in map(lambda x: Path(x).expanduser(), files):
        shutil.copyfile(f, raw / f.name)
        for i, r in enumerate(_rows_from_file(raw / f.name)):
            sid = norm_doi(r.get("doi")) or f"{f.stem}-{i}"
            pr = "" if source == "grey" else "yes"          # ACM DL, IEEE Xplore, Scopus index published work
            recs.append(record(source, sid, peer_reviewed=pr, **{k: v for k, v in r.items() if v}))
    return finish(source, run_id, recs, raw, query, filters)
