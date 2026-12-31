<h1 align="center">When the Harness Meets the Agent</h1>
<h3 align="center">A Systematic Review of LLM Agent Benchmarks and Evaluation Protocols</h3>

<p align="center">
  <b>Ahmed Y. Radwan</b><sup>1</sup> · <b>Athanasios V. Vasilakos</b><sup>2</sup> · <b>Christos Emmanouilidis</b><sup>3</sup> · <b>Shaina Raza</b><sup>1,*</sup><br>
  <sup>1</sup>Vector Institute &nbsp; <sup>2</sup>University of Agder &nbsp; <sup>3</sup>University of Groningen &nbsp; <sup>*</sup>Corresponding author: shaina.raza@vectorinstitute.ai
</p>

<p align="center">
  <a href="https://github.com/VectorInstitute/harness-aware-evaluation/actions/workflows/code_checks.yml">
    <img src="https://github.com/VectorInstitute/harness-aware-evaluation/actions/workflows/code_checks.yml/badge.svg" alt="code checks">
  </a>
  <a href="https://github.com/VectorInstitute/harness-aware-evaluation/actions/workflows/unit_tests.yml">
    <img src="https://github.com/VectorInstitute/harness-aware-evaluation/actions/workflows/unit_tests.yml/badge.svg" alt="unit tests">
  </a>
  <img src="https://img.shields.io/badge/python-≥3.11-blue.svg" alt="Python ≥ 3.11">
  <a href="https://github.com/astral-sh/uv">
    <img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json" alt="uv">
  </a>
  <a href="https://github.com/astral-sh/ruff">
    <img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="ruff">
  </a>
  <a href="LICENSE.md">
    <img src="https://img.shields.io/badge/license-Apache%202.0-blue.svg" alt="license">
  </a>
  <br>
  <a href="https://ssrn.com/abstract=7761479">
    <img src="https://img.shields.io/badge/SSRN-7761479-b31b1b.svg" alt="SSRN preprint">
  </a>
  <a href="https://vectorinstitute.github.io/harness-aware-evaluation/">
    <img src="https://img.shields.io/badge/Website-project%20page-2E3D4F.svg" alt="Project website">
  </a>
</p>

<p align="center">
  <img src="docs/assets/figures/teaser.webp" width="85%" alt="Evaluation framework: model, harness, environment and evaluator under a protocol">
</p>

---

LLM agent results depend on more than a backbone model. This systematic review treats each reported score as the outcome of a complete evaluation configuration:

> **Model (M) + Harness (H) + Environment (E) + Evaluator (V)**, tested under an explicit evaluation protocol.

The framework helps distinguish model capability from the effects of context and memory, tool interfaces, execution control, coordination, verification, permissions, environmental conditions, scoring criteria, and resource budgets.

## Contents

- [Key findings](#key-findings)
- [Repository](#repository): overview, layout, quick start, run the review yourself, use it for your own topic
- [Included studies](#included-studies): the 231 studies, by domain
- [Cited literature](#cited-literature) · [Citation](#citation) · [License](#license)

## Key findings

From the 231 included studies (harness comparisons keep the model fixed; changes in task success are in percentage points):

- **Some components are mostly held fixed.** Budgets and stopping rules were varied in only 47 of the 161 studies that set them, and sandboxing in 1 of 42.
- **The harness moves scores, but less than the model.** With the model fixed, changing the whole harness gives a median gain of +3.5 points (individual components +0.9 to +5.5); switching to a stronger model gives +12.2.
- **It still reorders models.** Across 81 studies that cross models with harnesses, the harness changes which model ranks first in 53%, and 19% of model pairs swap places.
- **Gains are not free.** Of 893 harness comparisons with cost on both sides (93 studies), 27.5% improve task success without increasing cost, 33.9% improve it at higher cost, and 38.5% show no improvement.

<p align="center"><img src="results/fig_C_effects.png" alt="Change in task success per harness component, against a stronger model" width="560"></p>

Numbers: [`results/table_B.md`](results/table_B.md), [`results/summary.md`](results/summary.md); figure captions in [`results/captions.md`](results/captions.md).

## Repository

### Overview

The code, protocol and data of the systematic review. Seven databases gave 52,303 records; screening, full-text appraisal and two reviewers narrowed them to 231 studies; their results tables were extracted, coded and pooled into the paper's figures and tables. Every number in the paper is written by a command here, nothing is counted by hand, and a fresh clone rebuilds all of `results/` in under a minute without API keys.

### Layout

```
harness-aware-evaluation/
├── protocol/              the review's design: RQs (topic.yaml), search, criteria, extraction   (edit for a new topic)
├── slr/                   the code: one command per step, `python -m slr -h`
│   ├── core.py            paths and shared helpers
│   ├── stage1_search/     ① search the databases, filter by the query, deduplicate
│   ├── stage2_screening/  ② title/abstract and full-text screening, quality, reviewer page
│   ├── stage3_extraction/ ③ extract results tables from the PDFs, check them, code mechanisms
│   └── stage4_synthesis/  ④ pool the evidence into figures and tables, one file per analysis in analyses/
├── decisions/             every human input: reviewers, corrections, hand extractions
├── exports/               manual database searches: SEARCH.md per database; put its export files here
├── data/                  replication bundle read by ④: stage folders 04_deduplication … 08_synthesis (53 MB)
├── results/               figures, tables and numbers in the paper
├── tests/                 offline tests, no API calls
├── docs/                  the project website
├── run.sh                 ① in one go (searches + imports exports/)
└── CITATION.cff           how to cite (GitHub's "Cite this repository" button)
```

Each folder has a short README of its own.

### Quick start: rebuild the paper's results

```bash
uv sync                          # Python 3.11+, https://docs.astral.sh/uv/
uv run python -m slr reproduce   # every figure, table and number -> results/  (no API calls, under a minute)
uv run python -m slr status      # where the review stands
uv run pytest tests              # offline tests
```

### Run the review yourself

Four stages, in order. Each has an automatic part and, where a person is needed, a short manual part.

**0. Setup**

```bash
uv sync
cp .env.example .env          # then fill in the keys below (.env is git-ignored)
```

| Variable | Needed for | Where to get it |
|---|---|---|
| `ANTHROPIC_API_KEY` | ② ③ screening, extraction, coding | [console.anthropic.com](https://console.anthropic.com/) |
| `OPENALEX_API_KEY` | ① OpenAlex search | [openalex.org](https://openalex.org/) |
| `OPENREVIEW_USERNAME`, `OPENREVIEW_PASSWORD` | ① OpenReview search | your OpenReview account |
| `SLR_DATA` | where the working data goes (tens of GB) | a folder outside the repo, e.g. `../slr_data` |
| `SLR_EMAIL` | ① contact sent to arXiv, OpenAlex, Crossref (optional) | your email |
| `SEMANTIC_SCHOLAR_API_KEY` | ① faster enrichment (optional) | [semanticscholar.org](https://www.semanticscholar.org/product/api) |
| `ANTHROPIC_BASE_URL` | only if you call Claude through a gateway | your organisation |

**① Collect papers** (52,303 records → 14,632 to screen)

Seven databases. Four have an open API and are searched by the script. Scopus, IEEE Xplore and ACM DL have no open
API (and usually need library access), so you search them by hand first:

```bash
1. uv run python -m slr strings   # writes exports/scopus/, exports/ieee_xplore/, exports/acm_dl/ SEARCH.md
2. open each SEARCH.md, run its search on the website, export all results (Scopus RIS, IEEE CSV, ACM BibTeX)
3. save the exported files next to that SEARCH.md
4. bash run.sh                    # searches arXiv, OpenReview, ACL Anthology, OpenAlex; imports your exports;
                                  # then filters and deduplicates all seven
```

Skipping steps 1–3 still works: `run.sh` then uses the four open sources only.

**② Screen** (14,632 → 5,431 full texts → 644 candidates → 231 included)

Automatic: AI title/abstract screening, open PDFs, full-text screening and quality score.

```bash
uv run python -m slr screen prepare all
uv run python -m slr screen api all
uv run python -m slr screen finalize
uv run python -m slr fulltext prepare
uv run python -m slr fulltext download
uv run python -m slr fulltext extract
uv run python -m slr fulltext screen
uv run python -m slr fulltext validate
uv run python -m slr fulltext summarize
```

Manual: PDFs that are not openly available, and the final decision.

```bash
1. uv run python -m slr fulltext links      # a page listing every missing PDF, with links and the file name to save it as
2. save each PDF under that name; then re-run  fulltext download  (it picks them up)
3. uv run python -m slr fulltext review     # review page; two reviewers decide Include/Exclude on every candidate
4. put the reviewers' saved CSVs in decisions/fulltext_review/
```

**③ Extract** (231 studies → checked results tables → 35 categories)

```bash
uv run python -m slr extraction all
uv run python -m slr verify
uv run python -m slr categories all
```

Manual: hand extractions and category corrections go in `decisions/` and override the model output.

**④ Synthesise** (every figure, table and number in `results/`)

```bash
uv run python -m slr results
```

**What is `decisions/`?** Every human input the pipeline reads: the reviewers' decisions, hand corrections and
hand extractions. It is kept apart from the code and the generated data, so AI outputs can be regenerated without
losing human work, and so a reader can see exactly what people decided. See [`decisions/README.md`](decisions/README.md).

### Use it for your own topic

Everything topic-specific is in [`protocol/`](protocol/); the code only reads it.

1. **Research questions and groups:** [`protocol/topic.yaml`](protocol/topic.yaml) (each RQ lists the analyses that answer it).
2. **Search and criteria:** dates, sources and query in `protocol.yaml`; criteria and quality items in `prompts/screen.md`, `prompts/fulltext.md`; extraction fields in `prompts/extract.md`; codebook in `mechanism_categories.csv`.
3. **A new figure or table:** one file in [`slr/stage4_synthesis/analyses/`](slr/stage4_synthesis/analyses/) with a `run(ctx)`, listed under its RQ ([output contract](slr/stage3_extraction/README.md#output-contract)).
4. Run the four stages above. The AI models are set in `protocol.yaml` (`claude-haiku-5-5` screening, `claude-sonnet-5-5` extraction).

Optional validation sets this review added by hand (a reference set for screening sensitivity, a recall set for
search recall) are not needed; without them those checks print "skipped".

## Included studies

The 231 studies the review includes, grouped by the domain of the benchmarks they report results on. Each row gives the study type and the harness components the study **varies** (changes between compared configurations); search the page (Ctrl/Cmd+F) for a component, e.g. `Verification`. Full metadata: [`results/included_studies.bib`](results/included_studies.bib). Browse them on the interactive [paper map](https://vectorinstitute.github.io/harness-aware-evaluation/map.html).

| Domain | Studies | Benchmark | Harness method | Empirical comparison |
|---|---:|---:|---:|---:|
| [Software engineering](#software-engineering) | 48 | 21 | 21 | 6 |
| [Web, GUI & mobile](#web-gui--mobile) | 11 | 6 | 2 | 3 |
| [Tools, APIs & MCP](#tools-apis--mcp) | 12 | 7 | 5 | 0 |
| [Security & safety](#security--safety) | 17 | 11 | 3 | 3 |
| [Science, health & finance](#science-health--finance) | 27 | 17 | 8 | 2 |
| [Embodied, games & 3D](#embodied-games--3d) | 13 | 1 | 12 | 0 |
| [Dialogue & assistants](#dialogue--assistants) | 11 | 6 | 5 | 0 |
| [General & multi-domain](#general--multi-domain) | 92 | 13 | 67 | 12 |

### Software engineering

<details>
<summary>48 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [A Process-Level Evaluation of LLM Discovery Agents](https://openreview.net/forum?id=nATPxisXJo) | 2026 | Benchmark | Context, Planning, Verification, Whole harness |
| [A Self-Evolving Framework for Efficient Terminal Agents via Observational Context Compression](https://openreview.net/forum?id=MMhankfnpV) | 2026 | Harness method | Context, Prompts, Whole harness |
| [AdaCoder: An Adaptive Planning and Multi-Agent Framework for Function-Level Code Generation](https://doi.org/10.1109/TSE.2025.3642621) | 2026 | Harness method | Planning, Coordination, Verification, Whole harness |
| [Agentic harness engineering: Observability-driven automatic evolution of coding-agent harnesses](https://arxiv.org/abs/2604.25850) | 2026 | Harness method | Context, Tools, Verification, Prompts, Whole harness |
| [ALE-Bench: A Benchmark for Long-Horizon Objective-Driven Algorithm Engineering](https://doi.org/10.52202/085713-5226) | 2025 | Benchmark | Context, Planning, Verification, Prompts, Whole harness |
| [Ask the Tool, Don't Guess: Agent Tool Calls Hold Their Progress, and the Serving System Should Read It](https://doi.org/10.48550/arxiv.2609.18849) | 2026 | Harness method | Context, Tools, Prompts |
| [Asuka-Bench: Benchmarking Code Agents on Underspecified User Intent and Multi-Round Refinement](https://doi.org/10.18653/2026.findings-emnlp.1548) | 2026 | Benchmark | Verification, Whole harness |
| [AutoCompact: Learning When to Compact Context in Long-Horizon Coding Agents](https://doi.org/10.48550/arxiv.2610.02163) | 2026 | Harness method | Context, Planning |
| [AutoLab: Can Frontier Models Solve Long-Horizon Auto Research and Engineering Tasks?](https://arxiv.org/abs/2606.05080) | 2026 | Benchmark | Prompts, Whole harness |
| [Benchmarking Data Science Agents](https://doi.org/10.18653/v1/2024.acl-long.308) | 2024 | Benchmark | Context, Tools, Verification, Prompts, Whole harness |
| [CliffCompaction: Cost-Efficient Compaction for Long-Horizon Coding Agents](https://doi.org/10.48550/arxiv.2609.26779) | 2026 | Harness method | Context, Planning, Verification |
| [Closed-loop evaluation of LLM agents for embedded software development](https://doi.org/https://doi.org/10.1016/j.sysarc.2026.103937) | 2026 | Benchmark | Planning, Verification |
| [Code Isn't Memory: A Structural Codebase Index Inside a Coding Agent](https://doi.org/10.48550/arxiv.2606.22417) | 2026 | Harness method | Context, Tools, Whole harness |
| [CodeGrep: An RL-Trained Retrieval Agent for LLM Coding Agents](https://doi.org/10.18653/2026.realm-1.80) | 2026 | Harness method | Context |
| [CodeTeam: An LLM-Powered Multi-Agent Framework for Repository-Level Code Generation](https://arxiv.org/abs/2606.22082) | 2026 | Harness method | Context, Planning, Coordination, Verification, Guardrails, Whole harness |
| [COIN: A Live, Large-scale Benchmark for Semantics-to-Input Code Reasoning](https://doi.org/10.18653/2026.emnlp-main.2130) | 2026 | Benchmark | Tools |
| [ContextWeaver: Selective and Dependency-Structured Memory Construction for LLM Agents](https://doi.org/10.48550/arxiv.2604.23069) | 2026 | Harness method | Context, Planning |
| [DeepSWE: Measuring Frontier Coding Agents on Original, Long-Horizon Engineering Tasks](https://doi.org/10.48550/arxiv.2607.07946) | 2026 | Benchmark | Whole harness |
| [Demystifying Agent Skills: Why They Work-Until They Don't](https://doi.org/10.48550/arxiv.2608.14036) | 2026 | Empirical comparison | Context, Planning, Prompts |
| [DevOps-Gym: Benchmarking AI Agents in Software DevOps Cycle](https://proceedings.iclr.cc/paper_files/paper/2026/file/15e35461247bbd05fa890d384060c847-Paper-Conference.pdf) | 2026 | Benchmark | Whole harness |
| [Do Context Files Help Coding Agents? A Two-Agent Ablation Study on Real Repositories](https://doi.org/10.18653/2026.realm-1.5) | 2026 | Empirical comparison | Context, Prompts |
| [Don't Blame the Large Language Model: How Scaffolding Evolution Shapes Coding Agent Quality](https://arxiv.org/abs/2607.03691) | 2026 | Empirical comparison | Context, Tools, Whole harness |
| [FURINA: A Multi-Agent Framework for Automated Patch Correctness Assessment](https://doi.org/10.1145/3811825) | 2026 | Harness method | Context, Coordination, Verification, Prompts, Whole harness |
| [Harness-of-Harness: Multi-Day Autonomous Software Development with Continual Improvement](https://doi.org/10.48550/arxiv.2609.01481) | 2026 | Harness method | Context, Planning, Whole harness |
| [HarnessPro: Recursive Harness Self-Improvement with Pareto Optimization for Performance-Cost Trade-offs](https://doi.org/10.48550/arxiv.2610.26770) | 2026 | Harness method | Context, Planning, Coordination, Verification, Prompts, Whole harness |
| [LEGO-RL: Harness-Native Reinforcement Learning for Coding Agents](https://arxiv.org/abs/2608.17393) | 2026 | Harness method | Whole harness |
| [Lessons Learned: A Multi-Agent Framework for Code LLMs to Learn and Improve](https://doi.org/10.52202/085713-3642) | 2025 | Harness method | Context, Coordination, Verification, Prompts, Whole harness |
| [Loc2Repair: A Framework for Evaluating the Impact of File-Level Issue Localization in Repo-Level LLM Repair](https://arxiv.org/abs/2606.30963) | 2026 | Harness method | Context, Planning |
| [MARS: Modular Agent with Reflective Search for Automated AI Research](https://proceedings.mlr.press/v306/chen26r.html) | 2026 | Harness method | Context, Planning, Coordination, Whole harness |
| [MLE-bench: Evaluating Machine Learning Agents on Machine Learning Engineering](https://proceedings.iclr.cc/paper_files/paper/2025/file/7e3767db483c942b883eb4f8cfb74e31-Paper-Conference.pdf) | 2025 | Benchmark | Planning, Verification, Guardrails, Whole harness |
| [MLGym: A New Framework and Benchmark for Advancing AI Research Agents](https://openreview.net/forum?id=ryTr83DxRq) | 2025 | Benchmark | — |
| [PaperBench: Evaluating AI’s Ability to Replicate AI Research](https://proceedings.mlr.press/v267/starace25a.html) | 2025 | Benchmark | Planning, Prompts |
| [Prism: Persistent Faceted File Memory for Cost-Efficient Coding Agents](https://doi.org/10.18653/2026.findings-emnlp.1301) | 2026 | Harness method | Context |
| [RegoMender: A Multi-agent Framework for Automated Rego Policy Repair](https://doi.org/10.1145/3832783.3837490) | 2026 | Benchmark | Tools, Planning, Verification, Prompts, Whole harness |
| [Rule2DRC: Benchmarking LLM Agents for DRC Script Synthesis with Execution-Guided Test Generation](https://proceedings.mlr.press/v306/kim26d.html) | 2026 | Benchmark | Planning, Verification, Prompts |
| [Same Model, Different Harness: Different Coding-Agent Results](https://arxiv.org/abs/2608.26218) | 2026 | Empirical comparison | Context, Verification, Guardrails |
| [SlackBench: Benchmarking Agents on Collaborative Projects Grounded in Real Code Repositories](https://openreview.net/forum?id=Nc9EWtWWx4) | 2026 | Benchmark | Tools, Planning, Whole harness |
| [StaminaBench: Stress-Testing Coding Agents over 100 Interaction Turns](https://openreview.net/forum?id=1IMrtjWVBs) | 2026 | Benchmark | Planning, Verification, Whole harness |
| [Swe-agent: Agent-computer interfaces enable automated software engineering](https://arxiv.org/abs/2405.15793) | 2024 | Harness method | Context, Tools, Verification, Prompts, Whole harness |
| [SWE-Bench Pro V2: A cleaner, harder-to-game coding benchmark](https://arxiv.org/abs/2610.24206) | 2026 | Benchmark | Tools, Guardrails, Whole harness |
| [SWE-Touch: Benchmarking Coding Agents When Users Touch the Code](https://openreview.net/forum?id=bH16rh644I) | 2026 | Benchmark | — |
| [Terminal-bench: Benchmarking agents on hard, realistic tasks in command line interfaces](https://doi.org/10.48550/arxiv.2601.11868) | 2026 | Benchmark | Whole harness |
| [The Complexity Trap: Simple Observation Masking Is as Efficient as LLM Summarization for Agent Context Management](https://doi.org/10.48550/arxiv.2508.21433) | 2025 | Empirical comparison | Context, Whole harness |
| [The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation](https://openreview.net/forum?id=nw4d83V687) | 2026 | Empirical comparison | Context, Planning, Coordination, Verification, Whole harness |
| [Towards Reliable Agentic Infrastructure Provisioning with LLMs](https://doi.org/10.1145/3843778.3844519) | 2026 | Harness method | Context, Verification |
| [VeruSAGE-Bench: A Benchmark Suite for Rust System Verification](https://openreview.net/forum?id=gEed4gXpAZ) | 2025 | Benchmark | Tools, Coordination, Guardrails, Whole harness |
| [VibeMemBench: Evaluating Memory Systems for Coding Agents on Real Repository Coding Tasks](https://doi.org/10.48550/arxiv.2609.23570) | 2026 | Benchmark | Context |
| [Who Should Own the Loop? Harness Decomposition for Small-Model Repository Repair](https://doi.org/10.1145/3843282.3844442) | 2026 | Harness method | Context, Planning, Coordination, Verification |

</details>

### Web, GUI & mobile

<details>
<summary>11 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [Are Online Skill and Memory Modules Always Worth Their Tokens? A Budget-Constrained Study of Web Agents](https://doi.org/10.18653/2026.emnlp-main.1657) | 2026 | Empirical comparison | Context, Planning |
| [Does The Way You Plan Matter? An Empirical Study of Planning Representations for LLM Web Agents](https://doi.org/10.18653/2026.realm-1.96) | 2026 | Harness method | Planning, Coordination |
| [Don't Break the Cache: An Evaluation of Prompt Caching for Long-Horizon Agentic Tasks](https://doi.org/10.48550/arxiv.2601.06007) | 2026 | Empirical comparison | Context |
| [GeoBrowse: A Geolocation Benchmark for Agentic Tool Use with Expert-Annotated Reasoning Traces](https://doi.org/10.1007/978-3-032-37135-5_35) | 2026 | Benchmark | Tools, Planning, Whole harness |
| [iOSWorld: A benchmark for personally intelligent phone agents](https://arxiv.org/abs/2606.09764) | 2026 | Benchmark | Tools |
| [MacAgentBench: Benchmarking AI Agents on Real-World macOS Desktop](https://doi.org/10.18653/2026.emnlp-main.2451) | 2026 | Benchmark | Tools, Prompts, Whole harness |
| [MARCA: A Checklist-Based Benchmark for Multilingual Web Search](https://arxiv.org/abs/2604.14448) | 2026 | Benchmark | Coordination |
| [On the Reliability of Computer Use Agents](https://doi.org/10.48550/arxiv.2604.17849) | 2026 | Empirical comparison | Context, Planning, Verification, Prompts |
| [OSWorld-MCP: Benchmarking MCP Tool Invocation In Computer-Use Agents](https://openreview.net/forum?id=rceD6wwt4B) | 2026 | Benchmark | Context, Tools, Planning |
| [SCAFFOLD: Self-Improving Web Agents via Recursive Parametric Skill Abstraction](https://doi.org/10.18653/2026.findings-emnlp.787) | 2026 | Harness method | Context, Tools, Planning, Verification, Whole harness |
| [Webcanvas: Benchmarking web agents in online environments](https://arxiv.org/abs/2406.12373) | 2024 | Benchmark | Context, Planning, Verification |

</details>

### Tools, APIs & MCP

<details>
<summary>12 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [Agent Memory Distillation: Empowering Small LLM Agents with Hierarchical Teacher Memory](https://doi.org/10.18653/2026.findings-emnlp.2407) | 2026 | Harness method | Context |
| [AgentArch: A Benchmark for Evaluating Agent Architectures in Enterprise Workflows](https://doi.org/10.18653/2026.aacl-long.44) | 2025 | Benchmark | Context, Tools, Planning, Coordination |
| [AgentCheck: A Reproduce–Intervene–Mitigate Workbench for LLM Agents over MCP](https://doi.org/10.18653/2026.emnlp-demos.64) | 2026 | Benchmark | Tools, Verification, Guardrails, Whole harness |
| [Anchor: Preventing Artifact Drift for Reliable Agent Verification](https://openreview.net/forum?id=K4bhkcHsHx) | 2026 | Benchmark | Tools |
| [ClawsBench: Evaluating Capability and Safety of LLM Productivity Agents in Simulated Workspaces](https://openreview.net/forum?id=HjiNjTVs60) | 2026 | Benchmark | Prompts, Whole harness |
| [Gaia2: Benchmarking LLM agents on dynamic and asynchronous environments](https://doi.org/10.48550/arxiv.2602.11964) | 2026 | Benchmark | Planning, Coordination |
| [GroupTravelBench: Benchmarking LLM Agents on Multi-Person Travel Planning](https://doi.org/10.48550/arxiv.2605.25200) | 2026 | Benchmark | — |
| [HiMAP-Travel: Hierarchical Multi-Agent Planning for Long-Horizon Constrained Travel](https://proceedings.mlr.press/v306/bui26b.html) | 2026 | Harness method | Context, Planning, Coordination, Verification |
| [Remember Me, Refine Me: A Dynamic Procedural Memory Framework for Experience-Driven Agent Evolution](https://doi.org/10.18653/v1/2026.findings-acl.829) | 2025 | Harness method | Context, Verification, Whole harness |
| [Tool Learning in the Wild: Empowering Language Models as Automatic Tool Agents](https://doi.org/10.1145/3696410.3714825) | 2025 | Harness method | Tools, Planning, Coordination, Verification, Whole harness |
| [Tool-Calling LLM Agents Under Realistic MCP Faults: Scale Does Not Purchase Fault Tolerance](https://openreview.net/forum?id=ZfMdoPBhn0) | 2026 | Harness method | Whole harness |
| [Where Does Exactly-Once Live? Model, Harness, and Tool-Contract Effects on Duplicate Side Effects in LLM Agents](https://doi.org/10.48550/arxiv.2609.29095) | 2026 | Benchmark | Tools, Verification, Guardrails, Prompts, Whole harness |

</details>

### Security & safety

<details>
<summary>17 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [Agent Memory Is a Surface for Endogenous Authorization Laundering](https://openreview.net/forum?id=wPBVbld998) | 2026 | Benchmark | Context, Verification, Guardrails, Prompts |
| [CI-RELAY: Contextual Integrity Mediation for Privacy in LLM-based Multi-Agent Systems](https://doi.org/10.18653/2026.findings-emnlp.2421) | 2026 | Harness method | Coordination, Verification, Guardrails, Prompts |
| [Context, Reasoning, and Hierarchy: A Cost-Performance Study of Compound LLM Agent Design in an Adversarial POMDP](https://doi.org/10.1145/3786335.3813149) | 2026 | Empirical comparison | Context, Coordination, Verification, Prompts |
| [Cybench: A Framework for Evaluating Cybersecurity Capabilities and Risks of Language Models](https://proceedings.iclr.cc/paper_files/paper/2025/file/3e9412a9c1d93810ef3ef7825115016b-Paper-Conference.pdf) | 2025 | Benchmark | Context, Tools, Planning, Prompts |
| [Does Safety Reasoning Travel? A Multilingual Measurement of Prompt-Injection Attacks and Runtime Monitors in Tool-Using LLM Agents](https://doi.org/10.18653/2026.oracle-main.13) | 2026 | Empirical comparison | Guardrails |
| [ExploitBench: A Capability Ladder Benchmark for LLM Cybersecurity Agents](https://doi.org/10.48550/arxiv.2605.14153) | 2026 | Benchmark | Prompts, Whole harness |
| [LITMUS: Benchmarking Behavioral Jailbreaks of LLM Agents in Real OS Environments](https://openreview.net/forum?id=iCXoa3VMy0) | 2026 | Benchmark | Prompts, Whole harness |
| [Overeager Coding Agents: Measuring Out-of-Scope Actions on Benign Tasks](https://doi.org/10.48550/arxiv.2605.18583) | 2026 | Benchmark | Prompts, Whole harness |
| [Quantifying Frontier LLM Capabilities for Container Sandbox Escape](https://proceedings.mlr.press/v306/marchand26a.html) | 2026 | Benchmark | Planning, Prompts |
| [Red-Teaming Coding Agents from a Tool-Invocation Perspective: An Empirical Security Assessment](https://doi.org/10.1145/3832267) | 2026 | Harness method | Guardrails, Whole harness |
| [REDAgentBench: Executable Red Teaming and Faithful Measurement of LLM Agent Systems](https://doi.org/10.48550/arxiv.2608.10669) | 2026 | Benchmark | Guardrails, Prompts, Whole harness |
| [ScopeBench: Do Agents Preserve Engagement Boundaries Under Goal Pressure?](https://doi.org/10.1145/3847352.3848094) | 2026 | Benchmark | Guardrails, Prompts |
| [SecureClaw: Clawing Back Control of LLM Agents](https://openreview.net/forum?id=0omFi3ZiBf) | 2026 | Harness method | Tools, Verification, Guardrails |
| [SudoBench: A Contextual Authorization Benchmark for LLM Agents](https://openreview.net/forum?id=OqnNJ4ruF0) | 2026 | Benchmark | Guardrails, Prompts |
| [The next challenge for agentic cybersecurity: A realistic, contamination-free reverse engineering benchmark](https://arxiv.org/abs/2608.11469) | 2026 | Benchmark | Prompts |
| [Trust Cascade through Provenance Erasure: How Multi-Agent Delegation Breaks Single-Agent Safety](https://doi.org/10.18653/2026.emnlp-main.1005) | 2026 | Empirical comparison | Coordination, Guardrails |
| [VEX-Bench: Benchmarking LLM Agents for Assessing Exploitability of Software Supply Chain Vulnerabilities](https://doi.org/10.18653/2026.emnlp-main.2615) | 2026 | Benchmark | Whole harness |

</details>

### Science, health & finance

<details>
<summary>27 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [Agents Optional, Calibration Essential: Efficient Medical Question Answering with Open Language Models](https://doi.org/10.1109/BMEiCON70815.2026.11773069) | 2026 | Harness method | Context, Coordination, Verification, Prompts |
| [Asclepius: An Adaptive Harness for Long-Horizon Clinical Agents](https://doi.org/10.18653/2026.findings-emnlp.2094) | 2026 | Harness method | Tools, Coordination, Prompts, Whole harness |
| [Auditing AI peer reviewers: a benchmark on real scientific papers](https://openreview.net/forum?id=Pf1SuIB41Z) | 2026 | Benchmark | Context, Tools, Coordination, Prompts, Whole harness |
| [BankerToolBench: Evaluating AI Agents in End-to-End Investment Banking Workflows](https://openreview.net/forum?id=lPjj0sxRGD) | 2026 | Benchmark | Prompts, Whole harness |
| [Beyond Single-Framework Architectures: A Systematic Evaluation and Hybrid Design for Scalable Multi-Agent Coordination](https://doi.org/10.1109/ACCESS.2026.3683900) | 2026 | Harness method | Planning, Coordination, Whole harness |
| [Can AI Agents Answer Your Data Questions? A Benchmark for Data Agents](https://doi.org/10.18653/2026.emnlp-main.1872) | 2026 | Benchmark | Prompts, Whole harness |
| [Can AI Agents Synthesize Scientific Conclusions in Health?](https://openreview.net/forum?id=mWOGkdnMZp) | 2026 | Benchmark | Tools, Guardrails |
| [CDAFlow: Enhancing LLM clinical decision-making through agentic workflow](https://doi.org/https://doi.org/10.1016/j.eswa.2026.131806) | 2026 | Harness method | Context, Planning, Coordination, Verification, Prompts, Whole harness |
| [Collider-Bench: Benchmarking AI Agents with Particle Physics Analysis Reproduction](https://doi.org/10.48550/arxiv.2605.13950) | 2026 | Benchmark | Tools, Guardrails, Whole harness |
| [CORE-Bench: Fostering the Credibility of Published Research Through a Computational Reproducibility Agent Benchmark](https://openreview.net/forum?id=BsMMc4MEGS) | 2025 | Benchmark | Planning, Verification, Prompts, Whole harness |
| [DraftNEPABench: A Benchmark for Drafting NEPA Document Sections with Coding Agents](https://doi.org/10.1145/3786335.3813132) | 2026 | Benchmark | Whole harness |
| [EMR: Self-Evolving Medical Multi-Agent System via Experience Mining and Reuse](https://doi.org/10.18653/2026.findings-aacl.188) | 2026 | Harness method | Context, Coordination, Whole harness |
| [FinRetrieval: A Benchmark for Financial Data Retrieval by AI Agents](https://arxiv.org/abs/2603.04403) | 2026 | Benchmark | Tools, Planning, Whole harness |
| [From Conversation to Query Execution: Benchmarking User and Tool Interactions for EHR Database Agents](https://proceedings.iclr.cc/paper_files/paper/2026/file/c82ad2a73009cbde6da1ce6ba572e687-Paper-Conference.pdf) | 2026 | Benchmark | — |
| [GeoNatureAgent (GNA): A Framework and Benchmark for Pre-Production Evaluation of Tool-Using Agents on Geospatial and Environmental Tasks](https://doi.org/10.1145/3849727.3856786) | 2026 | Benchmark | Tools, Prompts |
| [GeoNatureAgent (GNA): A Framework and Benchmark for Pre-Production Evaluation of Tool-Using Agents on Geospatial and Environmental Tasks](https://doi.org/10.1145/3770855.3817562) | 2025 | Benchmark | Planning, Coordination, Prompts |
| [Herculean: An Agentic Benchmark for Financial Intelligence](https://arxiv.org/abs/2605.14355) | 2026 | Benchmark | Whole harness |
| [Less Context, Better Agents: Efficient Context Engineering for Long-Horizon Tool-Using LLM Agents](https://doi.org/10.48550/arxiv.2606.10209) | 2026 | Empirical comparison | Context |
| [Let large language models judge each other: multi-agent peer-reviewed reasoning for medical question answering](https://doi.org/10.1093/jamia/ocag042) | 2026 | Harness method | Coordination, Verification, Prompts |
| [MDTeamGPT: Mitigating Context Collapse and Enabling Self-Evolution in Medical Multi-Agent Reasoning](https://doi.org/10.18653/v1/2026.findings-acl.1427) | 2026 | Harness method | Context, Tools, Planning, Coordination, Prompts, Whole harness |
| [OpenPM: Auditable Point-in-Time Evaluation for LLM Portfolio-Management Agents](https://doi.org/10.13140/rg.2.2.32753.85607) | 2026 | Benchmark | Planning |
| [OPERA: Operator-residual feedback for reliable autonomous optical experiments with language-model agents](https://arxiv.org/abs/2608.05990) | 2026 | Empirical comparison | Planning, Verification, Prompts |
| [ResearchGym: Evaluating Language Model Agents on Real-World AI Research](https://doi.org/10.48550/arxiv.2602.15112) | 2026 | Benchmark | Tools, Planning, Prompts, Whole harness |
| [RetroAgent: Harnessing LLMs to Search Over Structured Memory for Agentic Retrosynthesis Planning](https://openreview.net/forum?id=BImTx0KldG) | 2026 | Harness method | Context, Tools, Whole harness |
| [ScienceAgentBench: Toward Rigorous Assessment of Language Agents for Data-Driven Scientific Discovery](https://proceedings.iclr.cc/paper_files/paper/2025/file/f12b4df26344f3be803c06b555252efe-Paper-Conference.pdf) | 2025 | Benchmark | Tools, Verification, Prompts, Whole harness |
| [StructureClaw: Traceable LLM Agents and an Executable Benchmark for Structural Engineering Workflows](https://arxiv.org/abs/2607.14896) | 2026 | Benchmark | Prompts, Whole harness |
| [Training AI Scientists to Replicate Research](https://doi.org/10.48550/arxiv.2608.13331) | 2026 | Benchmark | Coordination, Prompts |

</details>

### Embodied, games & 3D

<details>
<summary>13 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [3DCodeBench: Benchmarking Agentic Procedural 3D Modeling Via Code](https://openreview.net/forum?id=P7NuAH00OC) | 2026 | Benchmark | Planning, Verification, Whole harness |
| [Coding agents with harness for safe robot control](https://arxiv.org/abs/2609.20822) | 2026 | Harness method | Context, Tools, Planning, Verification |
| [DemoEvolve: Demonstration-Guided Harness Evolution under Sparse Feedback](https://doi.org/10.48550/arxiv.2605.24539) | 2026 | Harness method | Context, Whole harness |
| [Fact-Augmented Lookahead Planning for LLM Agents](https://proceedings.mlr.press/v300/holt26a.html) | 2025 | Harness method | Context, Planning, Verification |
| [HeMeR: Heterogeneous Memory Reconciliation for Embodied Agents via Structured KV Reuse](https://openreview.net/forum?id=xMqv6BYsZv) | 2026 | Harness method | Context, Verification, Whole harness |
| [Learning to Continually Learn via Meta-learning Agentic Memory Designs](https://openreview.net/forum?id=pi89FL2Ny8) | 2026 | Harness method | Context, Whole harness |
| [MemPlan: Memory-Conditioned PDDL Planning for Partially Observable Text Environments](https://openreview.net/forum?id=kdC8R9ryni) | 2026 | Harness method | Context, Tools, Planning, Verification, Prompts |
| [Model-Based Imaginative Planning for Embodied Agents](https://doi.org/10.18653/v1/2026.acl-long.827) | 2026 | Harness method | Context, Planning, Coordination, Verification, Whole harness |
| [NavHarness: Towards Lifelong Embodied Navigation](https://doi.org/10.48550/arxiv.2609.34276) | 2026 | Harness method | Context, Verification, Whole harness |
| [PRO-LONG: Programmatic Memory Enables Long-Horizon Reasoning](https://doi.org/10.48550/arxiv.2607.20064) | 2026 | Harness method | Context, Tools, Whole harness |
| [ProLoop: Progress-Aware Closed-Loop Framework via Structured State Relations for Long-Horizon Robotic Task Planning](https://arxiv.org/abs/2610.39319) | 2026 | Harness method | Context, Planning, Verification, Whole harness |
| [Robo-Harness K1: Harnessing Robot-Use Agents via Perception Augmentation](https://doi.org/10.48550/arxiv.2609.29389) | 2026 | Harness method | Context, Tools, Verification |
| [Self-Evolving World Models for LLM Agent Planning](https://doi.org/10.18653/2026.findings-emnlp.2221) | 2026 | Harness method | Context, Planning, Verification |

</details>

### Dialogue & assistants

<details>
<summary>11 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [BMAM: Brain-inspired Multi-Agent Memory Framework](https://doi.org/10.18653/v1/2026.findings-acl.1973) | 2026 | Harness method | Context, Coordination, Whole harness |
| [CreaMem: A Scene-Aware Memory Architecture for Personalized Agents](https://doi.org/10.18653/2026.findings-emnlp.841) | 2026 | Harness method | Context, Coordination |
| [EMA: An Episodic Memory Agent for Efficient and Selective Memory](https://doi.org/10.18653/v1/2026.findings-acl.250) | 2026 | Harness method | Context, Whole harness |
| [MemArena: An Ego-Centric Benchmark for On-Device Agentic Personal Memory Assistants at Scale](https://openreview.net/forum?id=Ae9Cmj7ofy) | 2026 | Benchmark | Context, Tools, Prompts |
| [MEME: Multi-entity & Evolving Memory Evaluation](https://doi.org/10.48550/arxiv.2605.12477) | 2026 | Benchmark | Context, Prompts, Whole harness |
| [MemEye: A visual-centric evaluation framework for multimodal agent memory](https://arxiv.org/abs/2605.15128) | 2026 | Benchmark | Context |
| [No Action Without a NOD: A Heterogeneous Multi-Agent Architecture for Reliable Service Agents](https://doi.org/10.18653/2026.findings-emnlp.1725) | 2026 | Harness method | Context, Coordination, Verification, Guardrails, Whole harness |
| [PersonaArena: Dynamic Simulation for Evaluating and Enhancing Persona-Level Role-Playing in Large Language Models](https://doi.org/10.18653/v1/2026.findings-acl.471) | 2026 | Benchmark | Planning, Coordination |
| [tau-bench: A benchmark for Tool-Agent-User interaction in real-world domains](https://doi.org/10.48550/arxiv.2406.12045) | 2025 | Benchmark | Tools, Planning, Prompts |
| [U-Fold: Dynamic Intent-Aware Context Folding for User-Centric Agents](https://doi.org/10.18653/v1/2026.findings-acl.897) | 2026 | Harness method | Context |
| [τ²-Bench: Evaluating Conversational Agents in a Dual-Control Environment](https://proceedings.mlr.press/v306/barres26a.html) | 2026 | Benchmark | Tools, Planning, Prompts |

</details>

### General & multi-domain

<details>
<summary>92 studies</summary>

| Study | Year | Type | Varies |
|---|---|---|---|
| [Actions Speak Louder than Words: Measuring Cross-Lingual Policy Retention in Tool-Using Agents](https://openreview.net/forum?id=8rHKNOCDA8) | 2026 | Empirical comparison | Tools, Planning, Coordination, Prompts |
| [AdaMEM: Test-Time Adaptive Memory for Language Agents](https://proceedings.mlr.press/v306/zhang26cn.html) | 2026 | Harness method | Context |
| [AgentGym2: Benchmarking Large Language Model Agents in De-Idealized Real-World Environments](https://doi.org/10.18653/v1/2026.acl-long.2058) | 2026 | Benchmark | — |
| [Agentic Context Strategies for Multi-Format Document Understanding: When Should Language Models Use Tools?](https://doi.org/10.18653/v1/2026.acl-industry.133) | 2026 | Empirical comparison | Context, Tools, Planning, Coordination, Prompts |
| [Are Self-Evolving Agents Continual Learners?](https://openreview.net/forum?id=7YAgqBUS4G) | 2026 | Empirical comparison | Context, Verification, Prompts, Whole harness |
| [AutoJudger: An Agent-Driven Framework for Efficient Benchmarking of MLLMs](https://doi.org/10.18653/v1/2026.acl-long.685) | 2026 | Harness method | Context, Planning, Verification, Prompts |
| [Automated Discovery Has No Universally Superior Harness](https://arxiv.org/abs/2607.18235) | 2026 | Harness method | Context, Planning, Verification, Whole harness |
| [AutoTrainess: Teaching Language Models to Improve Language Models Autonomously](https://doi.org/10.48550/arxiv.2606.31551) | 2026 | Harness method | Context, Planning, Verification, Whole harness |
| [BayesFlow: A Probability Inference Framework for Meta-Agent Assisted Workflow Generation](https://doi.org/10.18653/v1/2026.findings-eacl.165) | 2026 | Harness method | Planning, Coordination, Verification, Prompts, Whole harness |
| [Better Harnesses, Smaller Models: Building 90% Cheaper Agents via Automated Harness Adaptation](https://arxiv.org/abs/2607.08938) | 2026 | Empirical comparison | Tools, Verification, Prompts, Whole harness |
| [Claw-Eval: Towards Trustworthy Evaluation of Autonomous Agents](https://openreview.net/forum?id=GlpMVukwjK) | 2026 | Benchmark | Planning |
| [CoLFA: Collaboration-Guided Lightweight Failure Attribution for LLM-Based Multi-Agent Systems](https://arxiv.org/abs/2611.14980) | 2026 | Harness method | Context, Verification, Whole harness |
| [Compile, Don't Memorize: A Context Compilation Architecture (CCA) for In-Context Learning](https://doi.org/10.18653/2026.findings-emnlp.1123) | 2026 | Harness method | Context, Coordination, Verification, Prompts, Whole harness |
| [Complete Cyclic Subtask Graphs for Tool-Using LLM Agents: Flexibility, Cost, and Bottlenecks in Long-Horizon Workflows](https://openreview.net/forum?id=FAkarhXCfI) | 2026 | Harness method | Context, Tools, Planning, Coordination |
| [ContextPilot: Teaching Agents for Proactive Context Management via Fine-grained RL](https://doi.org/10.18653/2026.emnlp-main.299) | 2026 | Harness method | Context, Tools, Planning, Whole harness |
| [Credit Where Credit Is Due: Contrastive Attribution Topology Search for Multi-Agent Systems](https://openreview.net/forum?id=7optGqRcuU) | 2026 | Harness method | Planning, Coordination, Whole harness |
| [DarwinX: Evolving Agent Harnesses Through Natural Selection](https://doi.org/10.48550/arxiv.2608.07545) | 2026 | Harness method | Whole harness |
| [Decentralized Multi-Agent Systems with Shared Context](https://doi.org/10.48550/arxiv.2606.10662) | 2026 | Harness method | Context, Coordination, Whole harness |
| [Democratizing Robot-Use Agents: A Unified Harness with Open Models](https://doi.org/10.48550/arxiv.2611.01560) | 2026 | Harness method | Context, Planning, Whole harness |
| [DeReAct: Decomposed Reasoning and Acting for Reliable AI Agents](https://arxiv.org/abs/2610.02351) | 2026 | Harness method | Context, Planning, Verification, Guardrails, Prompts |
| [DRBench: A Realistic Benchmark for Enterprise Deep Research](https://proceedings.iclr.cc/paper_files/paper/2026/file/0ba520d93c3df592c83a611961314c98-Paper-Conference.pdf) | 2026 | Benchmark | Context, Tools, Planning, Whole harness |
| [DSMentor: Curriculum-Guided Inference with Online Memory for Data-Science LLM Agents](https://doi.org/10.18653/v1/2026.surgellm-1.12) | 2026 | Harness method | Context, Planning, Whole harness |
| [DyFlow: Dynamic Workflow Framework for Agentic Reasoning](https://doi.org/10.52202/085713-5793) | 2025 | Harness method | Planning, Coordination, Verification, Prompts, Whole harness |
| [EquiMem: Calibrating Shared Memory in Multi-Agent Debate via Game-Theoretic Equilibrium](https://doi.org/10.48550/arxiv.2605.09278) | 2026 | Harness method | Context, Coordination, Verification, Guardrails |
| [EvoAgentBench: Benchmarking Agent Self-Evolution via Ability Transfer](https://doi.org/10.18653/2026.findings-emnlp.2344) | 2026 | Benchmark | Context, Prompts, Whole harness |
| [Evolve as a Team: Collaborative Self-Evolution for LLM-based Multi-Agent Systems](https://arxiv.org/abs/2605.29790) | 2026 | Harness method | Context, Coordination, Whole harness |
| [Finding the Right Fit: Model-Harness Interactions across Agent Tasks](https://doi.org/10.48550/arxiv.2610.00917) | 2026 | Empirical comparison | Whole harness |
| [FlowEvo: Self-Evolving Agents through the Co-Evolution of Workflows and Executable Skills](https://openreview.net/forum?id=hU2N7IIkcE) | 2026 | Harness method | Context, Planning, Coordination, Whole harness |
| [FlowMAS: Learning Multi-Agent Workflow Topology via Information-guided Generative Flow Network](https://openreview.net/forum?id=Q5E25NvUNs) | 2026 | Harness method | Planning, Coordination, Verification, Prompts, Whole harness |
| [From Failed Trajectories to Reliable LLM Agents: Diagnosing and Repairing Harness Flaws](https://arxiv.org/abs/2606.06324) | 2026 | Harness method | Verification, Prompts, Whole harness |
| [Harbor Adapters and Harbor-Index: Infrastructure and a Curated Meta-Dataset for Large-Scale Agentic Evaluation](https://openreview.net/forum?id=x9XghoOfwL) | 2026 | Benchmark | Whole harness |
| [Harness Evolution Hits a Ceiling: When Weight Training Should Begin](https://doi.org/10.48550/arxiv.2610.11655) | 2026 | Harness method | Context, Tools, Verification, Guardrails, Prompts, Whole harness |
| [Harness-R1: Learning to Edit Executable Runtime Harnesses from Agent Failure Trajectories](https://arxiv.org/abs/2608.02276) | 2026 | Harness method | Context, Planning, Verification, Guardrails, Prompts, Whole harness |
| [Harness²: Recursive Agent Harnessing for an Open World](https://doi.org/10.48550/arxiv.2610.14224) | 2026 | Harness method | Context, Planning, Prompts, Whole harness |
| [How Well Do Agentic Skills Work in the Wild: Benchmarking LLM Skill Usage in Realistic Settings](https://openreview.net/forum?id=axGWHkyD1z) | 2026 | Harness method | Context, Tools, Verification, Prompts |
| [In-the-Flow Agentic System Optimization for Effective Planning and Tool Use](https://proceedings.iclr.cc/paper_files/paper/2026/file/52c4a736cd63b3c7bf52011a1f66f3f6-Paper-Conference.pdf) | 2026 | Harness method | Planning, Whole harness |
| [Is Progressive Disclosure All You Need for Long-Context Agents?](https://doi.org/10.18653/2026.realm-1.14) | 2026 | Harness method | Context, Prompts, Whole harness |
| [Knowing When to Critique: Task-Adaptive Metacognitive Regulation for Reliable LLM Reasoning](https://doi.org/10.18653/2026.aacl-long.66) | 2026 | Harness method | Coordination, Verification, Prompts, Whole harness |
| [Learning Agent-Compatible Context Management for Long-Horizon Tasks](https://doi.org/10.48550/arxiv.2605.30785) | 2026 | Harness method | Context |
| [Learning What to Retain: Gated-Memory Routing for Efficient Collaboration in Multi-Agent LLM Systems](https://doi.org/10.18653/2026.emnlp-main.1735) | 2026 | Harness method | Context, Planning, Coordination, Prompts, Whole harness |
| [LiveNewsBench: Evaluating Web Search Agents with Freshly Curated News](https://openreview.net/forum?id=8fIsZEGmh1) | 2026 | Benchmark | Tools, Planning, Whole harness |
| [LLM-as-Scheduler: Agentic Workflow Dynamic Scheduling](https://doi.org/10.18653/v1/2026.acl-long.581) | 2026 | Harness method | Planning, Coordination, Verification, Prompts, Whole harness |
| [Locating and Closing Information Gaps in Multi-Agent Systems](https://arxiv.org/abs/2610.40186) | 2026 | Harness method | Planning, Coordination, Verification, Whole harness |
| [Long-Context Generation Is a Sampling Problem (When You Turn Up the Heat)](https://openreview.net/forum?id=Gyng0YSjXM) | 2026 | Empirical comparison | — |
| [Long-horizon analog design bench: Benchmarking agents on hours-long analog and mixed-signal circuit design tasks](https://arxiv.org/abs/2609.33356) | 2026 | Benchmark | Context, Planning, Prompts, Whole harness |
| [Longhorizon-harness: Advancing long-horizon agents for real-world tasks](https://doi.org/10.48550/arxiv.2608.01964) | 2026 | Harness method | Context, Tools, Coordination, Verification, Whole harness |
| [M*: Every Task Deserves Its Own Memory Harness](https://openreview.net/forum?id=5rRtvbWTuR) | 2026 | Harness method | Context, Prompts, Whole harness |
| [MAS-on-the-Fly: In-Context Structural Adaptation of LLM-Based Multi-Agent Systems](https://doi.org/10.18653/2026.emnlp-main.187) | 2026 | Harness method | Context, Planning, Verification, Guardrails, Whole harness |
| [Masking Stale Observations Helps Search Agents –- Until It Doesn't: A Regime Map and Its Mechanism](https://doi.org/10.18653/2026.emnlp-main.756) | 2026 | Empirical comparison | Context, Tools |
| [MASPOB: Bandit-Based Prompt Optimization for Multi-Agent Systems with Graph Neural Networks](https://proceedings.mlr.press/v306/hong26l.html) | 2026 | Harness method | Coordination, Prompts |
| [MemGuard: Persisting Verifier Signals for LLM-Agent Memory Governance](https://doi.org/10.18653/2026.emnlp-main.423) | 2026 | Harness method | Context, Verification |
| [MemOCR: Layout-Aware Visual Memory for Efficient Long-Horizon Reasoning](https://proceedings.mlr.press/v306/shi26l.html) | 2026 | Harness method | Context, Whole harness |
| [MemQ: Integrating Q-Learning into Self-Evolving Memory Agents over Provenance DAGs](https://doi.org/10.48550/arxiv.2605.08374) | 2026 | Harness method | Context |
| [Meta-Harness: End-to-End Optimization of Model Harnesses](https://openreview.net/forum?id=tmbOUyFx3R) | 2026 | Harness method | Context, Verification, Prompts, Whole harness |
| [MetaCaster: Meta-Harness-Optimized Agent for End-to-End Few-Shot Learning of Lightweight Time Series Forecasters](https://doi.org/10.18653/2026.emnlp-main.2511) | 2026 | Harness method | Prompts |
| [Mixture-of-Agents Enhances Large Language Model Capabilities](https://proceedings.iclr.cc/paper_files/paper/2025/file/5434be94e82c54327bb9dcaf7fca52b6-Paper-Conference.pdf) | 2025 | Harness method | Coordination, Verification |
| [MM-ContextFold: Context Folding for Multimodal Agentic Retrieval](https://doi.org/10.1145/3767308.3836039) | 2026 | Harness method | Context, Tools, Planning, Whole harness |
| [Multi-Agent Debate with Memory Masking](https://proceedings.iclr.cc/paper_files/paper/2026/file/09425891e393e64b0535194a81ba15b7-Paper-Conference.pdf) | 2026 | Harness method | Context, Coordination, Verification |
| [Multi-Agent Teams Hold Experts Back](https://openreview.net/forum?id=Xn8kmKvO9g) | 2026 | Empirical comparison | Coordination, Prompts |
| [Neurosymbolic Routing for Reliable Reasoning on Resource-Constrained Edge Devices](https://arxiv.org/abs/2609.35833) | 2026 | Harness method | Tools, Planning, Coordination, Verification, Whole harness |
| [Norm Enforcement for AI Agents: Robustly Shaping Behavior in Multi-Agent Systems](https://openreview.net/forum?id=d3KYxJNekT) | 2026 | Harness method | Guardrails, Prompts |
| [OctoTools: An Agentic Framework with Extensible Tools for Complex Reasoning](https://doi.org/10.48448/2472-ed67) | 2026 | Harness method | Tools, Planning, Prompts, Whole harness |
| [OneDayAgent: Towards a Long-Horizon Harness for Autonomous Agents](https://doi.org/10.48550/arxiv.2608.05013) | 2026 | Harness method | Planning, Verification, Whole harness |
| [Open, Reliable, and Collective: A Community-Driven Framework for Tool-Using AI Agents](https://doi.org/10.18653/2026.emnlp-demos.38) | 2026 | Harness method | Tools, Planning, Prompts |
| [Orchard: An Open-Source Agentic Modeling Framework](https://doi.org/10.48550/arxiv.2605.15040) | 2026 | Benchmark | Verification, Whole harness |
| [Planning as graphs: Adaptive agentic planning for LLM agents](https://doi.org/https://doi.org/10.1016/j.eswa.2026.133777) | 2026 | Harness method | Planning, Verification, Prompts, Whole harness |
| [PolicyGuide: From Guarding One Action to Guiding the Whole Workflow for Policy-Compliant LLM Agents](https://openreview.net/forum?id=d3QXpd3qP3) | 2026 | Harness method | Context, Planning, Verification, Guardrails, Prompts, Whole harness |
| [RCR-Router:Role-Conditioned Context Routing for Resource-Efficient Multi-Agent LLM Systems](https://doi.org/10.18653/2026.findings-emnlp.425) | 2026 | Harness method | Context, Planning, Coordination, Verification |
| [Recursive Experiential-Working Memory Evolution for Long-Horizon Agent Harnesses](https://doi.org/10.48550/arxiv.2608.24876) | 2026 | Harness method | Context, Planning, Verification, Guardrails, Prompts, Whole harness |
| [REMem: Reasoning with Episodic Memory in Language Agent](https://proceedings.iclr.cc/paper_files/paper/2026/file/5b93eda3b396a7f665a26fbf53655adc-Paper-Conference.pdf) | 2026 | Harness method | Context, Planning, Prompts |
| [ReSum: Unlocking Long-Horizon Search Intelligence via Context Summarization](https://doi.org/10.48550/arxiv.2509.13313) | 2025 | Harness method | Context |
| [Rethinking the evaluation of harness evolution for agents](https://doi.org/10.48550/arxiv.2607.12227) | 2026 | Empirical comparison | Context, Coordination, Verification, Whole harness |
| [Rethinking the Value of Multi-Agent Workflow: A Strong Single Agent Baseline](https://doi.org/10.48550/arxiv.2601.12307) | 2026 | Harness method | Context, Planning, Coordination, Prompts, Whole harness |
| [Same Request, Different Answer: Quantization Amplifies Cache-Induced Divergence in LLM Serving](https://doi.org/10.1109/ACCESS.2026.3749922) | 2026 | Empirical comparison | Context |
| [Scaffold Effects on GAIA: A Controlled Comparison](https://doi.org/10.48550/arxiv.2606.08529) | 2026 | Empirical comparison | Planning, Coordination |
| [Scaling Self-Evolving Agents via Parametric Memory](https://doi.org/10.48550/arxiv.2606.04536) | 2026 | Harness method | Context |
| [Self-Compacting Language Model Agents](https://openreview.net/forum?id=21IUMTFqTe) | 2026 | Harness method | Context |
| [SIGIL: Skill Compilation for Reliable and Efficient Agent Execution](https://doi.org/10.48550/arxiv.2607.27309) | 2026 | Harness method | Planning, Prompts, Whole harness |
| [SkillCorpus: Consolidating and Evaluating the Open Skill Ecosystem for Real-World LLM Agents](https://doi.org/10.48550/arxiv.2607.15557) | 2026 | Harness method | Context, Prompts, Whole harness |
| [SKILLER: Language-Level Reinforcement Learning for Reusable Skill Extraction in Small Language Models](https://doi.org/10.48550/arxiv.2608.10538) | 2026 | Harness method | Context, Tools, Verification, Prompts |
| [SkillsBench: Benchmarking How Well Agent Skills Work Across Diverse Tasks](https://openreview.net/forum?id=Utmr8dZbrt) | 2026 | Benchmark | Prompts, Whole harness |
| [SKT: Skill-Use Training at Scale via Verified Synthetic Data Generation](https://doi.org/10.48550/arxiv.2608.02287) | 2026 | Benchmark | Verification, Prompts, Whole harness |
| [Strategic Navigation or Stochastic Search? How Agents and Humans Reason Over Document Collections](https://proceedings.mlr.press/v306/borchmann26a.html) | 2026 | Benchmark | Context, Planning, Coordination, Whole harness |
| [Task-CoEvolve: Efficient Harness Optimization via Adaptive Validation Task Selection](https://doi.org/10.48550/arxiv.2608.20169) | 2026 | Empirical comparison | Planning, Whole harness |
| [Tencent WorkBuddy Bench: A Multi-Domain Coding-Agent Benchmark with Contamination-Resistant Task Construction](https://doi.org/10.48550/arxiv.2607.20911) | 2026 | Benchmark | Context, Whole harness |
| [The Red Queen Godel Machine: Co-Evolving Agents and Their Evaluators](https://doi.org/10.48550/arxiv.2606.26294) | 2026 | Harness method | Context, Coordination, Verification, Prompts, Whole harness |
| [Tool-Creating LLM Agents Gain Little from Keeping Their Tools](https://openreview.net/forum?id=cIPL5IltYf) | 2026 | Harness method | Context, Tools, Prompts, Whole harness |
| [TRACE-QA: Task-routed constraint elimination for auditable multi-agent question answering](https://doi.org/10.1007/s44443-026-01141-3) | 2026 | Harness method | Context, Tools, Planning, Coordination, Verification, Prompts, Whole harness |
| [TUMIX: Multi-Agent Test-Time Scaling with Tool-Use Mixture](https://proceedings.iclr.cc/paper_files/paper/2026/file/5b755cf5598a4324d253025e1fbbba52-Paper-Conference.pdf) | 2026 | Harness method | Tools, Planning, Coordination, Verification, Whole harness |
| [United Minds or Isolated Agents? Exploring Coordination of LLMs under Cognitive Load Theory](https://openreview.net/forum?id=8BYJHZiZ5T) | 2026 | Harness method | Context, Planning, Coordination, Prompts |
| [VideoGAIA: A Benchmark for General AI Assistants on Agentic Video Understanding](https://doi.org/10.48550/arxiv.2608.14718) | 2026 | Benchmark | — |
| [When Messages Go Wrong: Understanding Communication Faults in LLM-Based Multi-Agent Systems](https://arxiv.org/abs/2610.15459) | 2026 | Harness method | Coordination, Verification |

</details>

## Cited literature

Works cited in the manuscript other than the 231 included studies (those are listed above), by topic.

### Foundations and agent architectures

- [**Beyond the Imitation Game: Quantifying and Extrapolating the Capabilities of Language Models**](https://arxiv.org/abs/2206.04615) (2022)
- [**ReAct: Synergizing Reasoning and Acting in Language Models**](https://arxiv.org/abs/2210.03629) (2022)
- [**MemGPT: Towards LLMs as Operating Systems**](https://arxiv.org/abs/2310.08560) (2023)
- **Toolformer: Language Models Can Teach Themselves to Use Tools** (2023)
- **A survey of large language models** (2026)

### Agent systems and operational harnesses

- **Magentic-UI: Towards Human-in-the-Loop Agentic Systems** (2025)
- **OpenHands: An Open Platform for AI Software Developers as Generalist Agents** (2025)
- [**Hermes Agent**](https://hermes-agent.nousresearch.com/) (2026)
- [**NanoClaw**](https://github.com/nanocoai/nanoclaw) (2026)
- [**OpenClaw: Open-Source AI Assistant**](https://openclaw.ai/) (2026)
- **OWL: Optimized Workforce Learning for General Multi-Agent Assistance in Real-World Task Automation** (2026)

### Harness design, comparison, and optimization

- **AFlow: Automating Agentic Workflow Generation** (2025)
- [**Code as Agent Harness**](https://arxiv.org/abs/2605.18747) (2026)
- **Freehand: The bitter lesson comes to agent harnesses** (2026)
- [**Harness-Bench: Measuring Harness Effects Across Models in Realistic Agent Workflows**](https://arxiv.org/abs/2605.27922) (2026)
- [**HarnessOpt-Bench: Evaluating LLMs at Harness Optimization**](https://arxiv.org/abs/2608.06301) (2026)
- [**HarnessTax: How Much Does the Harness Matter for Coding Agents?**](https://arxiv.org/abs/2612.05657) (2026)
- [**Natural-Language Agent Harnesses**](https://arxiv.org/abs/2603.25723) (2026)
- [**Pairing Matters: Performance, Failures, and Efficiency in Lightweight Coding Agents**](https://arxiv.org/abs/2610.32131) (2026)
- [**Stop Comparing LLM Agents Without Disclosing the Harness**](https://arxiv.org/abs/2605.23950) (2026)
- [**Towards Direct Evaluation of Harness Optimizers via Priority Ranking**](https://arxiv.org/abs/2605.22505) (2026)
- [**Verified Multi-Agent Orchestration: A Plan-Execute-Verify-Replan Framework for Complex Query Resolution**](https://arxiv.org/abs/2603.11445) (2026)

### Environments and agent benchmarks

- **OSWorld: Benchmarking Multimodal Agents for Open-Ended Tasks in Real Computer Environments** (2024)
- **SWE-bench: Can Language Models Resolve Real-World GitHub Issues?** (2024)
- **WebArena: A Realistic Web Environment for Building Autonomous Agents** (2024)
- [**OS-Harm: A Benchmark for Measuring Safety of Computer Use Agents**](https://proceedings.neurips.cc/paper_files/paper/2025/file/4009bff0cd87ba2203c8e3a2f082aaec-Paper-Datasets_and_Benchmarks_Track.pdf) (2025)
- [**AgentNoiseBench: Benchmarking Robustness of Tool-Using LLM Agents under Noisy Conditions**](https://arxiv.org/abs/2602.11348) (2026)
- [**Are “Solved Issues” in SWE-bench Really Solved Correctly?**](https://arxiv.org/abs/2503.15223) (2026)
- [**E-Bench: Benchmarking Multi-Step Tool-Use Agents in Real-World Product Scenarios**](https://arxiv.org/abs/2607.23722) (2026)
- [**StressWeb: A Diagnostic Benchmark for Web Agent Robustness under Realistic Interaction Variability**](https://arxiv.org/abs/2604.16385) (2026)
- [**TUA-Bench: A Benchmark for General-Purpose Terminal-Use Agents**](https://arxiv.org/abs/2606.28480) (2026)
- [**WildClawBench: A Benchmark for Real-World, Long-Horizon Agent Evaluation**](https://arxiv.org/abs/2605.10912) (2026)

### Evaluators and evaluation protocols

- **AI Agents That Matter** (2024)
- [**AgentRewardBench: Evaluating Automatic Evaluations of Web Agent Trajectories**](https://arxiv.org/abs/2504.08942) (2025)

### Related surveys

- **A Survey on Large Language Model Based Autonomous Agents** (2024)
- **A Survey on Trustworthy LLM Agents: Threats and Countermeasures** (2025)
- **Evaluation and Benchmarking of LLM Agents: A Survey** (2025)
- **The Rise and Potential of Large Language Model Based Agents: A Survey** (2025)
- **A Survey on the Optimization of Large Language Model-Based Agents** (2026)
- **Agent harness for large language model agents: A survey** (2026)
- **Benchmark, Agent, and Tool-Use Harnesses for Large Language Models: A Taxonomy of Evaluation Infrastructure** (2026)
- **Evaluating and regulating agentic AI: A study of benchmarks, metrics, and regulation** (2026)
- **Evaluating LLM-Based Agents for Multi-Turn Conversations: A Survey** (2026)
- **From Question Answering to Task Completion: A Survey on Agent System and Harness Design** (2026)
- **Generalizability of Large Language Model-Based Agents: A Comprehensive Survey** (2026)
- **Harness Engineering for LLM Agents: A Survey of Harness Component Taxonomy, Evaluation, and Model–Harness Coevolution** (2026)
- **Large language model agent evaluation and benchmarking: a systematic survey, meta-taxonomy, and critical research roadmap** (2026)
- [**Transparency in Agentic AI: A Survey of Interpretability, Explainability, and Governance**](https://doi.org/10.2139/ssrn.7030899) (2026)

### Review methodology

- **The measurement of observer agreement for categorical data** (1977)
- **Procedures for performing systematic reviews** (2004)
- **Synthesis without meta-analysis (SWiM) in systematic reviews: reporting guideline** (2020)
- **How-to conduct a systematic literature review: A quick guide for computer science research** (2022)
- **The effects of continuous integration on software development: a systematic literature review** (2022)
- **Chapter 12: Synthesizing and presenting findings using other methods** (2024)
- **A systematic literature review of software engineering research on Jupyter notebook** (2025)
- [**A partial update of PRISMA 2020 to address the use of generative artificial intelligence in systematic reviews: outline of a new process for updating reporting guidelines**](https://doi.org/10.1016/j.jclinepi.2026.112599) (2026)

## Citation

```bibtex
@article{radwan2026harness,
  title     = {When the Harness Meets the Agent: A Systematic Review of
               LLM Agent Benchmarks and Evaluation Protocols},
  author    = {Radwan, Ahmed Y. and Vasilakos, Athanasios V.
               and Emmanouilidis, Christos and Raza, Shaina},
  journal   = {SSRN},
  year      = {2026},
  month     = {September},
  doi       = {10.2139/ssrn.7761479},
  url       = {https://ssrn.com/abstract=7761479}
}
```

## License

Code under the [Apache 2.0 license](LICENSE.md). See also the [code of conduct](CODE_OF_CONDUCT.md) and [contributing guide](CONTRIBUTING.md).

## Acknowledgements

Resources used in preparing this research were provided, in part, by the Province of Ontario, the Government of Canada through CIFAR, and companies sponsoring the Vector Institute. This research was funded by the European Union’s Horizon Europe AIXPERT project (Grant Agreement No. 101214389).
