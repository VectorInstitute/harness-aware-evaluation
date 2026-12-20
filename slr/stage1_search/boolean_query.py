"""The canonical boolean query, evaluated locally and identically for every source."""
from __future__ import annotations

import functools
import re

from ..core import config


def term_regex(term: str) -> re.Pattern:
    """'"LLM agent*"' -> \\bllm[\\s-]*agent\\w*  ;  'evaluat*' -> \\bevaluat\\w*  ;  'disclosure' -> \\bdisclosure\\b"""
    t = term.strip().strip('"')
    trunc = t.endswith("*")
    words = [w for w in re.split(r"[\s\-]+", t.rstrip("*")) if w]
    return re.compile(r"\b" + r"[\s\-]*".join(map(re.escape, words)) + (r"\w*" if trunc else r"\b"), re.I)


class Query:
    """Blocks whose name ends in `_title` are matched against the title only; all others against
    title + abstract + keywords."""

    def __init__(self, blocks: dict[str, list[str]], expr: str):
        self.blocks = {k: [(t, term_regex(t)) for t in v] for k, v in blocks.items()}
        for tok in re.findall(r"[A-Za-z_]+", expr):
            if tok not in self.blocks and tok not in ("AND", "OR", "NOT"):
                raise ValueError(f"query uses unknown block {tok!r}")
        self.expr = re.sub(r"\b(AND|OR|NOT)\b", lambda m: m.group(1).lower(), " ".join(expr.split()))

    def hits(self, title: str = "", abstract: str = "", keywords: str = "") -> dict[str, list[str]]:
        full = " ".join(x for x in (title, abstract, keywords) if x)
        return {k: [t for t, rx in v if rx.search(title if k.endswith("_title") else full)]
                for k, v in self.blocks.items()}

    def __call__(self, title: str = "", abstract: str = "", keywords: str = "") -> bool:
        h = self.hits(title or "", abstract or "", keywords or "")
        return bool(eval(self.expr, {"__builtins__": {}}, {k: bool(v) for k, v in h.items()}))

    def prefilter(self):
        """A fast necessary condition, or None: one regex over the anchor blocks (agent, llm, agent_word, harness
        terms). Used only if the query is provably false whenever all anchor blocks are false."""
        anchors = [k for k in ("agent", "llm", "agent_word", "harness", "harness_title") if k in self.blocks]
        env = {k: k not in anchors for k in self.blocks}
        if not anchors or eval(self.expr, {"__builtins__": {}}, env):
            return None
        return re.compile("|".join(rx.pattern for k in anchors for _, rx in self.blocks[k]), re.I)

    def title_signal(self, title: str) -> bool:
        """Weak title-only test (used to decide which records are worth a metadata lookup)."""
        h = self.hits(title or "", title or "")
        return any(h[k] for k in ("agent", "llm", "agent_word", "harness") if k in h)


@functools.lru_cache(maxsize=1)
def canonical() -> Query:
    cfg = config()
    return Query(cfg["blocks"], cfg["query"])
