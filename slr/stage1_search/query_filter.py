"""Apply the search query locally to every search run."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from ..core import (FIELDS, LOGS, RUNS, config, database_sources, enriched_csv, log, matched_csv, now, read_csv, say,
                   write_csv)
from .boolean_query import canonical


def search_runs() -> list[Path]:
    return sorted(p for p in RUNS.glob("*.csv"))


def filter_run(path: Path) -> Path:
    """Apply the canonical query locally to the title, abstract and keywords a record has, as a database applies
    TITLE-ABS-KEY. A record that still has no abstract after enrichment is kept when its title and keywords match
    (match_basis 'query_no_abstract'); it is screened on its title. Other streams (snowball, grey) are not
    filtered."""
    enriched = enriched_csv(path)
    src = enriched if enriched.exists() else path
    recs, q = read_csv(src), canonical()
    min_abs = config()["enrich"]["min_abstract_chars"]
    kept = []
    for r in recs:
        if r["source"] not in database_sources():
            r["match_basis"] = "not_filtered"
        elif q(r["title"], r["abstract"], r["keywords"]):
            r["match_basis"] = "query" if len(r["abstract"]) >= min_abs else "query_no_abstract"
        else:
            continue
        kept.append(r)
    out = write_csv(matched_csv(path), kept, FIELDS)
    basis = Counter(r["match_basis"] for r in kept)
    log("filter", run=path.stem, input=src.name, n_in=len(recs), n_kept=len(kept), basis=dict(basis),
        enriched=enriched.exists())
    rows = [r for r in read_csv(LOGS / "filter_log.csv") if r["run_id"] != path.stem]
    rows.append({"run_id": path.stem, "source": recs[0]["source"] if recs else "", "n_server": len(recs),
                 "n_enriched": sum(1 for r in recs if r.get("enriched_from")), "n_kept": len(kept),
                 "n_query": basis["query"], "n_query_no_abstract": basis["query_no_abstract"],
                 "n_not_filtered": basis["not_filtered"], "date": now()})
    write_csv(LOGS / "filter_log.csv", rows)
    say(f"[filter] {path.stem}: {len(recs)} -> {len(kept)} {dict(basis)}")
    return out
