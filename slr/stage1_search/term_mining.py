"""Derive search terms from the ref set (the 'objective approach', Hausner et al. 2012, J Clin Epidemiol).

    python -m slr mine fetch      (Mac: needs internet)  ref abstracts + two background samples
    python -m slr mine terms      (offline)              rank words/phrases: frequent in ref, rare in background
    python -m slr count "<boolean>" | --file q.tsv      (Mac)  OpenAlex hit count of a candidate string, period-limited

Files (slr_data/00_validation/term_mining/):
  ref_abstracts.csv      the 111 survey references with abstracts looked up (arXiv, OpenAlex, Crossref)
  background_cs.csv       random sample of computer-science works 2022–search date (OpenAlex sample, fixed seed)
  background_agents.csv   random sample of LLM-agent works ("agent*" AND an LLM term) in the same period
  terms.csv               every candidate term with its document frequency in each corpus and its lift

To keep validation honest, every paper in protocol/recall_set.csv (dev and hold-out) is removed from the mining
corpus: the recall set stays an independent test of whatever string the terms produce.
"""
from __future__ import annotations

import re
from collections import Counter

from ..core import (CONFIG, DESIGN, FIELDS, REFS, Stop, config, get, log, period, read_csv, say, session, write_csv)
from .search_recall import Index

MINE = DESIGN
STOP = set("""a an the of for and or in on to with by from as at is are be been being this that these those we our
our their its it into via using use used based than then also can may such which who whose how what when where while
over under across between within without about towards toward new novel approach method methods paper study results
show shows propose proposed present presents introduce introduces work works first two three one more most both each
other not no only all any some many much well large small high low however here there do does did has have had will
would should could""".split())


# ------------------------------------------------------------------ fetch (needs internet)
def _sample(s, flt: str, search: str | None, n: int, seed: int) -> list[dict]:
    from .database_search import OPENALEX, openalex_params, openalex_record
    out, page = [], 1
    while len(out) < n:
        p = {"filter": flt, "sample": n, "seed": seed, "per-page": 200, "page": page}
        if search:
            p["search.title_and_abstract"] = search
        js = get(s, OPENALEX, openalex_params(**p), pause=0.6).json()
        res = js.get("results", [])
        if not res:
            break
        out += [openalex_record(w, "background") for w in res]
        page += 1
    return out


def fetch(n: int = 4000) -> None:
    from .metadata_enrichment import enrich_records
    start, end = period()
    s, seed = session(), config()["seed"]
    ref = read_csv(REFS)
    if not ref:
        raise Stop("term mining needs a reference set (decisions/reference_set.csv); it is an optional step.")
    recs = [{**dict.fromkeys(FIELDS, ""), "record_id": g["ref_id"], "source": "ref", "title": g["title"],
             "doi": g["doi"], "arxiv_id": g["arxiv_id"], "year": g["year"], "venue": g["venue"]} for g in ref]
    stats = enrich_records(recs, s, gate=False)
    write_csv(MINE / "ref_abstracts.csv", recs, FIELDS)
    say(f"ref: {sum(len(r['abstract']) >= 50 for r in recs)}/{len(recs)} with abstracts {stats}")
    base = f"from_publication_date:{start},to_publication_date:{end},has_abstract:true"
    for name, flt, search in (
            ("cs", base + ",primary_topic.field.id:17", None),
            ("agents", base, '(agent OR agents OR agentic) AND (LLM OR LLMs OR "large language model" OR "language model")')):
        rows = _sample(s, flt, search, n, seed)
        write_csv(MINE / f"background_{name}.csv", rows, FIELDS)
        say(f"background_{name}: {len(rows)} records")
    log("mine_fetch", ref=len(recs), n=n)


# ------------------------------------------------------------------ terms (offline)
_TOK = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def grams(text: str, nmax: int = 3) -> set[str]:
    toks = _TOK.findall(text.lower())
    out = set()
    for n in range(1, nmax + 1):
        for i in range(len(toks) - n + 1):
            g = toks[i:i + n]
            if g[0] in STOP or g[-1] in STOP or any(t.isdigit() for t in g) or (n == 1 and len(g[0]) < 3):
                continue
            out.add(" ".join(g))
    return out


def _df(docs: list[set[str]]) -> Counter:
    c = Counter()
    for d in docs:
        c.update(d)
    return c


def terms(min_ref: float = 0.08, top: int = 80) -> list[dict]:
    ref = [r for r in read_csv(MINE / "ref_abstracts.csv") if len(r["abstract"]) >= 50]
    test = read_csv(CONFIG / "recall_set.csv")
    ix = Index(test, "title")
    train = [g for g in ref if not ix.find(g)]                       # recall-set papers are never mined
    say(f"mining corpus: {len(train)} ref abstracts ({len(ref) - len(train)} recall-set papers held out)")
    corp = {"ref": train, "cs": read_csv(MINE / "background_cs.csv"), "agents": read_csv(MINE / "background_agents.csv")}
    docs = {k: [grams(r["title"] + " . " + r["abstract"]) for r in v] for k, v in corp.items()}
    df = {k: _df(v) for k, v in docs.items()}
    n = {k: max(1, len(v)) for k, v in docs.items()}
    rows = []
    for t, c in df["ref"].items():
        pg = c / n["ref"]
        if pg < min_ref:
            continue
        pa, pc = df["agents"][t] / n["agents"], df["cs"][t] / n["cs"]
        rows.append({"term": t, "ref_df": round(pg, 3), "agents_df": round(pa, 4), "cs_df": round(pc, 4),
                     "lift_vs_agents": round((pg + 1e-3) / (pa + 1e-3), 1),
                     "lift_vs_cs": round((pg + 1e-3) / (pc + 1e-3), 1),
                     "n_ref": c})
    rows.sort(key=lambda r: (-r["lift_vs_agents"], -r["ref_df"]))
    write_csv(MINE / "terms.csv", rows)
    say(f"{'term':38s} ref  agents   cs     lift(agents)")
    for r in rows[:top]:
        say(f"{r['term'][:38]:38s} {r['ref_df']:.2f}  {r['agents_df']:.3f}  {r['cs_df']:.4f}  {r['lift_vs_agents']}")
    return rows


# ------------------------------------------------------------------ count (needs internet)
def count(query: str | None = None, file: str | None = None) -> None:
    """OpenAlex hit count of one boolean string (title+abstract, search period) or of every 'name<TAB>query' line."""
    from .database_search import OPENALEX, openalex_params
    start, end = period()
    qs = [("query", query)] if query else [tuple(l.split("\t", 1)) for l in open(file, encoding="utf-8")
                                            if l.strip() and not l.startswith("#")]
    s, out = session(), []
    for name, q in qs:
        js = get(s, OPENALEX, openalex_params(**{"search.title_and_abstract": q.strip(), "per-page": 1,
                                                 "filter": f"from_publication_date:{start},to_publication_date:{end}"}),
                 pause=0.6).json()
        cnt = (js.get("meta") or {}).get("count")
        out.append({"name": name, "count": cnt, "query": q.strip()})
        say(f"{cnt!s:>8}  {name}")
    if file:
        write_csv(MINE / "counts.csv", out)
