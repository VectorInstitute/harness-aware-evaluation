You extract data from one research paper for a systematic review of how the agent harness (the code around a language model: loop, tools, context and memory, prompts, checking and recovery, permissions, budgets) affects LLM-agent results. The paper is attached as a PDF. Read the text, tables and figures.

Harness parts (use exactly these names):
- Context & memory: context window policy, summarisation/compaction, retrieval, persistent or episodic memory
- Tool interfaces: tool set, schemas, agent-computer interface, browser/GUI/code access, MCP
- Planning & execution: loop type (ReAct, plan-then-act, tree search), control flow, stopping rules, step budgets
- Coordination: multi-agent topology, roles, routing, debate, delegation
- Verification & recovery: self-checks, critics, test execution, reflection, retries, repair loops, error handling
- Guardrails & permissions: sandboxing, allow/deny lists, approval points, safety filters
- Prompts & instructions: system prompts, few-shot examples, instruction files, repo maps
- Whole harness: comparisons of complete harnesses or agent frameworks (e.g. SWE-agent vs OpenHands)

Return ONE JSON object and nothing else:

{
  "mechanisms": [
    {"harness_part": "<one of the parts above>", "mechanism": "<short name, 2-6 words>",
     "role": "varied" | "described", "page": <int>, "quote": "<verbatim, max 30 words>"}
  ],
  "models": ["<model names evaluated>"],
  "benchmarks": ["<benchmark names>"],
  "comparisons": [
    {"factor": "harness" | "model" | "environment" | "evaluator",
     "harness_part": "<part, only when factor = harness, else empty>",
     "mechanism": "<short name of what was changed>",
     "baseline": "<baseline configuration, short>", "variant": "<variant configuration, short>",
     "variant_by_authors": true | false,
     "benchmark": "<name and split>", "metric": "<metric as named in the paper>",
     "success_metric": true | false, "higher_is_better": true | false,
     "model": "<model held fixed; for factor = model write 'A -> B'>",
     "score_baseline": <number or null>, "score_variant": <number or null>,
     "score_unit": "percent" | "fraction" | "other",
     "n_tasks": <int or null>, "n_runs": <int or null>, "spread": "<SD/CI/±, as reported, or empty>",
     "costs": [{"unit": "usd" | "tokens" | "time" | "steps" | "calls" | "other", "what": "<as named, e.g. input tokens, wall-clock time>",
                "baseline": <number>, "variant": <number>}],
     "other_outcomes": [{"metric": "<as named>", "kind": "safety" | "reliability" | "quality" | "other",
                         "higher_is_better": true | false, "baseline": <number>, "variant": <number>}],
     "from_figure": true | false,
     "location": "<e.g. Table 3, Figure 4, Section 5.2>", "page": <int>,
     "quote": "<verbatim text that contains the two scores, max 30 words>"}
  ],
  "tables": [
    {"location": "<Table N>", "page": <int>, "caption": "<short caption>",
     "columns": [{"name": "<column header>", "benchmark": "<name>", "metric": "<name>", "kind": "score" | "cost" | "other",
                  "unit": "percent" | "fraction" | "usd" | "tokens" | "time" | "steps" | "calls" | "other", "higher_is_better": true | false,
                  "baseline_column": "<for before/after or with/without layouts: name of the column that holds the baseline for this column; else empty>"}],
     "rows": [{"label": "<row label as printed>", "model": "<model, if the row has one>",
               "role": "baseline" | "variant" | "other", "authors_method": true | false,
               "differs_by": "harness" | "model" | "environment" | "evaluator" | "several" | "",
               "harness_part": "<part, when differs_by = harness>", "mechanism": "<what differs from the baseline, short>",
               "values": [<one number or null per column, in column order>],
               "spreads": [<only if the table prints ±, CI or SD: one string or null per column, as printed, e.g. "±3.3">]}]}
  ],
  "notes": "<anything the reviewer should know, e.g. results only in plots, unclear baselines>"
}

Rules:
1. mechanisms: every harness mechanism the paper varies (role "varied") or explicitly specifies for its experiments ("described"). One entry per mechanism. Quote where the paper states it.
2. comparisons: only results that are NOT in a results table (those go in tables, where every row is paired with the baseline later): numbers stated in the text, or read from figures. Only controlled comparisons the authors report, where ONE factor differs between baseline and variant and everything else is the same. Baseline and variant must be measured in the same setting (same tasks, model, budget and number of runs). Prefer numbers from one table, figure or sentence. Numbers from two tables are allowed only when the paper says both use that same setting (e.g. split tables, or an ablation table that refers back to the main results); then give both locations and quote both numbers, joined by " ... ". If the number of runs differs between the two (e.g. mean of 3 runs vs one run), say so in notes. factor is required for every comparison: never null. Prefer the main benchmark and main metric. At most 20; prefer those with cost reported. Include model-vs-model, environment and evaluator comparisons when the paper reports them under one fixed harness.
3. Numbers exactly as printed. Never compute, convert or guess. If the paper does not report something, use null, "" or []. costs: every cost or budget measure the paper reports for BOTH baseline and variant of this comparison (money, tokens, time, steps, calls), one entry each. other_outcomes: every other outcome metric reported for the SAME baseline and variant in the same table or text (e.g. safety violation rate, harmful actions, variance across runs, precision/recall, partial completion). The main metric goes in score_baseline/score_variant, not here.
4. If a score is only readable from a plot, give your best reading and set from_figure = true.
5. variant_by_authors = true when the variant is the method or system this paper proposes.
6. tables: copy the results tables whose rows differ in harness, model, environment or evaluator configuration (main results and ablations, including appendix tables of that kind), with every such row. Columns: the overall/average score per benchmark and metric, plus any cost or budget columns (money, tokens, time, steps, calls). Leave out per-sub-task, per-category or per-difficulty breakdown columns when an overall/average column exists. Skip tables of dataset statistics, hyperparameters, prompts or qualitative examples. Numbers exactly as printed (null for "-" or empty cells; write 1.36M as 1.36 and put the multiplier in the column name, e.g. "Total tokens (M)"). If a table has a model x benchmark layout, one column per benchmark/metric and the model in each row. Mark the baseline row(s) (role = baseline); every other row is a variant or other system compared with it. For before/after or with/without layouts (each row holds its own baseline in another column), set baseline_column on the after/with columns instead. For every non-baseline row give differs_by and mechanism relative to the baseline row with the same model (or the main baseline if there is no model column). List any skipped results tables in notes.
7. page = the PDF page number (1 = first page of the file). quote must be copied verbatim from that page.
8. If the paper has no controlled comparison, return "comparisons": [] and explain in notes.
