"""Search strings for the databases searched through their web interfaces (Scopus, IEEE Xplore, ACM DL),
generated from the query blocks in protocol/protocol.yaml, so they never drift from the protocol.

    python -m slr strings            prints every string, ready to paste

Scopus runs the canonical query exactly. IEEE Xplore allows at most 10 wildcards per search, so the query is
run as four searches whose union is the query (relying on IEEE's automatic plural/stem matching for complete
words). ACM DL runs it as one query. Every export is filtered again locally with the canonical query.
"""
from __future__ import annotations

import re

from ..core import DROP, ROOT, Stop, config, period, say

# Truncated stems that are not words themselves: IEEE needs the wildcard; for complete words (agent*, benchmark*)
# IEEE's stemming already matches the plural and verb forms.
IEEE_KEEP = {"evaluat", "ablat", "compar", "reproducib", "outperform", "measur", "assess", "reliab", "orchestrat",
             "delegat", "experiment"}
EXPECTED = ("((agent or (llm and agent_word)) and ((harness and evaluation) or evaluation_title or "
            "(factor_title and evaluation))) or (harness_title and (agent or llm))")


def _norm_expr() -> str:
    e = re.sub(r"\b(AND|OR|NOT)\b", lambda m: m.group(1).lower(), " ".join(config()["query"].split()))
    return re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", e))


def scopus() -> str:
    """The canonical query in Scopus syntax: *_title blocks -> TITLE(), the rest -> TITLE-ABS-KEY()."""
    blocks = config()["blocks"]
    start, end = period()

    def sub(m):
        name = m.group(0)
        if name not in blocks:
            return name.upper()
        field = "TITLE" if name.endswith("_title") else "TITLE-ABS-KEY"
        return f"{field}({' OR '.join(blocks[name])})"
    expr = re.sub(r"[A-Za-z_]+", sub, _norm_expr())
    return f"({expr}) AND PUBYEAR > {int(start[:4]) - 1} AND PUBYEAR < {int(end[:4]) + 1}"


def _ieee_term(t: str, field: str) -> str:
    q = t.startswith('"')
    w = t.strip('"')
    if w.endswith("*") and w.rstrip("*").split()[-1].lower() not in IEEE_KEEP:
        w = w.rstrip("*")
    return f'"{field}":' + (f'"{w}"' if q or " " in w or "-" in w else w)


def ieee() -> list[str]:
    """Four searches whose union is the canonical query (each within IEEE's limit of 10 wildcards)."""
    if _norm_expr() != EXPECTED:
        raise Stop("the query in protocol/protocol.yaml changed; update slr/stage1_search/search_strings.py (IEEE branches) to match it")
    b = config()["blocks"]
    any_, ti = "All Metadata", "Document Title"
    g = lambda name, field=any_: "(" + " OR ".join(_ieee_term(t, field) for t in b[name]) + ")"
    who = f"({g('agent')} OR ({g('llm')} AND {g('agent_word')}))"
    out = [f"{who} AND {g('harness')} AND {g('evaluation')}",
           f"{who} AND {g('evaluation_title', ti)}",
           f"{who} AND {g('factor_title', ti)} AND {g('evaluation')}",
           f"{g('harness_title', ti)} AND ({g('agent')} OR {g('llm')})"]
    for i, s in enumerate(out, 1):
        if s.count("*") > 10:
            raise Stop(f"IEEE search {i} has {s.count('*')} wildcards (limit 10)")
    return out


def _acm_term(t: str) -> str:
    """ACM DL (Lucene): no wildcards inside quoted phrases, none for complete words (its stemming covers plurals;
    wildcards on common words overflow its query limit), kept only on stems that are not words (evaluat*)."""
    if t.startswith('"'):
        return '"' + t.strip('"').rstrip("*") + '"'
    if t.endswith("*") and t.rstrip("*").lower() not in IEEE_KEEP:
        return t.rstrip("*")
    return t


def acm() -> list[str]:
    """Four searches whose union is the canonical query (one query overflows ACM's limits):
    *_title blocks -> Title:(...), the rest -> Title, Abstract or author Keyword."""
    if _norm_expr() != EXPECTED:
        raise Stop("the query in protocol/protocol.yaml changed; update slr/stage1_search/search_strings.py (ACM branches) to match it")
    b = config()["blocks"]

    def g(name):
        terms = " OR ".join(_acm_term(t) for t in b[name])
        if name.endswith("_title"):
            return f"Title:({terms})"
        return f"(Title:({terms}) OR Abstract:({terms}) OR Keyword:({terms}))"
    who = f"({g('agent')} OR ({g('llm')} AND {g('agent_word')}))"
    return [f"{who} AND {g('harness')} AND {g('evaluation')}",
            f"{who} AND {g('evaluation_title')}",
            f"{who} AND {g('factor_title')} AND {g('evaluation')}",
            f"{g('harness_title')} AND ({g('agent')} OR {g('llm')})"]


def acm_url(query: str, collection: str = "dl") -> str:
    """collection: dl = ACM Full-Text collection; all = ACM Guide to Computing Literature."""
    import urllib.parse
    start, end = period()
    return ("https://dl.acm.org/action/doSearch?fillQuickSearch=false&expand=" + collection + "&AllField=" +
            urllib.parse.quote_plus(query) + f"&AfterYear={start[:4]}&BeforeYear={end[:4]}")


GUIDE = {   # site, where to paste, export format
    "scopus": ("Scopus", "https://www.scopus.com/search/form.uri?display=advanced",
               "Advanced document search: paste the query as is (the years are inside it).",
               "Export all results as **RIS**, with *Citation information*, *Bibliographical information* and "
               "*Abstract & keywords* ticked."),
    "ieee_xplore": ("IEEE Xplore", "https://ieeexplore.ieee.org/search/advanced/command",
                    "Advanced Search > Command Search: paste one search, set the years to {y0}-{y1}.",
                    "Export > Search Results > **CSV**, all results."),
    "acm_dl": ("ACM Digital Library", "https://dl.acm.org/search/advanced",
               "Open the link of each search (it sets the query, the years and the ACM Full-Text collection).",
               "Select all results > Export Citations > **BibTeX** > Download."),
}
CAP = ("If a search finds more results than the site exports at once (1,000 on IEEE Xplore and ACM DL), "
       "export it in year ranges (e.g. 2023-2025, then 2026). Every file goes in this folder; overlaps are removed later.")


def searches(source: str) -> list[str]:
    """The search strings typed into one database UI, in order."""
    return {"scopus": lambda: [scopus()], "ieee_xplore": ieee, "acm_dl": acm}[source]()


def logged_query(source: str) -> str:
    """The query recorded in the search log for an import: the strings themselves, numbered when there are several."""
    qs = searches(source)
    if len(qs) == 1:
        return qs[0]
    tag = {"ieee_xplore": "IEEE", "acm_dl": "ACM"}[source]
    return " || ".join(f"[{tag} {i}] {q}" for i, q in enumerate(qs, 1))


def search_md(source: str) -> str:
    start, end = period()
    name, url, where, export = GUIDE[source]
    qs = searches(source)
    out = [f"# {name}: manual search", "",
           f"Period {start} to {end}. {name} has no open API, so this search is run by hand on the website "
           "(usually needs library access).", "",
           f"1. Open {url}",
           f"2. {where.format(y0=start[:4], y1=end[:4])}",
           f"3. {export}",
           "4. Save the file(s) in this folder, then run `bash run.sh` (or `python -m slr import " + source + "`).", "",
           CAP, ""]
    for i, q in enumerate(qs, 1):
        title = f"## Search {i} of {len(qs)}" if len(qs) > 1 else "## Query"
        out += [title, ""]
        if source == "acm_dl":
            out += [f"[Open this search on ACM DL]({acm_url(q)})", "", "Query (for the record):", ""]
        out += ["```", q, "```", ""]
    return "\n".join(out)


def write_guides() -> list:
    paths = []
    for src in GUIDE:
        d = DROP / src
        d.mkdir(parents=True, exist_ok=True)
        (d / "SEARCH.md").write_text(search_md(src), encoding="utf-8")
        paths.append(d / "SEARCH.md")
    return paths


def show() -> None:
    """Write exports/<source>/SEARCH.md for the three manual databases and say what to do next."""
    paths = write_guides()
    say("Manual searches (Scopus, IEEE Xplore, ACM DL) written to:")
    for p in paths:
        say(f"  {p.relative_to(ROOT)}")
    say("Next: follow each SEARCH.md, save the exported files next to it, then run:  bash run.sh")
