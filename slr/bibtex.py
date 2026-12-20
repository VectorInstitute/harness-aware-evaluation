"""Minimal, dependency-free BibTeX and RIS parsers (fast enough for the full ACL Anthology dump).

parse_bibtex(text) -> list of {"ENTRYTYPE", "ID", <field>: value, ...}   (field names lower-case)
parse_ris(text)    -> list of {"TY", "TI", "AB", "AU": [..], "PY", "DO", "UR", "JO"/"T2", "KW": [..], ...}
"""
from __future__ import annotations

import re

_MONTHS = {m: str(i) for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _read_braced(s: str, i: int) -> tuple[str, int]:
    """s[i] == '{' ; return (content, index after matching '}')."""
    depth, j = 0, i
    while j < len(s):
        ch = s[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def _read_quoted(s: str, i: int) -> tuple[str, int]:
    depth, j = 0, i + 1
    while j < len(s):
        ch = s[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == '"' and depth == 0:
            return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def _strip_latex(v: str) -> str:
    v = re.sub(r"\\[a-zA-Z]+\s*\{([^{}]*)\}", r"\1", v)     # \emph{x} -> x
    v = re.sub(r"\\[`'^\"~=.uvHtcdbk]\{?([a-zA-Z])\}?", r"\1", v)  # accents
    v = v.replace("{", "").replace("}", "").replace("\\&", "&").replace("~", " ")
    return re.sub(r"\s+", " ", v).strip()


_ENTRY = re.compile(r"@\s*([a-zA-Z]+)\s*([({])")
_FIELD = re.compile(r"([A-Za-z0-9_\-:.+]+)\s*=\s*")
_TOKEN = re.compile(r"[^,#}\s]+")


def parse_bibtex(text: str, strip_latex: bool = True) -> list[dict]:
    strings = dict(_MONTHS)
    out = []
    i, n = 0, len(text)
    while True:
        at = text.find("@", i)
        if at < 0:
            break
        m = _ENTRY.match(text, at)              # match at a position: slicing the text here would be O(n^2)
        if not m:
            i = at + 1
            continue
        etype = m.group(1).lower()
        j = m.end()
        if etype == "comment" or etype == "preamble":
            _, i = _read_braced(text, j - 1) if m.group(2) == "{" else (None, j)
            continue
        if etype == "string":
            body, i = _read_braced(text, j - 1)
            mm = re.match(r"\s*([^\s=]+)\s*=\s*[{\"](.*)[}\"]\s*$", body, re.S)
            if mm:
                strings[mm.group(1).lower()] = mm.group(2)
            continue
        # key
        k_end = text.find(",", j)
        if k_end < 0:
            break
        key = text[j:k_end].strip()
        j = k_end + 1
        entry = {"ENTRYTYPE": etype, "ID": key}
        while j < n:
            # skip whitespace/commas
            while j < n and text[j] in " \t\r\n,":
                j += 1
            if j >= n or text[j] in "})":
                j += 1
                break
            fm = _FIELD.match(text, j)
            if not fm:
                # malformed; jump to next entry
                j = text.find("\n@", j)
                j = n if j < 0 else j
                break
            fname = fm.group(1).lower()
            j = fm.end()
            parts = []
            while True:
                if j < n and text[j] == "{":
                    v, j = _read_braced(text, j)
                elif j < n and text[j] == '"':
                    v, j = _read_quoted(text, j)
                else:
                    mm = _TOKEN.match(text, j)
                    tok = mm.group(0) if mm else ""
                    j += len(tok)
                    v = strings.get(tok.lower(), tok)
                parts.append(v)
                while j < n and text[j] in " \t\r\n":
                    j += 1
                if j < n and text[j] == "#":
                    j += 1
                    while j < n and text[j] in " \t\r\n":
                        j += 1
                    continue
                break
            val = "".join(parts)
            entry[fname] = _strip_latex(val) if strip_latex else val
        out.append(entry)
        i = j
    return out


def parse_ris(text: str) -> list[dict]:
    out, cur = [], {}
    multi = {"AU", "A1", "A2", "KW"}
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])  - ?(.*)$", line)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "ER":
            if cur:
                out.append(cur)
            cur = {}
            continue
        if tag in multi:
            cur.setdefault(tag, []).append(val)
        elif tag in cur:
            cur[tag] += " " + val
        else:
            cur[tag] = val
    if cur:
        out.append(cur)
    return out
