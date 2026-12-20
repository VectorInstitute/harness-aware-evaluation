"""Full-text screening, PDF -> text. Local, no model.

  fulltext pilot    100 PDFs (stratified by publisher, >= 20 ref) through pypdf, PyMuPDF and pdfplumber
                    -> slr_data/06_full_text_screening/text/pilot/ (sample.csv, results.csv, report.md, review.html)
  fulltext extract  every retrieved PDF with the library chosen after the pilot (config: screening.fulltext_text)
                    -> text/full/<rid>.txt (all pages, '=== page N ===' markers), text/excerpt/<rid>.txt (what the LLM
                       reads, [SECTION] labels), text/index.csv (one row per PDF: checks and status)
"""
from __future__ import annotations

import html
import random
import re
import statistics
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ..core import FULLTEXT, ref_includes, SCREEN, Stop, config, log, read_csv, rel, say, write_csv

PDFS = FULLTEXT / "pdfs"
TEXT = FULLTEXT / "text"
FULL, EXCERPT, PILOT = TEXT / "full", TEXT / "excerpt", TEXT / "pilot"
INDEX = TEXT / "index.csv"
LIBS = ["pypdf", "pymupdf", "pdfplumber"]
MAX_PAGES = 80                     # main paper + start of the appendix; very long PDFs are rare and slow
MIN_CHARS = 2000                   # "readable" (plan, approved 2026-11-30)
INDEX_FIELDS = ["rid", "library", "pages", "pages_read", "chars", "garble_rate", "abstract_match", "title_found",
                "sections_found", "excerpt_chars", "status", "seconds", "error"]


# ------------------------------------------------------------------ reading a PDF
def read_pdf(path: Path, lib: str, max_pages: int = MAX_PAGES) -> tuple[list[str], int]:
    """(text of each page read, total pages) with one library."""
    if lib == "pypdf":
        from pypdf import PdfReader
        pages = PdfReader(path).pages
        return [(p.extract_text() or "") for p in pages[:max_pages]], len(pages)
    if lib == "pymupdf":
        import pymupdf
        with pymupdf.open(path) as doc:
            return [doc[i].get_text() for i in range(min(max_pages, doc.page_count))], doc.page_count
    if lib == "pdfplumber":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return [(p.extract_text() or "") for p in pdf.pages[:max_pages]], len(pdf.pages)
    raise ValueError(lib)


def full_text(pages: list[str]) -> str:
    return "\n".join(f"=== page {i} ===\n{t}" for i, t in enumerate(pages, 1))


def plain(text: str) -> str:
    """Page markers out, hyphenated line breaks joined, spaces collapsed."""
    text = re.sub(r"^=== page \d+ ===$", "", text, flags=re.M).replace("\r", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    return re.sub(r"[ \t]+", " ", text)


# ------------------------------------------------------------------ checks
def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def garble_rate(text: str) -> float:
    """Share of characters in extraction junk: (cid:N) glyphs, U+FFFD, and runs of single letters split by spaces."""
    if not text:
        return 1.0
    bad = sum(len(m) for m in re.findall(r"\(cid:\d+\)", text)) + text.count("�")
    bad += sum(len(m.group(0)) for m in re.finditer(r"(?:\b[A-Za-z] ){6,}", text))
    return round(bad / len(text), 4)


def abstract_match(text: str, abstract: str, n: int = 4) -> float | None:
    """Share of the metadata abstract's word 4-grams found in the first 20k characters of the text. Tests reading
    order (two-column pages) and character mapping against an independent source."""
    a = _words(abstract)
    if len(a) < 20:
        return None
    grams = {tuple(a[i:i + n]) for i in range(len(a) - n + 1)}
    t = _words(plain(text)[:20000])
    have = {tuple(t[i:i + n]) for i in range(len(t) - n + 1)}
    return round(len(grams & have) / len(grams), 3)


def title_found(first_page: str, title: str) -> bool:
    """>= 90% of the title's word pairs appear on page 1."""
    a, t = _words(title), _words(first_page)
    pairs = {tuple(a[i:i + 2]) for i in range(len(a) - 1)} or {tuple(a)}
    have = {tuple(t[i:i + 2]) for i in range(len(t) - 1)} | {tuple(t[i:i + 1]) for i in range(len(t))}
    return bool(a) and len(pairs & have) / len(pairs) >= 0.9


# ------------------------------------------------------------------ the excerpt the LLM reads
HEAD = re.compile(r"^\s*(?:\d+(?:\.\d+)*\.?|[IVX]+\.)?\s*(abstract|introduction|contributions?|method(?:s|ology)?|"
                  r"approach|experiments?|experimental \w+|empirical \w+|evaluation|setup|results|"
                  r"related work|background|discussion|conclusions?|limitations|references|appendix)\b[^\n]{0,40}$",
                  re.I | re.M)
CONTRIB = re.compile(r"[^.\n]*(?:our (?:main |key )?contributions?|we make the following contributions|"
                     r"in this (?:paper|work), we|this paper (?:introduces|presents|proposes))[^\n]*(?:\n[^\n]+){0,6}", re.I)
COST = re.compile(r"[^.\n]*(?:\$\s?\d|\bUSD\b|\bcosts?\b|\btokens?\b|\blatency\b|\bwall[- ]clock\b|\bbudget\b|"
                  r"\bAPI calls?\b|\b\d+\s*steps\b|step limit|max(?:imum)? (?:number of )?(?:steps|turns))[^.\n]*", re.I)
CAP = 34000                       # worst case: every part at its own limit fits
MODEL = re.compile(r"\b(?:GPT-?[345](?:\.\d)?\w*|GPT-4o\w*|ChatGPT|Claude[\w .-]{0,20}|Gemini[\w .-]{0,15}|Gemma\w*|"
                   r"Llama[\w .-]{0,15}|LLaMA\w*|Qwen[\w.-]*|DeepSeek[\w.-]*|Mistral\w*|Mixtral\w*|Phi-\d\w*|Kimi\w*|"
                   r"GLM-?\d\w*|Grok\w*|Command[- ]R\w*|CodeLlama\w*|StarCoder\w*|InternLM\w*|Yi-\d\w*)|"
                   r"\bo[134](?:-mini|-preview|-pro)?\b")
RELEASE = re.compile(r"github\.com/|huggingface\.co/|(?:code|data|dataset|benchmark|traces?|implementation)s?"
                     r"(?: and \w+)? (?:is|are|will be|has been|have been) (?:publicly |openly )?(?:available|released)|"
                     r"\bwe (?:release|open[- ]source)\b", re.I)


def matching_lines(text: str, rx: re.Pattern, n: int, each: int = 300) -> str:
    """Lines (sentences in prose, rows in tables) that match `rx`, first occurrence only, at most `n`."""
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if line and rx.search(line) and line[:each] not in out:
            out.append(line[:each])
            if len(out) >= n:
                break
    return "\n".join(out)
CAPTION = re.compile(r"^[ \t]*(?:(?:Table|Figure|Fig\.)[ \t]*\d+[ \t]*[:.|]|TABLE[ \t]+[IVXLC\d]+\b|FIGURE[ \t]+\d+\b)[^\n]*(?:\n[^\n]+)?", re.M)


def captions(text: str, each: int = 250, total: int = 7000) -> str:
    """Every table and figure caption (the label line plus the next line), each cut to `each` characters, first
    occurrence only, in order; the reference list is excluded by the caller."""
    seen, out = set(), []
    for m in CAPTION.finditer(text):
        c = re.sub(r"\s+", " ", m.group(0)).strip()[:each]
        key = re.match(r"\S+\s*\S+", c).group(0).lower().rstrip(":.|")
        if key not in seen:
            seen.add(key)
            out.append(c)
    return "\n".join(out)[:total]


ABSTRACT = re.compile(r"\b(?:abstract|a ?b ?s ?t ?r ?a ?c ?t)\b\s*[—–:.\-]?\s*", re.I)


def find_abstract(text: str, metadata: str = "", n: int = 2500) -> str:
    """The abstract from the PDF (the word 'Abstract' in any layout: own line, 'Abstract—…', 'A B S T R A C T'),
    ending at the introduction heading; if the PDF has none, the abstract from the metadata, marked as such."""
    m = ABSTRACT.search(text[:15000])
    if m:
        rest = text[m.end():m.end() + n + 500]
        stop = re.search(r"^\s*(?:\d+\.?|I\.)?\s*introduction\b|^\s*(?:keywords|index terms|ccs concepts)\b", rest, re.I | re.M)
        chunk = rest[:stop.start()] if stop else rest
        if len(chunk.strip()) >= 300:
            return chunk.strip()[:n]
    return f"(from the bibliographic record; not found in the PDF)\n{metadata.strip()[:n]}" if metadata.strip() else ""


FAMILY = {"introduction": "intro", "contribution": "intro", "experiment": "setup", "evaluation": "setup",
          "setup": "setup", "empirical": "setup", "method": "method", "approach": "method", "result": "results"}


def family(name: str) -> str:
    return next((f for k, f in FAMILY.items() if name.startswith(k)), name)


def is_heading(m: re.Match) -> bool:
    """A real heading, not a sentence that starts with the same word: the word is capitalised, the line is short and
    does not end like a sentence."""
    line = m.group(0).strip()
    return m.group(1)[0].isupper() and len(line) <= 60 and not re.search(r"[.,;:]$", line)


def sections(text: str, cap: int = CAP, abstract: str = "") -> str:
    """Abstract, introduction, contribution statements, experimental setup (or the method section if there is none), results, every table/figure caption and cost lines,
    each with a [LABEL]. If the headings are not recognised, the first `cap` characters instead."""
    text = plain(text)
    heads = [(m.start(), m.group(1).lower()) for m in HEAD.finditer(text) if is_heading(m)]

    def part(*names, n=5000):
        """From the first heading in `names` to the next heading of a different family (so '4 Experiments' runs on
        through '4.1 Setup' and '4.2 Evaluation' and stops at '5 Results' or 'Conclusion')."""
        for i, (pos, name) in enumerate(heads):
            if any(name.startswith(x) for x in names):
                end = next((p for p, nm in heads[i + 1:] if family(nm) != family(name)), len(text))
                return text[pos:end][:n].strip()
        return ""
    body = text[:heads[[h[1] for h in heads].index("references")][0]] if any(h[1] == "references" for h in heads) else text
    cost = list(dict.fromkeys(m.group(0).strip()[:300] for m in COST.finditer(body)))[:15]
    out = []
    for label, chunk in (("ABSTRACT", find_abstract(text, abstract)), ("INTRODUCTION", part("introduction", n=4000)),
                         ("CONTRIBUTIONS", "\n".join(m.group(0).strip() for m in CONTRIB.finditer(text[:40000]))[:2000]),
                         ("EXPERIMENTAL SETUP", part("experimental", "experiment", "evaluation", "setup", "empirical", n=4000)),
                         ("METHOD", "" if part("experimental", "experiment", "evaluation", "setup", "empirical")
                                    else part("method", "approach", n=4000)),
                         ("RESULTS", part("results", n=2500)),
                         ("CAPTIONS", captions(body)),
                         ("COST LINES", "\n".join(cost)),
                         ("MODEL LINES", matching_lines(body, MODEL, 25)),
                         ("RELEASE LINES", matching_lines(body, RELEASE, 5))):
        if chunk:
            out.append(f"[{label}]\n{chunk}")
    found = {o.split("]")[0][1:] for o in out}
    if {"INTRODUCTION", "EXPERIMENTAL SETUP", "METHOD"} & found and len(found) >= 2:     # headings were recognised
        return "\n\n".join(out)[:cap]
    return text[:cap]


def labels(excerpt: str) -> list[str]:
    return re.findall(r"^\[([A-Z ]+)\]$", excerpt, re.M)


# ------------------------------------------------------------------ one PDF, one library
def measure(job: tuple) -> dict:
    """Read one PDF with one library and compute every check. Runs in a worker process."""
    rid, lib, title, abstract = job
    t0 = time.time()
    row = {"rid": rid, "library": lib}
    try:
        pages, total = read_pdf(PDFS / f"{rid}.pdf", lib)
    except Exception as e:                       # noqa: BLE001 — any parser failure = unreadable
        return row | {"status": "unreadable", "error": f"{type(e).__name__}: {e}"[:200], "seconds": round(time.time() - t0, 2)}
    full = full_text(pages)
    ex = sections(full, abstract=abstract)
    am = abstract_match(full, abstract)
    row |= {"pages": total, "pages_read": len(pages), "chars": len(plain(full).strip()), "garble_rate": garble_rate(full),
            "abstract_match": "" if am is None else am, "title_found": "yes" if title_found(pages[0] if pages else "", title) else "no",
            "sections_found": ";".join(labels(ex)), "excerpt_chars": len(ex), "seconds": round(time.time() - t0, 2), "error": ""}
    row["_full"], row["_excerpt"] = full, ex
    return row


def run(jobs: list[tuple], workers: int = 8):
    with ProcessPoolExecutor(workers) as pool:
        yield from pool.map(measure, jobs, chunksize=4)


def metadata() -> dict[str, dict]:
    """rid -> title, abstract (from the stage-5 sheet; independent of the PDF)."""
    return {r["rid"]: r for r in read_csv(SCREEN / "ta_final.csv")}


# ------------------------------------------------------------------ pilot
def stratum(r: dict) -> str:
    from .full_text_screening import publisher
    if r["pdf_source"].startswith("arxiv") or (r["arxiv_id"] and "openalex" not in r["pdf_source"]):
        return "arXiv"
    p = publisher(r)
    return {"Elsevier": "Elsevier/Springer", "Springer": "Elsevier/Springer", "OpenReview": "OpenReview/ACL",
            "ACL": "OpenReview/ACL"}.get(p, p if p in ("IEEE", "ACM") else "other")


QUOTA = {"arXiv": 40, "IEEE": 15, "ACM": 10, "Elsevier/Springer": 10, "OpenReview/ACL": 10, "other": 15}


def pilot(n_ref: int = 20, seed: int = 20261130, review_n: int = 15) -> None:
    """Test the three libraries on 100 PDFs. Writes text/pilot/: sample.csv, results.csv, <lib>/<rid>.txt excerpts,
    report.md (one table per library) and review.html (15 papers, the three excerpts side by side, good/bad ticks)."""
    from ..stage1_search.search_recall import Index
    from .full_text_screening import SHEET
    rows = [r for r in read_csv(SHEET) if r["retrieved"] == "yes" and (PDFS / f"{r['rid']}.pdf").exists()]
    rng = random.Random(seed)
    ix = Index(rows)
    ref = sorted({ix.find(g) for g in ref_includes()} - {""})
    pick = set(rng.sample(ref, min(n_ref, len(ref))))
    by = {}
    for r in rows:
        by.setdefault(stratum(r), []).append(r["rid"])
    have = Counter(stratum(r) for r in rows if r["rid"] in pick)
    for s, q in QUOTA.items():
        pool = sorted(set(by.get(s, [])) - pick)
        pick |= set(rng.sample(pool, max(0, min(len(pool), q - have[s]))))
    rest = sorted({r["rid"] for r in rows} - pick)
    pick |= set(rng.sample(rest, max(0, 100 - len(pick))))
    meta, sheet = metadata(), {r["rid"]: r for r in rows}
    sample = [{"rid": rid, "stratum": stratum(sheet[rid]), "ref": "yes" if rid in ref else "", "title": sheet[rid]["title"]}
              for rid in sorted(pick)]
    PILOT.mkdir(parents=True, exist_ok=True)
    write_csv(PILOT / "sample.csv", sample, ["rid", "stratum", "ref", "title"])
    say(f"pilot sample: {len(sample)} PDFs {dict(Counter(s['stratum'] for s in sample))}, ref {sum(bool(s['ref']) for s in sample)}")
    jobs = [(s["rid"], lib, s["title"], meta.get(s["rid"], {}).get("abstract", "")) for lib in LIBS for s in sample]
    results = []
    for row in run(jobs):
        d = PILOT / row["library"]
        d.mkdir(exist_ok=True)
        (d / f"{row['rid']}.txt").write_text(row.pop("_excerpt", ""), encoding="utf-8")
        row.pop("_full", None)
        results.append(row)
    fields = [f for f in INDEX_FIELDS if f != "status"]
    write_csv(PILOT / "results.csv", results, fields)
    report(sample, results)
    review(sample, rng.sample(sample, min(review_n, len(sample))))
    log("fulltext_pilot", n=len(sample), libraries=LIBS)
    say(f"-> {rel(PILOT / 'report.md')} and {rel(PILOT / 'review.html')}")


def _num(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def report(sample: list[dict], results: list[dict]) -> None:
    strata = {s["rid"]: s["stratum"] for s in sample}
    lines = ["# PDF-to-text pilot (100 PDFs)", "",
             "Checks: readable = no error and >= 2,000 characters; abstract match = share of the metadata abstract's word "
             "4-grams found in the text (reading order, character mapping); title on page 1; garble = share of junk "
             "characters ((cid:N), U+FFFD, s p a c e d letters); sections = labels the excerpt found.", "",
             "| library | readable | abstract match (median) | abstract match >= 0.8 | title on p.1 | garble (median) | "
             "garble > 1% | intro + setup/method found | sec / PDF (median) |", "|---|---|---|---|---|---|---|---|---|"]
    for lib in LIBS:
        rs = [r for r in results if r["library"] == lib]
        ok = [r for r in rs if not r.get("error") and (r.get("chars") or 0) >= MIN_CHARS]
        am = [_num(r.get("abstract_match")) for r in rs if _num(r.get("abstract_match")) is not None]
        gr = [_num(r.get("garble_rate")) for r in rs if _num(r.get("garble_rate")) is not None]
        both = [r for r in rs if "INTRODUCTION" in str(r.get("sections_found")) and ("EXPERIMENTAL SETUP" in str(r.get("sections_found")) or "METHOD" in str(r.get("sections_found")))]
        pct = lambda k, n: f"{k}/{n} ({100 * k / n:.0f}%)" if n else "–"
        lines.append(f"| {lib} | {pct(len(ok), len(rs))} | {statistics.median(am):.2f} | {pct(sum(a >= 0.8 for a in am), len(am))} | "
                     f"{pct(sum(r.get('title_found') == 'yes' for r in rs), len(rs))} | {statistics.median(gr):.4f} | "
                     f"{pct(sum(g > 0.01 for g in gr), len(gr))} | {pct(len(both), len(rs))} | "
                     f"{statistics.median([r['seconds'] for r in rs]):.2f} |")
    lines += ["", "## Abstract match by publisher (median)", "", "| publisher | n | " + " | ".join(LIBS) + " |",
              "|---|---|" + "---|" * len(LIBS)]
    for s in QUOTA:
        rids = {k for k, v in strata.items() if v == s}
        cells = []
        for lib in LIBS:
            v = [_num(r["abstract_match"]) for r in results if r["library"] == lib and r["rid"] in rids and _num(r.get("abstract_match")) is not None]
            cells.append(f"{statistics.median(v):.2f}" if v else "–")
        lines.append(f"| {s} | {len(rids)} | " + " | ".join(cells) + " |")
    lines += ["", "## Problems (any library: error, < 2,000 chars, abstract match < 0.5, or garble > 1%)", ""]
    for r in sorted(results, key=lambda r: (r["rid"], r["library"])):
        am, gr = _num(r.get("abstract_match")), _num(r.get("garble_rate"))
        if r.get("error") or (r.get("chars") or 0) < MIN_CHARS or (am is not None and am < 0.5) or (gr is not None and gr > 0.01):
            lines.append(f"- {r['rid']} ({strata[r['rid']]}) {r['library']}: chars={r.get('chars', 0)} abstract={r.get('abstract_match', '')} "
                         f"garble={r.get('garble_rate', '')} {r.get('error', '')}")
    (PILOT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def review(sample: list[dict], picks: list[dict]) -> None:
    """A local page: for each paper the PDF link and the three excerpts side by side, with good/bad ticks kept in the
    browser and a button that copies the ticks as JSON (paste them back to the chat)."""
    cards = []
    for s in picks:
        cols = []
        for lib in LIBS:
            t = (PILOT / lib / f"{s['rid']}.txt").read_text(encoding="utf-8") if (PILOT / lib / f"{s['rid']}.txt").exists() else ""
            cols.append(f"<div class=col><h3>{lib} <label><input type=radio name='{s['rid']}' value='{lib}'> best</label></h3>"
                        f"<pre>{html.escape(t[:6000])}</pre></div>")
        cards.append(f"<section><h2>{html.escape(s['title'])}</h2><p class=m>{s['rid']} · {s['stratum']}{' · ref' if s['ref'] else ''} · "
                     f"<a href='{(PDFS / (s['rid'] + '.pdf')).resolve().as_uri()}' target=_blank>open PDF</a> · "
                     f"<label><input type=checkbox name='{s['rid']}-allbad'> all three bad</label></p>"
                     f"<div class=row>{''.join(cols)}</div></section>")
    page = ("<!doctype html><meta charset=utf-8><title>PDF-to-text pilot review</title><style>"
            "body{font:14px system-ui;margin:0;padding:16px;background:#f6f7f6;color:#1c2422}section{background:#fff;border:1px solid #dde3e1;"
            "border-radius:8px;padding:12px;margin:0 0 16px}.row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}"
            "pre{white-space:pre-wrap;font-size:11px;max-height:420px;overflow:auto;background:#f6f7f6;padding:6px;margin:0}"
            "h2{font-size:15px;margin:0}h3{font-size:13px;margin:4px 0}.m{color:#5d6b67;margin:4px 0 8px}</style>"
            "<h1>PDF-to-text pilot: which excerpt reads best?</h1><p>For each paper open the PDF, then tick the library whose "
            "excerpt matches it best (or 'all three bad'). Then press <button id=copy>Copy my answers</button> and paste them in the chat.</p>"
            + "".join(cards) +
            "<script>const K='pdf_pilot';let s={};try{s=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){}"
            "document.querySelectorAll('input').forEach(i=>{const k=i.type=='radio'?i.name:i.name;"
            "if(i.type=='radio')i.checked=s[k]===i.value;else i.checked=!!s[k];"
            "i.onchange=()=>{s[k]=i.type=='radio'?i.value:i.checked;try{localStorage.setItem(K,JSON.stringify(s))}catch(e){}}});"
            "document.getElementById('copy').onclick=async e=>{const t=JSON.stringify(s);try{await navigator.clipboard.writeText(t);"
            "e.target.textContent='Copied'}catch(_){prompt('Copy:',t)}};</script>")
    (PILOT / "review.html").write_text(page, encoding="utf-8")


# ------------------------------------------------------------------ full run
def status(row: dict, max_garble: float) -> str:
    if row.get("error"):
        return "unreadable"
    if (row.get("chars") or 0) < MIN_CHARS:
        return "low_text"
    return "garbled" if (_num(row.get("garble_rate")) or 0) > max_garble else "ok"


BAD = ("unreadable", "low_text", "garbled")
FAILED = TEXT / "failed.csv"


def _settings() -> tuple[str, float]:
    cfg = config()["screening"].get("fulltext_text") or {}
    lib, max_garble = cfg.get("library"), cfg.get("max_garble")
    if lib not in LIBS or max_garble is None:
        raise Stop("STOP: set screening.fulltext_text.library and max_garble in protocol/protocol.yaml after the pilot "
                   "(python3 -m slr fulltext pilot)")
    return lib, float(max_garble)


def extract(limit: int = 0, retry_failed: bool = False) -> None:
    """Every retrieved PDF -> text/full, text/excerpt, text/index.csv (library and garble threshold from config
    screening.fulltext_text). Resumes: PDFs already in index.csv are skipped.
    --retry-failed: PDFs with a bad status (unreadable, low_text, garbled) are read again, first with the configured
    library (picks up a PDF you replaced by hand), then with each other library; the first 'ok' result is kept.
    Bad PDFs count as 'full text not usable' (E5, reported with the reports not retrieved). text/failed.csv lists them;
    ref papers are flagged."""
    from .full_text_screening import FIELDS, SHEET
    lib, max_garble = _settings()
    rows = read_csv(SHEET)
    index = {r["rid"]: r for r in read_csv(INDEX)} if INDEX.exists() else {}
    meta = metadata()
    have = [r for r in rows if r["retrieved"] == "yes" and (PDFS / f"{r['rid']}.pdf").exists()]
    if retry_failed:
        todo = [r for r in have if index.get(r["rid"], {}).get("status") in BAD]
        order = [lib] + [x for x in LIBS if x != lib]
    else:
        todo = [r for r in have if r["rid"] not in index]
        order = [lib]
    if limit:
        todo = todo[:limit]
    FULL.mkdir(parents=True, exist_ok=True)
    EXCERPT.mkdir(parents=True, exist_ok=True)
    fixed, pending = 0, {r["rid"]: r for r in todo}
    for k, use in enumerate(order):
        jobs = [(r["rid"], use, r["title"], meta.get(r["rid"], {}).get("abstract", "")) for r in pending.values()]
        if not jobs:
            break
        say(f"{'retry: ' if retry_failed else ''}{len(jobs)} PDFs with {use}")
        for i, row in enumerate(run(jobs), 1):
            full, ex = row.pop("_full", ""), row.pop("_excerpt", "")
            row["status"] = status(row, max_garble)
            last = k == len(order) - 1
            if row["status"] == "ok" or not retry_failed or last:
                if full:
                    (FULL / f"{row['rid']}.txt").write_text(full, encoding="utf-8")
                    (EXCERPT / f"{row['rid']}.txt").write_text(ex, encoding="utf-8")
                if retry_failed and row["status"] != "ok":
                    row["error"] = (row.get("error") or "") + f" [tried {', '.join(order)}]"
                index[row["rid"]] = row
                pending.pop(row["rid"], None)
                fixed += retry_failed and row["status"] == "ok"
            if i % 250 == 0:
                write_csv(INDEX, list(index.values()), INDEX_FIELDS)
                say(f"  {i}/{len(jobs)}")
    write_csv(INDEX, list(index.values()), INDEX_FIELDS)
    for r in rows:
        if r["rid"] in index:
            r["text_status"], r["text_chars"] = index[r["rid"]]["status"], str(index[r["rid"]].get("excerpt_chars", ""))
    write_csv(SHEET, rows, FIELDS)
    failed = failures(rows, index, meta)
    counts = Counter(r["status"] for r in index.values())
    log("fulltext_extract", library=lib, max_garble=max_garble, retry=retry_failed, read=len(todo), fixed=fixed,
        status=dict(counts), ref_failed=[f["rid"] for f in failed if f["ref"]])
    say(f"{'retry: fixed ' + str(fixed) + ' of ' + str(len(todo)) + '; ' if retry_failed else 'read ' + str(len(todo)) + ' new; '}"
        f"status over all {len(index)}: {dict(counts)} -> {rel(INDEX)}")
    ref = [f for f in failed if f["ref"]]
    say(f"bad PDFs: {len(failed)} -> {rel(FAILED)} (counted as full text not usable, E5)"
        + (f"\nREFERENCE-SET PAPERS WITH A BAD PDF ({len(ref)}): replace the PDF by hand, then run `fulltext extract --retry-failed`:\n"
           + "\n".join(f"  {f['rid']} {f['status']}: {f['title'][:90]}" for f in ref) if ref else ""))


def failures(rows: list[dict], index: dict, meta: dict) -> list[dict]:
    """text/failed.csv: every PDF whose text is not usable, ref papers first, then by citations."""
    from ..stage1_search.search_recall import Index
    ix = Index(rows)
    ref = {ix.find(g) for g in ref_includes()} - {""}
    out = [{"rid": r["rid"], "ref": "yes" if r["rid"] in ref else "", "status": index[r["rid"]]["status"],
            "cited_by": meta.get(r["rid"], {}).get("cited_by", ""), "pages": index[r["rid"]].get("pages", ""),
            "chars": index[r["rid"]].get("chars", ""), "garble_rate": index[r["rid"]].get("garble_rate", ""),
            "error": index[r["rid"]].get("error", ""), "title": r["title"], "year": r["year"], "doi": r["doi"],
            "pdf": rel(PDFS / f"{r['rid']}.pdf")}
           for r in rows if index.get(r["rid"], {}).get("status") in BAD]
    out.sort(key=lambda f: (not f["ref"], -int(f["cited_by"] or 0)))
    write_csv(FAILED, out, list(out[0]) if out else ["rid", "ref", "status", "title"])
    return out


def excerpts() -> None:
    """Rebuild every text/excerpt/<rid>.txt from text/full/<rid>.txt (after a change to sections(); no PDF reading)."""
    meta, index = metadata(), {r["rid"]: r for r in read_csv(INDEX)}
    n = 0
    for f in sorted(FULL.glob("*.txt")):
        ex = sections(f.read_text(encoding="utf-8"), abstract=meta.get(f.stem, {}).get("abstract", ""))
        (EXCERPT / f.name).write_text(ex, encoding="utf-8")
        if f.stem in index:
            index[f.stem]["excerpt_chars"], index[f.stem]["sections_found"] = len(ex), ";".join(labels(ex))
        n += 1
    write_csv(INDEX, list(index.values()), INDEX_FIELDS)
    log("fulltext_excerpts", n=n)
    say(f"rebuilt {n} excerpts -> {rel(EXCERPT)}")
