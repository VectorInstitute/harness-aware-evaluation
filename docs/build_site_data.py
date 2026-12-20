"""Build the data behind the project page's paper map (docs/data/map.json).

Run from the repository root:  uv run python docs/build_site_data.py

Sources (nothing is recomputed by hand):
  results/table_A.csv                    harness components, categories, and the studies that vary each one (Table IV)
  slr.stage4_synthesis.summary_tables    the same coding, for the studies that keep a category fixed
  results/corpus_by_study.csv            study type, publication year and status
  data/08_synthesis/rq1_studies.csv      title and application domain
  decisions/included_studies_corrected.bib + bibliographic_corrections.csv   key, authors, venue, link
No abstracts are written (the public bundle carries none).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # run as a script from the repository root

from slr.core import DATA, DECISIONS, RESULTS
from slr.stage3_extraction.mechanism_coding import codebook
from slr.stage4_synthesis.summary_tables import MIN_LINK, fig_e_layout, subtopic_rows
from slr.stage4_synthesis.topic import PART_COL, SHORT

ABOUT = {   # one line per component, as on the site's overview page
    "Context & memory": "What the harness supplies to the model at each call, and what external memory keeps for later retrieval.",
    "Tool interfaces": "How tools are presented to the model and invoked: descriptions, input schemas, and action formats.",
    "Planning & execution": "How model calls become a workflow: subtasks, their order, budgets, and when to revise or stop.",
    "Coordination": "How several agents divide responsibilities, exchange information, and combine their contributions.",
    "Verification & recovery": "How intermediate results are checked to decide whether to proceed, retry, or revise the plan.",
    "Guardrails & permissions": "Which actions an agent may take, which need approval, and how unsafe actions are blocked.",
    "Prompts & instructions": "System prompts, task instructions, and instruction files that guide how the model reads a task.",
    "Whole harness": "Comparisons of complete harnesses that differ in more than one component.",
}
OUT = Path(__file__).resolve().parent / "data" / "map.json"
N_INCLUDED = 231


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def detex(s: str) -> str:
    s = re.sub(r"\\[a-zA-Z]+\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\$\^?\{?\\?star\}?\$", "*", s)
    s = s.replace("^2", "²").replace("\\&", "&").replace("--", "–").replace("~", " ")
    s = re.sub(r"\\[\"'`^~]\{?([A-Za-z])\}?", r"\1", s)
    s = re.sub(r"[{}$\\]", "", s)
    return " ".join(s.split())


def bib_fields() -> dict[str, dict]:
    text = (DECISIONS / "included_studies_corrected.bib").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"^% (R[0-9a-f]{10})\n(@.*?)(?=^% R[0-9a-f]{10}\n|\Z)", text, re.S | re.M):
        body, f = m.group(2), {}
        for name in ("title", "author", "year", "doi", "url", "eprint", "journal", "booktitle"):
            v = re.search(r"\b" + name + r"\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"[^\"]*\")", body, re.I)
            if v:
                f[name] = v.group(1)[1:-1].strip()
        out[m.group(1)] = f
    return out


def short_authors(field: str) -> str:
    names = [n.strip() for n in re.split(r"\s+and\s+", " ".join(field.split())) if n.strip()]
    if not names:
        return ""
    first = detex(names[0])
    last = first.split(",")[0] if "," in first else first.split()[-1]
    if len(names) == 1:
        return last
    if len(names) == 2 and names[1].lower() != "others":
        second = detex(names[1])
        return f"{last} and {second.split(',')[0] if ',' in second else second.split()[-1]}"
    return f"{last} et al."


def link(f: dict) -> str:
    if f.get("doi"):
        return "https://doi.org/" + f["doi"]
    if f.get("url"):
        return f["url"]
    m = re.search(r"arXiv:(\d{4}\.\d{4,5})", f.get("journal", "") + " " + f.get("eprint", ""))
    if m or f.get("eprint"):
        return "https://arxiv.org/abs/" + (m.group(1) if m else f["eprint"])
    return ""


def record_link(r: dict) -> str:
    """Link from the merged search record when the BibTeX entry has none (DOI, then arXiv, then URL)."""
    if r.get("doi"):
        return "https://doi.org/" + r["doi"]
    if r.get("arxiv_id"):
        return "https://arxiv.org/abs/" + r["arxiv_id"]
    return r.get("url", "")


def graph() -> dict:
    """Fig. E's network: same inputs (varied categories per study, >= 3 studies per node) and same layout function."""
    import numpy as np
    from collections import Counter, defaultdict
    from itertools import combinations
    book, _ = codebook()
    cats = [(p, c) for p, v in book.items() for c in v]
    per = defaultdict(set)
    for r in subtopic_rows():
        if r["role"] == "varied" and r["code"] not in ("NH", "OTHER"):
            per[r["rid"]].add(r["code"])
    size = Counter(c for s in per.values() for c in s)
    nodes = [(p, c) for p, c in cats if size[c["code"]] >= 3]
    codes = [c["code"] for _, c in nodes]
    edge: Counter = Counter()
    for s in per.values():
        for a, b in combinations(sorted(x for x in s if x in codes), 2):
            edge[(a, b)] += 1
    X = fig_e_layout(np, codes, {c["code"]: p for p, c in nodes}, size, edge)
    links = [{"a": a, "b": b, "n": n} for (a, b), n in sorted(edge.items()) if n >= MIN_LINK]
    figure_edges = {(r["a"], r["b"]): int(r["studies"]) for r in read(RESULTS / "fig_E_edges.csv")}
    assert figure_edges == dict(edge), "graph differs from Fig. E (results/fig_E_edges.csv)"
    return {"nodes": [{"code": c, "x": round(float(X[i, 0]), 4), "y": round(float(X[i, 1]), 4), "size": size[c],
                       "short": SHORT.get(c, c)} for i, c in enumerate(codes)],
            "links": links}


def main() -> None:
    corrections = read(DECISIONS / "bibliographic_corrections.csv")
    key_of = {r["rid"]: r["key"] for r in corrections}
    rid_of = {v: k for k, v in key_of.items()}
    corpus = {r["rid"]: r for r in read(RESULTS / "corpus_by_study.csv")}
    rq1 = {r["rid"]: r for r in read(DATA / "08_synthesis" / "rq1_studies.csv")}
    record = {r["rid"]: r for r in read(DATA / "06_full_text_screening" / "included.csv")}   # fallback links
    bib = bib_fields()
    table = read(RESULTS / "table_A.csv")

    # Studies that vary each category: exactly Table IV's list. Studies that keep it fixed: same coding, never varied.
    varied = {r["code"]: {rid_of[k] for k in r["tested_keys"].split(",") if k} for r in table}
    used: dict[str, set] = {}
    for r in subtopic_rows():
        if r["rid"] in key_of and r.get("code") in varied:
            used.setdefault(r["code"], set()).add(r["rid"])
    fixed = {c: used.get(c, set()) - v for c, v in varied.items()}

    num = lambda v: float(v) if v not in ("", None) else None   # noqa: E731
    part_stats = {r["part"]: r for r in read(RESULTS / "table_B.csv")}   # Table V
    components, seen = [], {}
    for r in table:
        if r["part"] not in seen:
            b = part_stats.get(r["part"], {})
            seen[r["part"]] = {"name": r["part"], "colour": PART_COL.get(r["part"], "#666666"), "about": ABOUT.get(r["part"], ""),
                               "effect": {"studies": num(b.get("studies")), "median": num(b.get("median")),
                                          "cost": num(b.get("cost_change")), "cost_n": num(b.get("cost_n"))},
                               "categories": []}
            components.append(seen[r["part"]])
        seen[r["part"]]["categories"].append({   # Table IV columns
            "code": r["code"], "name": r["category"], "what": r["what"],
            "varied_n": int(r["tested_n"]), "fixed_n": int(r["setup_only_n"]),
            "acc": num(r["acc"]), "acc_n": num(r["acc_n"]), "cost": num(r["cost"]), "cost_n": num(r["cost_n"])})

    papers = []
    for rid in sorted(key_of):
        f, c, s = bib.get(rid, {}), corpus.get(rid, {}), rq1.get(rid, {})
        papers.append({
            "id": rid,
            "key": key_of[rid],
            "title": detex(f.get("title") or s.get("title", "")),
            "authors": short_authors(f.get("author", "")),
            "year": int(c.get("year") or f.get("year") or 0) or None,
            "venue": detex(f.get("booktitle") or f.get("journal") or ""),
            "status": c.get("status", ""),
            "type": c.get("study_type", ""),
            "domain": s.get("domain", ""),
            "link": link(f) or record_link(record.get(rid, {})),
            "varied": sorted(code for code, v in varied.items() if rid in v),
            "fixed": sorted(code for code, v in fixed.items() if rid in v),
        })

    # Checks: 231 studies, and the varied counts reproduce Table IV.
    assert len(papers) == N_INCLUDED, f"expected {N_INCLUDED} studies, got {len(papers)}"
    for r in table:
        assert len(varied[r["code"]]) == int(r["tested_n"]), r["code"]
        assert len(fixed[r["code"]]) == int(r["setup_only_n"]), (r["code"], len(fixed[r["code"]]), r["setup_only_n"])
    missing = [p["key"] for p in papers if not p["link"]]
    none = [p["key"] for p in papers if not p["varied"]]

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"components": components, "papers": papers, "graph": graph()}, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    print(f"{len(papers)} studies, {len(components)} components, {sum(len(c['categories']) for c in components)} categories")
    print(f"{len(none)} studies vary no category; {len(missing)} without a link: {', '.join(missing) or '-'}")
    print(f"wrote {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT}")


if __name__ == "__main__":
    main()
