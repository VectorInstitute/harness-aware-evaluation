"""Replication bundle: copy the few data files that `python -m slr results` reads into data/, so a fresh clone can
rebuild every figure, table and number of the paper without the full 30 GB working data or any API call.

    SLR_DATA=../slr_data python -m slr bundle      # from the full local data -> data/
    python -m slr results                          # in a clone: reads data/ (the default when SLR_DATA is unset)

Abstracts and keywords are dropped (third-party text, and 90% of the size); every record keeps its id, title, year,
venue and decision, so each count in the PRISMA flow can still be traced to individual records.
"""
import csv
import shutil

from ..core import DATA, ROOT, Stop, rel, say

# stage file -> columns to drop. Everything here is read by `results` (synthesis) and nothing else is needed.
FILES = {
    "04_deduplication/dedupe_summary.json": None,
    "04_deduplication/auto_excluded.csv": ["abstract", "keywords", "authors"],      # excluded before screening
    "05_title_abstract_screening/ta_final.csv": ["abstract", "keywords"],
    "06_full_text_screening/fulltext.csv": [],
    "06_full_text_screening/included.csv": [],
    "07_data_extraction/full/studies.csv": ["notes"],                             # free-text working notes
    "07_data_extraction/full/mechanisms.csv": [],
    "07_data_extraction/full/comparisons.csv": [],
    "07_data_extraction/full/tables.csv": [],
    "07_data_extraction/full/checked/comparisons_checked.csv": [],
    "07_data_extraction/full/checked/table_pairs_checked.csv": [],
    "07_data_extraction/full/checked/tables_checked.csv": [],
    "07_data_extraction/full/categories/assigned.csv": [],
    "07_data_extraction/full/categories/comparison_subtopics.csv": [],
    "08_synthesis/rq1_studies.csv": [],
    "08_synthesis/rq1_map.csv": [],
    "08_synthesis/rq1_domains.jsonl": None,
}
OUT = ROOT / "data"
# working labels that name a local setup, replaced by a neutral label in the public copy (no count depends on them)
RELABEL = {"pdf_source": ("manual: publisher site via ", "manual: publisher site via library access")}  # (prefix, neutral label)


def bundle() -> None:
    if DATA.resolve() == OUT.resolve():
        raise Stop("SLR_DATA points at data/ itself; set it to the full working data (e.g. SLR_DATA=../slr_data).")
    csv.field_size_limit(10**9)
    total = 0
    for name, drop in FILES.items():
        src, dst = DATA / name, OUT / name
        if not src.exists():
            raise Stop(f"missing {src}: run the pipeline through synthesis first.")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if drop is None:                                   # json / jsonl: copied as is
            shutil.copy2(src, dst)
        else:
            with open(src, encoding="utf-8", newline="") as fi, open(dst, "w", encoding="utf-8", newline="") as fo:
                rd = csv.DictReader(fi)                    # values copied as is (bar RELABEL); only the dropped columns go
                wr = csv.DictWriter(fo, [k for k in rd.fieldnames if k not in drop], extrasaction="ignore")
                wr.writeheader()
                for row in rd:
                    for col, (prefix, label) in RELABEL.items():
                        if (row.get(col) or "").startswith(prefix):
                            row[col] = label
                    wr.writerow(row)
        total += dst.stat().st_size
        say(f"  {name}  {dst.stat().st_size / 1e6:5.1f} MB")
    say(f"bundle: {len(FILES)} files, {total / 1e6:.1f} MB -> {rel(OUT)}")
