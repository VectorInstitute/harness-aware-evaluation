"""Consistency of the shipped results: every harness effect is grouped by the same category coding as RQ1 and Table A,
so Table A (categories) and Table B (components) can never disagree. Reads results/ and the bundled label file only.

    python -m pytest tests/test_consistency.py -q
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RES = REPO / "results"
LABELS = REPO / "data" / "07_data_extraction" / "full" / "categories" / "comparison_subtopics.csv"
REF_ROWS = {"Stronger model", "Environment change", "Evaluator change"}


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _code_part() -> tuple[dict, dict]:
    if not LABELS.exists():
        pytest.skip("bundled label file not present")
    lab = {r["id"]: r["code"] for r in _rows(LABELS)}
    part = {r["code"]: r["part"] for r in _rows(REPO / "protocol" / "mechanism_categories.csv")}
    return lab, part


def test_every_harness_effect_uses_its_category_component():
    lab, part = _code_part()
    for r in _rows(RES / "rq2_deltas_used.csv"):
        if r["row"] in REF_ROWS:
            continue
        code = lab.get(r["ckey"], "")
        assert code not in ("", "NH", "OTHER"), f"harness effect without a harness category: {r['ckey']}"
        assert part[code] == r["row"], f"{r['ckey']}: row {r['row']} but category {code} is {part[code]}"


def test_component_studies_equal_union_of_their_categories():
    lab, part = _code_part()
    comp, cat = defaultdict(set), defaultdict(set)
    for r in _rows(RES / "rq2_deltas_used.csv"):
        if r["row"] in REF_ROWS:
            continue
        comp[r["row"]].add(r["rid"]); cat[lab[r["ckey"]]].add(r["rid"])
    table_b = {r["part"]: int(r["studies"]) for r in _rows(RES / "table_B.csv")}
    for c, studies in comp.items():
        union = set().union(*(s for k, s in cat.items() if part[k] == c))
        assert studies == union and table_b[c] == len(union), c


def test_no_category_has_more_studies_than_its_component():
    table_b = {r["part"]: int(r["studies"]) for r in _rows(RES / "table_B.csv")}
    for a in _rows(RES / "table_A.csv"):
        if a["acc_n"]:
            assert int(a["acc_n"]) <= table_b[a["part"]], (a["category"], a["acc_n"], table_b[a["part"]])
