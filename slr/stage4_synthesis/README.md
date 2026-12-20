# ④ Synthesis

Pools the extracted evidence into the paper's figures, tables and numbers. Only within-study changes are used
(same model on both sides, percentage points or cost ratios), summarised as medians across studies.

**Driven by the research questions.** `protocol/topic.yaml` lists each RQ with the analyses that answer it;
`python -m slr results` (alias `reproduce`) runs exactly those, plus the ones under `always`.

| File | Does |
|---|---|
| `results.py` | reads the RQ list, runs each analysis, writes `results/summary.md` and `results/captions.md` |
| `evidence.py` | shared rules: effects (Δ, success metrics only), costs, model × harness grids, plot style; `context()` loads everything once |
| `analyses/` | **one file per figure or table**, each with `run(ctx)` and its `CAPTION` |
| `topic.py` | loads the labels from `protocol/topic.yaml` (components, colours, categories, domains) |
| `summary_tables.py` | Tables A–B, the category network (Fig. E), `included_studies.bib` |
| `domain_labels.py` | one application domain per study (`claude-haiku-5-5`, cached) → `08_synthesis/rq1_studies.csv` |
| `corpus_figures.py`, `prisma_flow.py`, `pipeline_figure.py` | timeline and venues; PRISMA flow; pipeline figure (all counts read from the data) |
| `replication_bundle.py` | copies the files synthesis reads into `data/` |

| Analysis | Answers | Output |
|---|---|---|
| `studies_by_domain` | RQ1 | Fig. A |
| `components_by_domain` | RQ1 | Fig. B |
| `category_table` | RQ1 | Table A, Fig. E, `included_studies.bib` |
| `effects_by_component` | RQ2 | Fig. C |
| `harness_vs_model` | RQ2 | Fig. F |
| `effect_table` | RQ2, RQ3 | Table B |
| `cost_vs_accuracy` | RQ3 | Fig. D |
| `reporting` | RQ3 | Fig. G |
| `corpus_figures`, `prisma_flow`, `pipeline_figure`, `combined_figure` | the review itself | corpus figures, PRISMA, pipeline, Figs A–D on one page |

**Add an RQ:** copy an analysis file (e.g. `analyses/studies_by_domain.py`), change what it draws, and list its name
under the new RQ in `protocol/topic.yaml`. **Drop an RQ:** delete it from `topic.yaml`. A name with no file stops
the run with `STOP: no analysis '<name>'`.
