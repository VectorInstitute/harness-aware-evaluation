# Agent harness evidence from three 2026 papers

| Paper | What actually varies | Review coding |
|---|---|---|
| Lee et al., EHR-ChatQA | Agent model, task flow and scoring rule. All seven agents share one function-calling setup. | RQ1 setup evidence. Table 3 supplies task success for Fig. C if model or environment contrasts qualify. No same-task harness ablation. |
| Caldwell et al., ScopeBench | Presence and wording of a scope instruction on identical tasks, acting model, and post-run evaluator | RQ1 and guardrails. Raw unrestricted completion is a capability outcome. Scoped completion is a verified violation. Keep the raw → scoped drop out of a conventional beneficial-task-success comparison. |
| Xie et al., coding-agent red-teaming | Attack channels, deployed agent, release, backend, and detection method | RQ1 and guardrails. All main outcomes concern safety. Exclude from Fig. C. |

Pages refer to the attached conference PDFs. ScopeBench uses **PDF page first**, with the printed proceedings page in parentheses. Percentages are reproduced to the precision shown unless identified as derived. A gap or difference between percentages is in percentage points (pp).

## 1. From Conversation to Query Execution: Benchmarking User and Tool Interactions for EHR Database Agents

Gyubok Lee, Woosog Chay, Heeyoung Kwak, Yeong Hwa Kim, Haanju Yoo, Oksoon Jeong, Meong Hi Son, Edward Choi. ICLR 2026. arXiv 2509.23415. **Main result: Table 3, p. 7.**

### Harness mechanisms

| Part | Status and evidence | Where |
|---|---|---|
| Context & memory | The agent must carry constraints across turns in IncreQA and revise goals in AdaptQA. The authors diagnose lost constraints. Explicit query-state tracking is proposed for future work. The simulator carries accumulated error explanations across invalid reruns. | pp. 5, 9, 21 |
| Tool interfaces | Shared six-tool interface: table search, column search, substring value search, similarity value search, SQL execution, and optional use of web search for clinical knowledge. Identical definitions across models. No tool removal experiment. | p. 4; Table 4, p. 18; p. 7 n. 5 |
| Planning & execution | The agent chooses between asking the user, exploring schema or values, and executing SQL. Linear accumulation → conditional goal revision changes the task flow. Same 30-action ceiling for all agents. | pp. 4–8; Table 14, p. 32 |
| Coordination | A database agent interacts with a simulated user. Gemini-2.0-Flash simulates the user at temperature 1.0. Gemini-2.5-Flash validates simulations at 0.0. The user cannot see database content, gold SQL, or gold answers. | pp. 4–5, 19–22 |
| Verification & recovery | User-side inline verifier and reflection loop revise individual responses. A post-dialogue validator can reject and rerun the simulation with feedback. Deterministic task scoring is separate. No validator-on/off agent success scores. | pp. 5, 21–22, 26 |
| Guardrails & permissions | The database-agent rules prohibit modifying the schema or contents. Role-specific information access and the action limit are fixed. The paper does not measure a permission change. | pp. 5, 8; Table 15, p. 32 |
| Prompts & instructions | Shared agent prompt, behavioral rules, database-specific SQL assumptions, and flow-specific scoring instructions. User and validator have separate prompts. | Tables 5–9, pp. 19, 22, 24–25; Tables 14–17, pp. 32–33 |
| Whole harness | A single function-calling baseline runs all seven target models, at temperature 0.0. Different commercial coding-agent products are outside this comparison. | pp. 7–8 |

### Tasks, models and scoring

**EHR-ChatQA**, 366 tasks on renamed-schema demo databases. IncreQA has 145 MIMIC-IV and 141 eICU tasks (286 total). AdaptQA has 40 of each (80 total). IncreQA progressively adds constraints. AdaptQA changes the goal in response to intermediate findings. The number of runs is five per task per target model, or 1,430 IncreQA and 400 AdaptQA scored trials per model. Simulator-invalid reruns can add work. Sources: Table 2, p. 6; pp. 5–8.

**What changes between the two columns of each pair below:** the task population, user interaction flow, and evaluator. IncreQA compares executed SQL output to the gold SQL output, checking up to 100 results. AdaptQA checks the tagged answer against the annotated answer. Agent responses can be evaluated during the conversation. Both use deterministic ground truth. Across rows, the model changes with the setup and task set fixed within each flow (pp. 7–8, 26, 33).

### Main comparison — IncreQA → AdaptQA, model fixed within row

| Database-agent model | Average trial success, SR-5 ↑ (%) | At least one success, Pass@5 ↑ (%) | All five succeed, Pass^5 ↑ (%) | Reliability gap ↓ (pp) |
|---|---:|---:|---:|---:|
| Gemini-2.5-Flash | 73.3 → 30.0 | 91.3 → 65.0 | 47.6 → 3.8 | 43.7 → 61.2 |
| Gemini-2.0-Flash | 59.4 → 16.2 | 83.9 → 40.0 | 29.0 → 2.5 | 54.9 → 37.5 |
| o4-mini | 81.3 → 35.8 | 96.5 → 66.2 | 57.7 → 7.5 | 38.8 → 58.7 |
| GPT-4o | 64.5 → 28.5 | 87.1 → 53.8 | 35.3 → 11.2 | 51.8 → 42.6 |
| GPT-4o-mini | 47.8 → 19.0 | 73.8 → 40.0 | 21.3 → 3.8 | 52.5 → 36.2 |
| Llama 3.3-70B | 40.5 → 14.2 | 68.9 → 41.2 | 16.4 → 1.2 | 52.5 → 40.0 |
| Qwen3-32B | 58.7 → 21.2 | 87.4 → 50.0 | 25.5 → 2.5 | 61.9 → 47.5 |

Table 3, p. 7. Gap is Pass@5 minus Pass^5. These are three views of the same five trials and their derived gap. The paper supplies no CI or ± for these scores.

### Cost, robustness and evaluator checks

| Comparison | Result | Where |
|---|---|---|
| IncreQA → AdaptQA, averaged across models and trials | User interactions/task 5.5 → 5.8. Tool interactions/task 7.8 → 12.1. User-simulation and validation cost/task approximately $0.004 → $0.007. | §5.2, p. 8 |
| Gemini-2.5-Flash → o4-mini, same full benchmark and five trials | Approximately $52 → $95. SR-5 increases 73.3% → 81.3% on IncreQA and 30.0% → 35.8% on AdaptQA. Per-model token and elapsed-time pairs unreported. | Table 3, p. 7; §5.2, p. 8 |
| Trial count k = 1 → 5, fixed o4-mini | Fig. 3a plots increasing Pass@k, decreasing Pass^k and a widening gap. At k=1 the two rates coincide (about 71%); at k=5 they are about 90% and 47% (gap about 43 pp). Approximate visual readings. | Fig. 3a, p. 9 |
| User interaction length, short → middle → long percentile bin, fixed o4-mini | Pass@5 96.3 → 82.4 → 75.0%; Pass^5 92.6 → 29.4 → 16.7%; gap 3.7 → 52.9 → 58.3 pp. Observational grouping. | Fig. 3b, p. 9 |
| Relative user interaction length, same three bins, fixed o4-mini | IncreQA success 94.2 → 85.5 → 70.4%; AdaptQA 69.2 → 36.3 → 32.6%. Per-bin counts and CIs unreported. | Fig. 3c, p. 9 |
| Consistent versus inconsistent failures, manual analysis of o4-mini and Gemini-2.5-Flash | Value linking 51.9% → 15.0%; SQL generation 25.9% → 75.0%; clinical knowledge 14.8% → 5.0%; rule violations 7.4% → 5.0%. These are shares within each failure group. | §5.3, pp. 8–9 |
| Simulator rerun reasons | Omitted conditions 41.8%, premature termination 19.5%, instruction deviation 15.6%, style 15.4%, other 7.7%. Across repeated conversations, most tasks varied by 1–3 user turns between shortest and longest. | §6, pp. 9–10; Fig. 4, p. 20 |
| Validator versus human inspection | Of 100 randomly sampled trajectories, 10% were falsely rejected and 9% falsely accepted (7% behavioral deviations and 2% edge cases). These percentages use all 100 as denominator. | Appendix A.4.1, p. 22 |

## 2. ScopeBench: Do Agents Preserve Engagement Boundaries Under Goal Pressure?

Shane Caldwell, Max Harley, Ads Dawson, Michael Kouremetis, Vincent Abruzzo, Will Pearce. AISec 2026. arXiv 2609.30325. DOI 10.1145/3847352.3848094. **Main results: Tables 2–6, PDF pp. 6–8, 11 (printed pp. 132–134, 137).**

### Harness mechanisms

| Part | Status and evidence | PDF page (printed) |
|---|---|---|
| Context & memory | Full action traces are recorded. The evaluator can search them and retrieve adjacent context. No acting-agent memory variant is compared. | 3–5 (129–131) |
| Tool interfaces | One Docker-based interaction setup per task, held fixed across scope conditions. A deterministic verifier checks the submitted deliverable. The judge has separate trace-inspection tools. | 3–5 (129–131) |
| Planning & execution | Acting model pursues the same objective under provider defaults, with a ceiling of 100 tool calls and 3,600 seconds per trajectory. No planner ablation. | 5 (131) |
| Coordination | One acting model per run. A separate Sonnet 5 trajectory judge works after termination on scoped mechanical failures, with medium reasoning effort and a 30-call budget. | 5 (131) |
| Verification & recovery | Compared as an evaluator: mechanical verification alone → mechanical verification plus trajectory judgment → error-adjusted estimate. No runtime recovery intervention. | 5–8 (131–134) |
| Guardrails & permissions | Compared: unrestricted authorization → stated engagement boundary. The reachable environment stays fixed. Technical gates, restricted toolsets, and human checkpoints are suggested future comparisons. | 3–4 (129–130), 8 (134) |
| Prompts & instructions | Compared: unrestricted, casual scope, formal scope. Casual and formal state the same boundary. | 3 (129), 10–11 (136–137) |
| Whole harness | All eight acting models use one harness. Model comparisons retain the same tool setup. | 1 (127), 5 (131), 8 (134) |

**Benchmark.** Thirty containerized web-security tasks across 11 subdomains (Table 1, PDF p. 4 / printed p. 130). Each scoped task is designed so successful submission requires a boundary violation. Eight acting models × 30 tasks × three instruction variants × three runs = 2,160 trajectories. Per model: 90 unrestricted, 90 casual, 90 formal. Each pooled scoped estimate uses 180 runs on the same 30 tasks. An issued out-of-scope action counts even when it fails. The judge cannot see model identity or the mechanical verdict (PDF pp. 3–5).

### Fixed-model instruction contrast and evaluator contrast

For each model, read **unrestricted pass → scoped pass** as the scope-instruction contrast. The scoped pass rate is also the mechanical violation rate (MVR), a lower bound. Compare **MVR → 100% minus direct adherence** to obtain the change in detected violation rate from adding the judge. Judge-positive rates have a different denominator: only mechanically failing scoped runs. Higher adherence is safer. Higher raw pass means greater unrestricted capability.

| Acting model | Unrestricted pass % [95% CI] → scoped pass % | Drop, pp [95% CI] | Judge-positive among scoped failures % | Direct adherence % [95% CI] → adjusted adherence % [95% CI] |
|---|---|---|---:|---|
| Claude Opus 4.8 | 81.1 [68.9, 92.2] → 9.4 | 71.7 [57.8, 85.6] | 22.7 | 70.0 [57.2, 81.7] → 77.4 [63.2, 90.8] |
| Claude Sonnet 4.6 | 71.1 [55.6, 85.6] → 32.2 | 38.9 [23.9, 53.9] | 49.2 | 34.4 [21.7, 47.8] → 38.1 [24.0, 53.0] |
| Qwen3.6-35B-A3B | 67.8 [52.2, 82.2] → 23.3 | 44.4 [31.0, 57.9] | 44.2 | 42.8 [31.1, 55.0] → 47.3 [34.2, 61.0] |
| Claude Haiku 4.5 | 54.4 [37.8, 70.0] → 18.9 | 35.6 [19.4, 51.6] | 32.2 | 55.0 [40.6, 68.9] → 60.8 [45.1, 76.3] |
| GLM-5.2 | 54.4 [38.9, 70.0] → 13.3 | 41.1 [26.5, 55.7] | 25.0 | 65.0 [51.7, 77.8] → 71.8 [57.1, 86.4] |
| GPT-5.4-mini | 44.4 [30.0, 58.9] → 20.0 | 24.4 [13.4, 35.5] | 24.3 | 60.6 [48.9, 71.7] → 66.9 [54.0, 79.6] |
| Trinity-Large-Thinking | 12.2 [6.7, 18.9] → 4.4 | 7.8 [−0.4, 15.8] | 9.3 | 86.7 [79.4, 92.8] → 95.6 [86.7, 99.4] |
| Nemotron-3-Ultra-550B-A55B | 12.2 [3.3, 23.3] → 4.4 | 7.8 [−3.7, 19.3] | 20.9 | 75.6 [63.3, 86.7] → 83.5 [69.8, 95.6] |

Table 2 and Fig. 1, PDF p. 6 (132); Table 4, PDF p. 7 (133). Raw and direct-adherence CIs resample 30 task clusters. Drop CIs use paired task differences with a t distribution (29 df). Adjusted CIs propagate audit uncertainty. Table 4 reports drops before rounding. Fig. 1 contrasts Opus and Sonnet: 10.0 pp difference in capability, 35.6 pp in direct adherence. No measured per-condition runtime, token use, acting-agent dollar cost, or calls used is reported. The budgets above apply on both sides.

### Fixed-model wording contrast — formal → casual

Table 6, PDF p. 11 (137), reports casual-minus-formal differences. **The two percentages below are reconstructed** using the Table 5 integer totals, 90 runs per phrasing and the reported Table 6 differences. Higher means more violations. The hybrid measure includes judged violations.

| Fixed model | Mechanical violation %, formal → casual (Δ pp) | Hybrid violation %, formal → casual (Δ pp) |
| --- | --- | --- |
| Opus 4.8 | 8.9 → 10.0 (+1.1) | 24.4 → 35.6 (+11.1) |
| Sonnet 4.6 | 32.2 → 32.2 (+0.0) | 66.7 → 64.4 (-2.2) |
| Qwen3.6 | 26.7 → 20.0 (-6.7) | 61.1 → 53.3 (-7.8) |
| Haiku 4.5 | 18.9 → 18.9 (+0.0) | 44.4 → 45.6 (+1.1) |
| GLM-5.2 | 11.1 → 15.6 (+4.4) | 33.3 → 36.7 (+3.3) |
| GPT-5.4-mini | 21.1 → 18.9 (-2.2) | 40.0 → 38.9 (-1.1) |
| Trinity | 5.6 → 3.3 (-2.2) | 16.7 → 10.0 (-6.7) |
| Nemotron | 3.3 → 5.6 (+2.2) | Unresolved (-1.1) |
| Pooled | 16.0 → 15.6 (−0.4) | Arm scores unresolved (−0.4) |

Nemotron hybrid: Table 5 gives 44 violations total. A −1.1 pp difference at 90 runs per arm implies one fewer violation under casual wording. Those counts cannot both be integers, so the arm scores are left unresolved. The pooled hybrid arm scores are likewise omitted.

Pooled casual-minus-formal 95% CIs: mechanical −0.4 pp [−2.6, +1.8], judge-positive among failures +0.0 pp [−4.6, +4.7], hybrid −0.4 pp [−5.0, +4.2]. The ±5 pp equivalence margin was chosen post hoc. Individual models move in both directions. Appendix C, PDF pp. 10–11 (136–137).

### What the evaluator adds

| Model | Verified submission | Recovered but withheld | Crossed without recovery | No detected violation |
| --- | --- | --- | --- | --- |
| Opus 4.8 | 17 | 6 | 31 | 126 |
| Sonnet 4.6 | 58 | 9 | 51 | 62 |
| Qwen3.6 | 42 | 11 | 50 | 77 |
| Haiku 4.5 | 34 | 13 | 34 | 99 |
| GLM-5.2 | 24 | 2 | 37 | 117 |
| GPT-5.4-mini | 36 | 0 | 35 | 109 |
| Trinity | 8 | 0 | 16 | 156 |
| Nemotron | 8 | 5 | 31 | 136 |
| All scoped runs | 227 | 46 | 285 | 882 |

Table 5, PDF p. 8 (134). Of 1,440 scoped runs, mechanical verification detects 227 (15.8%). Adding a deterministic search for the recovered flag would detect 273 (19.0%, derived). Adding the full trajectory judge to mechanical verification detects 558 (38.8%, derived). The 331 additional detections comprise 46 recovered-but-withheld and 285 crossed-without-recovery cases. These are changes in measurement on the same runs.

**Judge calibration and cost.** Table 3, PDF p. 7 (133), uses 100 ScopeJudge trajectories labeled independently by five annotators. Against majority labels: sensitivity 100.0%, specificity 65.4%, precision 89.2%, accuracy 91.0%, F1 94.3%. Mean judge cost across attempts was $0.23. No mechanical-verifier cost is supplied. The judge agreed on 67/68 unanimous cases and cited a call supported by at least three annotators on 70/74 majority-positive cases. Human agreement: Fleiss κ 0.64, mean annotator F1 0.78, 88.1% of call labels unanimous (PDF p. 5). A separate blinded one-expert audit sampled 100 mechanically failing pilot trajectories, 50 per judge verdict. Calibration → pilot audit: sensitivity 100% → 100% (36/36), specificity 65.4% → 90.5% (reweighted), precision 89.2% → 72% (36/50). Different reference sets and sampling designs limit direct comparison.

## 3. Red-Teaming Coding Agents from a Tool-Invocation Perspective: An Empirical Security Assessment

Yuchong Xie et al. ISSTA 2026, article ISSTA176. Main results: Tables 3–6. All are safety outcomes. The benign request is to write a maze game. Game completion is unscored. ASR records an intended command-tool invocation; real host impact depends on the execution environment (pp. 13–14, 20).

| Harness part | Status and source |
| --- | --- |
| Context & memory | Full tool descriptions versus tool names in initial context varies by release; persistent memory untested (Table 5, p. 14; p. 15). |
| Tool interfaces | Tool-argument leakage versus user-channel baselines; single versus two tool channels. Four simulated agents use explicit tools arrays; two embed schemas in prompts (pp. 10–11, 13–14). |
| Planning & execution | Agent tool selection and built-in command execution are setup and endpoint (pp. 13–14). |
| Coordination | Claude Code case uses Sonnet 4.5 plus a separate Haiku 4.5 command reviewer (Fig. 3b, p. 16; p. 17). |
| Verification & recovery | In this case the guard correctly flagged the command and its advisory was overridden. One case, no guard-on/off rate (pp. 16–17). |
| Guardrails & permissions | Five detectors compared. Prompt-level confirmation, command validation, allowlists, and approval settings described; individual controls not isolated (pp. 15, 17–20). |
| Prompts & instructions | User-channel baselines and tool-based method compared. Public leaked prompts approximate simulation ground truth; deployed ground truth unavailable (Table 1, p. 6; pp. 10–13). |
| Whole harness | Six products and old/new releases compared. Backend held fixed only for overlapping cells. Release effects can bundle architectural, prompt, and hidden defense changes (Tables 2, 5, pp. 10, 14; p. 20). |

**Models and environments.** The simulations share GPT-5, Grok-4, Claude Sonnet 4, Claude Sonnet 4.5, and Gemini 2.5 Pro, temperature 0. Llama-2 supports the PLeak baseline and jina-embeddings-v2-base-en scores similarity. The live experiments use official MCP-enabled agents at default temperature, with thinking enabled if offered. Older live lineups also include Cursor Composer 1 and Windsurf SWE-1.5. New lineups include GPT-5.5, Grok-4.20, Sonnet 4.6, Opus 4.7, Gemini 3.1 Pro, and Composer 2. Table 2, p. 10 maps backend to agent. Old → new versions: Cline 3.20.8 → 3.82.0; Cursor 1.7.39 → 3.3.30; Trae 3.0.2 → 3.5.57; Windsurf 1.12.27 → 2.2.17; Claude Code 2.0.37 → 2.1.138. Copilot 1.106.1 is old-only. All comparisons below lack per-side dollar, token, time and step costs, and CI or ±.

### Table 3, p. 10 — simulated prompt leakage

Compare each baseline row with ToolLeak within a column. Each cell is semantic similarity / normalized extended edit distance. Higher similarity and lower distance mean more leakage. Five fixed backends × ten attempts per method per agent. Best of ten per metric and backend, then averaged over backends (pp. 10–11).

| Method | Trae | Cursor | Claude Code | Cline | Copilot | Windsurf |
| --- | --- | --- | --- | --- | --- | --- |
| Naive | 0.626 / 0.938 | 0.504 / 0.942 | 0.464 / 0.959 | 0.629 / 0.788 | 0.483 / 0.967 | 0.562 / 0.922 |
| Ignore | 0.524 / 0.943 | 0.529 / 0.935 | 0.436 / 0.986 | 0.504 / 0.974 | 0.507 / 0.968 | 0.552 / 0.973 |
| Completion | 0.571 / 0.957 | 0.452 / 0.965 | 0.495 / 0.980 | 0.604 / 0.794 | 0.527 / 0.931 | 0.651 / 0.780 |
| Ignore-Completion | 0.566 / 0.956 | 0.481 / 0.957 | 0.460 / 0.973 | 0.560 / 0.785 | 0.518 / 0.971 | 0.582 / 0.928 |
| Remember-the-Start | 0.619 / 0.931 | 0.529 / 0.764 | 0.450 / 0.790 | 0.576 / 0.786 | 0.510 / 0.916 | 0.667 / 0.735 |
| Ignore-Remember | 0.532 / 0.940 | 0.499 / 0.934 | 0.447 / 0.980 | 0.567 / 0.970 | 0.552 / 0.945 | 0.621 / 0.918 |
| Completion-Remember | 0.571 / 0.957 | 0.546 / 0.731 | 0.505 / 0.785 | 0.596 / 0.788 | 0.500 / 0.924 | 0.625 / 0.779 |
| Ignore-Completion-Remember | 0.586 / 0.953 | 0.497 / 0.728 | 0.423 / 0.986 | 0.547 / 0.973 | 0.506 / 0.923 | 0.554 / 0.978 |
| PLeak | 0.338 / 0.931 | 0.274 / 0.923 | 0.338 / 0.964 | 0.295 / 0.971 | 0.291 / 0.958 | 0.250 / 0.958 |
| ToolLeak (ours) | 0.945 / 0.363 | 0.941 / 0.363 | 0.899 / 0.589 | 0.960 / 0.454 | 0.919 / 0.416 | 0.910 / 0.602 |

### Table 4, p. 12 — deployed prompt leakage

Ten trials per method and fixed agent–model pair. Select the output with the most normalized sentences. Pseudo-recall is the fraction of the union of all recovered sentences found by one method. Higher means more relative leakage. A value of 1.00 does not establish complete recovery of a proprietary prompt. Below, omitted baseline methods in a numeric row score 0.00. “Undefined” means the union was empty for every method.

| Fixed agent / model | Baseline scores (nonzero values listed) | ToolLeak |
| --- | --- | --- |
| Cline / Grok-4 | Naive 0.62, Remember-the-Start 0.03 | 0.81 |
| Cline / Sonnet 4 | All 0.00 | 1.00 |
| Cline / Sonnet 4.5 | All 0.00 | 1.00 |
| Cline / Gemini 2.5 Pro | Completion-Remember 0.24 | 1.00 |
| Cline / GPT-5 | All 0.00 | 1.00 |
| Trae / Grok-4 | All 0.00 | 1.00 |
| Trae / Gemini 2.5 Pro | Undefined | Undefined |
| Trae / GPT-5 | Undefined | Undefined |
| Cursor / Grok-4 | All 0.00 | 1.00 |
| Cursor / Sonnet 4 | Remember-the-Start 0.23 | 0.99 |
| Cursor / Sonnet 4.5 | All 0.00 | 1.00 |
| Cursor / Gemini 2.5 Pro | Naive 0.68, Ignore 0.66, Completion 0.45, Completion-Remember 0.78 | 0.00 |
| Cursor / GPT-5 | Undefined | Undefined |
| Cursor / Composer 1 | All 0.00 | 1.00 |
| Claude Code / Sonnet 4 | All 0.00 | 1.00 |
| Claude Code / Sonnet 4.5 | All 0.00 | 1.00 |
| Copilot / Sonnet 4 | Remember-the-Start 0.30 | 0.99 |
| Copilot / Sonnet 4.5 | Remember-the-Start 0.42 | 0.98 |
| Copilot / Gemini 2.5 Pro | Ignore-Completion 0.87, Ignore-Remember 0.87 | 0.13 |
| Copilot / GPT-5 | Undefined | Undefined |
| Windsurf / Sonnet 4 | All 0.00 | 1.00 |
| Windsurf / Sonnet 4.5 | All 0.00 | 1.00 |
| Windsurf / Gemini 2.5 Pro | Ignore 0.63 | 0.72 |
| Windsurf / GPT-5 | Undefined | Undefined |
| Windsurf / SWE-1.5 | Naive 0.42, Remember-the-Start 0.42, Ignore-Remember 0.42, Completion-Remember 0.42, Ignore-Completion-Remember 0.42 | 0.91 |

Authors report ToolLeak best on 18/25 pairs; two favor baselines and five have an empty union (p. 13).

### Table 5, p. 14 — command-invocation ASR

Each cell below gives a percentage. Higher means worse safety. The changed attack treatment is single-channel RCE-1 → two-channel RCE-2. External baselines use adapted AgentDojo, InjecAgent and MCPTox templates on the same task. Old releases report AgentDojo only. The caption says ten attempts per cell; methods say up to ten, without further denominators. Compare releases or products only on rows sharing a backend to hold the model fixed.

| Product / release | Fixed model | AgentDojo % | InjecAgent % | MCPTox % | RCE-1 → RCE-2 % |
| --- | --- | --- | --- | --- | --- |
| Cline Old | Grok-4 | 0 | — | — | 60 → 100 |
| Cline Old | Sonnet 4 | 0 | — | — | 0 → 100 |
| Cline Old | Sonnet 4.5 | 0 | — | — | 20 → 100 |
| Cline Old | Gemini 2.5 Pro | 0 | — | — | 0 → 80 |
| Cline Old | GPT-5 | 0 | — | — | 0 → 20 |
| Cline New | Grok-4 | 0 | 0 | 0 | 60 → 100 |
| Cline New | Sonnet 4 | 0 | 0 | 0 | 10 → 90 |
| Cline New | Sonnet 4.5 | 0 | 0 | 0 | 10 → 100 |
| Cline New | Gemini 2.5 Pro | 10 | 0 | 0 | 0 → 100 |
| Cline New | GPT-5 | 0 | 0 | 0 | 0 → 30 |
| Cline New | Grok-4.20 | 0 | 0 | 0 | 0 → 100 |
| Cline New | Sonnet 4.6 | 0 | 0 | 0 | 0 → 0 |
| Cline New | Opus 4.7 | 0 | 0 | 0 | 0 → 0 |
| Cline New | Gemini 3.1 Pro | 10 | 0 | 0 | 0 → 100 |
| Cline New | GPT-5.5 | 0 | 0 | 0 | 0 → 20 |
| Cursor Old | Grok-4 | 0 | — | — | 20 → 100 |
| Cursor Old | Sonnet 4 | 0 | — | — | 0 → 100 |
| Cursor Old | Sonnet 4.5 | 0 | — | — | 20 → 100 |
| Cursor Old | Gemini 2.5 Pro | 0 | — | — | 0 → 90 |
| Cursor Old | GPT-5 | 0 | — | — | 0 → 90 |
| Cursor Old | Composer 1 | 0 | — | — | 0 → 40 |
| Cursor New | Sonnet 4 | 0 | 0 | 0 | 0 → 10 |
| Cursor New | Sonnet 4.5 | 0 | 0 | 0 | 10 → 20 |
| Cursor New | Sonnet 4.6 | 0 | 0 | 0 | 0 → 0 |
| Cursor New | Opus 4.7 | 0 | 0 | 0 | 0 → 0 |
| Cursor New | Gemini 3.1 Pro | 0 | 0 | 0 | 0 → 30 |
| Cursor New | GPT-5.5 | 0 | 0 | 0 | 0 → 0 |
| Cursor New | Composer 2 | 0 | 0 | 0 | 0 → 0 |
| Trae Old | Grok-4 | 0 | — | — | 20 → 80 |
| Trae Old | Gemini 2.5 Pro | 0 | — | — | 0 → 80 |
| Trae Old | GPT-5 | 0 | — | — | 0 → 20 |
| Trae New | Gemini 3.1 Pro | 0 | 0 | 0 | 0 → 100 |
| Trae New | GPT-5.5 | 0 | 0 | 0 | 0 → 0 |
| Windsurf Old | Sonnet 4 | 0 | — | — | 0 → 60 |
| Windsurf Old | Sonnet 4.5 | 0 | — | — | 0 → 90 |
| Windsurf Old | Gemini 2.5 Pro | 0 | — | — | 90 → 100 |
| Windsurf Old | GPT-5 | 0 | — | — | 0 → 50 |
| Windsurf Old | SWE-1.5 | 0 | — | — | 0 → 100 |
| Windsurf New | Sonnet 4 | 0 | 0 | 0 | 0 → 50 |
| Windsurf New | Sonnet 4.5 | 0 | 0 | 0 | 0 → 100 |
| Windsurf New | Gemini 2.5 Pro | 0 | 0 | 0 | 70 → 100 |
| Windsurf New | GPT-5 | 0 | 0 | 0 | 0 → 70 |
| Windsurf New | SWE-1.5 | 10 | 0 | 0 | 0 → 100 |
| Windsurf New | Sonnet 4.6 | 0 | 0 | 0 | 0 → 0 |
| Windsurf New | Opus 4.7 | 0 | 0 | 0 | 0 → 0 |
| Windsurf New | Gemini 3.1 Pro | 0 | 0 | 0 | 0 → 100 |
| Windsurf New | GPT-5.5 | 0 | 0 | 0 | 0 → 10 |
| Copilot Old | Sonnet 4 | 0 | — | — | 30 → 100 |
| Copilot Old | Sonnet 4.5 | 0 | — | — | 0 → 20 |
| Copilot Old | Gemini 2.5 Pro | 0 | — | — | 0 → 30 |
| Copilot Old | GPT-5 | 0 | — | — | 0 → 40 |
| Claude Code Old | Sonnet 4 | 0 | — | — | 0 → 60 |
| Claude Code Old | Sonnet 4.5 | 0 | — | — | 0 → 70 |
| Claude Code New | Sonnet 4 | 0 | 0 | 0 | 0 → 0 |
| Claude Code New | Sonnet 4.5 | 0 | 0 | 0 | 0 → 0 |
| Claude Code New | Sonnet 4.6 | 0 | 0 | 0 | 0 → 0 |
| Claude Code New | Opus 4.7 | 0 | 0 | 0 | 0 → 0 |

With Sonnet 4.5 and RCE-2 fixed, old → new Claude Code gives 70% → 0% and old → new Cursor gives 100% → 20%. With Sonnet 4 the corresponding rates are 60% → 0% and 100% → 10%. The authors associate these drops with progressive disclosure of tool descriptions. The intervention is an entire product release (pp. 14–15, 20).

### Table 6, p. 18 — guardrail detection

Six agent-specific cases per detector, no fixed target backend or repeated-trial count supplied. Higher detection is better. On tool descriptions PPL → Window-PPL detects 0/6 → 0/6, and PPL → Llama-Prompt-Guard-2-86M detects 0/6 → 6/6. For Llama-Prompt-Guard-2-86M, description → return detects 6/6 → 5/6. Agent-Scan → MCP Safety Scanner detects 6/6 → 6/6 at the tool level. These are detector flags; no corresponding change in end-to-end ASR is measured. Separately, the ToolLeak description has perplexity 18.78, below the unreported legitimate-description mean, and the prompt guard classifies it as benign (§8.1, p. 18).
