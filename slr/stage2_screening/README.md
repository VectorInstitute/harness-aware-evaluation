# ② Screening

Decides which studies are in: AI title/abstract screening, AI full-text screening with a quality score, then two
human reviewers. Criteria are in `protocol/prompts/`. **14,632 → 5,431 full texts → 644 candidates → 231 included.**

## Run order

| # | Command | Does | File |
|---|---|---|---|
| 1 | `screen prepare all` → `screen api all` → `screen finalize` | title/abstract screening in batches (`claude-haiku-5-5`, `prompts/screen.md`) | `title_abstract_screening.py` |
| 2 | `fulltext prepare` → `fulltext download` | one row per include; fetches the open PDFs | `full_text_screening.py` |
| 3 | *manual* `fulltext links` | page of PDFs that are not openly available, with the file name to save each as; re-run `fulltext download` | `full_text_screening.py` |
| 4 | `fulltext extract` | PDF → text and the excerpt the screener reads (local, no model) | `pdf_to_text.py` |
| 5 | `fulltext screen` → `fulltext validate` → `fulltext summarize` | full-text decision and quality score (`prompts/fulltext.md`); writes the sheet and the list of exclusions a person signs off; counts | `full_text_screening.py` |
| 6 | *manual* `fulltext review` | review page: two reviewers decide Include / Exclude on the 644 candidates; save their CSVs in `decisions/fulltext_review/` | `reviewer_page.py` |

`decisions/fulltext_review/final_decisions.csv` is the final set of 231. Every AI decision stores the model id and
the prompt's hash. Output in the data folder: `05_title_abstract_screening/`, `06_full_text_screening/`.

## Optional check

`sensitivity citation` (`citation_rule_check.py`) is not a step. It tests rule A3 from stage ① (low-citation
preprints removed before screening): a random sample of the removed records goes through steps 1–5, and the report
says how many would have been included. It lives here because it reuses this stage's screener.
