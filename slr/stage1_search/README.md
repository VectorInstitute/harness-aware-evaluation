# ① Search

Finds every candidate study: searches seven databases, keeps the records that match one Boolean query, and merges
duplicates. **52,303 records → 14,632 to screen.**

| File | Does | Command |
|---|---|---|
| `database_search.py` | searches arXiv, OpenAlex, OpenReview, ACL Anthology; imports the export files in `exports/<source>/` | `search <source>`, `import <source>` |
| `metadata_enrichment.py` | fills missing abstracts and years (arXiv, Crossref, Semantic Scholar, OpenAlex) | `enrich` |
| `boolean_query.py` | the canonical query, built from the blocks in `protocol/protocol.yaml` | |
| `query_filter.py` | applies that query to every record, the same way for every source | `filter` |
| `deduplication.py` | merges duplicates (ids, then titles); automatic exclusions A1 not English, A2 not a paper, A3 low-citation preprint | `dedupe` |
| `search_strings.py` | writes `exports/<source>/SEARCH.md`: the searches to run by hand on Scopus, IEEE Xplore and ACM DL | `strings` |
| `search_recall.py`, `term_mining.py` | optional validation: recall on known papers, term mining from a reference set | `recall`, `holdout`, `mine` |

How to run it:

1. `python -m slr strings`, then follow each `exports/<source>/SEARCH.md`: search Scopus, IEEE Xplore and ACM DL by
   hand and save the exported files next to it (these three have no open API).
2. `bash run.sh` (repo root): searches the four open sources, imports your exports, then filters and deduplicates.

Output in the data folder: `01_collection/`, `02_enrichment/`,
`03_query_filter/`, `04_deduplication/records.csv`. Raw downloads in `01_collection/raw/` are never edited.
