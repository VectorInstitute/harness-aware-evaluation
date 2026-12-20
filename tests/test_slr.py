"""Offline tests: units (query, ids, parsers, stats, dedupe rules, enrichment with a fake network) and the whole
pipeline end to end on synthetic data. Runs in a temporary root, never touching slr_data/ or decisions/.

    python -m pytest tests -q        or        python tests/test_slr.py
"""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="slr_test_"))
shutil.copytree(REPO / "protocol", TMP / "protocol")
cfg = (TMP / "protocol" / "protocol.yaml").read_text().replace('search_date: ""', 'search_date: "2026-12-01"')
(TMP / "protocol" / "protocol.yaml").write_text(cfg)
os.environ["SLR_ROOT"] = str(TMP)
os.environ["SLR_DATA"] = str(TMP / "data")
os.environ.setdefault("OPENALEX_API_KEY", "test-key")
sys.path.insert(0, str(REPO))

from slr import bibtex as bib
from slr import core  # noqa: E402
from slr.stage1_search import metadata_enrichment as enrich
from slr.stage1_search import deduplication as dedupe  # noqa: E402
from slr.stage1_search.boolean_query import canonical  # noqa: E402

C = " We evaluate the agents on a benchmark and compare scaffolds."


# ------------------------------------------------------------------ units
def test_query_matches_phrasings():
    q = canonical()
    for text in ("LLM agents", "LLM-based agents", "language model agents", "LM agents", "AI agents",
                 "an agentic system", "LLM multiagent systems", "GPT-4 powered agents", "coding agents"):
        assert q("", text + C), text
    assert not q("", "Reinforcement learning agents in gridworlds" + C)       # no LLM
    assert not q("", "Multi-agent reinforcement learning for UAV swarms" + C)  # multi-agent alone is not enough
    assert not q("", "We evaluate a CNN on ImageNet benchmarks.")
    assert q("Scaffolding large language models", "We evaluate scaffolded large language models.")


def test_title_only_blocks():
    q = canonical()
    assert q("Meta-Harness: optimizing the harness of coding agents", "")           # harness in the title
    assert not q("Harnessing open-source LLMs for tabular data", "We evaluate an LLM.")  # the verb never counts
    assert q("AgentBench: evaluating LLMs as agents", "Large language model agents act in environments.")
    assert not q("A retrosynthesis planner", "An LLM agent plans synthesis routes; we evaluate it on a benchmark.")


def test_autoexclude_rules():
    base = {**dict.fromkeys(dedupe.MERGED_FIELDS, ""), "arm": "database", "abstract": "x" * 400}
    rows = [{**base, "rid": "en"}, {**base, "rid": "fr", "language": "fr"}, {**base, "rid": "ds", "type": "dataset"},
            {**base, "rid": "noabs", "abstract": ""},
            {**base, "rid": "old19", "peer_reviewed": "no", "cited_by": "19", "date": "2024-03-10"},
            {**base, "rid": "old20", "peer_reviewed": "no", "cited_by": "20", "date": "2024-03-10"},
            {**base, "rid": "new4", "peer_reviewed": "no", "cited_by": "4", "date": "2026-06-01"},
            {**base, "rid": "new5", "peer_reviewed": "no", "cited_by": "5", "date": "2026-06-01"},
            {**base, "rid": "yearonly", "peer_reviewed": "no", "cited_by": "3", "year": "2025"},   # treated as new
            {**base, "rid": "pub0", "peer_reviewed": "yes", "cited_by": "0", "date": "2023-01-10"},
            {**base, "rid": "nocount", "peer_reviewed": "no", "cited_by": "", "date": "2023-01-10"}]
    keep, out = dedupe.autoexclude(rows)
    assert {r["rid"]: r["auto_code"] for r in out} == {"fr": "A1", "ds": "A2", "old19": "A3", "new4": "A3",
                                                        "yearonly": "A3"}
    assert {r["rid"] for r in keep} == {"en", "noabs", "old20", "new5", "pub0", "nocount"}  # no abstract rule


def test_openalex_resumes_after_budget_stop():
    from slr.stage1_search import database_search as sources
    calls, real = {"n": 0}, sources.get

    class R:
        def __init__(self, js): self.js = js
        def json(self): return self.js

    def fake(sess, url, params, pause=0, **k):
        calls["n"] += 1
        if calls["n"] == 45:
            raise core.Stop("budget")
        i = 0 if params["cursor"] == "*" else int(params["cursor"])
        tag = params.get("search.title", "h")[:5]
        return R({"meta": {"count": 60, "next_cursor": str(i + 1) if i < 29 else None},
                  "results": [{"id": f"W{tag}{i}_{j}", "title": f"t{i}"} for j in range(2)]})
    sources.get = fake
    try:
        try:
            sources.search_openalex("oa_resume")
        except core.Stop:
            pass
        rows = core.read_csv(sources.search_openalex("oa_resume"))
    finally:
        sources.get = real
    assert len(rows) == 180 and calls["n"] < 45 + 90                      # finished branches are not re-downloaded


def test_arxiv_snapshot_and_oai_topup():
    from slr.stage1_search import database_search as sources

    def paper(aid, title, abstract, created):
        return {"id": aid, "title": title, "abstract": abstract, "authors": "A. One, B. Two and C. Three",
                "categories": "cs.AI cs.CL", "journal-ref": None, "doi": None,
                "versions": [{"version": "v1", "created": created}]}
    rows = [paper("2601.00001", "AgentBench: evaluating LLMs as agents", "LLM agents act." + C, "Mon, 5 Jan 2026 10:00:00 GMT"),
            paper("2201.00002", "AgentBench old: evaluating LLMs as agents", "LLM agents." + C, "Mon, 3 Jan 2022 10:00:00 GMT"),
            paper("2601.00003", "Protein folding with transformers", "We evaluate a model." + C, "Tue, 6 Jan 2026 10:00:00 GMT"),
            paper("2611.00004", "Meta-Harness for coding agents", "A harness.", "Tue, 10 Nov 2026 10:00:00 GMT")]
    snap = core.SNAPSHOTS / "kaggle-arxiv" / "2026-11-20"
    snap.mkdir(parents=True)
    (snap / sources.KAGGLE_FILE).write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    def oai_page(recs, token):
        body = "".join(
            f'<record><header><identifier>oai:arXiv.org:{a}</identifier></header><metadata>'
            f'<arXiv xmlns="http://arxiv.org/OAI/arXiv/"><id>{a}</id><created>{d}</created>'
            f'<authors><author><keyname>Doe</keyname><forenames>Jane</forenames></author></authors>'
            f'<title>{t}</title><categories>cs.AI</categories><abstract>{b}</abstract></arXiv></metadata></record>'
            for a, d, t, b in recs)
        rt = f'<resumptionToken cursor="0" completeListSize="3">{token}</resumptionToken>' if token is not None else ""
        return ('<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords>' + body + rt +
                "</ListRecords></OAI-PMH>")
    pages = {"": oai_page([("2611.00004", "2026-11-10", "Meta-Harness for coding agents", "A harness."),
                           ("2611.00005", "2026-11-25", "Evaluating web agents", "LLM agents browse." + C)], "t1"),
             "t1": oai_page([("1901.00009", "2019-01-01", "Evaluating old agents", "LLM agents." + C),
                             ("2611.00006", "2026-11-26", "Cooking recipes", "Food.")], "")}
    calls = {"n": 0, "fail_at": 2}

    class R:
        def __init__(self, t): self.text = t

    def fake_get(sess, url, params, **k):
        calls["n"] += 1
        if calls["n"] == calls["fail_at"]:
            raise core.Stop("HTTP 503")
        return R(pages[params.get("resumptionToken", "")])
    real = sources.get
    sources.get = fake_get
    try:
        try:
            sources.search_arxiv("ax_t")
            raise AssertionError("should stop when OAI-PMH fails")
        except core.Stop:
            pass
        rows = core.read_csv(sources.search_arxiv("ax_t"))             # resumes at page 2 with the saved token
    finally:
        sources.get = real
    assert calls["n"] == 3
    ids = {r["arxiv_id"] for r in rows}
    assert ids == {"2601.00001", "2611.00004", "2611.00005"}              # period, query, overlap counted once
    assert next(r for r in rows if r["arxiv_id"] == "2601.00001")["authors"] == "A. One; B. Two; C. Three"


def test_prefilter_never_drops_a_match():
    q = canonical()
    pre = q.prefilter()
    assert pre is not None
    for t, a in [("Harness for LLM evaluation", ""), ("A compound AI system benchmark", "We evaluate it."),
                 ("Evaluating GPT-4 assistants", "Assistants are tested."), ("Graph learning", "No agents here.")]:
        assert not q(t, a) or pre.search(f"{t} {a}")


def test_database_strings_follow_the_protocol():
    from slr.stage1_search import search_strings as strings
    sc = strings.scopus()
    assert sc.count("(") == sc.count(")") and "TITLE(benchmark*" in sc and "PUBYEAR > 2022" in sc
    assert all(s.count("*") <= 10 for s in strings.ieee())          # IEEE Xplore wildcard limit
    assert all('*"' not in q for q in strings.acm())                  # ACM: no wildcard inside a phrase


def test_ids():
    assert core.arxiv_id("10.48550/arXiv.2405.15793") == "2405.15793"
    assert core.arxiv_id("https://arxiv.org/abs/2405.15793v3") == "2405.15793"
    assert core.arxiv_id("10.1145/3597503.3639187") == ""
    assert core.norm_doi("https://doi.org/10.1145/ABC") == "10.1145/abc"
    assert core.norm_title("SWE-agent: {A}gent–Computer Interfaces!") == "swe agent agent computer interfaces"


def test_bibtex_and_ris():
    e = bib.parse_bibtex('@string{x = "Proc"} @inproceedings{k1, title = {The {LLM} Agent}, '
                         'booktitle = x # " 2024", year = 2024, eprint = {2405.15793}}')[0]
    assert (e["ID"], e["title"], e["booktitle"], e["year"]) == ("k1", "The LLM Agent", "Proc 2024", "2024")
    r = bib.parse_ris("TY  - JOUR\nTI  - A title\nAU  - Doe, J\nAU  - Roe, R\nPY  - 2025\nER  - \n")[0]
    assert r["TI"] == "A title" and r["AU"] == ["Doe, J", "Roe, R"]


def test_grams():
    from slr.stage1_search.term_mining import grams
    g = grams("We study the agent harness of LLM agents on SWE-bench.")
    assert "agent harness" in g and "llm agents" in g and "swe-bench" in g and "the" not in g and "of llm" not in g


def test_stats():
    p, lo, hi = core.wilson(27, 27)
    assert p == 1 and abs(lo - 0.8754) < 1e-3
    a = core.agreement([(1, 1)] * 45 + [(0, 0)] * 45 + [(1, 0)] * 5 + [(0, 1)] * 5)
    assert abs(a["raw"] - 0.9) < 1e-9 and abs(a["kappa"] - 0.8) < 1e-9


class FakeResponse:
    def __init__(self, status=200, text="", js=None, url=""):
        self.status_code, self.text, self._js, self.url, self.content = status, text, js, url, text.encode()

    def json(self):
        return self._js


class FakeSession:
    """arXiv id_list, OpenAlex doi filter and Crossref title search, from canned data."""
    headers = {}
    ABS = "We evaluate LLM agents with several scaffolds on a benchmark and report harness ablations in detail."

    def get(self, url, params=None, timeout=0):
        params = params or {}
        if "arxiv.org" in url:
            entries = "".join(
                f"<entry><id>http://arxiv.org/abs/{i}v2</id><title>Paper {i}</title><summary>{self.ABS}</summary>"
                f"<published>2025-02-01T00:00:00Z</published></entry>" for i in params["id_list"].split(","))
            return FakeResponse(text=f'<feed xmlns="http://www.w3.org/2005/Atom" '
                                     f'xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">{entries}</feed>')
        if "crossref" in url:
            return FakeResponse(js={"message": {"items": [
                {"title": ["Harness design for LLM agents"], "DOI": "10.1000/xyz", "issued": {"date-parts": [[2024]]},
                 "abstract": f"<jats:p>{self.ABS}</jats:p>", "container-title": ["Venue"]}]}})
        if "openalex" in url:
            return FakeResponse(js={"results": [], "meta": {}})
        if "semanticscholar" in url:                  # title match: none found
            return FakeResponse(status=404, js={"error": "Title match not found"})
        raise AssertionError(url)

    def post(self, url, params=None, json=None, headers=None, timeout=0, data=None):
        assert "semanticscholar" in url and len(json["ids"]) <= 500
        return FakeResponse(js=[None for _ in json["ids"]])


def test_enrich_fills_only_empty_fields():
    recs = [dict.fromkeys(core.FIELDS, "") for _ in range(3)]
    recs[0].update(record_id="a:1", source="openalex", title="Paper 2501.00001 on LLM agents", arxiv_id="2501.00001")
    recs[1].update(record_id="a:2", source="scopus", title="Harness design for LLM agents", year="2024")
    recs[2].update(record_id="a:3", source="scopus", title="Unrelated LLM agents", abstract="x" * 80, year="2023", doi="10.1/a")
    stats = enrich.enrich_records(recs, FakeSession())
    assert recs[0]["abstract"].startswith("We evaluate") and recs[0]["year"] == "2025"
    assert recs[1]["doi"] == "10.1000/xyz" and "crossref" in recs[1]["enriched_from"] and recs[1]["year"] == "2024"
    assert recs[2]["enriched_from"] == "" and stats["needed"] == 2


def test_enrich_skips_id_only_and_never_asks_openalex_about_its_own_records():
    calls = []

    class Counting(FakeSession):
        def get(self, url, params=None, timeout=0):
            calls.append(url)
            return super().get(url, params, timeout)

    recs = [dict.fromkeys(core.FIELDS, "") for _ in range(3)]
    recs[0].update(record_id="o:1", source="openalex", title="Benchmarking LLM agents without abstract", year="2024",
                   doi="10.9/oa")
    recs[1].update(record_id="r:1", source="openreview", title="LLM agents with a harness", abstract="y" * 80, year="2025")
    recs[2].update(record_id="s:1", source="scopus", title="Scaffolds for LLM agents", year="2024", doi="10.9/sc")
    stats = enrich.enrich_records(recs, Counting())
    assert stats["needed"] == 2                                   # the id-only OpenReview record is not looked up
    oa = [u for u in calls if "openalex" in u]
    assert len(oa) == 2                                           # scopus record only: DOI batch + title search
    assert sum("crossref" in u for u in calls) == 2               # both short-abstract records, free source first
    calls.clear()
    recs[2]["abstract"] = ""
    enrich.enrich_records([recs[2]], Counting(), paid=False)
    assert not any("openalex" in u for u in calls)                # --free-only never spends OpenAlex budget


def test_enrich_semantic_scholar_fills_abstracts_by_doi_and_title():
    ABS = "We compare agent harnesses for LLM agents on three benchmarks and report the effect of each scaffold."

    class S2(FakeSession):
        def get(self, url, params=None, timeout=0, headers=None):
            if "search/match" in url:
                return FakeResponse(js={"data": [{"title": "Agent scaffolds without a DOI for LLM agents", "year": 2025,
                                                  "abstract": ABS, "externalIds": {}}]})
            return super().get(url, params, timeout)

        def post(self, url, params=None, json=None, headers=None, timeout=0, data=None):
            return FakeResponse(js=[{"title": "x", "year": 2026, "abstract": ABS, "externalIds": {"DOI": "10.9/s2"}}
                                    if i == "DOI:10.9/s2" else None for i in json["ids"]])

    recs = [dict.fromkeys(core.FIELDS, "") for _ in range(2)]
    recs[0].update(record_id="o:9", source="openalex", title="Harness study of LLM agents", year="2026", doi="10.9/s2")
    recs[1].update(record_id="a:9", source="acl", title="Agent scaffolds without a DOI for LLM agents", year="2025")
    enrich.enrich_records(recs, S2(), paid=False)
    assert recs[0]["abstract"] == ABS and "semanticscholar" in recs[0]["enriched_from"]
    assert recs[1]["abstract"] == ABS and "semanticscholar-title" in recs[1]["enriched_from"]


def test_enrich_survives_semantic_scholar_refusing(monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda *_: None)

    class Refusing(FakeSession):
        def post(self, url, params=None, json=None, headers=None, timeout=0, data=None):
            return FakeResponse(status=429, text="Too Many Requests")

    recs = [dict.fromkeys(core.FIELDS, "") for _ in range(1)]
    recs[0].update(record_id="o:7", source="openalex", title="Harness study of LLM agents", year="2026", doi="10.9/x")
    stats = enrich.enrich_records(recs, Refusing(), paid=False)        # no Stop: the step is skipped
    assert stats["still_missing_abstract"] == 1


def test_env_file_fills_only_missing_variables(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text('# keys\nSLR_T_A="from-file"\nexport SLR_T_B=b\nSLR_T_C=file\n')
    monkeypatch.setenv("SLR_T_C", "terminal")
    monkeypatch.delenv("SLR_T_A", raising=False)
    monkeypatch.delenv("SLR_T_B", raising=False)
    core._load_env(f)
    assert os.environ["SLR_T_A"] == "from-file" and os.environ["SLR_T_B"] == "b" and os.environ["SLR_T_C"] == "terminal"


def test_dedupe_never_merges_numbered_titles():
    rows = []
    for i, t in enumerate(["Agent Bench 1: tasks for LLM agents", "Agent Bench 2: tasks for LLM agents",
                           "A study of harnesses for LLM agents", "A study of harness for LLM agents"]):
        rows.append({**dict.fromkeys(core.FIELDS, ""), "record_id": f"arxiv:{i}", "source": "arxiv",
                     "title": t, "year": "2025"})
    core.write_csv(core.FILTER / "unit.matched.csv", rows, core.FIELDS)
    s = dedupe.dedupe([core.FILTER / "unit.matched.csv"])
    assert s["database_unique"] == 3                                    # 1 and 2 stay apart; the plural pair merges
    for p in [core.FILTER / "unit.matched.csv", *(core.DEDUPE).glob("*")]:
        p.unlink()


# ------------------------------------------------------------------ end to end
def cli(*args):
    r = subprocess.run([sys.executable, "-m", "slr", *args], cwd=REPO, env={**os.environ}, capture_output=True, text=True)
    assert r.returncode == 0, f"{args}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
    return r.stdout


def wcsv(path, rows):
    core.write_csv(path, rows, list(rows[0]))


def test_pipeline_end_to_end():
    rng = random.Random(1)
    papers = [{"aid": f"25{i % 9 + 1:02d}.{10000 + i}", "rel": i < 120,
               "title": f"Harness ablation {i} for LLM agents" if i < 120 else f"Vision paper {i} on segmentation",
               "abs": ("We evaluate LLM agents with different scaffolds and harness designs on a benchmark."
                       if i < 120 else "We evaluate a convolutional network on natural images for segmentation.")}
              for i in range(400)]
    for i in range(5):                                                 # surveys: relevant-looking, excluded E7
        papers.append({"aid": f"2611.{20000 + i}", "rel": False, "title": f"A survey of harness design for LLM agents {i}",
                       "abs": "We survey evaluations of LLM agents and their scaffolds across benchmarks."})
    for src, p in (("arxiv", 0.75), ("openalex", 0.6)):
        rows = [{**dict.fromkeys(core.FIELDS, ""), "record_id": f"{src}:{x['aid']}", "source": src, "source_id": x["aid"],
                 "arxiv_id": x["aid"] if src == "arxiv" or k % 3 else "", "title": x["title"],
                 "abstract": "" if src == "openalex" and k % 11 == 0 else x["abs"], "year": "2025",
                 "run_id": f"{src}_t"} for k, x in enumerate(papers) if rng.random() < p]
        core.write_csv(core.RUNS / f"{src}_t.csv", rows, core.FIELDS)
    seeds = papers[:50] + papers[300:310]
    (TMP / "refs.bib").write_text("\n".join(f"@article{{s{j}, title = {{{x['title']}}}, year = {{2025}}, "
                                            f"eprint = {{{x['aid']}}}}}" for j, x in enumerate(seeds)))
    (TMP / "main.tex").write_text(r"\cite{s0,s1}")
    cli("ref", "--bib", str(TMP / "refs.bib"), "--tex", str(TMP / "main.tex"))
    ref = core.read_csv(core.REFS)
    for g in ref:
        rel = "Harness" in g["title"]
        g.update(human_decision="include" if rel else "exclude", human_code="" if rel else "E1", reviewer="t")
    wcsv(core.REFS, ref)
    rs = [{"arxiv_id": papers[60 + k]["aid"], "doi": "", "title": papers[60 + k]["title"], "expected": "include",
           "verified": "", "use": "1", "holdout": "", "notes": ""} for k in range(27)]   # optional recall set
    wcsv(core.CONFIG / "recall_set.csv", rs)
    cli("holdout")
    for run in ("arxiv_t", "openalex_t"):                              # no network: filter the raw runs directly
        cli("filter", run)
    kept = core.read_csv(core.FILTER / "openalex_t.matched.csv")
    assert not any("Vision" in r["title"] for r in kept if r["abstract"])
    cli("dedupe")
    ds = json.loads((core.DEDUPE / "dedupe_summary.json").read_text())
    union = {r["source_id"] for s in ("arxiv_t", "openalex_t") for r in core.read_csv(core.FILTER / f"{s}.matched.csv")}
    assert ds["database_unique"] == len(union)
    cli("recall", "--stage", "final")

    recs = {r["rid"]: r for r in core.read_csv(dedupe.MERGED)}

    def answer(batch):
        out = []
        for line in Path(batch).read_text().splitlines():
            r = recs[json.loads(line)["rid"]]
            if "survey" in r["title"].lower():
                out.append({"rid": r["rid"], "decision": "exclude", "criterion": "E7", "reason": "a survey"})
                continue
            rel = "harness" in (r["title"] + r["abstract"]).lower()
            out.append({"rid": r["rid"], "decision": "include" if rel else ("maybe" if not r["abstract"] else "exclude"),
                        "criterion": "I1,I2,I3" if rel else ("I1?" if not r["abstract"] else "E1"), "reason": "test"})
        return out

    for subset in ("calibration", "all"):
        cli("screen", "prepare", subset)
        bdir = sorted((core.SCREEN / "batches").glob(subset + "-*"))[-1]
        for b in sorted(bdir.glob("*.jsonl")):
            (TMP / "ans.json").write_text(json.dumps(answer(b)))
            cli("screen", "record", str(b), str(TMP / "ans.json"), "--model", "test")
        if subset == "calibration":
            assert "PASS" in cli("screen", "validate", "calibration")
    cli("screen", "sheets")
    for name, cols in (("check_includes.csv", ["human_decision"]), ("check_excludes.csv", ["human_decision"]),
                       ("blind_sample.csv", ["human1_decision", "human2_decision"])):
        rows = core.read_csv(core.SCREEN / "human" / name)
        for r in rows:
            for c in cols:
                t = r["title"].lower()
                r[c] = "include" if "harness" in t and "survey" not in t else "exclude"
            if "survey" in r["title"].lower():
                r["human_code" if "human_code" in r else "human1_code"] = "E7"
        if rows:
            wcsv(core.SCREEN / "human" / name, rows)
    assert "Test 3" in cli("screen", "validate", "final")
    cli("screen", "finalize")
    cli("fulltext", "prepare")
    ft = core.read_csv(core.FULLTEXT / "fulltext.csv")
    for k, r in enumerate(ft):
        code = "E5" if k % 25 == 0 else ("E2" if k % 10 == 0 else "")
        d = "exclude" if code else "include"
        r.update(retrieved="no" if code == "E5" else "yes", decision=d, code=code)
    wcsv(core.FULLTEXT / "fulltext.csv", ft)
    cli("fulltext", "summarize")
    assert len(core.read_csv(core.SCREEN / "surveys.csv")) >= 1
    # stages 8-9 (AI extraction, categories, results) need the API and real PDFs: not part of this offline test
    cli("status")


def test_runs_without_reference_set(monkeypatch):
    """The reference set is optional validation: without it the screening checks are skipped, not failed."""
    from slr.stage2_screening import full_text_screening as fulltext, title_abstract_screening as title_abstract
    monkeypatch.setattr(core, "REFS", TMP / "no_reference_set.csv")
    assert core.ref_includes() == []
    assert title_abstract.validate("calibration")["ref"]["gate"] is None
    assert fulltext.validate()["gate"] is None


def _topic_root(rqs: str) -> dict:
    """A root with the bundled data and a topic.yaml whose research questions are replaced by `rqs`."""
    root = Path(tempfile.mkdtemp(prefix="slr_rq_"))
    shutil.copytree(REPO / "protocol", root / "protocol")
    (root / "decisions").symlink_to(REPO / "decisions")
    for d in (REPO / "data").iterdir():
        if d.is_dir():
            (root / "data").mkdir(exist_ok=True); (root / "data" / d.name).symlink_to(d)
    t = (root / "protocol" / "topic.yaml").read_text()
    a, b = t.index("research_questions:"), t.index("\n\n# RQ2/RQ3: the groups")
    (root / "protocol" / "topic.yaml").write_text(t[:a] + rqs + t[b:])
    return {**os.environ, "SLR_ROOT": str(root), "SLR_DATA": str(root / "data")}


def test_any_number_of_research_questions():
    """The RQs in topic.yaml decide what is built: one RQ with one analysis builds that figure only."""
    if not (REPO / "data" / "08_synthesis").exists():
        return                                                   # no bundled data in this checkout
    env = _topic_root('research_questions:\n  RQ1: {question: "Which domains?", analyses: [studies_by_domain]}\nalways: []')
    r = subprocess.run([sys.executable, "-m", "slr", "results"], cwd=REPO, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    out = Path(env["SLR_ROOT"]) / "results"
    assert (out / "fig_A_overview.png").exists() and not (out / "fig_C_effects.png").exists()
    assert "## RQ1: studies_by_domain" in (out / "summary.md").read_text()
    caps = (out / "captions.md").read_text()
    assert "**Figure A.**" in caps and "**Figure C.**" not in caps

    env = _topic_root("research_questions:\n  RQ1: {question: x, analyses: [no_such_analysis]}\nalways: []")
    r = subprocess.run([sys.executable, "-m", "slr", "results"], cwd=REPO, env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "STOP: no analysis 'no_such_analysis'" in r.stderr


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} passed ({TMP})")


def test_ref_e7_counts_as_kept_for_sensitivity_only():
    from slr.stage2_screening.title_abstract_screening import kept, kept_for_ref
    assert kept_for_ref({"decision": "exclude", "criterion": "E7"})
    assert not kept("exclude")
    assert not kept_for_ref({"decision": "exclude", "criterion": "E2"})
    assert not kept_for_ref({"decision": "exclude", "criterion": "E27"})
    assert kept_for_ref({"decision": "maybe", "criterion": ""})


def test_fulltext_sections_and_rules():
    from slr.stage2_screening import full_text_screening as ft
    paper = ("Title\nAbstract\nWe study agents." + " x" * 400 + "\n1 Introduction\nAgents are popular. In this paper, we "
             "compare three scaffolds on SWE-bench.\nOur contributions are: (1) a controlled harness swap.\n"
             "2 Related Work\nMany.\n4 Experimental Setup\nWe use GPT-4o with a ReAct loop and a 30-step limit.\n"
             "Table 1: Resolve rate per scaffold.\nFigure 2: Ablation of the ReAct loop.\n5 Conclusion\nDone.\nReferences\n[1] x")
    ex = ft.sections(paper)
    assert "[INTRODUCTION]" in ex and "[EXPERIMENTAL SETUP]" in ex and "30-step limit" in ex and "Table 1:" in ex and "Figure 2: Ablation" in ex and "[CAPTIONS]" in ex
    assert "[CONTRIBUTIONS]" in ex and "controlled harness swap" in ex
    m = dict.fromkeys(ft.MECHS, "absent")
    ok = {"rid": "r", "decision": "include", "code": "", "model": "GPT-4o", "mechanisms": {**m, "LOOP": "described"},
          "reason": "x", "evidence": [{"quote": "ReAct loop"}], "i2": "c",
          "quality": {k: (1 if k in ft.COMMON + ft.FIT + ft.BY_TYPE["c"] else "NA") for k in ft.QUALITY}}
    assert ft.check(ok) == ""
    assert "quality" in ft.check({**ok, "quality": {}})                  # an include needs every item
    assert "wrong" in ft.check({**ok, "quality": {**ok["quality"], "R3": 3}})
    assert "I3" in ft.check({**ok, "mechanisms": m})                     # include without any mechanism
    assert "E1-E8" in ft.check({**ok, "decision": "exclude", "code": ""})
    assert ft.check({**ok, "decision": "maybe"})                          # no maybe at full text
    assert ft.needs_signoff({**ok, "decision": "exclude", "code": "E8", "evidence": []})
    assert ft.needs_signoff({**ok, "decision": "exclude", "code": "E8", "unsure": True})
    assert not ft.needs_signoff({**ok, "decision": "exclude", "code": "E8"})
    r = {"arxiv_id": "", "doi": "10.18653/v1/2024.acl-long.5", "url": "", "members": "openreview:abc;acl:x"}
    src = [s for s, _ in ft.pdf_candidates(r)]
    assert src == ["openreview", "acl"] and ft.pdf_candidates(r)[1][1] == "https://aclanthology.org/2024.acl-long.5.pdf"


def test_text_checks():
    from slr.stage2_screening import pdf_to_text as tx
    full = tx.full_text(["Agent Harness Study\nAbstract\nWe evalu-\nate agents.", "1 Introduction\nText.\n4 Experimental Setup\nIt costs $3 per task.\n5 Results\nGood.\nReferences\n[1] cost $9"])
    assert full.startswith("=== page 1 ===") and "=== page 2 ===" in full
    assert "evaluate" in tx.plain(full) and "=== page" not in tx.plain(full)
    ex = tx.sections(full)
    assert {"INTRODUCTION", "EXPERIMENTAL SETUP", "RESULTS", "COST LINES"} <= set(tx.labels(ex))
    assert "$3 per task" in ex and "$9" not in ex.split("[COST LINES]")[1]   # reference list not mined
    assert tx.garble_rate("(cid:12)(cid:13)") > 0.9 and tx.garble_rate("normal words here") == 0
    abstract = "We evaluate twelve agent harnesses on three benchmarks and report accuracy and cost for each one of them today in our study"
    assert tx.abstract_match("x " + abstract, abstract) == 1.0 and tx.abstract_match("nothing", abstract) == 0.0
    assert tx.abstract_match("x", "too short") is None
    assert tx.title_found("Agent Harness Study\nauthors", "Agent Harness Study") and not tx.title_found("other", "Agent Harness Study")
    assert tx.status({"error": "x"}, 0.01) == "unreadable" and tx.status({"chars": 10}, 0.01) == "low_text"
    assert tx.status({"chars": 5000, "garble_rate": 0.2}, 0.01) == "garbled" and tx.status({"chars": 5000, "garble_rate": 0}, 0.01) == "ok"


def test_bad_text_is_e5_and_counted_apart():
    from slr.stage2_screening import full_text_screening as ft
    bad = {"retrieved": "yes", "text_status": "garbled", "code": "E5"}
    assert ft._bad_text(bad) and not ft._not_retrieved(bad)
    assert ft._not_retrieved({"retrieved": "no", "text_status": "", "code": ""})
    assert not ft._bad_text({"retrieved": "yes", "text_status": "ok", "code": ""})


def test_abstract_any_layout_or_metadata():
    from slr.stage2_screening import pdf_to_text as tx
    body = "We study agent harnesses in depth. " * 12
    for head in ("Abstract\n", "Abstract—", "A B S T R A C T\n", "ABSTRACT: "):
        got = tx.find_abstract("Title\nAuthors\n" + head + body + "\n1 Introduction\nMore text.")
        assert got.startswith("We study") and "More text" not in got, head
    assert tx.find_abstract("no such word here", "Metadata abstract text.").endswith("Metadata abstract text.")
    assert "bibliographic record" in tx.find_abstract("nothing", "Meta.")


def test_sections_ignore_sentences_and_keep_subsections():
    from slr.stage2_screening import pdf_to_text as tx
    paper = ("Abstract\n" + "We study agents. " * 30 + "\n1 Introduction\nIntro text.\n4 Experiments\nWe run three agents.\n"
             "4.1 Setup\nWe use GPT-4o with 50 steps.\nresults in the log are kept.\n4.2 Evaluation\nPass@1 on SWE-bench.\n"
             "5 Results\nScores went up.\n6 Conclusion\nDone.")
    ex = tx.sections(paper)
    setup = ex.split("[EXPERIMENTAL SETUP]")[1].split("\n[")[0]
    assert "50 steps" in setup and "Pass@1" in setup and "Scores went up" not in setup     # subsections kept, stops at Results
    assert "results in the log are kept" in setup                                      # a sentence is not a heading


def test_model_and_release_lines():
    from slr.stage2_screening import pdf_to_text as tx
    paper = ("Abstract\n" + "We study agents. " * 30 + "\n1 Introduction\nIntro.\n4 Experiments\nSetup text.\n"
             "| SWE-agent | GPT-4o | 23.1 |\nWe also run Claude 3.5 Sonnet and Qwen2.5-72B with o3-mini as judge.\n"
             "Code is available at https://github.com/x/y.\n5 Conclusion\nDone.\nReferences\n[1] Llama paper")
    ex = tx.sections(paper)
    ml = ex.split("[MODEL LINES]")[1].split("\n[")[0]
    assert "GPT-4o | 23.1" in ml and "Claude 3.5 Sonnet" in ml and "Llama paper" not in ml   # tables kept, references not
    assert "github.com/x/y" in ex.split("[RELEASE LINES]")[1]
    assert not tx.MODEL.search("we used a small model for the o3 ozone dataset".replace("o3 ", "O3 "))


def test_quality_items_by_type_and_screener_field():
    from slr.stage2_screening import full_text_screening as ft
    m = dict.fromkeys(ft.MECHS, "absent")
    q = {k: "NA" for k in ft.QUALITY} | {k: 2 for k in ft.COMMON + ft.FIT + ft.BY_TYPE["a"]}
    d = {"rid": "r", "decision": "include", "code": "", "i2": "a", "model": "GPT-4o", "reason": "x",
         "mechanisms": {**m, "WHOLE": "varied"}, "quality": q}
    assert ft.check(d) == "" and ft.quality_score(d) == 1.0
    assert "wrong" in ft.check({**d, "quality": {**q, "K1": 1}})          # K1 does not apply to a benchmark-only paper
    assert ft.check(ft.normalize({**d, "quality": {**q, "K1": 1}})) == ""  # ... and is set to NA by normalize()
    unk = {**d, "quality": {**q, "C2": "NA", "C1": 0}}                    # C2 unknown: left out of the score
    assert ft.check(unk) == "" and ft.quality_score(unk) == round(8 / 10, 3)
    assert "wrong" in ft.check({**d, "quality": {**q, "B2": "NA"}})       # B2 applies to type a
    assert "I2 type" in ft.check({**d, "i2": ""})
    d2 = {**d, "i2": "a,c", "quality": {**q, "K1": 0, "K2": 0}}
    assert ft.check(d2) == "" and ft.quality_score(d2) == round(12 / 16, 3)  # C1-3 + B1-3 = 12 of max 16 (with K1, K2)


def test_manual_export_drop_folder():
    """`slr strings` writes exports/<source>/SEARCH.md; `slr import scopus` reads every file saved next to it
    and logs the generated query, so no query has to be typed by hand."""
    from slr.stage1_search import database_search, search_strings
    search_strings.write_guides()
    folder = core.DROP / "scopus"
    assert (folder / "SEARCH.md").exists()
    (folder / "part1.ris").write_text("TY  - JOUR\nTI  - Agent harness one\nPY  - 2025\nDO  - 10.1/a\nER  - \n")
    (folder / "part2.ris").write_text("TY  - JOUR\nTI  - Agent harness two\nPY  - 2026\nDO  - 10.1/b\nER  - \n")
    out = database_search.import_exports("scopus", run_id="scopus_droptest")
    assert len(core.read_csv(out)) == 2
    log = [r for r in core.read_csv(core.LOGS / "search_log.csv") if r["run_id"] == "scopus_droptest"]
    assert log and log[0]["server_query"] == search_strings.scopus()
