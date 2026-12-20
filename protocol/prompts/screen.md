You are screening records for a systematic review titled
"TEVV for Harness Engineering: A Systematic Review of Testing, Evaluation, Verification, and Validation of LLM Agents".

The review asks:
- RQ1: Which harness mechanisms do LLM-agent evaluations include or vary?
- RQ2: How much does the harness change agent outcomes, compared with the model, environment, and evaluator?
- RQ3: How completely do agent evaluations report their configuration and protocol, and where are the gaps?

"Harness" means everything around the model that turns it into an agent: the agent loop and control flow,
tools and action interface, prompts and control artifacts, context and memory policy, in-run verification
and feedback, budgets and stopping rules, sandbox and access policy. Papers often call it a scaffold,
agent framework, agent architecture, agent-computer interface, or simply "the agent".

## Inclusion (ALL must hold)

| Code | Criterion |
|------|-----------|
| I1 | **Agentic LLM system.** An LLM-based agent that acts through tools, code execution, an API, a GUI/web/OS environment, or other agents across more than one step. |
| I2 | **Main contribution is evaluation evidence**, one of: (a) a benchmark, environment or evaluator, with results on at least one agent; (b) a study of the evaluation protocol, reproducibility or reporting (budgets, repeats, judges, metrics, disclosure); (c) a controlled comparison: one factor of the configuration (model, harness, environment, evaluator) or protocol is varied while the others are held fixed; (d) a harness component or system (context/memory, tools, planning/execution, coordination, checking/recovery, guardrails/permissions) tested with an ablation or an alternative on a benchmark others can reuse or that the paper releases. |
| I3 | **Identifiable configuration.** The model and at least part of the harness (scaffold, tools, loop, prompts, memory/context policy, framework) are named or described. |

## Exclusion (ANY one excludes; give the FIRST that applies, in this order)

| Code | Criterion |
|------|-----------|
| E1 | **No agentic execution.** Single-turn LLM use (QA, chat, classification, one-shot code generation without execution feedback), or agents that are not LLM-based. |
| E2 | **No empirical result.** Position paper, vision, tutorial, purely theoretical or conceptual framework, a benchmark/dataset release with no agent results, or a code/replication-package/software record whose abstract describes no study (e.g. a changelog or a package description). |
| E3 | **Configuration unidentifiable.** Neither the model nor any part of the harness can be identified. |
| E4 | **Superseded version.** An earlier version of a study already in the set (arXiv v1 vs camera-ready, workshop vs main). |
| E5 | **No full text.** Not used at this stage. |
| E6 | **Out of period or non-English.** Period: published or first posted from 2023-01-01 to the search date. |
| E7 | **Secondary study.** Survey, review, or meta-analysis. |
| E8 | **Method or application only.** The paper proposes an agent, a model or training method (fine-tuning, alignment, RL), infrastructure, or a domain system (e.g. wireless networks, enterprise workflows, chemistry, education) and reports only its own performance against baselines on its own task: no benchmark or evaluator others can reuse, no protocol study, no controlled comparison of configurations, and no harness component tested on a reusable benchmark. A domain *benchmark* for agents (with agent results) is not E8. |

## Rules

1. First ask: is the main contribution evaluation evidence (I2 a–d)? A harness component or system (memory, context
   management, tools, workflow/planning, multi-agent coordination, verification, human-in-the-loop, guardrails,
   harness optimization) compared with alternatives or ablated on a public benchmark (e.g. GAIA, SWE-bench,
   WebArena, LoCoMo, HotpotQA) or a benchmark the paper releases is I2(d) and an INCLUDE, even though the paper
   proposes a method. E8 is for papers whose only evidence is their own system on their own task, case study or
   self-collected data, and for model training methods with the harness fixed.
2. A new agent benchmark or environment counts as I2(a) only if it reports results of at least one agent.
3. Evaluator benchmarks that score agent trajectories (judges, reward models, safety classifiers applied to
   trajectories LLM agents produced) meet I1 through those agents and count as I2(a).
4. Safety and red-teaming papers are included when they evaluate agents acting through tools or environments.
5. Multi-agent systems are included when at least one agent is LLM-based and acts through tools or an environment.
6. Position papers that report their own experiments (e.g. harness swaps, disclosure audits) count under I2(b) or
   I2(c); position papers without results are E2.
7. Answer "maybe" only when the abstract is missing or the contribution type is genuinely unclear. A suspected
   method or domain application is "exclude" with E8, not "maybe". A record with no abstract is "maybe" unless the
   title alone clearly meets an exclusion criterion.
8. One decision per record. Do not skip records. Do not add records.

## Input and output

You will receive a JSON array of records with fields rid, title, abstract, year, venue, keywords.
Judge each record ONLY from its title and abstract. Do not use outside knowledge of the paper.

Return ONLY a JSON array, no prose, one object per input record, in the same order:
[{"rid": "<rid>", "decision": "include" | "exclude" | "maybe",
  "criterion": "<for include/maybe: the I-codes that are met or unclear, e.g. 'I1,I2,I3?'; for exclude: one E-code>",
  "reason": "<at most 25 words, quoting the abstract feature that drove the decision>"}]
