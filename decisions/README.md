# Decisions

Every human input the pipeline reads. It is kept apart from the code and the generated data, so AI outputs can be
regenerated without losing human work, and so a reader can see exactly what people decided. Reviewers are anonymised.

| Folder / file | Holds |
|---|---|
| `fulltext_review/` | the two reviewers' Include/Exclude on the 644 candidates, their disagreements and the consensus; `final_decisions.csv` = the 231 |
| `manual_extraction/` | studies extracted by hand where the AI draft was not usable (3) |
| `category_checks/` | corrections to the AI's category labels |
| `extraction_checks/` | human checks of the extraction pilots |
| `dedupe_overrides.csv` | duplicate pairs decided by hand |
| `domain_check.csv` | corrections to the domain labels (none were needed) |
| `publication_dates.csv` | publication months looked up by hand for the 6 included studies whose record has only a year |

Optional: `reference_set.csv`, a hand-labelled list of known-relevant papers used to check screening
sensitivity.
