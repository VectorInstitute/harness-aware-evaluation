"""LLM-assisted title/abstract screening, human verification, validation against humans, final decisions.

Decision record (slr_data/05_title_abstract_screening/decisions.jsonl, one line per record, later lines win):
  {rid, decision: include|exclude|maybe, criterion, reason, model, prompt_sha256, batch, mode: api|chat, ts}
"""
from __future__ import annotations

import json
import math
import random
import re
from collections import Counter

from ..core import (FULLTEXT, ref_includes, PROMPTS, SCREEN, Stop, VALID, agreement, append_jsonl, bootstrap_ci, config,
                   fmt_ci, log, now, read_csv, read_jsonl, rel, say, sha256, wilson, write_csv, write_json)
from ..stage1_search.deduplication import MERGED
from ..stage1_search.search_recall import Index

HUMAN = SCREEN / "human"
DECISIONS = SCREEN / "decisions.jsonl"
SHOWN = ["rid", "title", "abstract", "year", "venue", "url"]


def prompt() -> tuple[str, str]:
    """The screening prompt (self-contained: criteria, rules, output format) and its SHA-256."""
    text = (PROMPTS / "screen.md").read_text(encoding="utf-8")
    return text, sha256(text, is_text=True)


def check(d: dict) -> str:
    """'' if the decision is well-formed, else the problem."""
    if d.get("decision") not in ("include", "exclude", "maybe"):
        return f"decision must be include|exclude|maybe, got {d.get('decision')!r}"
    if d["decision"] == "exclude" and len(re.findall(r"\bE[1-8]\b", d.get("criterion", ""))) != 1:
        return f"an exclusion needs exactly one code E1-E8, got {d.get('criterion')!r}"
    return "" if d.get("rid") and d.get("reason") else "rid and reason are required"


def decisions() -> dict[str, dict]:
    return {d["rid"]: d for d in read_jsonl(DECISIONS)}


def kept(decision: str) -> bool:
    return decision in ("include", "maybe")          # maybe goes to full text


def kept_for_ref(d: dict) -> bool:
    """Sensitivity test only: a ref paper excluded with E7 counts as kept, because E7 records are kept in
    surveys.csv for comparison and snowballing."""
    return kept(d["decision"]) or bool(re.search(r"\bE7\b", d.get("criterion", "")))


# ------------------------------------------------------------------ batches
def prepare(subset: str) -> None:
    """Write slr_data/05_title_abstract_screening/batches/<subset>/batch_NNNN.jsonl. 'calibration' = human ref includes plus an equal
    number of random records; 'sample' = sample_n random records (pilot for human review); 'all' = every record
    without a decision. Order is shuffled with the seed."""
    cfg, rng = config()["screening"], random.Random(config()["seed"])
    recs, done = read_csv(MERGED), decisions()
    if subset == "calibration":
        ref = ref_includes()
        if not ref:
            raise Stop("'calibration' needs a reference set (decisions/reference_set.csv); use 'sample' instead.")
        if len(ref) < cfg["min_ref_includes"]:
            say(f"WARNING only {len(ref)} ref includes; the protocol needs >= {cfg['min_ref_includes']}.")
        ix = Index(recs)
        pos = {ix.find(g) for g in ref} - {""}
        others = [r for r in recs if r["rid"] not in pos]
        chosen = [r for r in recs if r["rid"] in pos] + rng.sample(others, min(len(pos), len(others)))
    elif subset == "sample":
        chosen = random.Random(config()["seed"] + 2).sample([r for r in recs if r["rid"] not in done],
                                                            cfg["sample_n"])
    else:
        chosen = list(recs)
    chosen = [r for r in chosen if r["rid"] not in done]
    rng.shuffle(chosen)
    text, digest = prompt()
    out = SCREEN / "batches" / f"{subset}-{len(list((SCREEN / 'batches').glob(subset + '-*'))) + 1:02d}"
    out.mkdir(parents=True)
    (SCREEN / "prompt.md").write_text(text, encoding="utf-8")
    bs = cfg["batch_size"]
    for n, i in enumerate(range(0, len(chosen), bs), 1):
        append_jsonl(out / f"batch_{n:04d}.jsonl",
                     [{k: r[k] for k in ("rid", "title", "abstract", "year", "venue", "keywords")} for r in chosen[i:i + bs]])
    log("screen_prepare", subset=subset, n=len(chosen), batches=rel(out), prompt_sha256=digest)
    say(f"{len(chosen)} records in {math.ceil(len(chosen) / bs)} batches -> {rel(out)}\n"
        f"prompt: {rel(SCREEN / 'prompt.md')} (sha256 {digest[:12]})")


def latest_batches(subset: str):
    dirs = sorted((SCREEN / "batches").glob(subset + "-*"))
    if not dirs:
        raise Stop(f"no batches for {subset}; run `screen prepare {subset}` first.")
    return dirs[-1]


def record_batch(batch_file, answer: list[dict], model: str, mode: str) -> str:
    """Validate the screener's answer for one batch and append it. Returns '' or the problem (nothing is written)."""
    batch = read_jsonl(batch_file)
    want = sorted(r["rid"] for r in batch)
    if sorted(d.get("rid", "") for d in answer) != want:
        return "the answer must contain exactly the batch's rids"
    bad = [f"{d['rid']}: {check(d)}" for d in answer if check(d)]
    if bad:
        return "; ".join(bad[:3])
    _, digest = prompt()
    append_jsonl(DECISIONS, [{"rid": d["rid"], "decision": d["decision"], "criterion": d.get("criterion", ""),
                              "reason": d["reason"], "model": model, "prompt_sha256": digest,
                              "batch": f"{batch_file.parent.name}/{batch_file.name}", "mode": mode, "ts": now()}
                             for d in answer])
    return ""


def run_api(subset: str, max_batches: int = 0) -> None:
    """Screen batches through the Anthropic API (ANTHROPIC_API_KEY in the environment)."""
    import anthropic
    cfg = config()["screening"]
    text, _ = prompt()
    # The system prompt is identical for every batch, so it is cached (verified via cache_read_input_tokens).
    system = [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]
    client, done, n = anthropic.Anthropic(), decisions(), 0
    for bf in sorted(latest_batches(subset).glob("batch_*.jsonl")):
        batch = [r for r in read_jsonl(bf) if r["rid"] not in done]
        if not batch:
            continue
        problem = "no attempt"
        for _ in range(3):
            try:
                msg = client.messages.create(model=cfg["model"], max_tokens=16000, system=system,
                                             messages=[{"role": "user", "content": json.dumps(batch, ensure_ascii=False)}])
            except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
                problem = f"API error: {getattr(e, 'status_code', '')} {e}"[:300]
                continue
            u = msg.usage
            log("screen_api_call", batch=f"{bf.parent.name}/{bf.name}", model=msg.model, stop=msg.stop_reason,
                input=u.input_tokens, output=u.output_tokens, cache_read=u.cache_read_input_tokens or 0,
                cache_write=u.cache_creation_input_tokens or 0)
            out = "".join(getattr(b, "text", "") for b in msg.content)
            m = re.search(r"\[.*\]", out, re.S)
            try:
                problem = record_batch(bf, json.loads(m.group(0)) if m else [], msg.model, "api")
            except json.JSONDecodeError as e:
                problem = f"bad JSON: {e}"
            if not problem:
                break
        say(f"  {bf.name}: {'ok' if not problem else 'FAILED ' + problem}")
        n += 1
        if max_batches and n >= max_batches:
            break


def record_chat(batch_file: str, answer_file: str, model: str) -> None:
    """Record decisions an LLM produced in chat (answer_file = JSON array for that batch)."""
    from pathlib import Path
    problem = record_batch(Path(batch_file), json.loads(Path(answer_file).read_text(encoding="utf-8")), model, "chat")
    if problem:
        raise Stop(problem)
    say(f"recorded {batch_file}")


# ------------------------------------------------------------------ human sheets
def _no_overwrite(path):
    if any(any(v for k, v in r.items() if k.startswith(("human", "reviewer"))) for r in read_csv(path)):
        raise Stop(f"{rel(path)} already has human entries.")


def human_sheets() -> None:
    """check_includes.csv (every include/maybe, LLM decision shown), check_excludes.csv (15% of excludes, shown),
    blind_sample.csv (200 random records, LLM decision hidden, two labellers). Fill human_* columns, keep file names."""
    cfg, rng = config()["screening"], random.Random(config()["seed"] + 1)
    dec, recs = decisions(), read_csv(MERGED)
    if missing := [r["rid"] for r in recs if r["rid"] not in dec]:
        raise Stop(f"{len(missing)} records have no decision yet.")
    rows = [{**r, **{f"llm_{k}": dec[r["rid"]][k] for k in ("decision", "criterion", "reason")}} for r in recs]
    inc = [r for r in rows if kept(r["llm_decision"])]
    exc = [r for r in rows if not kept(r["llm_decision"])]
    sheets = {
        "check_includes.csv": (inc, SHOWN + ["llm_decision", "llm_criterion", "llm_reason",
                                             "human_decision", "human_code", "reviewer", "note"]),
        "check_excludes.csv": (rng.sample(exc, round(len(exc) * cfg["check_exclude_fraction"])),
                               SHOWN + ["llm_decision", "llm_criterion", "llm_reason",
                                        "human_decision", "human_code", "reviewer", "note"]),
        "blind_sample.csv": (rng.sample(rows, min(cfg["blind_sample_n"], len(rows))),
                             SHOWN + ["human1_decision", "human1_code", "human1_reviewer", "human2_decision",
                                      "human2_code", "human2_reviewer", "human_consensus", "note"]),
    }
    for name, (data, cols) in sheets.items():
        _no_overwrite(HUMAN / name)
        write_csv(HUMAN / name, sorted(data, key=lambda r: r["rid"]), cols)
    log("human_sheets", **{k: len(v[0]) for k, v in sheets.items()})
    say(", ".join(f"{k}: {len(v[0])}" for k, v in sheets.items()) + "\nHuman values: include | exclude.")


def _label(v):
    v = (v or "").strip().lower()
    return None if v not in ("include", "exclude") else v == "include"


# ------------------------------------------------------------------ validation
def validate(stage: str) -> dict:
    """Test 2 (sensitivity on human-labelled ref includes; gate = Wilson lower bound) and, at stage 'final',
    Test 3 (blind sample: sensitivity, specificity, precision, NPV, kappa, AC1) plus the exclude/include checks."""
    cfg, dec, recs = config()["screening"], decisions(), read_csv(MERGED)
    ref = ref_includes()
    not_eligible = cfg.get("gate_not_eligible") or {}          # author-selected, outside the screening criteria
    ix = Index(recs)
    pairs = [(g, ix.find(g)) for g in ref if g["bib_key"] not in not_eligible]
    screened = [(g, rid) for g, rid in pairs if rid in dec]
    k = sum(kept_for_ref(dec[rid]) for _, rid in screened)
    k_e7 = sum(not kept(dec[rid]["decision"]) and kept_for_ref(dec[rid]) for _, rid in screened)
    sens = wilson(k, len(screened))
    gate = None if not ref else not math.isnan(sens[1]) and sens[1] >= cfg["sensitivity_lower_bound"]
    res = {"stage": stage, "ref": {"includes": len(ref), "in_records": sum(bool(r) for _, r in pairs),
                                    "screened": len(screened), "kept": k, "kept_as_e7": k_e7, "not_eligible": list(not_eligible), "sensitivity": sens,
                                    "gate": gate}}
    L = [f"# Screening validation ({stage})", "", "## Test 2: sensitivity on ref includes", "",
         f"{k}/{len(screened)} kept = {fmt_ci(sens)}. Gate (lower bound >= {cfg['sensitivity_lower_bound']}): "
         f"**{'skipped (no reference set)' if gate is None else 'PASS' if gate else 'FAIL'}**",
         f"(kept includes {k_e7} surveys excluded with E7: they stay in surveys.csv)",
         f"(left out: {len(not_eligible)} ref papers judged not eligible, added as author-selected: "
         f"{', '.join(f'{k} [{v}]' for k, v in not_eligible.items()) or 'none'})", ""]
    L += [f"- missed {rid}: {g['title'][:90]} | {dec[rid]['criterion']}: {dec[rid]['reason']}"
          for g, rid in screened if not kept_for_ref(dec[rid])]
    if stage == "final" and (HUMAN / "blind_sample.csv").exists():      # optional human blind sample
        blind = read_csv(HUMAN / "blind_sample.csv")
        hp = [(_label(r["human_consensus"] or r["human1_decision"]), kept(dec[r["rid"]]["decision"]))
              for r in blind if r["rid"] in dec and _label(r["human_consensus"] or r["human1_decision"]) is not None]
        hh = [(_label(r["human1_decision"]), _label(r["human2_decision"])) for r in blind
              if _label(r["human1_decision"]) is not None and _label(r["human2_decision"]) is not None]
        c = Counter(hp)
        tp, fn, fp, tn = c[(True, True)], c[(True, False)], c[(False, True)], c[(False, False)]
        ag = agreement(hp)
        res["blind"] = {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "sensitivity": wilson(tp, tp + fn),
                        "specificity": wilson(tn, tn + fp), "precision": wilson(tp, tp + fp), "npv": wilson(tn, tn + fn),
                        **ag, "kappa_ci": bootstrap_ci(hp, "kappa", seed=config()["seed"])}
        res["inter_human"] = agreement(hh)
        b = res["blind"]
        L += ["", f"## Test 3: blind sample (n = {len(hp)}; TP {tp}, FN {fn}, FP {fp}, TN {tn})", "",
              f"- sensitivity {fmt_ci(b['sensitivity'])}", f"- specificity {fmt_ci(b['specificity'])}",
              f"- precision {fmt_ci(b['precision'])}", f"- NPV {fmt_ci(b['npv'])}",
              f"- raw {ag.get('raw', math.nan):.3f}, kappa {ag.get('kappa', math.nan):.3f} "
              f"[{b['kappa_ci'][0]:.3f}, {b['kappa_ci'][1]:.3f}], AC1 {ag.get('ac1', math.nan):.3f}, "
              f"PABAK {ag.get('pabak', math.nan):.3f}"]
        if hh:
            L.append(f"- inter-human (n = {len(hh)}): raw {res['inter_human']['raw']:.3f}, "
                     f"kappa {res['inter_human']['kappa']:.3f}")
        for name in ("check_excludes.csv", "check_includes.csv"):
            labels = [_label(r["human_decision"]) for r in read_csv(HUMAN / name)]
            labels = [x for x in labels if x is not None]
            res[name] = wilson(sum(labels), len(labels))
            what = "human-relevant among LLM excludes" if "excl" in name else "human-confirmed LLM includes"
            L.append(f"- {what}: {sum(labels)}/{len(labels)} = {fmt_ci(res[name])}")
    write_json(VALID / f"screening_{stage}.json", res)
    (VALID / f"screening_{stage}.md").write_text("\n".join(L), encoding="utf-8")
    log("screen_validate", stage=stage, gate=gate, sensitivity=list(sens))
    say("\n".join(L))
    return res


SURVEY_FIELDS = ["rid", "title", "authors", "year", "venue", "arxiv_id", "doi", "url", "stage", "reason",
                 "scope_notes", "overlap_with_us"]


def surveys() -> None:
    """slr_data/05_title_abstract_screening/surveys.csv: every survey/review excluded with E7 (title/abstract or full text). Kept to
    compare our review against (related work) and as starting points for backward citation searching.
    The two last columns are for your notes and are preserved across re-runs."""
    old = {r["rid"]: r for r in read_csv(SCREEN / "surveys.csv")}
    rows = {r["rid"]: {**r, "stage": "title/abstract", "reason": r.get("llm_reason", "")}
            for r in read_csv(SCREEN / "ta_final.csv") if "E7" in r["ta_code"]}
    rows.update({r["rid"]: {**r, "stage": "full text", "reason": r.get("notes", "")}
                 for r in read_csv(FULLTEXT / "fulltext.csv") if r.get("decision") == "exclude" and r.get("code") == "E7"})
    for rid, r in rows.items():
        for k in ("scope_notes", "overlap_with_us"):
            r[k] = old.get(rid, {}).get(k, "")
    write_csv(SCREEN / "surveys.csv", sorted(rows.values(), key=lambda r: r["rid"]), SURVEY_FIELDS)
    say(f"{len(rows)} surveys/reviews -> {rel(SCREEN / 'surveys.csv')}")


def finalize() -> None:
    """Final title/abstract decision: human where a human checked (blind > includes > excludes), else the LLM screener."""
    dec, recs = decisions(), read_csv(MERGED)
    human = {}
    for name in ("check_excludes.csv", "check_includes.csv", "blind_sample.csv"):
        for r in read_csv(HUMAN / name):
            v = r.get("human_decision") or r.get("human_consensus") or r.get("human1_decision")
            if _label(v) is not None:
                human[r["rid"]] = (v.strip().lower(), r.get("human_code") or r.get("human1_code", ""), name)
    out, flips = [], Counter()
    for r in recs:
        if r["rid"] not in dec:
            raise Stop("some records have no decision.")
        c = "include" if kept(dec[r["rid"]]["decision"]) else "exclude"
        final, code, by = human.get(r["rid"], (c, dec[r["rid"]]["criterion"] if c == "exclude" else "", "llm"))
        if final != c:
            flips[f"{c}->{final}"] += 1
        out.append({**r, "llm_decision": dec[r["rid"]]["decision"],
                    "llm_reason": dec[r["rid"]]["reason"], "ta_decision": final, "ta_code": code, "ta_by": by})
    write_csv(SCREEN / "ta_final.csv", out)
    surveys()
    log("screen_finalize", counts=dict(Counter(r["ta_decision"] for r in out)), human_overturned=dict(flips))
    say(f"{dict(Counter(r['ta_decision'] for r in out))}; overturned by humans: {dict(flips)}")
