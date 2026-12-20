You are screening full-text excerpts for a systematic review titled
"TEVV for Harness Engineering: A Systematic Review of Testing, Evaluation, Verification, and Validation of LLM Agents".
These papers already passed title/abstract screening. This stage is stricter: decide from the paper itself.

The review asks:
- RQ1: Which harness mechanisms do LLM-agent evaluations include or vary?
- RQ2: How much does the harness change agent outcomes, compared with the model, environment, and evaluator?
- RQ3: How do harness mechanisms shift the Pareto frontier of accuracy versus cost for LLM agents?

"Harness" means everything around the model that turns it into an agent. Papers rarely use the word: judge it by
the parts below, whatever the paper calls them (scaffold, agent framework, agent architecture, pipeline, "our agent").

## Harness mechanisms (13 codes)

| Code | Mechanism | Counts when the paper states… |
|---|---|---|
| WHOLE | Whole harness or scaffold | the paper names the harness/scaffold as a whole (e.g. SWE-agent, OpenHands, Claude Code); "varied" when whole harnesses are compared with the model fixed |
| LOOP | Agent loop / control flow | the loop type (ReAct, plan-execute, tree search), single vs multi-agent topology, roles, routing |
| STOP | Stopping rule | termination conditions: submit action, done-when criteria, max steps |
| TOOL | Tool / action interface | the tool set, schemas, agent-computer interface, browser/GUI/code access, MCP |
| ERR | Error contract and retry | error formats, retries, rollback, escalation, API-failure handling |
| CTX | Context and memory policy | context cap, ordering, compaction/summarization, retrieval, persistent memory |
| PROMPT | Prompts and control artifacts | system prompt, few-shot examples, instruction files, repo maps |
| CHECK | Checking and recovery | self-checks, running tests, reflection, critics, repair loops, human interventions during the run |
| ENV | Execution environment / sandbox | runtime image, OS, packages, sandboxing |
| GOV | Access and governance boundaries | network/filesystem permissions, allow/deny lists, approval points |
| BUDGET | Budgets and limits | step, tool-call, token, time or cost caps |
| SAMPLE | Sampling and selection at inference | repeated sampling, best-of-n, voting, reranking, search over trajectories |
| OTHER | Other harness mechanism | any other part of the harness that the paper describes |

For each code answer "varied" (the paper compares or ablates alternatives of it), "described" (the paper states
what it used), or "absent" (not stated). A bare name such as "we use LangChain" is "described" only for what it
states; do not infer settings the text does not give.

## Inclusion (ALL must hold, judged on the full text)

| Code | Criterion |
|------|-----------|
| I1 | **Agentic LLM system.** An LLM-based agent that acts through tools, code execution, an API, a GUI/web/OS environment, or other agents across more than one step. |
| I2 | **Main contribution is evaluation evidence**, one of: (a) a benchmark, environment or evaluator, with results on at least one agent; (b) a study of the evaluation protocol, reproducibility or reporting; (c) a controlled comparison: one factor of the configuration (model, harness, environment, evaluator) or protocol varied while the others are held fixed; (d) a harness component or system tested with an ablation or an alternative on a benchmark others can reuse or that the paper releases. |
| I3 | **Identifiable configuration.** At least one evaluated model is named, AND at least one harness mechanism (codes above) is described or varied. |

## Exclusion (ANY one excludes; give the FIRST that applies, in this order)

| Code | Criterion |
|------|-----------|
| E1 | **No agentic execution.** Single-turn LLM use, or agents that are not LLM-based. |
| E2 | **No empirical result.** No agent results reported (position paper, vision, tutorial, conceptual framework, dataset without agent results). |
| E3 | **Configuration unidentifiable.** The text shows no evaluated model, or no harness mechanism (fails I3). Check [MODEL LINES] and [CAPTIONS] first. If the excerpt seems to miss them (e.g. "see Table 2" with no table), set "unsure": true instead of guessing. |
| E4 | **Superseded version.** The text says it is an earlier version of another paper in the set. |
| E5 | **No full text.** The excerpt is empty or unreadable. |
| E6 | **Out of period or non-English.** First posted before 2023-01-01, or not in English. |
| E7 | **Secondary study.** Survey, review, or meta-analysis. |
| E8 | **Method or application only.** Its own agent, training method, infrastructure or domain system, evaluated only on its own task or self-collected data: no reusable or released benchmark, no protocol study, no controlled comparison. A domain benchmark for agents with agent results is not E8. |

## Rules
1. Decide "include" or "exclude". There is no "maybe" at this stage.
2. Every decision cites evidence: for each key claim (I2 type, the model, each mechanism you mark, or the E-code) give
   the section label from the excerpt and a short verbatim quote (at most 25 words).
3. Set "unsure": true when the excerpt does not let you decide with confidence (e.g. the setup section is missing).
   Do not guess to avoid "unsure".
4. Position papers that report their own experiments count under I2(b) or I2(c).
5. Evaluator benchmarks that score agent trajectories (judges, reward models, safety classifiers) meet I1 and count as I2(a).
   In a study of evaluators or graders (including audits of how benchmarks score agents), the evaluator model counts as
   the evaluated model for I3, and the grading setup counts as the harness mechanism.
6. One decision per paper. Do not skip papers. Use only the excerpt; do not use outside knowledge of the paper.

## Quality score (for every include; 2 = yes, 1 = partial, 0 = no, "NA" = does not apply to this paper's type)

Score only what the excerpt states. Every item scored 1 or 2 needs one evidence quote.

Common (every include):
| Item | 2 (yes) | 1 (partial) | 0 (no) |
|---|---|---|---|
| C1 Configuration specified | model version + harness name/version or code + key settings (e.g. steps, temperature, tools) | model and harness named, settings missing | model or harness not identifiable |
| C2 Artifacts released | code AND data/traces released (link or statement) | one of them released | the paper says they are not released. If the excerpt says nothing about release, answer "NA" (unknown), not 0 |
| C3 Repeated runs or uncertainty | 2+ runs per configuration, or an interval/SE with its method | uncertainty without method, or repeats on a subset | single run, point estimates only |

By I2 type (score the items of every type the paper has; "NA" for the others):
| Item | Type | 2 (yes) | 1 (partial) | 0 (no) |
|---|---|---|---|---|
| B1 Task source and construction | a | where tasks come from and how they were built/filtered | source only | neither |
| B2 Quality control of tasks | a | validation of tasks (human check, solvability) AND contamination or dedup check | one of them | neither |
| B3 Scoring defined and validated | a | metric/grader defined AND validated (tests verified, judge agreement with humans) | defined, not validated | not defined |
| P1 Protocol factor isolated | b | one protocol factor (tasks, budget, trials, aggregation, scorer) varied with the rest fixed | varied, other things change too | nothing varied |
| P2 Breadth | b | 2+ models AND 2+ benchmarks | one of them | neither |
| K1 Factor isolated | c, d | one factor changed (harness part, model, environment, evaluator) with the rest fixed and stated | mostly fixed, one confound named | several change at once |
| K2 Reusable baseline | c, d | a baseline or alternative on a benchmark others can reuse (public or released) | baseline on own data only | no baseline |

RQ fit (every include):
| Item | 2 (yes) | 1 (partial) | 0 (no) |
|---|---|---|---|
| R1 Harness varied | a harness mechanism or the whole harness is varied (compared or ablated) | mechanisms only described | none |
| R2 Controlled comparison with numbers | one factor (harness part, model, environment or evaluator) changed while the rest is held fixed, with scores reported | a comparison with numbers, but other things change too or what is fixed is unclear | no comparison with numbers |
| R3 Accuracy and cost | accuracy AND cost (USD, tokens, steps, time or API calls) for each compared variant | cost reported, but not for each variant | no cost |

For an exclusion, leave "quality" empty ({}).

## Input and output

You will receive a JSON array of papers with fields rid, title, year, venue, text. The text is an excerpt with
section labels in brackets: [ABSTRACT], [INTRODUCTION], [CONTRIBUTIONS], [EXPERIMENTAL SETUP] or [METHOD],
[RESULTS], [CAPTIONS] (every table and figure caption), [COST LINES] (sentences that mention cost, tokens, time or steps),
[MODEL LINES] (sentences and table rows that name a model), [RELEASE LINES] (code/data availability).
An abstract marked "from the bibliographic record" was not found in the PDF. Without labels, the text is the start of the paper.

Return ONLY a JSON array, no prose, one object per input paper, in the same order:
[{"rid": "<rid>", "decision": "include" | "exclude", "code": "<E1–E8 for exclude, empty for include>",
  "i2": "<letters a–d that apply, empty if none>", "model": "<evaluated model(s) as written, empty if none>",
  "mechanisms": {"WHOLE": "described|varied|absent", "LOOP": "…", "STOP": "…", "TOOL": "…", "ERR": "…", "CTX": "…", "PROMPT": "…",
                 "CHECK": "…", "ENV": "…", "GOV": "…", "BUDGET": "…", "SAMPLE": "…", "OTHER": "…"},
  "quality": {"C1": 0|1|2, "C2": …, "C3": …, "B1": 0|1|2|"NA", "B2": …, "B3": …, "P1": …, "P2": …, "K1": …, "K2": …,
              "R1": 0|1|2, "R2": …, "R3": …},
  "evidence": [{"claim": "<I2 | model | mechanism code | E-code | quality item>", "section": "<label>", "quote": "<verbatim>"}],
  "unsure": true | false,
  "reason": "<at most 30 words>"}]
