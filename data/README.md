# Data (replication bundle)

The files `python -m slr results` reads, so a fresh clone rebuilds every figure, table and number without the full
working data or any API call. Same stage folders as the pipeline:

```
04_deduplication/              automatic exclusions (per record) and duplicate counts
05_title_abstract_screening/   title/abstract decision per record
06_full_text_screening/        full-text decision and quality score per report; included.csv = eligible
07_data_extraction/full/       extracted studies, mechanisms, comparisons, tables; checked/ = verified; categories/ = coding
08_synthesis/                  one row per included study: domain, type, components varied
```
04_deduplication/              automatic exclusions (per record) and dedupe counts
05_title_abstract_screening/           title/abstract decision per record
06_full_text_screening/  full-text decision and quality score per report; included.csv = eligible
07_data_extraction/full/     extracted studies, mechanisms, comparisons and tables; checked/ = verified; categories/ = coding
08_synthesis/           one row per included study: domain, type, components varied
```
04_deduplication/              automatic exclusions (per record) and duplicate counts
05_title_abstract_screening/   title/abstract decision per record
06_full_text_screening/        full-text decision and quality score per report; included.csv = eligible
07_data_extraction/full/       extracted studies, mechanisms, comparisons, tables; checked/ = verified; categories/ = coding
08_synthesis/                  one row per included study: domain, type, components varied
```

Abstracts and keywords are left out (third-party text). Rebuilt from the full data with
`SLR_DATA=../slr_data python -m slr bundle`. PDFs, raw search downloads and AI logs stay in the full working data.
