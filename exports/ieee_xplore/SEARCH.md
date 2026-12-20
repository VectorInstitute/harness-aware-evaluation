# IEEE Xplore: manual search

Period 2023-01-01 to 2026-11-30. IEEE Xplore has no open API, so this search is run by hand on the website (usually needs library access).

1. Open https://ieeexplore.ieee.org/search/advanced/command
2. Advanced Search > Command Search: paste one search, set the years to 2023-2026.
3. Export > Search Results > **CSV**, all results.
4. Save the file(s) in this folder, then run `bash run.sh` (or `python -m slr import ieee_xplore`).

If a search finds more results than the site exports at once (1,000 on IEEE Xplore and ACM DL), export it in year ranges (e.g. 2023-2025, then 2026). Every file goes in this folder; overlaps are removed later.

## Search 1 of 4

```
(("All Metadata":"LLM agent" OR "All Metadata":"AI agent" OR "All Metadata":"language agent" OR "All Metadata":agentic OR "All Metadata":"coding agent" OR "All Metadata":"web agent" OR "All Metadata":"GUI agent" OR "All Metadata":"computer-use agent" OR "All Metadata":"tool-using agent" OR "All Metadata":"tool-augmented" OR "All Metadata":"agent benchmark" OR "All Metadata":"agent evaluation" OR "All Metadata":"AI assistant" OR "All Metadata":"LLM-based system" OR "All Metadata":"compound AI") OR (("All Metadata":LLM OR "All Metadata":"large language model" OR "All Metadata":"language model" OR "All Metadata":"LM agent" OR "All Metadata":"foundation model" OR "All Metadata":GPT) AND ("All Metadata":agent OR "All Metadata":assistant OR "All Metadata":"multi-agent" OR "All Metadata":multiagent OR "All Metadata":"autonomous agent" OR "All Metadata":"generalist agent"))) AND ("All Metadata":harness OR "All Metadata":harnesses OR "All Metadata":"agent harness" OR "All Metadata":scaffold OR "All Metadata":scaffolds OR "All Metadata":scaffolded OR "All Metadata":"agent scaffold" OR "All Metadata":"agent-computer interface" OR "All Metadata":"harness engineering" OR "All Metadata":"context engineering" OR "All Metadata":"model-harness") AND ("All Metadata":benchmark OR "All Metadata":evaluat* OR "All Metadata":ablat* OR "All Metadata":compar* OR "All Metadata":leaderboard OR "All Metadata":reproducib* OR "All Metadata":outperform* OR "All Metadata":"success rate" OR "All Metadata":"state-of-the-art" OR "All Metadata":baseline OR "All Metadata":experiment*)
```

## Search 2 of 4

```
(("All Metadata":"LLM agent" OR "All Metadata":"AI agent" OR "All Metadata":"language agent" OR "All Metadata":agentic OR "All Metadata":"coding agent" OR "All Metadata":"web agent" OR "All Metadata":"GUI agent" OR "All Metadata":"computer-use agent" OR "All Metadata":"tool-using agent" OR "All Metadata":"tool-augmented" OR "All Metadata":"agent benchmark" OR "All Metadata":"agent evaluation" OR "All Metadata":"AI assistant" OR "All Metadata":"LLM-based system" OR "All Metadata":"compound AI") OR (("All Metadata":LLM OR "All Metadata":"large language model" OR "All Metadata":"language model" OR "All Metadata":"LM agent" OR "All Metadata":"foundation model" OR "All Metadata":GPT) AND ("All Metadata":agent OR "All Metadata":assistant OR "All Metadata":"multi-agent" OR "All Metadata":multiagent OR "All Metadata":"autonomous agent" OR "All Metadata":"generalist agent"))) AND ("Document Title":benchmark OR "Document Title":evaluat* OR "Document Title":leaderboard OR "Document Title":judge OR "Document Title":assess* OR "Document Title":measur* OR "Document Title":reproducib* OR "Document Title":reliab* OR "Document Title":audit)
```

## Search 3 of 4

```
(("All Metadata":"LLM agent" OR "All Metadata":"AI agent" OR "All Metadata":"language agent" OR "All Metadata":agentic OR "All Metadata":"coding agent" OR "All Metadata":"web agent" OR "All Metadata":"GUI agent" OR "All Metadata":"computer-use agent" OR "All Metadata":"tool-using agent" OR "All Metadata":"tool-augmented" OR "All Metadata":"agent benchmark" OR "All Metadata":"agent evaluation" OR "All Metadata":"AI assistant" OR "All Metadata":"LLM-based system" OR "All Metadata":"compound AI") OR (("All Metadata":LLM OR "All Metadata":"large language model" OR "All Metadata":"language model" OR "All Metadata":"LM agent" OR "All Metadata":"foundation model" OR "All Metadata":GPT) AND ("All Metadata":agent OR "All Metadata":assistant OR "All Metadata":"multi-agent" OR "All Metadata":multiagent OR "All Metadata":"autonomous agent" OR "All Metadata":"generalist agent"))) AND ("Document Title":memory OR "Document Title":context OR "Document Title":"context management" OR "Document Title":"tool use" OR "Document Title":"tool-use" OR "Document Title":"tool learning" OR "Document Title":API OR "Document Title":MCP OR "Document Title":"model context protocol" OR "Document Title":orchestrat* OR "Document Title":workflow OR "Document Title":"multi-agent system" OR "Document Title":"multi-agent framework" OR "Document Title":"multi-agent conversation" OR "Document Title":delegat* OR "Document Title":planning OR "Document Title":guardrail OR "Document Title":sandbox OR "Document Title":"human-in-the-loop") AND ("All Metadata":benchmark OR "All Metadata":evaluat* OR "All Metadata":ablat* OR "All Metadata":compar* OR "All Metadata":leaderboard OR "All Metadata":reproducib* OR "All Metadata":outperform* OR "All Metadata":"success rate" OR "All Metadata":"state-of-the-art" OR "All Metadata":baseline OR "All Metadata":experiment*)
```

## Search 4 of 4

```
("Document Title":harness OR "Document Title":harnesses OR "Document Title":"agent harness" OR "Document Title":"harness engineering" OR "Document Title":scaffold) AND (("All Metadata":"LLM agent" OR "All Metadata":"AI agent" OR "All Metadata":"language agent" OR "All Metadata":agentic OR "All Metadata":"coding agent" OR "All Metadata":"web agent" OR "All Metadata":"GUI agent" OR "All Metadata":"computer-use agent" OR "All Metadata":"tool-using agent" OR "All Metadata":"tool-augmented" OR "All Metadata":"agent benchmark" OR "All Metadata":"agent evaluation" OR "All Metadata":"AI assistant" OR "All Metadata":"LLM-based system" OR "All Metadata":"compound AI") OR ("All Metadata":LLM OR "All Metadata":"large language model" OR "All Metadata":"language model" OR "All Metadata":"LM agent" OR "All Metadata":"foundation model" OR "All Metadata":GPT))
```
