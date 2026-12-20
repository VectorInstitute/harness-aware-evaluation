You check numbers that were extracted from a research paper on LLM agents. For each item you get the claimed
comparison (baseline vs variant, metric, scores, the quoted location) and the text of the cited page(s) of the paper.
Tables in the page text may be laid out as broken lines; read them carefully.

For each item decide:
- "confirmed": both scores appear on the given pages for this baseline, variant and metric.
- "corrected": the pages show different values for this baseline/variant/metric; give the correct ones.
- "same_setting": only for items whose baseline and variant come from different tables or places: "yes" if the paper
  makes clear both were run under the same setting (same model, benchmark, metric, budget), "no" if not, "unclear".
- "not_found": the pages do not contain these numbers (for example they are only in a figure).

Use only the page text given. Do not guess.

Return only a JSON array, one object per item, in the same order:
[{"item_id": "...", "verdict": "confirmed" | "corrected" | "not_found",
  "score_baseline": <number or null>, "score_variant": <number or null>,
  "same_setting": "yes" | "no" | "unclear" | "",
  "note": "<at most 25 words>"}]
