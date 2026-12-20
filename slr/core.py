"""Paths, config, record schema, normalization, file I/O, logging, HTTP and statistics."""
from __future__ import annotations

import csv
import datetime as dt
import functools
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(os.environ.get("SLR_ROOT", Path(__file__).resolve().parent.parent))


def _load_env(path: Path) -> None:
    """KEY=VALUE lines from .env (git-ignored) fill variables not already set in the terminal."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.removeprefix("export ").split("=", 1)
            v = v.strip()
            v = v[1:-1] if v[:1] in "\"'" and v[-1:] == v[:1] and len(v) > 1 else v.split(" #")[0].strip()   # quotes or trailing comment
            if v:                                                   # empty = not set
                os.environ.setdefault(k.strip(), v)


_load_env(ROOT / ".env")
# slr/ holds what is pushed: protocol, code, human decisions, results. Bulky data lives outside, in ../slr_data.
CONFIG = ROOT / "protocol"                     # protocol.yaml, codebook, rubric (fixed before screening)
PROMPTS = CONFIG / "prompts"
DECISIONS = ROOT / "decisions"                 # every human input: reviewers, overrides, corrections, hand extractions
RESULTS = ROOT / "results"                     # figures, tables and CSVs used by the paper
DATA = Path(os.environ.get("SLR_DATA", ROOT / "data"))   # full local data: set SLR_DATA (e.g. ../slr_data)
LOGS = DATA / "logs"

# Where each pipeline stage keeps its files: <data>/NN_stage/, numbered in run order. Every path in the code comes from here.
VALID = DATA / "00_validation"                 # optional checks: reference set, search recall, screening gates
DESIGN = VALID / "term_mining"                 # optional: search terms mined from the reference set
REFS = DECISIONS / "reference_set.csv"         # optional: human-labelled reference set (validation only)
COLLECT = DATA / "01_collection"               # stage 1: raw search downloads and one CSV per search run
RAW, RUNS, EXPORTS = COLLECT / "raw", COLLECT / "runs", COLLECT / "exports"
DROP = ROOT / "exports"                         # manual searches: put Scopus / IEEE / ACM export files in exports/<source>/
MANUAL_SOURCES = ("scopus", "ieee_xplore", "acm_dl")
ENRICH = DATA / "02_enrichment"                # stage 2: missing abstracts and years filled in
FILTER = DATA / "03_query_filter"              # stage 3: records that match the query
DEDUPE = DATA / "04_deduplication"             # stage 4: one record per study, automatic exclusions A1-A3
SCREEN = DATA / "05_title_abstract_screening"  # stage 5
FULLTEXT = DATA / "06_full_text_screening"     # full-text screening: PDFs, text, eligibility, quality
EXTRACT = DATA / "07_data_extraction"          # stage 7: extracted data, checks, mechanism coding
SYNTH = DATA / "08_synthesis"                  # extraction: one row per included study (domains, components)


def run_csv(run) -> Path:
    return RUNS / f"{Path(str(run)).stem}.csv"


def enriched_csv(run) -> Path:
    return ENRICH / f"{Path(str(run)).name.split('.')[0]}.enriched.csv"


def matched_csv(run) -> Path:
    return FILTER / f"{Path(str(run)).name.split('.')[0]}.matched.csv"
SNAPSHOTS = DATA / "snapshots"          # downloaded bulk metadata, shared by trial and real runs, never edited

FIELDS = ["record_id", "source", "source_id", "arxiv_id", "doi", "openalex_id", "title", "abstract", "authors",
          "year", "date", "venue", "url", "keywords", "run_id", "retrieved_at", "enriched_from", "match_basis",
          "type", "language", "cited_by", "peer_reviewed"]


class Stop(SystemExit):
    """A precondition failed. Fix the cause; never work around it."""

    def __init__(self, msg: str):
        super().__init__(f"STOP: {msg}")


# ------------------------------------------------------------------ config
@functools.lru_cache(maxsize=None)
def config() -> dict:
    import yaml
    with open(CONFIG / "protocol.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def search_date() -> str:
    d = (config().get("search_date") or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        raise Stop("set search_date: YYYY-MM-DD in protocol/protocol.yaml before searching.")
    return d


def period() -> tuple[str, str]:
    return config()["period_start"], search_date()


def database_sources() -> set[str]:
    return set(config()["sources"])


# ------------------------------------------------------------------ normalization
_ARXIV = re.compile(r"(?<!\d)(\d{4}\.\d{4,5})(?:v\d+)?(?!\d)")
_ARXIV_OLD = re.compile(r"\b([a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?\b")
_DOI = re.compile(r"^(https?://(dx\.)?doi\.org/|doi:)?10\.\d{4,9}/", re.I)


def arxiv_id(text) -> str:
    """Bare arXiv id (no version) from an id, URL, arXiv DOI (10.48550/arXiv.X) or free text."""
    if not text:
        return ""
    s = str(text).strip()
    if _DOI.match(s) and "10.48550" not in s:
        return ""                                   # a publisher DOI is never an arXiv id
    m = _ARXIV.search(s)
    if m:
        return m.group(1)
    m = _ARXIV_OLD.search(s) if "arxiv" in s.lower() else None
    return m.group(1).lower() if m else ""


def norm_doi(doi) -> str:
    d = str(doi or "").strip().lower()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d)
    return d.removeprefix("doi:").strip()


def norm_title(title) -> str:
    t = re.sub(r"[{}\\$]", "", str(title or ""))
    t = "".join(ch if unicodedata.category(ch)[0] in "LNM" else " " for ch in unicodedata.normalize("NFKD", t))
    t = t.encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip()


def clean(s) -> str:
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return ""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", str(s))).strip()   # no control chars


def title_similarity(a: str, b: str) -> float:
    from difflib import SequenceMatcher
    return SequenceMatcher(None, norm_title(a), norm_title(b)).ratio()


# ------------------------------------------------------------------ files
def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def sha256(path_or_text, is_text: bool = False) -> str:
    h = hashlib.sha256()
    if is_text:
        h.update(path_or_text.encode("utf-8"))
        return h.hexdigest()
    p = Path(path_or_text)
    files = sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]
    for f in files:
        h.update(f.relative_to(p).as_posix().encode() if p.is_dir() else b"")
        h.update(f.read_bytes())
    return h.hexdigest()


def ref_includes() -> list[dict]:
    """Optional validation. The 'include' rows of a human-labelled reference set (decisions/reference_set.csv), used to
    check that screening keeps known relevant papers. No file -> [] and every such check is skipped."""
    return [g for g in read_csv(REFS) if g.get("human_decision") == "include"]


def read_csv(path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        lines = (line.replace("\x00", "") for line in fh)       # files written before control chars were removed
        return [{k: (v or "") for k, v in row.items() if k is not None} for row in csv.DictReader(lines)]


def bib_corrections() -> dict[str, dict]:
    """rid -> {key, status, venue}: publication status of each included study, checked by hand against the cited
    (published) version (decisions/bibliographic_corrections.csv). Overrides the merged search record's peer_reviewed
    and venue in the corpus figures and the sensitivity split; screening (A3) used the search-date record."""
    return {r["rid"]: r for r in read_csv(DECISIONS / "bibliographic_corrections.csv")}


def write_csv(path, rows: list[dict], fields: list[str] | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: clean(r.get(k, "")) for k in fields})
    return path


def read_jsonl(path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_jsonl(path, rows) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def write_json(path, obj) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return path


def new_dir(path) -> Path:
    """Raw outputs are immutable: a run directory is created once and never overwritten."""
    path = Path(path)
    if path.exists() and any(path.iterdir()):
        raise Stop(f"{path} exists. Raw outputs are never overwritten; use another --run-id.")
    path.mkdir(parents=True, exist_ok=True)
    return path


def rel(path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT.parent.resolve()).as_posix()
    except ValueError:
        return str(path)


# ------------------------------------------------------------------ logging
@functools.lru_cache(maxsize=1)
def code_version() -> str:
    """Git commit of the code (with -dirty if modified), else a hash of the .py files: every log line is traceable."""
    code = Path(__file__).resolve().parent
    try:
        head = subprocess.run(["git", "-C", str(code), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5)
        if head.returncode == 0:
            dirty = subprocess.run(["git", "-C", str(code), "status", "--porcelain", "."],
                                   capture_output=True, text=True, timeout=5).stdout.strip()
            return head.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        pass
    h = hashlib.sha256()
    for f in sorted(code.rglob("*.py")):
        h.update(f.read_bytes())
    return "code-" + h.hexdigest()[:10]


def log(event: str, **fields) -> None:
    """Append one line to slr_data/logs/events.jsonl: the audit trail of every step."""
    append_jsonl(LOGS / "events.jsonl", [{"ts": now(), "event": event, "code": code_version(), **fields}])


SEARCH_LOG = ["run_id", "source", "date_run", "search_date", "period", "server_query", "filters",
              "n_server", "raw_dir", "raw_sha256", "operator", "notes"]


def log_search(**kw) -> None:
    """One row per search run in slr_data/logs/search_log.csv (published verbatim, PRISMA-S)."""
    path = LOGS / "search_log.csv"
    rows = read_csv(path)
    kw.setdefault("operator", os.environ.get("SLR_OPERATOR", ""))
    rows.append(kw)
    write_csv(path, rows, SEARCH_LOG)


# ------------------------------------------------------------------ http
def contact_email() -> str:
    """Polite-API contact (arXiv, OpenAlex, Crossref): SLR_EMAIL from .env, else protocol.yaml 'email', else none."""
    return os.environ.get("SLR_EMAIL") or config().get("email") or ""


def session():
    import requests
    s = requests.Session()
    email = contact_email()
    s.headers["User-Agent"] = f"slr-review (mailto:{email})" if email else "slr-review"
    return s


def get(sess, url: str, params: dict | None = None, tries: int = 5, pause: float = 0.0, ok=(200,), post: bool = False,
        json_body=None, headers: dict | None = None):
    """GET (or form POST for very long queries, or JSON POST when json_body is given) with exponential backoff.
    Returns the response for statuses in `ok`, None for 404, else stops."""
    for i in range(tries):
        try:
            if json_body is not None:
                r = sess.post(url, params=params, json=json_body, headers=headers, timeout=90)
            elif post:
                r = sess.post(url, data=params, timeout=90)
            else:
                r = sess.get(url, params=params, headers=headers, timeout=90) if headers else \
                    sess.get(url, params=params, timeout=90)
        except Exception as e:  # network errors
            err = repr(e)
        else:
            if r.status_code in ok:
                if pause:
                    time.sleep(pause)
                return r
            if r.status_code == 404:
                return None
            err = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (400, 401, 403):
                break
        time.sleep(min(120, 5 * 2 ** i))                        # 5, 10, 20, 40, 80, 120 ... seconds
    if "openalex" in url and "429" in err:
        err += (" -- daily OpenAlex budget probably used up (check api.openalex.org/rate-limit). "
                "Re-run tomorrow: cached lookups are kept.")
    raise Stop(f"{url} failed: {err}")


# ------------------------------------------------------------------ statistics
Z95 = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float, float]:
    """Proportion with its Wilson score 95% interval; NaNs when n = 0."""
    if n == 0:
        return (math.nan,) * 3
    p = k / n
    d = 1 + Z95 ** 2 / n
    c = (p + Z95 ** 2 / (2 * n)) / d
    h = Z95 * math.sqrt(p * (1 - p) / n + Z95 ** 2 / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def fmt_ci(t) -> str:
    return "n/a" if math.isnan(t[0]) else f"{t[0]:.3f} [{t[1]:.3f}, {t[2]:.3f}]"


def agreement(pairs: list[tuple]) -> dict:
    """Raw agreement, Cohen's kappa, Gwet's AC1 and PABAK for two raters, any number of categories."""
    n = len(pairs)
    if n == 0:
        return {"n": 0}
    cats = sorted({x for p in pairs for x in p}, key=str)
    po = sum(a == b for a, b in pairs) / n
    pa = {c: sum(a == c for a, _ in pairs) / n for c in cats}
    pb = {c: sum(b == c for _, b in pairs) / n for c in cats}
    pe = sum(pa[c] * pb[c] for c in cats)
    q = max(len(cats), 2)
    pe1 = sum(((pa[c] + pb[c]) / 2) * (1 - (pa[c] + pb[c]) / 2) for c in cats) / (q - 1)
    return {"n": n, "raw": po,
            "kappa": (po - pe) / (1 - pe) if pe < 1 else math.nan,
            "ac1": (po - pe1) / (1 - pe1) if pe1 < 1 else math.nan,
            "pabak": (q * po - 1) / (q - 1)}


def bootstrap_ci(pairs, stat: str, reps: int = 2000, seed: int = 0) -> tuple[float, float]:
    import random
    rng = random.Random(seed)
    vals = sorted(v for v in (agreement([pairs[rng.randrange(len(pairs))] for _ in pairs])[stat]
                              for _ in range(reps)) if not math.isnan(v)) if pairs else []
    if not vals:
        return (math.nan, math.nan)
    return vals[int(0.025 * len(vals))], vals[min(len(vals) - 1, int(0.975 * len(vals)))]


def say(*a) -> None:
    print(*a, file=sys.stderr if a and str(a[0]).startswith(("WARNING", "STOP")) else sys.stdout, flush=True)
