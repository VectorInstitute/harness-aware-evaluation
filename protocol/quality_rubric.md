# Quality appraisal (stage 6, same items as prompts/fulltext.md)

Scored by the LLM screener in the stage-6 call for every include (2 = yes, 1 = partial, 0 = no, NA = item does not
apply to the paper's I2 type), with a quote for every 1 or 2. Two humans double-rate a random 100 candidates; κ per
item is reported. Items follow 2026 SE-SLR practice: type-adapted criteria (Jiang, Lo, Liu 2026, arXiv 2512.22256),
0/1/2 scoring with RQ-relevance items and a threshold set after scoring (He et al. 2026, arXiv 2605.05267), concrete
items only (van der Kuil et al. 2026, arXiv 2608.20385).

## Use
- **Filter 2:** R2 = 2 (a controlled comparison with numbers), required by RQ2 and RQ3.
- **Filter 3:** rigour = (common + type items) / applicable maximum; threshold chosen after scoring from the cut table
  (`fulltext summarize`), logged in docs/DECISION_LOG.md. RQ-fit items are not part of rigour.
- The result (~600 candidates) goes to human review (-> ~200-250 final set for RQ1-RQ3).

## Common (every include)
| Item | 2 (yes) | 1 (partial) | 0 (no) |
|---|---|---|---|
| C1 Configuration specified | model version + harness name/version or code + key settings | model and harness named, settings missing | not identifiable |
| C2 Artifacts released | code AND data/traces released | one of them | neither |
| C3 Repeated runs or uncertainty | 2+ runs per configuration, or interval/SE with method | uncertainty without method, or repeats on a subset | single run |

## By I2 type
| Item | Type | 2 (yes) | 1 (partial) | 0 (no) |
|---|---|---|---|---|
| B1 Task source and construction | a | source and how tasks were built/filtered | source only | neither |
| B2 Quality control of tasks | a | task validation AND contamination or dedup check | one | neither |
| B3 Scoring defined and validated | a | metric/grader defined AND validated | defined only | not defined |
| P1 Protocol factor isolated | b | one protocol factor varied, rest fixed | varied with confounds | nothing varied |
| P2 Breadth | b | 2+ models AND 2+ benchmarks | one | neither |
| K1 Factor isolated | c, d | one factor changed, rest fixed and stated | one confound named | several change |
| K2 Reusable baseline | c, d | baseline on a public or released benchmark | own data only | no baseline |

## RQ fit (every include)
| Item | 2 (yes) | 1 (partial) | 0 (no) |
|---|---|---|---|
| R1 Harness varied (RQ1) | a mechanism or the whole harness compared/ablated | only described | none |
| R2 Controlled comparison with numbers (RQ2) | one factor changed, rest fixed, scores reported | numbers, but confounded or unclear | none |
| R3 Accuracy and cost (RQ3) | accuracy AND cost for each variant | cost not for each variant | no cost |
