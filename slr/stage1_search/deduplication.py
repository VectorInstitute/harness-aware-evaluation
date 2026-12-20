"""Merge filtered runs into one record per study, then apply automatic exclusions A1-A3."""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from ..core import (DECISIONS, DEDUPE, FIELDS, FILTER, LOGS, Stop, config, database_sources, log, norm_doi, norm_title, read_csv,
                   say, search_date, write_csv, write_json)

MERGED = DEDUPE / "records.csv"
MERGED_FIELDS = ["rid"] + FIELDS + ["sources", "members", "n_members", "arm"]


class UnionFind:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b) -> bool:
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[max(a, b)] = min(a, b)
        return a != b


def _year(r):
    return int(r["year"][:4]) if r.get("year", "")[:4].isdigit() else None


def _close_years(a, b) -> bool:
    ya, yb = _year(a), _year(b)
    return ya is None or yb is None or abs(ya - yb) <= 1


def _same_abstract(a, b) -> bool:
    xa, xb = norm_title(a["abstract"])[:600], norm_title(b["abstract"])[:600]
    return len(xa) < 80 or len(xb) < 80 or SequenceMatcher(None, xa, xb).ratio() >= 0.6


def dedupe(inputs: list[Path] | None = None) -> dict:
    """Merge every *.matched.csv. Same DOI, same arXiv id, same normalized title (years within 1), or fuzzy title
    (>= dedupe.title_match, identical numbers, years within 1, similar abstracts) = one study. Borderline pairs
    go to slr_data/logs/dedupe_review.csv; decisions in decisions/dedupe_overrides.csv (record_id_a, record_id_b,
    decision=same|different) apply on the next run. Record ids (rid) are stable across runs."""
    cfg = config()["dedupe"]
    files = inputs or sorted(FILTER.glob("*.matched.csv"))
    if not files:
        raise Stop("no slr_data/03_query_filter/*.matched.csv; run `filter` first.")
    recs = [r for f in files for r in read_csv(f)]
    for r in recs:
        r["_t"] = norm_title(r["title"])
    uf, merges = UnionFind(len(recs)), []
    over = read_csv(DECISIONS / "dedupe_overrides.csv")
    different = {frozenset((o["record_id_a"], o["record_id_b"])) for o in over if o["decision"] == "different"}
    decided = {frozenset((o["record_id_a"], o["record_id_b"])) for o in over if o["decision"] in ("same", "different")}

    def join(i, j, why):
        if frozenset((recs[i]["record_id"], recs[j]["record_id"])) not in different and uf.union(i, j):
            merges.append({"a": recs[i]["record_id"], "b": recs[j]["record_id"], "reason": why,
                           "title_a": recs[i]["title"], "title_b": recs[j]["title"]})

    for key, fn in (("doi", lambda r: norm_doi(r["doi"])), ("arxiv_id", lambda r: r["arxiv_id"])):
        first = {}
        for i, r in enumerate(recs):
            k = fn(r)
            if k in first:
                join(first[k], i, key)
            elif k:
                first[k] = i
    by_title = defaultdict(list)
    for i, r in enumerate(recs):
        if len(r["_t"]) >= 12:
            by_title[r["_t"]].append(i)
    for idx in by_title.values():
        for j in idx[1:]:
            if _close_years(recs[idx[0]], recs[j]):
                join(idx[0], j, "title")
    blocks, review = defaultdict(list), []
    for t in by_title:
        blocks[" ".join(t.split()[:2])].append(t)
    for ts in blocks.values():
        for a in range(len(ts)):
            for b in range(a + 1, len(ts)):
                ta, tb = ts[a], ts[b]
                if re.findall(r"\d+", ta) != re.findall(r"\d+", tb) or abs(len(ta) - len(tb)) > 0.2 * max(len(ta), len(tb)):
                    continue
                ratio = SequenceMatcher(None, ta, tb).ratio()
                i, j = by_title[ta][0], by_title[tb][0]
                if ratio >= cfg["title_match"] and _close_years(recs[i], recs[j]) and _same_abstract(recs[i], recs[j]):
                    join(i, j, f"fuzzy:{ratio:.3f}")
                elif cfg["review_band"][0] <= ratio < cfg["review_band"][1] and \
                        frozenset((recs[i]["record_id"], recs[j]["record_id"])) not in decided:
                    review.append({"record_id_a": recs[i]["record_id"], "record_id_b": recs[j]["record_id"],
                                   "ratio": f"{ratio:.3f}", "title_a": recs[i]["title"], "title_b": recs[j]["title"],
                                   "decision": "", "reviewer": ""})
    ids = defaultdict(list)
    for i, r in enumerate(recs):
        ids[r["record_id"]].append(i)
    for o in over:
        if o["decision"] == "same":
            for i in ids.get(o["record_id_a"], []):
                for j in ids.get(o["record_id_b"], []):
                    join(i, j, "override")

    registry_path = DEDUPE / "id_registry.csv"
    registry = {r["record_id"]: r["rid"] for r in read_csv(registry_path)}
    clusters = defaultdict(list)
    for i in range(len(recs)):
        clusters[uf.find(i)].append(recs[i])
    dbs, out = database_sources(), []
    for members in clusters.values():
        known = sorted({registry[m["record_id"]] for m in members if m["record_id"] in registry})
        rid = known[0] if known else "R" + hashlib.sha1(min(m["record_id"] for m in members).encode()).hexdigest()[:10]
        for m in members:
            registry[m["record_id"]] = rid
        best = max(members, key=lambda m: (len(m["abstract"]), m["source"] != "arxiv"))
        row = {k: best.get(k, "") for k in FIELDS}
        for k in ("doi", "arxiv_id", "openalex_id", "year", "date", "url", "authors", "keywords", "type", "language"):
            row[k] = row[k] or next((m[k] for m in members if m.get(k)), "")
        row["peer_reviewed"] = "yes" if any(m.get("peer_reviewed") == "yes" for m in members) else \
            ("no" if any(m.get("peer_reviewed") == "no" for m in members) else "")
        cites = [int(float(m["cited_by"])) for m in members if str(m.get("cited_by", "")).replace(".", "").isdigit()]
        row["cited_by"] = str(max(cites)) if cites else ""
        row["venue"] = next((m["venue"] for m in members if m["venue"] and m["source"] != "arxiv"), row["venue"])
        srcs = sorted({m["source"] for m in members})
        arm = "database" if any(s in dbs for s in srcs) else next(s for s in config()["other_streams"] + srcs if s in srcs)
        out.append({**row, "rid": rid, "sources": ";".join(srcs), "n_members": len(members), "arm": arm,
                    "members": ";".join(sorted(m["record_id"] for m in members))})
    out.sort(key=lambda r: r["rid"])
    every = out
    keep, auto = autoexclude([c for c in out if c["arm"] == "database"])   # rules apply to the database arm only
    out = sorted(keep + [c for c in out if c["arm"] != "database"], key=lambda r: r["rid"])
    write_csv(MERGED, out, MERGED_FIELDS)
    write_csv(DEDUPE / "auto_excluded.csv", auto, MERGED_FIELDS + ["auto_code"])
    write_csv(registry_path, [{"record_id": k, "rid": v} for k, v in sorted(registry.items())], ["record_id", "rid"])
    write_csv(LOGS / "dedupe_log.csv", merges, ["a", "b", "reason", "title_a", "title_b"])
    write_csv(LOGS / "dedupe_review.csv", review, ["record_id_a", "record_id_b", "ratio", "title_a", "title_b",
                                                   "decision", "reviewer"])
    per_source = Counter(r["source"] for r in recs)
    auto_by_arm = Counter((a["arm"], a["auto_code"]) for a in auto)
    n_db = sum(v for k, v in per_source.items() if k in dbs)
    db_clusters = sum(1 for c in every if c["arm"] == "database")
    summary = {"inputs": [f.name for f in files], "records_per_source": dict(per_source),
               "database_records": n_db, "database_unique": db_clusters, "database_duplicates": n_db - db_clusters,
               "other_streams": {s: {"records": per_source[s],
                                     "found_by_databases": sum(1 for c in every if s in c["sources"].split(";") and c["arm"] == "database"),
                                     "new": sum(1 for c in every if c["arm"] == s)}
                                 for s in config()["other_streams"] if per_source[s]},
               "unique_records": len(every), "pairs_for_review": len(review),
               "auto_excluded": {f"{arm}:{code}": n for (arm, code), n in sorted(auto_by_arm.items())},
               "database_auto_excluded": sum(n for (arm, _), n in auto_by_arm.items() if arm == "database"),
               "to_screen": len(out)}
    write_json(DEDUPE / "dedupe_summary.json", summary)
    log("dedupe", **{k: v for k, v in summary.items() if k != "inputs"})
    say(f"[dedupe] {len(recs)} records -> {len(every)} unique ({summary['database_duplicates']} database "
        f"duplicates); {len(auto)} removed by automatic rules {dict(Counter(a['auto_code'] for a in auto))}; "
        f"{len(out)} to screen")
    if review:
        say(f"WARNING {len(review)} borderline pairs in slr_data/logs/dedupe_review.csv: decide them, copy into "
            "decisions/dedupe_overrides.csv, re-run dedupe.")
    return summary


# ------------------------------------------------------------------ automatic exclusions
AUTO_CODES = {"A1": "not English", "A2": "not a research paper (dataset, editorial, thesis...)",
              "A3": "low-impact preprint (few citations for its age)"}


def preprint_is_low_impact(r: dict, rule: dict, search_date: str) -> bool:
    """A3: preprint with a known citation count below the threshold for its age. Unknown count keeps the record;
    a record whose date is only a year counts as old only if the year ends before the age cut-off."""
    if not rule or r.get("peer_reviewed") != "no" or not str(r.get("cited_by", "")).replace(".", "").isdigit():
        return False
    y, m, d = (int(x) for x in search_date[:10].split("-"))
    months = int(rule.get("age_months", 12))
    y, m = (y - months // 12, m - months % 12) if m > months % 12 else (y - months // 12 - 1, m + 12 - months % 12)
    cut = f"{y:04d}-{m:02d}-{d:02d}"
    date = (r.get("date") or "").strip()
    if len(date) >= 10:
        old = date[:10] < cut
    else:
        yr = (r.get("year") or date[:4]).strip()
        old = bool(yr) and yr < cut[:4]
    return int(float(r["cited_by"])) < int(rule["min_old"] if old else rule["min_new"])


def autoexclude(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Rule-based exclusions before screening (A1-A3, config autoexclude). First rule that applies is recorded.
    Unknown values never exclude: an unknown language or record type keeps the record."""
    cfg = config().get("autoexclude") or {}
    if not cfg:
        return rows, []
    keep, out = [], []
    for r in rows:
        code = ""
        if r.get("language") and r["language"] not in cfg.get("languages", ["en", ""]):
            code = "A1"
        elif r.get("type") and r["type"] in cfg.get("drop_types", []):
            code = "A2"
        elif preprint_is_low_impact(r, cfg.get("preprint_citations") or {}, search_date()):
            code = "A3"
        (out if code else keep).append({**r, "auto_code": code} if code else r)
    return keep, out
