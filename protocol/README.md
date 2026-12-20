# Protocol

The review's design. Every command reads it; nothing topic-specific is hard-coded elsewhere. **For a new topic,
start here.**

| File | Holds |
|---|---|
| `topic.yaml` | **research questions and the analyses that answer each**, harness components and colours, categories, domains, which metrics count as success |
| `protocol.yaml` | period, sources, query blocks, automatic exclusions A1–A3, screening thresholds, quality cut, AI models, seed |
| `prompts/screen.md` | eligibility criteria (I1–I3, E1–E8) and the title/abstract screening prompt |
| `prompts/fulltext.md` | full-text eligibility and the quality items |
| `prompts/extract.md`, `prompts/verify_extraction.md` | what to extract from each study, and how drafts are checked |
| `prompts/domains.md` | the domain-labelling prompt (`{domains}` is filled from `topic.yaml`) |
| `prompts/categorise.md`, `mechanism_categories.csv` | the codebook: 35 categories in 8 harness components |
| `mechanisms.csv`, `quality_rubric.md` | screening mechanism codes, how the quality score is used |
| `grey_log.csv` | grey literature found by hand (empty: not used in this review) |

Prompts are hashed; the hash is stored with every AI decision, so a changed prompt never mixes with old decisions.
