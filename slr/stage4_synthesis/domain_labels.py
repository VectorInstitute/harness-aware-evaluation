"""Synthesis input: one row per included study with its application domain (one label per study, claude-haiku-5-5 from
the title and the benchmarks the study reports results on, as extracted from the full text; fixed prompt, cached), study type, models and the harness parts it varies or describes.
Used by Figs. A and B. Run: python3 -m slr domains

Inputs : decisions/fulltext_review/final_decisions.csv (final = include),
         the stage-6 decisions (mechanisms varied/described, study type, models), the title/abstract records.
Outputs: slr_data/08_synthesis/rq1_studies.csv (one row per study), slr_data/08_synthesis/rq1_map.csv (counts).
"""
import collections
import json
import csv
import re

from ..core import SYNTH, DECISIONS, EXTRACT, SCREEN, read_csv, write_csv
from ..stage2_screening.full_text_screening import final_decisions, prompt
SYN = SYNTH

from .topic import DOMAIN_LIST, DOMAIN_PROMPT, DOMAINS, GROUPS, OTHER_DOMAIN   # from protocol/topic.yaml


def llm_domains(items: list[dict]) -> dict[str, str]:
    """rid -> (domain, benchmark_domains) from claude-haiku-5-5 (title + benchmarks from the extraction), cached in
    slr_data/08_synthesis/rq1_domains.jsonl (keyed by prompt hash)."""
    import json
    import anthropic
    from ..core import append_jsonl, config, read_jsonl, sha256
    cache_f = SYN / "rq1_domains.jsonl"
    h = sha256(DOMAIN_PROMPT, is_text=True)
    have = {d["rid"]: d for d in read_jsonl(cache_f) if d.get("prompt_sha256") == h} if cache_f.exists() else {}
    todo = [x for x in items if x["rid"] not in have]
    client = anthropic.Anthropic()
    for i in range(0, len(todo), 20):
        batch = todo[i:i + 20]
        msg = client.messages.create(model=config()["screening"]["model"], max_tokens=12000, system=DOMAIN_PROMPT,
                                     messages=[{"role": "user", "content": json.dumps(batch, ensure_ascii=False)}])
        out = re.search(r"\[.*\]", "".join(getattr(b, "text", "") for b in msg.content), re.S)
        ans = [a for a in (json.loads(out.group(0)) if out else []) if a.get("domain") in DOMAIN_LIST]
        append_jsonl(cache_f, [{**a, "model": msg.model, "prompt_sha256": h} for a in ans])
        have.update({a["rid"]: {**a, "model": msg.model} for a in ans})
    return have


RELEASE = re.compile(r"(our |the )?(code|data|dataset|implementation)s?( and \w+)? (is|are|will be) (publicly )?(available|released)[^.]*|github\.com\S*", re.I)


def domain(title: str, abstract: str) -> str:
    """Domain from the title; the abstract only when the title names none (release statements removed)."""
    for text in (title, RELEASE.sub(" ", abstract)):
        d = next((d for d, rx in DOMAINS if re.search(rx, text, re.I)), None)
        if d:
            return d
    return OTHER_DOMAIN


def main() -> None:
    final = {r["rid"] for r in csv.DictReader(open(DECISIONS / "fulltext_review" / "final_decisions.csv")) if r["final"] == "include"}
    dec = final_decisions(prompt()[1])
    meta = {r["rid"]: r for r in read_csv(SCREEN / "ta_final.csv")}
    bench = {r["rid"]: r["benchmarks"] for r in read_csv(EXTRACT / "full" / "studies.csv")}
    doms = llm_domains([{"rid": rid, "title": meta.get(rid, {}).get("title", ""), "benchmarks": bench.get(rid, "")}
                        for rid in sorted(final)])
    # harness parts from the subtopic coding (with the reviewer's corrections), as in Table A and Fig. E
    from ..stage3_extraction.mechanism_coding import codebook
    from .summary_tables import subtopic_rows
    part_of = {c["code"]: p for p, cs in codebook()[0].items() for c in cs}
    tested, used = collections.defaultdict(set), collections.defaultdict(set)
    for a in subtopic_rows():
        if a["code"] in part_of:
            (tested if a["role"] == "varied" else used)[a["rid"]].add(part_of[a["code"]])
    # reviewer's corrections (decisions/domain_check.csv, column correct_domain) override the model's label
    chk = DECISIONS / "domain_check.csv"
    fix = {r["rid"]: r["correct_domain"].strip() for r in read_csv(chk) if r.get("correct_domain", "").strip() in DOMAIN_LIST} if chk.exists() else {}
    for rid, dom in fix.items():
        if rid in doms:
            doms[rid] = {**doms[rid], "domain": dom}
    rows = []
    for rid in sorted(final):
        d, m = dec.get(rid, {}), meta.get(rid, {})
        varied = [g for g, _ in GROUPS if g in tested[rid]]
        described = [g for g, _ in GROUPS if g in used[rid] and g not in tested[rid]]
        types = sorted(set(re.sub(r"[^a-d]", "", str(d.get("i2", "")))))
        rows.append({"rid": rid, "title": m.get("title", ""), "year": m.get("year", ""), "domain": doms[rid]["domain"] if rid in doms else domain(m.get("title", ""), m.get("abstract", "")),
                     "benchmarks": bench.get(rid, ""), "benchmark_domains": json.dumps(doms.get(rid, {}).get("benchmark_domains", {}), ensure_ascii=False),
                     "study_type": ";".join({"a": "benchmark", "b": "protocol study", "c": "controlled comparison",
                                              "d": "harness component"}[t] for t in types),
                     "models": d.get("model", ""), "varied": ";".join(varied), "described": ";".join(described)})
    unmatched = [rid for rid in final if rid not in doms]
    if unmatched:
        print(f"WARNING: {len(unmatched)} studies without a model domain (keyword rule used): {', '.join(sorted(unmatched))}")
    SYN.mkdir(parents=True, exist_ok=True)
    write_csv(SYN / "rq1_studies.csv", rows, list(rows[0]))

    gnames = [g for g, _ in GROUPS]
    dnames = [d for d in DOMAIN_LIST if any(r["domain"] == d for r in rows)]
    cell = collections.Counter((r["domain"], g) for r in rows for g in r["varied"].split(";") if g)
    write_csv(SYN / "rq1_map.csv", [{"domain": dn, **{g: cell[(dn, g)] for g in gnames},
                                     "studies": sum(r["domain"] == dn for r in rows)} for dn in dnames],
              ["domain", *gnames, "studies"])
    print(f"{len(rows)} studies -> {SYN / 'rq1_studies.csv'}, rq1_map.csv")
    for g in gnames:
        print(f"  {g:26} varied in {sum(g in r['varied'].split(';') for r in rows):3}")
