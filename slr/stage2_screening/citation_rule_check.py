"""Sensitivity check of the citation rule (A3), fully automated: a random sample of the records removed as
low-citation preprints goes through the same title/abstract screening, PDF retrieval (open copies only), text
extraction and full-text screening as the main run. Separate work folder; the main sheets are not touched.

  python3 -m slr sensitivity citation [--n 500]  -> slr_data/00_validation/sensitivity/ and sensitivity_citation_rule.md
"""
from __future__ import annotations

import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor

from ..core import DEDUPE, VALID, append_jsonl, config, log, read_csv, read_jsonl, rel, say, session, write_csv

WORK = VALID / "sensitivity"


def _ask(client, system, model, payload) -> tuple[list, str]:
    import anthropic
    for _ in range(3):
        try:
            msg = client.messages.create(model=model, max_tokens=16000, system=system,
                                         messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}])
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            time.sleep(5)
            err = f"API error: {e}"[:200]
            continue
        log("sensitivity_api_call", model=msg.model, stop=msg.stop_reason, input=msg.usage.input_tokens,
            output=msg.usage.output_tokens, cache_read=msg.usage.cache_read_input_tokens or 0)
        m = re.search(r"\[.*\]", "".join(getattr(b, "text", "") for b in msg.content), re.S)
        try:
            return (json.loads(m.group(0)) if m else []), msg.model
        except json.JSONDecodeError as e:
            err = f"bad JSON: {e}"
    return [], err


def citation(n: int = 500, workers: int = 6) -> None:
    import anthropic
    from . import title_abstract_screening as s5
    from . import full_text_screening as s6
    from .pdf_to_text import full_text, read_pdf, sections
    cfg = config()["screening"]
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "pdfs").mkdir(exist_ok=True)
    (WORK / "excerpt").mkdir(exist_ok=True)
    a3 = sorted((r for r in read_csv(DEDUPE / "auto_excluded.csv") if r["auto_code"] == "A3"), key=lambda r: r["rid"])
    sample = random.Random(config()["seed"]).sample(a3, min(n, len(a3)))
    write_csv(WORK / "sample.csv", sample, list(sample[0]))
    say(f"sample: {len(sample)} of {len(a3):,} A3 records (seed {config()['seed']})")
    client = anthropic.Anthropic()

    # 1. title/abstract, stage-5 prompt
    ta_file = WORK / "ta_decisions.jsonl"
    text5, h5 = s5.prompt()
    sys5 = [{"type": "text", "text": text5, "cache_control": {"type": "ephemeral"}}]
    done = {d["rid"]: d for d in read_jsonl(ta_file) if d.get("prompt_sha256") == h5} if ta_file.exists() else {}
    todo = [{k: r.get(k, "") for k in s5.SHOWN} for r in sample if r["rid"] not in done]
    batches = [todo[i:i + 25] for i in range(0, len(todo), 25)]

    def ta(b):
        ans, model = _ask(client, sys5, cfg["model"], b)
        ok = [d for d in ans if not s5.check(d)] if ans else []
        return [{**d, "model": model, "prompt_sha256": h5} for d in ok if d.get("rid") in {x["rid"] for x in b}]
    with ThreadPoolExecutor(workers) as pool:
        for recs in pool.map(ta, batches):
            append_jsonl(ta_file, recs)
    tad = {d["rid"]: d for d in read_jsonl(ta_file) if d.get("prompt_sha256") == h5}
    kept = [r for r in sample if r["rid"] in tad and s5.kept(tad[r["rid"]]["decision"])]
    say(f"title/abstract: {len(tad)} screened, {len(kept)} kept")

    # 2. open PDFs only, then text
    s = session()
    for r in kept:
        out = WORK / "pdfs" / f"{r['rid']}.pdf"
        if out.exists():
            continue
        r6 = {**r, "members": r.get("members", ""), "arxiv_id": r.get("arxiv_id", ""), "doi": r.get("doi", ""), "url": r.get("url", "")}
        for _, url in s6.pdf_candidates(r6):
            data = s6._fetch_pdf(s, url)
            if data:
                out.write_bytes(data)
                break
            time.sleep(1)
    lib = cfg["fulltext_text"]["library"]
    meta = {r["rid"]: r for r in sample}
    for r in kept:
        p, ex = WORK / "pdfs" / f"{r['rid']}.pdf", WORK / "excerpt" / f"{r['rid']}.txt"
        if p.exists() and not ex.exists():
            try:
                pages, _ = read_pdf(p, lib)
                ex.write_text(sections(full_text(pages), abstract=meta[r["rid"]].get("abstract", "")), encoding="utf-8")
            except Exception as e:                       # noqa: BLE001
                say(f"  unreadable {r['rid']}: {e}")
    got = [r for r in kept if (WORK / "excerpt" / f"{r['rid']}.txt").exists()]
    say(f"full text: {len(got)} of {len(kept)} retrieved (open copies only)")

    # 3. full text, stage-6 prompt
    ft_file = WORK / "ft_decisions.jsonl"
    text6, h6 = s6.prompt()
    sys6 = [{"type": "text", "text": text6, "cache_control": {"type": "ephemeral"}}]
    fdone = {d["rid"] for d in read_jsonl(ft_file) if d.get("prompt_sha256") == h6} if ft_file.exists() else set()
    todo6 = [{"rid": r["rid"], "title": r["title"], "year": r["year"], "venue": r["venue"],
              "text": (WORK / "excerpt" / f"{r['rid']}.txt").read_text(encoding="utf-8")} for r in got if r["rid"] not in fdone]
    b6 = [todo6[i:i + 4] for i in range(0, len(todo6), 4)]

    def ft(b):
        ans, model = _ask(client, sys6, cfg["model"], b)
        ans = [s6.normalize(d) for d in ans]
        good = [d for d in ans if not s6.check(d) and d.get("rid") in {x["rid"] for x in b}]
        if len(good) < len(b) and len(b) > 1:          # retry the rest one by one
            for x in b:
                if x["rid"] not in {d["rid"] for d in good}:
                    a1, _ = _ask(client, sys6, cfg["model"], [x])
                    good += [s6.normalize(d) for d in a1 if not s6.check(s6.normalize(d))]
        return [{**d, "screener_model": model, "prompt_sha256": h6} for d in good]
    with ThreadPoolExecutor(workers) as pool:
        for recs in pool.map(ft, b6):
            append_jsonl(ft_file, recs)
    fd = {d["rid"]: d for d in read_jsonl(ft_file) if d.get("prompt_sha256") == h6}
    cut = cfg["quality_cut"]
    inc = [r for r in got if r["rid"] in fd and fd[r["rid"]]["decision"] == "include"]
    cand = [r for r in inc if (s6.quality_score(fd[r["rid"]]) or 0) >= cut]

    # 4. report
    L = ["# Sensitivity: the citation rule (A3)", "",
         f"Random sample of {len(sample)} of the {len(a3):,} records removed as low-citation preprints (seed {config()['seed']}),",
         "run through the same title/abstract screening, open-PDF retrieval, text extraction and full-text screening",
         f"as the main review (prompts {h5[:12]} and {h6[:12]}). Paywalled PDFs were not fetched by hand.", "",
         "| step | n | share of sample | projected to all A3 records |", "|---|---|---|---|"]
    for lab, k in [("sampled", len(sample)), ("kept at title/abstract", len(kept)), ("full text retrieved", len(got)),
                   ("eligible at full text", len(inc)), (f"quality >= {cut} (would be candidates)", len(cand))]:
        L.append(f"| {lab} | {k} | {k / len(sample):.1%} | ~{round(len(a3) * k / len(sample)):,} |")
    L += ["", "For comparison, the main run: 14,632 screened -> 644 candidates (4.4%).", "",
          "## Would-be candidates", ""] + [
        f"- {r['title'][:110]} ({r['year']}; quality {s6.quality_score(fd[r['rid']]):.2f}; "
        f"R1/R2/R3 = {fd[r['rid']]['quality'].get('R1')}/{fd[r['rid']]['quality'].get('R2')}/{fd[r['rid']]['quality'].get('R3')})"
        for r in cand]
    (VALID / "sensitivity_citation_rule.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    log("sensitivity_citation", sampled=len(sample), kept=len(kept), retrieved=len(got), eligible=len(inc), candidates=len(cand))
    say("\n".join(L))
    say(f"-> {rel(VALID / 'sensitivity_citation_rule.md')}")
