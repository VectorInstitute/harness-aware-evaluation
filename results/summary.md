# Results figures

Studies: 231. Effect sizes from verified items (tables and text); 'needs check', 'unusable' and figure readings left out.

## RQ1: studies_by_domain

## RQ1: components_by_domain

## RQ1: category_table
Table A: 35 categories; tested counts from component lists + labelled comparisons; 7 studies test no category.
Fig. E: 34 categories tested in >= 3 studies; 320 links shown (>= 3 studies).
BibTeX: 231 entries -> results/included_studies.bib (216 keys kept from the existing .bib).

## RQ2: effects_by_component
| Row | Pairs (studies) | Median Δ [IQR], points | % of studies improving |
|---|---|---|---|
| Context & memory | 2595 (84) | +1.7 [-1.4, +4.7] | 61.9% |
| Tool interfaces | 364 (29) | +5.5 [-3.8, +11.6] | 72.4% |
| Planning & execution | 444 (57) | +1.4 [-2.0, +5.0] | 63.2% |
| Coordination | 738 (42) | +0.9 [-1.1, +6.7] | 61.9% |
| Verification & recovery | 834 (54) | +2.1 [-2.1, +6.5] | 59.3% |
| Guardrails & permissions | 74 (8) | +1.2 [-0.5, +2.9] | 62.5% |
| Prompts & instructions | 579 (55) | +2.0 [-0.1, +6.6] | 72.7% |
| Whole harness | 1351 (85) | +3.5 [-0.2, +10.4] | 69.4% |
| Stronger model | 1141 (60) | +12.2 [+5.3, +21.1] | 100.0% |
| Environment change | 154 (18) | -2.4 [-4.9, +0.1] | 27.8% |
| Evaluator change | 47 (13) | -3.1 [-4.3, -0.2] | 15.4% |

## RQ2: harness_vs_model
Fig. F: 81 studies / 293 crossed result columns. Harness spread > model spread in 37% of studies; median variance share: model 61%, harness 24%, interaction 7%. Best model changes with the harness in 53% of studies; 19% of model pairs flip order.

## RQ2: effect_table
Table B: 11 rows (8 harness parts + 3 reference rows) -> results/table_B.*
Own vs other, Table B (median of study medians, own / other): Context & memory +5.6 / +0.0 (n 59/69); Tool interfaces +10.1 / +0.8 (n 14/22); Planning & execution +2.5 / +0.4 (n 25/44); Coordination +2.6 / +0.8 (n 27/30); Verification & recovery +4.5 / +0.3 (n 29/38); Guardrails & permissions +0.6 / +2.2 (n 7/3); Prompts & instructions +6.3 / +1.3 (n 18/43); Whole harness +8.8 / +0.6 (n 54/64)

## RQ2: sensitivity
Sensitivity groups (studies): all 231, peer 150, preprint 81, multi 182, single 49, q_high 129, q_low 102; quality cut 0.875.
Differences whose 95% interval excludes 0: Tool interfaces (peer − preprint -11.0 [-28.9, -0.1]).
Direction-free (median of study medians of |Δ|): components 4.3 to 8.2, whole harness 7.0, stronger model 12.2; harness rows below the model in 45 of 47 subgroup cells.

## RQ3: cost_vs_accuracy
Fig. D: 893 harness comparisons with cost on both sides (93 studies): better & cheaper 28%, better, costlier 34%, not better 39%.

## RQ3: reporting
Fig. G (studies with extracted results, n = 231): Cost in USD or tokens 60%, Time, steps or calls 51%, Run-to-run variation (SD, CI, ±) 58%, More than one run 79%, Number of tasks 65%

## corpus_figures
Review stages by year: share from 2026 Screened 68%, Eligible 76%, Candidates 87%, Included 90% -> fig_review_years
Corpus: 231 studies; by year 2024 3, 2025 19, 2026 209; 0 without a month (left out of the quarterly bars); status Conference 118, Preprint only 81, Workshop 19, Journal 13. Topic shift (earlier n=125 -> later n=106): largest rise Whole harness +9 pts, largest fall Coordination -14 pts.

## pipeline_figure
Pipeline figure: 11 steps -> results/fig_pipeline.png

## prisma_flow
PRISMA figure: 52,303 -> 231 -> results/fig_prisma.svg

## combined_figure
