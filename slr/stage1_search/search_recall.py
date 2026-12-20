"""Reference set from the survey bibliography, recall hold-out, search recall, and matching known papers."""
from __future__ import annotations

import random
import re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from .. import bibtex as bib
from ..core import (CONFIG, FILTER, REFS, ref_includes, Stop, VALID, arxiv_id, clean, config, database_sources, fmt_ci, log,
                   norm_doi, norm_title, read_csv, rel, say, wilson, write_csv)

REF_FIELDS = ["ref_id", "bib_key", "entrytype", "title", "authors", "year", "venue", "doi", "arxiv_id", "url",
               "cited_in_main", "human_decision", "human_code", "reviewer", "decided_on", "notes"]


def cited_keys(tex: Path) -> set[str]:
    text = tex.read_text(encoding="utf-8", errors="replace") if tex.exists() else ""
    return {k.strip() for m in re.finditer(r"\\(?:no)?cite[a-zA-Z*]*\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}", text)
            for k in m.group(1).split(",") if k.strip()}


def ref(bib_path: Path, tex_path: Path) -> None:
    """references.bib -> decisions/reference_set.csv for human labelling. The bibliography is ground truth for
    validation (search recall, screening calibration), never a source of records: papers the searches miss
    are reported as recall misses, not added."""
    ref_path = REFS
    if any(r.get("human_decision") for r in read_csv(ref_path)):
        raise Stop(f"{rel(ref_path)} already has human decisions; it is never regenerated.")
    entries = bib.parse_bibtex(bib_path.read_text(encoding="utf-8", errors="replace"))
    cited = cited_keys(tex_path)
    rows = []
    for e in entries:
        doi = norm_doi(e.get("doi"))
        aid = next((a for a in map(arxiv_id, (e.get("eprint"), doi, e.get("url"), e.get("journal"), e.get("note"),
                                              e.get("howpublished"))) if a), "")
        rows.append({"ref_id": f"G-{e['ID']}", "bib_key": e["ID"], "entrytype": e["ENTRYTYPE"],
                     "title": clean(e.get("title")), "year": clean(e.get("year"))[:4], "doi": doi, "arxiv_id": aid,
                     "authors": "; ".join(x.strip() for x in e.get("author", "").split(" and ") if x.strip()),
                     "venue": clean(e.get("booktitle") or e.get("journal") or e.get("howpublished") or e.get("publisher")),
                     "url": e.get("url", ""), "cited_in_main": ("yes" if e["ID"] in cited else "no") if cited else "unknown"})
    write_csv(ref_path, rows, REF_FIELDS)
    n = sum(bool(r["arxiv_id"]) for r in rows)
    log("ref", n=len(rows), with_arxiv=n, cited=sum(r["cited_in_main"] == "yes" for r in rows))
    say(f"{len(rows)} bib entries ({n} with arXiv id) -> {rel(ref_path)}\n"
        "Next (human): label every row against the criteria in protocol/prompts/screen.md (human_decision, human_code, reviewer).")


class Index:
    """Find a known paper (recall set, ref set) in a record list: arXiv id, DOI, exact title, fuzzy title."""

    def __init__(self, records: list[dict], id_field: str = "rid"):
        self.ax, self.doi, self.title = {}, {}, {}
        for r in records:
            rid = r.get(id_field) or r["record_id"]
            for d, k in ((self.ax, arxiv_id(r.get("arxiv_id")) or arxiv_id(r.get("doi"))),
                         (self.doi, norm_doi(r.get("doi"))), (self.title, norm_title(r.get("title")))):
                if k:
                    d.setdefault(k, rid)

    def find(self, t: dict, fuzzy: float = 0.93) -> str:
        a, d, ti = arxiv_id(t.get("arxiv_id")) or arxiv_id(t.get("doi")), norm_doi(t.get("doi")), norm_title(t.get("title"))
        hit = (a and self.ax.get(a)) or (d and self.doi.get(d)) or (ti and self.title.get(ti))
        if hit or len(ti) < 15:
            return hit or ""
        best = max(((SequenceMatcher(None, ti, x).ratio(), rid) for x, rid in self.title.items() if x[:3] == ti[:3]),
                   default=(0, ""))
        return best[1] if best[0] >= fuzzy else ""


RECALL_SET = CONFIG / "recall_set.csv"


def holdout() -> None:
    """Draw the search-validation hold-out once (fixed seed) into protocol/recall_set.csv."""
    if not RECALL_SET.exists():
        raise Stop("no recall set (protocol/recall_set.csv); the hold-out is an optional validation step.")
    rows = read_csv(RECALL_SET)
    if any(r["holdout"] in ("0", "1") for r in rows):
        raise Stop("hold-out already drawn; redrawing would leak hold-out papers into string tuning.")
    used = [i for i, r in enumerate(rows) if r["use"] == "1"]
    k = round(len(used) * config()["recall"]["holdout_fraction"])
    pick = set(random.Random(config()["seed"]).sample(used, k))
    for i, r in enumerate(rows):
        r["holdout"] = ("1" if i in pick else "0") if i in used else ""
    write_csv(RECALL_SET, rows)
    log("holdout", n=len(used), holdout=k)
    say(f"hold-out: {k} of {len(used)}. Tune strings only with `recall --stage dev`.")


def recall(stage: str = "dev") -> dict:
    """Search recall per database and for the union of databases, with Wilson 95% CIs."""
    if not RECALL_SET.exists() and not REFS.exists():
        raise Stop("recall needs a recall set (protocol/recall_set.csv) or a reference set; both are optional.")
    targets = [r for r in read_csv(RECALL_SET) if r["use"] == "1"]
    if stage == "dev" and any(r["holdout"] for r in targets):
        targets = [r for r in targets if r["holdout"] == "0"]
    sets = {"recall_set": targets}
    ref = ref_includes()
    if ref:
        sets["ref_includes"] = ref
    by_src = defaultdict(list)
    for f in sorted(FILTER.glob("*.matched.csv")):
        for r in read_csv(f):
            if r["source"] in database_sources():
                by_src[r["source"]].append(r)
    if not by_src:
        raise Stop("no filtered database searches yet.")
    idx = {s: Index(v, "record_id") for s, v in by_src.items()}
    union = Index([r for v in by_src.values() for r in v], "record_id")
    lines, missed, res = [f"# Search recall ({stage})", ""], [], {}
    for name, rows in sets.items():
        lines += [f"## {name} (n = {len(rows)})", "", "| source | found | recall [95% CI] |", "|---|---|---|"]
        for s, ix in sorted(idx.items()):
            k = sum(bool(ix.find(r)) for r in rows)
            lines.append(f"| {s} | {k}/{len(rows)} | {fmt_ci(wilson(k, len(rows)))} |")
        groups = {"all": rows}
        if name == "recall_set" and stage == "final":
            groups = {"development": [r for r in rows if r["holdout"] == "0"],
                      "hold-out": [r for r in rows if r["holdout"] == "1"], "all": rows}
        for g, gr in groups.items():
            found = [bool(union.find(r)) for r in gr]
            res[f"{name}:{g}"] = wilson(sum(found), len(gr))
            lines.append(f"| **all databases ({g})** | {sum(found)}/{len(gr)} | {fmt_ci(res[f'{name}:{g}'])} |")
            if g == "all":
                missed += [{"set": name, "id": r.get("arxiv_id") or r.get("doi") or r.get("bib_key", ""),
                            "title": r["title"], "holdout": r.get("holdout", ""), "why_missed": ""}
                           for r, ok in zip(gr, found) if not ok]
        lines.append("")
    (VALID).mkdir(parents=True, exist_ok=True)
    (VALID / f"recall_{stage}.md").write_text("\n".join(lines), encoding="utf-8")
    write_csv(VALID / "recall_missed.csv", missed, ["set", "id", "title", "holdout", "why_missed"])
    log("recall", stage=stage, result={k: list(v) for k, v in res.items()})
    say("\n".join(lines))
    return res
