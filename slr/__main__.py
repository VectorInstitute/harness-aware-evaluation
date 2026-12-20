"""Command line: python -m slr <command> [options].  `python -m slr -h` lists commands."""
from __future__ import annotations

import argparse
from pathlib import Path

from .stage1_search import search_recall as recall
from .stage2_screening import citation_rule_check as sensitivity
from .stage1_search import term_mining as terms
from .stage3_extraction import extraction_checks as verify
from .stage1_search import database_search as search
from .stage1_search import metadata_enrichment as enrich
from .stage1_search import query_filter as filtering
from .stage1_search import deduplication as dedupe
from .stage2_screening import title_abstract_screening as screen
from .stage2_screening import full_text_screening as fulltext
from .stage2_screening import pdf_to_text as text
from .stage2_screening import reviewer_page as review
from .stage3_extraction import data_extraction as extraction
from .stage3_extraction import mechanism_coding as categories
from .stage4_synthesis import replication_bundle as bundle
from .stage4_synthesis import domain_labels as domains
from .stage4_synthesis import prisma_flow as prisma
from .stage4_synthesis import results as results_mod
from .core import DECISIONS, FULLTEXT, REFS, ROOT, enriched_csv, matched_csv, read_csv, read_jsonl, run_csv, say


def status() -> None:
    """One-screen view of where the review stands."""
    def n(p):
        return len(read_csv(p)) if Path(p).exists() else "-"
    runs = filtering.search_runs()
    say(f"searches:  {', '.join(p.stem for p in runs) or 'none'}")
    say(f"enriched:  {sum(enriched_csv(p).exists() for p in runs)}/{len(runs)}   "
        f"filtered: {sum(matched_csv(p).exists() for p in runs)}/{len(runs)}")
    ref = read_csv(REFS)
    say(f"ref set:   {len(ref)} entries, {sum(g.get('human_decision') == 'include' for g in ref)} includes" if ref
        else "ref set:   none (optional; validation checks are skipped)")
    say(f"records:   {n(dedupe.MERGED)}   decisions: {len(read_jsonl(screen.DECISIONS))}   "
        f"full text: {n(fulltext.SHEET)}   eligible: {n(FULLTEXT / 'included.csv')}   candidates: {n(FULLTEXT / 'candidates.csv')}")
    fin = DECISIONS / "fulltext_review" / "final_decisions.csv"
    if fin.exists():
        say(f"final set: {sum(r['final'] == 'include' for r in read_csv(fin))} studies included after reviewer verification")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m slr", description=f"Systematic review pipeline ({ROOT})")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")
    add = lambda name, obj, help: sub.add_parser(name, help=help, description=obj.__doc__,
                                                 formatter_class=argparse.RawDescriptionHelpFormatter)

    p = add("search", search, "run a database search (arxiv | openalex | openreview | acl)")
    p.add_argument("source", choices=["arxiv", "openalex", "openreview", "acl"])
    p.add_argument("--run-id")
    p.add_argument("--dry-run", action="store_true", help="print the server query only (arxiv, openalex)")
    p.add_argument("--bib", help="acl: use a local anthology+abstracts.bib(.gz)")
    p = add("venues", search.list_venues, "list OpenReview venue ids containing PATTERN, or --check the configured ones")
    p.add_argument("pattern", nargs="?", default="")
    p.add_argument("--check", action="store_true", help="check every venue in protocol/protocol.yaml; writes slr_data/logs/venues_check.txt")
    p = add("import", search.import_exports, "import the Scopus / IEEE Xplore / ACM DL export files saved in exports/<source>/")
    p.add_argument("source", nargs="?", help="scopus | ieee_xplore | acm_dl | grey")
    p.add_argument("--source", dest="source_opt", help=argparse.SUPPRESS)          # old form, still accepted
    p.add_argument("--files", nargs="+", help="export files (default: every file in exports/<source>/)")
    p.add_argument("--query", help="the exact string typed into the database UI (default: the generated strings)")
    p.add_argument("--filters", default="")
    p.add_argument("--run-id")
    p = add("ref", recall.ref, "references.bib -> ref set for human labelling (validation only)")
    p.add_argument("--bib", required=True, help="the paper's .bib file")
    p.add_argument("--tex", required=True, help="the paper's main .tex file (marks which entries are cited)")
    p = add("enrich", enrich, "fill missing abstracts and years (arXiv, Crossref, Semantic Scholar, then OpenAlex)")
    p.add_argument("--free-only", action="store_true",
                   help="only the free lookups (arXiv, Crossref, Semantic Scholar); spends no OpenAlex budget")
    p.add_argument("runs", nargs="*", help="run ids (default: every search not yet enriched)")
    p = add("filter", filtering.filter_run, "apply the canonical query to search runs")
    p.add_argument("runs", nargs="*")
    add("dedupe", dedupe.dedupe, "merge filtered runs into slr_data/04_deduplication/records.csv")
    add("holdout", recall.holdout, "draw the recall hold-out once")
    p = add("recall", recall.recall, "search recall on the recall set and ref includes")
    p.add_argument("--stage", choices=["dev", "final"], default="dev")
    p = add("screen", screen, "title/abstract screening steps")
    ss = p.add_subparsers(dest="step", required=True, metavar="step")
    for name, help in (("prepare", "write batches"), ("api", "screen batches via the Anthropic API")):
        q = ss.add_parser(name, help=help)
        q.add_argument("subset", choices=["calibration", "sample", "all"])
        if name == "api":
            q.add_argument("--max-batches", type=int, default=0)
    q = ss.add_parser("record", help="record a chat answer (JSON array) for one batch")
    q.add_argument("batch")
    q.add_argument("answer")
    q.add_argument("--model", required=True)
    ss.add_parser("sheets", help="write the human verification sheets")
    q = ss.add_parser("validate", help="validate the LLM screener against human labels")
    q.add_argument("stage", choices=["calibration", "final"])
    ss.add_parser("finalize", help="final title/abstract decisions")
    p = add("fulltext", fulltext, "full-text screening: prepare, download, links, pilot, extract, screen, validate, summarize")
    p.add_argument("step", choices=["prepare", "download", "links", "pilot", "extract", "excerpts", "review", "testset", "screen", "test", "validate", "summarize"])
    p.add_argument("--limit", type=int, default=0, help="download/extract: at most N papers this run")
    p.add_argument("--max-batches", type=int, default=0, help="screen: at most N API calls")
    p.add_argument("--ref", action="store_true", help="screen: ref papers only (for the gate)")
    p.add_argument("--unsure", action="store_true", help="screen: second pass on the full text for unsure exclusions")
    p.add_argument("--workers", type=int, default=6, help="screen: API calls in parallel")
    p.add_argument("--test", action="store_true", help="screen: the 50 ref + 50 random test set only")
    p.add_argument("--retry-failed", action="store_true", help="extract: read bad PDFs again (configured library, then the others)")
    p = add("verify", verify, "extraction: automatic checks of the extraction drafts")
    p.add_argument("--ai", action="store_true", help="also run the second reader on comparisons the text check cannot confirm")
    p = add("sensitivity", sensitivity, "automated sensitivity check of the citation rule (A3)")
    p.add_argument("which", choices=["citation"])
    p.add_argument("--n", type=int, default=500)
    p = add("snowball", search.snowball, "backward and forward citation chasing of included studies")
    p.add_argument("--from", dest="start_from", choices=["both", "included", "surveys"], default="both",
                   help="starting papers: included studies, surveys (E7), or both")
    p.add_argument("--round", type=int, default=1)
    p.add_argument("--direction", choices=["both", "backward", "forward"], default="both")
    p = add("mine", terms, "derive search terms from the ref set (fetch: Mac; terms: offline)")
    p.add_argument("step", choices=["fetch", "terms"])
    p.add_argument("--n", type=int, default=4000, help="fetch: size of each background sample")
    p = add("count", terms.count, "OpenAlex hit count of a boolean string, or of every name<TAB>query line in --file")
    p.add_argument("query", nargs="?")
    p.add_argument("--file")
    add("prisma", prisma.prisma, "PRISMA 2020 counts (from the data files) and flow figure")
    p = add("extraction", extraction, "extraction: AI drafts from the PDFs (pilot | all), then a human checks them (review page)")
    p.add_argument("step", choices=["pilot", "all", "review"])
    p.add_argument("--n", type=int, default=0, help="pilot: number of studies (default from protocol.yaml)")
    p.add_argument("--round", type=int, default=1, help="pilot: round number; round 2+ draws new studies into slr_data/07_data_extraction/pilot<round>")
    p.add_argument("--set", default="pilot", help="review: pilot, pilot2, ... or full")
    p = add("categories", categories, "extraction: group mechanism names into categories (calibrate | all | missing | review)")
    p.add_argument("step", choices=["calibrate", "all", "missing", "comparisons", "review"])
    p.add_argument("--n", type=int, default=0, help="calibrate: sample size (default 300)")
    p.add_argument("--set", default="", help="review: calibration or all (default: all if assigned.csv exists)")
    add("domains", domains, "synthesis input: application domain + study coding per included study (slr_data/08_synthesis/rq1_studies.csv)")
    add("results", results_mod.results, "synthesis: every figure and table for the RQs in protocol/topic.yaml")
    add("reproduce", results_mod.results, "same as results: rebuild results/ from the bundled data in data/")
    add("bundle", bundle.bundle, "copy the data files `results` needs into data/ (replication bundle, no abstracts)")
    add("status", status, "where the review stands")
    sub.add_parser("strings", help="write exports/<source>/SEARCH.md: the manual searches for Scopus, IEEE Xplore and ACM DL")

    a = ap.parse_args(argv)
    if a.cmd == "search":
        if a.source == "arxiv":
            search.search_arxiv(a.run_id, a.dry_run)
        elif a.source == "openalex":
            search.search_openalex(a.run_id, a.dry_run)
        elif a.source == "openreview":
            search.search_openreview(a.run_id)
        else:
            search.search_acl(a.run_id, a.bib)
    elif a.cmd == "venues":
        if a.check:
            search.check_venues()
        else:
            print("\n".join(search.list_venues(a.pattern)))
    elif a.cmd == "import":
        src = a.source or a.source_opt
        if not src:
            p_err = "STOP: name the source, e.g.  python -m slr import scopus"
            raise SystemExit(p_err)
        search.import_exports(src, a.files, a.query, a.filters, a.run_id)
    elif a.cmd == "ref":
        recall.ref(Path(a.bib), Path(a.tex))
    elif a.cmd in ("enrich", "filter"):
        runs = [run_csv(r) for r in a.runs] or filtering.search_runs()
        for r in runs:
            if a.cmd == "enrich" and not a.runs and enriched_csv(r).exists():
                continue                                   # already enriched; name the run to redo it
            if a.cmd == "enrich":
                enrich.enrich_run(r, paid=not a.free_only)
            else:
                filtering.filter_run(r)
    elif a.cmd == "recall":
        recall.recall(a.stage)
    elif a.cmd == "screen":
        {"prepare": lambda: screen.prepare(a.subset), "api": lambda: screen.run_api(a.subset, a.max_batches),
         "record": lambda: screen.record_chat(a.batch, a.answer, a.model), "sheets": screen.human_sheets,
         "validate": lambda: screen.validate(a.stage), "finalize": screen.finalize}[a.step]()
    elif a.cmd == "fulltext":
        {"prepare": fulltext.prepare, "download": lambda: fulltext.download(a.limit), "links": fulltext.links, "pilot": text.pilot, "extract": lambda: text.extract(a.limit, a.retry_failed), "excerpts": text.excerpts, "review": review.review,
         "testset": fulltext.test_set, "test": fulltext.test_report,
         "screen": lambda: fulltext.screen(a.max_batches, ("ref" if a.ref else ("test" if a.test else "all")) + ("-unsure" if a.unsure else ""), a.workers),
         "validate": fulltext.validate, "summarize": fulltext.summarize}[a.step]()
    elif a.cmd == "verify":
        verify.run(a.ai)
    elif a.cmd == "sensitivity":
        sensitivity.citation(a.n)
    elif a.cmd == "snowball":
        search.snowball(a.start_from, a.round, a.direction)
    elif a.cmd == "mine":
        terms.fetch(a.n) if a.step == "fetch" else terms.terms()
    elif a.cmd == "count":
        terms.count(a.query, a.file)
    elif a.cmd == "strings":
        from .stage1_search import search_strings as db_strings
        db_strings.show()
    elif a.cmd == "categories":
        {"calibrate": lambda: categories.calibrate(a.n), "all": categories.run_all, "missing": categories.run_missing, "comparisons": categories.run_comparisons, "review": lambda: categories.review(a.set if a.set in ("calibration", "all") else "")}[a.step]()
    elif a.cmd == "extraction":
        {"pilot": lambda: extraction.run("pilot", a.n, a.round), "all": lambda: extraction.run("all"),
         "review": lambda: extraction.review(a.set)}[a.step]()
    else:
        {"dedupe": dedupe.dedupe, "holdout": recall.holdout, "prisma": prisma.prisma,
         "results": results_mod.results, "reproduce": results_mod.results, "domains": domains.main, "bundle": bundle.bundle, "status": status}[a.cmd]()


if __name__ == "__main__":
    main()
