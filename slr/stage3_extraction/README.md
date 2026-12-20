# ③ Extraction

Turns each included study into data: every results table that compares configurations, the mechanisms it varies or
keeps fixed, and its costs. **231 studies → checked comparisons → 35 categories.**

| File | Does | Command |
|---|---|---|
| `data_extraction.py` | the AI reads each PDF (text + page images, `claude-sonnet-5-5`, `prompts/extract.md`) and drafts the data; a review page for human checks | `extraction pilot / all / review` |
| `extraction_checks.py` | checks every draft: quotes and values found on the stated page, units, ranges; a second AI reader for the rest | `verify` |
| `mechanism_coding.py` | codes each mechanism into the codebook (`protocol/mechanism_categories.csv`) with two models; a page to check them | `categories calibrate / all / comparisons / review` |

Hand extractions (`decisions/manual_extraction/`) replace the AI draft for studies it could not do; human category
corrections (`decisions/category_checks/`) override the models. Output: `07_data_extraction/` in the data folder.

## Output contract

What synthesis reads. A review on another topic can extract differently, as long as it writes these files
(in `07_data_extraction/full/`) with these columns.

| File | One row per | Columns synthesis uses |
|---|---|---|
| `checked/tables_checked.csv` | table cell | `rid`, `row`, `model`, `role`, `column`, `metric`, `kind`, `unit`, `higher_is_better`, `value`, `harness_part` |
| `checked/table_pairs_checked.csv` | variant row paired with its baseline | `rid`, `factor`, `harness_part`, `model`, `same_model`, `metric`, `unit`, `score_baseline`, `score_variant`, `status` |
| `checked/comparisons_checked.csv` | comparison stated in the text | `rid`, `factor`, `harness_part`, `metric`, `score_baseline`, `score_variant`, `cost_baseline`, `cost_variant`, `cost_unit`, `status` |
| `categories/assigned.csv`, `categories/comparison_subtopics.csv` | mechanism / comparison | `rid`, `role` (varied or described), `final_part`, `code` (a codebook category) |
| `studies.csv`, `mechanisms.csv`, `comparisons.csv`, `tables.csv` | the drafts before checking | kept for the record |

Only rows whose `status` starts with `verified` or `corrected` enter the effect sizes. `08_synthesis/rq1_studies.csv`
(one row per study: `domain`, `study_type`, `varied`, `described`) is built from these by `python -m slr domains`.
