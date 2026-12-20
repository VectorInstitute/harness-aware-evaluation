# Scopus: manual search

Period 2023-01-01 to 2026-11-30. Scopus has no open API, so this search is run by hand on the website (usually needs library access).

1. Open https://www.scopus.com/search/form.uri?display=advanced
2. Advanced document search: paste the query as is (the years are inside it).
3. Export all results as **RIS**, with *Citation information*, *Bibliographical information* and *Abstract & keywords* ticked.
4. Save the file(s) in this folder, then run `bash run.sh` (or `python -m slr import scopus`).

If a search finds more results than the site exports at once (1,000 on IEEE Xplore and ACM DL), export it in year ranges (e.g. 2023-2025, then 2026). Every file goes in this folder; overlaps are removed later.

## Query

```
(((TITLE-ABS-KEY("LLM agent*" OR "AI agent*" OR "language agent*" OR agentic OR "coding agent*" OR "web agent*" OR "GUI agent*" OR "computer-use agent*" OR "tool-using agent*" OR "tool-augmented" OR "agent benchmark*" OR "agent evaluation*" OR "AI assistant*" OR "LLM-based system*" OR "compound AI") OR (TITLE-ABS-KEY(LLM* OR "large language model*" OR "language model*" OR "LM agent*" OR "foundation model*" OR GPT*) AND TITLE-ABS-KEY(agent* OR assistant* OR "multi-agent" OR multiagent OR "autonomous agent*" OR "generalist agent*"))) AND ((TITLE-ABS-KEY(harness OR harnesses OR "agent harness*" OR scaffold OR scaffolds OR scaffolded OR "agent scaffold*" OR "agent-computer interface*" OR "harness engineering" OR "context engineering" OR "model-harness") AND TITLE-ABS-KEY(benchmark* OR evaluat* OR ablat* OR compar* OR leaderboard* OR reproducib* OR outperform* OR "success rate*" OR "state-of-the-art" OR baseline* OR experiment*)) OR TITLE(benchmark* OR evaluat* OR leaderboard* OR judge* OR assess* OR measur* OR reproducib* OR reliab* OR audit*) OR (TITLE(memory OR context OR "context management" OR "tool use" OR "tool-use" OR "tool learning" OR API* OR MCP OR "model context protocol" OR orchestrat* OR workflow* OR "multi-agent system*" OR "multi-agent framework*" OR "multi-agent conversation" OR delegat* OR planning OR guardrail* OR sandbox* OR "human-in-the-loop") AND TITLE-ABS-KEY(benchmark* OR evaluat* OR ablat* OR compar* OR leaderboard* OR reproducib* OR outperform* OR "success rate*" OR "state-of-the-art" OR baseline* OR experiment*)))) OR (TITLE(harness OR harnesses OR "agent harness*" OR "harness engineering" OR scaffold*) AND (TITLE-ABS-KEY("LLM agent*" OR "AI agent*" OR "language agent*" OR agentic OR "coding agent*" OR "web agent*" OR "GUI agent*" OR "computer-use agent*" OR "tool-using agent*" OR "tool-augmented" OR "agent benchmark*" OR "agent evaluation*" OR "AI assistant*" OR "LLM-based system*" OR "compound AI") OR TITLE-ABS-KEY(LLM* OR "large language model*" OR "language model*" OR "LM agent*" OR "foundation model*" OR GPT*)))) AND PUBYEAR > 2022 AND PUBYEAR < 2027
```
