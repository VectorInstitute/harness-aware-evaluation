"""Extraction: group the extracted mechanism names into shared categories within each harness part.

  python -m slr categories calibrate [--n 300]   both models on a stratified sample -> calibration_report.md
  python -m slr categories all                   both models on every mechanism     -> assigned.csv
  python -m slr categories missing               only mechanisms without a current label (keeps all others)
  python -m slr categories review                checking website (categories/review/index.html)

Codebook: protocol/mechanism_categories.csv once approved, else slr_data/07_data_extraction/full/categories/categories_draft.csv.
Each request holds the mechanisms of ONE part and only that part's categories (plus OTHER). Two models (Sonnet, Haiku)
label independently; they agree -> that category; they disagree / OTHER / low confidence -> flagged for the human check.
Answers are cached per model and codebook version, so re-running only sends what is missing.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from ..core import CONFIG, EXTRACT, PROMPTS, config, log, read_csv, rel, say, write_csv

CAT = EXTRACT / "full" / "categories"
MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5"]
PART_FIX = {"Retrieval": "Context & memory", "Tools & interfaces": "Tool interfaces"}
CHUNK = 40


def codebook_path():
    f = CONFIG / "mechanism_categories.csv"
    return f if f.exists() else CAT / "categories_draft.csv"


def codebook() -> tuple[dict[str, list[dict]], str]:
    f = codebook_path(); rows = read_csv(f)
    by = defaultdict(list)
    for r in rows:
        by[r["part"]].append(r)
    return by, hashlib.sha256(f.read_bytes()).hexdigest()[:12]


def mechanisms() -> list[dict]:
    out = []
    for m in read_csv(EXTRACT / "full" / "mechanisms.csv"):
        if m["mechanism"] in ("", "----"):
            continue
        part = PART_FIX.get(m["harness_part"], m["harness_part"])
        out.append({"id": m["item_id"], "rid": m["rid"], "part": part, "name": m["mechanism"], "role": m["role"],
                    "page": m["page"], "quote": m["quote"]})
    return out


def sample(n: int) -> list[dict]:
    rng = random.Random(config()["seed"]); by = defaultdict(list)
    for m in mechanisms():
        by[m["part"]].append(m)
    total = sum(len(v) for v in by.values()); out = []
    for p, v in by.items():
        k = min(len(v), max(25, round(n * len(v) / total)))
        out += rng.sample(v, k)
    return out


def book_text(book: dict[str, list[dict]]) -> str:
    lines = ["Categories:"]
    for part, cats in book.items():
        lines.append(f"\n{part}:")
        for c in cats:
            lines.append(f"- {c['code']} {c['category']}: {c['definition']}" + (f" Decide: {c['decide_vs_neighbours']}" if c["decide_vs_neighbours"] else ""))
    lines += ["\n- NH: not a harness mechanism (training, data or modality, task design, scoring rules, hardware).",
              "- OTHER: a harness mechanism that fits no category."]
    return "\n".join(lines)


def label(items: list[dict], model: str, cache_f) -> dict[str, dict]:
    """Label items with one model; cached in cache_f (jsonl)."""
    import anthropic
    book, sha = codebook()
    done = {}
    if cache_f.exists():
        for line in cache_f.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            if d.get("codebook") == sha:
                done[d["id"]] = d
    todo = [m for m in items if m["id"] not in done]
    system = [{"type": "text", "text": (PROMPTS / "categorise.md").read_text(encoding="utf-8") + "\n\n" + book_text(book),
               "cache_control": {"type": "ephemeral"}}]
    client = anthropic.Anthropic()
    chunks = []
    for part in sorted({m["part"] for m in todo}):
        ms = [m for m in todo if m["part"] == part]
        chunks += [(part, ms[i:i + CHUNK]) for i in range(0, len(ms), CHUNK)]

    def call(job):
        part, ms = job
        payload = "Mechanisms (suggested part: " + part + "):\n" + json.dumps(
            [{"id": m["id"], "name": m["name"], "sentence": m["quote"][:400], "suggested_part": part} for m in ms], ensure_ascii=False)
        for _ in range(3):
            try:
                msg = client.messages.create(model=model, max_tokens=8000, system=system, messages=[{"role": "user", "content": payload}])
                text = "".join(getattr(b, "text", "") for b in msg.content)
                got = {d["id"]: d for d in json.loads(text[text.find("{"):text.rfind("}") + 1])["items"]}
                log("categories_call", model=model, part=part, n=len(ms), input=msg.usage.input_tokens, output=msg.usage.output_tokens)
                valid = {c["code"] for v in book.values() for c in v} | {"OTHER", "NH"}
                return [dict(got.get(m["id"], {"code": "OTHER", "confidence": "low", "reason": "missing in answer"}), id=m["id"]) |
                        ({"code": "OTHER", "reason": "invalid code " + str(got.get(m["id"], {}).get("code"))} if got.get(m["id"], {}).get("code") not in valid else {})
                        for m in ms]
            except Exception as e:                                      # noqa: BLE001 - retried, then reported
                err = str(e)[:200]
        say(f"  FAILED {model} {part}: {err}")
        return []

    with ThreadPoolExecutor(max_workers=4) as pool:
        for res in pool.map(call, chunks):
            with cache_f.open("a", encoding="utf-8") as fh:
                for d in res:
                    d["codebook"] = sha; d["model"] = model; done[d["id"]] = d
                    fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    return done


def combine(items, a: dict, b: dict) -> list[dict]:
    book, sha = codebook(); name = {c["code"]: c["category"] for v in book.values() for c in v} | {"OTHER": "Other", "NH": "Not a harness mechanism"}
    part_of = {c["code"]: p for p, v in book.items() for c in v}
    out = []
    for m in items:
        x, y = a.get(m["id"], {}), b.get(m["id"], {})
        agree = x.get("code") == y.get("code") and x.get("code")
        flag = [] if agree else ["models disagree"]
        if x.get("code") == "OTHER" or y.get("code") == "OTHER":
            flag.append("other")
        if "low" in (x.get("confidence"), y.get("confidence")):
            flag.append("low confidence")
        code = x.get("code") or y.get("code") or "OTHER"
        if code == "NH" or y.get("code") == "NH":
            flag.append("not a harness mechanism")
        out.append({**{k: m[k] for k in ("id", "rid", "part", "name", "role", "page", "quote")}, "final_part": part_of.get(code, m["part"]),
                    "code": code, "category": name.get(code, code),
                    "sonnet": x.get("code", ""), "sonnet_second": x.get("second", ""), "sonnet_conf": x.get("confidence", ""), "sonnet_reason": x.get("reason", ""),
                    "haiku": y.get("code", ""), "haiku_second": y.get("second", ""), "haiku_conf": y.get("confidence", ""), "haiku_reason": y.get("reason", ""),
                    "flags": " | ".join(flag), "codebook": sha})
    return out


FIELDS = ["id", "rid", "part", "name", "role", "page", "quote", "final_part", "code", "category", "sonnet", "sonnet_second", "sonnet_conf", "sonnet_reason",
          "haiku", "haiku_second", "haiku_conf", "haiku_reason", "flags", "codebook"]


def report(rows: list[dict], title: str) -> str:
    L = [f"# {title}", "", f"Codebook: {rel(codebook_path())} ({rows[0]['codebook'] if rows else ''}); {len(rows)} mechanisms.", "",
         "Rows = part suggested by the extraction. 'Moved' = the chosen category is in another part. NH = not a harness mechanism.", "",
         "| Suggested part | n | Other (Sonnet) | Other (Haiku) | NH (Sonnet) | Moved part | Models agree | Low confidence |",
         "|---|---|---|---|---|---|---|---|"]
    for p in sorted({r["part"] for r in rows}):
        rs = [r for r in rows if r["part"] == p]; n = len(rs)
        L.append(f"| {p} | {n} | {sum(r['sonnet'] == 'OTHER' for r in rs) / n:.0%} | {sum(r['haiku'] == 'OTHER' for r in rs) / n:.0%} | "
                 f"{sum(r['sonnet'] == 'NH' for r in rs) / n:.0%} | {sum(r['final_part'] != p and r['code'] not in ('OTHER', 'NH') for r in rs) / n:.0%} | "
                 f"{sum(r['sonnet'] == r['haiku'] for r in rs) / n:.0%} | {sum('low confidence' in r['flags'] for r in rs) / n:.0%} |")
    n = len(rows)
    a_, b_ = [r["sonnet"] for r in rows], [r["haiku"] for r in rows]
    po = sum(x == y for x, y in zip(a_, b_)) / n; ca, cb = Counter(a_), Counter(b_)
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / n / n; kappa = (po - pe) / (1 - pe) if pe < 1 else 1
    L += ["", f"Cohen's kappa between the two models: {kappa:.2f} (observed agreement {po:.0%})."]
    L += ["", f"All: Other {sum(r['sonnet'] == 'OTHER' for r in rows) / n:.0%} (Sonnet) / {sum(r['haiku'] == 'OTHER' for r in rows) / n:.0%} (Haiku); "
          f"models agree {sum(r['sonnet'] == r['haiku'] for r in rows) / n:.0%}.", "", "## Category counts (Sonnet)", ""]
    cnt = Counter((r["final_part"], r["sonnet"]) for r in rows)
    L += [f"- {p} / {c}: {k}" for (p, c), k in sorted(cnt.items())]
    L += ["", "## Overlaps: where the models disagree, or Sonnet names a close second (pairs, most frequent first)", ""]
    pairs = Counter()
    for r in rows:
        if r["sonnet"] != r["haiku"] and r["sonnet"] and r["haiku"]:
            pairs[tuple(sorted((r["sonnet"], r["haiku"])))] += 1
        if r["sonnet_second"]:
            pairs[tuple(sorted((r["sonnet"], r["sonnet_second"])))] += 1
    L += [f"- {a} / {b}: {k}" for (a, b), k in pairs.most_common(25)]
    L += ["", "## Moved to another part (Sonnet)", ""]
    L += [f"- [{r['part']} -> {r['final_part']}] {r['name']} ({r['code']})" for r in rows if r["final_part"] != r["part"] and r["code"] not in ("OTHER", "NH")]
    L += ["", "## Not a harness mechanism (NH, by either model)", ""]
    L += [f"- [{r['part']}] {r['name']}  (Sonnet: {r['sonnet']}, Haiku: {r['haiku']})" for r in rows if "NH" in (r["sonnet"], r["haiku"])]
    L += ["", "## Names put in OTHER (by either model)", ""]
    L += [f"- [{r['part']}] {r['name']}  (Sonnet: {r['sonnet']}, Haiku: {r['haiku']}; {r['sonnet_reason']})" for r in rows if "OTHER" in (r["sonnet"], r["haiku"])]
    return "\n".join(L) + "\n"


def calibrate(n: int = 0) -> None:
    CAT.mkdir(parents=True, exist_ok=True)
    items = sample(n or 300)
    say(f"calibration: {len(items)} mechanisms, codebook {rel(codebook_path())}, models {', '.join(MODELS)}")
    a = label(items, MODELS[0], CAT / "calibration_sonnet.jsonl"); b = label(items, MODELS[1], CAT / "calibration_haiku.jsonl")
    rows = combine(items, a, b)
    write_csv(CAT / "calibration.csv", rows, FIELDS)
    (CAT / "calibration_report.md").write_text(report(rows, "Category calibration"), encoding="utf-8")
    say(report(rows, "Category calibration").split("## Category counts")[0]); say(f"report -> {rel(CAT / 'calibration_report.md')}")


def run_all() -> None:
    CAT.mkdir(parents=True, exist_ok=True)
    items = mechanisms()
    say(f"all: {len(items)} mechanisms, codebook {rel(codebook_path())}, models {', '.join(MODELS)}")
    a = label(items, MODELS[0], CAT / "all_sonnet.jsonl"); b = label(items, MODELS[1], CAT / "all_haiku.jsonl")
    rows = combine(items, a, b)
    write_csv(CAT / "assigned.csv", rows, FIELDS)
    (CAT / "assigned_report.md").write_text(report(rows, "Category assignment"), encoding="utf-8")
    say(report(rows, "Category assignment").split("## Category counts")[0]); say(f"-> {rel(CAT / 'assigned.csv')}")


def run_missing() -> None:
    """Label only mechanisms that have no current label in assigned.csv (new rows, e.g. hand extractions, or rows whose
    name changed). Every other label stays as it is; rows whose mechanism no longer exists are dropped."""
    items = mechanisms(); now = {m["id"]: m for m in items}
    old = read_csv(CAT / "assigned.csv")
    keep = [r for r in old if r["id"] in now and r["name"] == now[r["id"]]["name"]]
    have = {r["id"] for r in keep}
    todo = [m for m in items if m["id"] not in have]
    dropped = len(old) - len(keep)
    say(f"missing: {len(todo)} mechanisms to label ({dropped} stale labels replaced or dropped), models {', '.join(MODELS)}")
    if todo:
        a = label(todo, MODELS[0], CAT / "all_sonnet.jsonl"); b = label(todo, MODELS[1], CAT / "all_haiku.jsonl")
        keep += combine(todo, a, b)
    order = {m["id"]: i for i, m in enumerate(items)}
    keep.sort(key=lambda r: order.get(r["id"], 1e9))
    write_csv(CAT / "assigned.csv", keep, FIELDS)
    log("categories_missing", labelled=len(todo), dropped=dropped)
    say(f"-> {rel(CAT / 'assigned.csv')} ({len(keep)} rows)")


def review(which: str = "") -> None:
    """Checking website for calibration.csv or assigned.csv: category -> papers -> mechanisms, with both models' answers."""
    import os
    import shutil
    from ..core import FULLTEXT
    src = CAT / ("assigned.csv" if (which == "all" or (not which and (CAT / "assigned.csv").exists())) else "calibration.csv")
    rows = [r for r in read_csv(src) if r["code"] != "NH"]     # not harness mechanisms: dropped
    name = src.stem
    book, sha = codebook()
    meta = {r["rid"]: r for r in read_csv(FULLTEXT / "included.csv")}
    from ..stage4_synthesis.evidence import study_types
    stype = study_types()
    cats = [{"part": p, "code": c["code"], "name": c["category"], "def": c["definition"], "decide": c["decide_vs_neighbours"]}
            for p, v in book.items() for c in v]
    cats += [{"part": "", "code": "OTHER", "name": "Other", "def": "A harness mechanism that fits no category.", "decide": ""}]
    rng = random.Random(config()["seed"]); rids = sorted({r["rid"] for r in rows})
    sample30 = set(rng.sample(rids, min(30, len(rids))))
    out = CAT / f"review_{name}"; (out / "papers").mkdir(parents=True, exist_ok=True)
    for rid in rids:
        s_, d_ = FULLTEXT / "pdfs" / f"{rid}.pdf", out / "papers" / f"{rid}.pdf"
        if s_.exists() and not d_.exists():
            try:
                os.link(s_, d_)
            except OSError:
                shutil.copy2(s_, d_)
    items = [{"id": r["id"], "rid": r["rid"], "t": meta.get(r["rid"], {}).get("title", r["rid"]), "y": meta.get(r["rid"], {}).get("year", ""), "st": stype.get(r["rid"], ""),
              "part": r["part"], "fpart": r["final_part"], "name": r["name"], "role": r["role"], "page": r["page"], "quote": r["quote"],
              "code": r["code"], "s": r["sonnet"], "s2": r["sonnet_second"], "sc": r["sonnet_conf"], "sr": r["sonnet_reason"],
              "h": r["haiku"], "hc": r["haiku_conf"], "hr": r["haiku_reason"], "flags": r["flags"], "s30": r["rid"] in sample30} for r in rows]
    page = PAGE.replace("__DATA__", json.dumps({"items": items, "cats": cats, "set": name, "codebook": sha}, ensure_ascii=False).replace("</", "<\\/"))
    page = page.replace("__KEY__", f"slr-categories-{name}")
    (out / "index.html").write_text(page, encoding="utf-8")
    log("categories_review_page", set=name, items=len(items))
    say(f"checking page -> {rel(out / 'index.html')}  ({len(items)} mechanisms, {len(rids)} papers; open in Chrome)")


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Categories</title><style>
:root{color-scheme:light;--label:#1d1d1f;--sec:#6e6e73;--bg:#f5f5f7;--card:#fff;--sep:rgba(0,0,0,.1);--fill:rgba(120,120,128,.12);--accent:#0071e3;--ok:#248a3d;--bad:#d70015;--warn:#b25000;--sel:rgba(0,113,227,.1)}
*{box-sizing:border-box}html,body{height:100%}
body{margin:0;font:15px/1.45 -apple-system,BlinkMacSystemFont,"SF Pro Text","Helvetica Neue",Arial,sans-serif;color:var(--label);background:var(--bg);display:flex;flex-direction:column;-webkit-font-smoothing:antialiased}
header{display:flex;align-items:center;gap:16px;padding:12px 24px;background:var(--bg);border-bottom:1px solid var(--sep)}
header h1{font-size:17px;font-weight:600;margin:0}
.seg{display:inline-flex;background:var(--fill);border-radius:999px;padding:2px}
.seg button{border:0;background:none;font:inherit;font-size:13px;padding:5px 14px;border-radius:999px;color:var(--label);cursor:pointer}
.seg button.on{background:var(--card);box-shadow:0 1px 3px rgba(0,0,0,.12);font-weight:500}
.count{color:var(--sec);font-size:13px;font-variant-numeric:tabular-nums}
.search{font:inherit;font-size:13px;border:0;background:var(--fill);border-radius:999px;padding:6px 14px;width:200px;color:var(--label)}
.btn{font:inherit;font-size:13px;font-weight:500;border:0;border-radius:999px;padding:6px 16px;cursor:pointer;background:var(--fill);color:var(--label)}
.btn.primary{background:var(--accent);color:#fff}
main{flex:1;display:grid;grid-template-columns:300px minmax(0,1fr);min-height:0}
nav{overflow:auto;padding:16px 12px 24px 16px}
nav h2{font-size:13px;font-weight:400;color:var(--sec);margin:18px 12px 6px}
nav .group{background:var(--card);border-radius:12px;overflow:hidden}
nav .row{display:flex;justify-content:space-between;gap:10px;padding:9px 12px;font-size:14px;cursor:pointer;border-top:1px solid var(--sep)}
nav .row:first-child{border-top:0}nav .row.on{background:var(--sel)}nav .row span:last-child{color:var(--sec);font-variant-numeric:tabular-nums}
nav .row.empty{color:var(--sec)}
nav .who{margin:22px 12px 0}nav .who input{font:inherit;font-size:13px;border:0;background:var(--fill);border-radius:8px;padding:6px 10px;width:100%;color:var(--label)}
#main{overflow:auto;padding:28px 40px 60px}
.wrap{max-width:860px}
.title{font-size:28px;font-weight:600;letter-spacing:-.01em;margin:0}
.part{color:var(--sec);font-size:15px;margin:2px 0 0}
.def{font-size:15px;margin:10px 0 0;color:var(--label)}
details.rule{margin:8px 0 0;font-size:13px;color:var(--sec)}details.rule summary{cursor:pointer;color:var(--accent);list-style:none}
details.rule summary::-webkit-details-marker{display:none}
.paper{background:var(--card);border-radius:18px;margin:22px 0 0;overflow:hidden}
.ph{padding:14px 18px 10px}.ph a{font-size:15px;font-weight:600;color:var(--label);text-decoration:none}.ph a:hover{color:var(--accent)}
.ph .meta{font-size:13px;color:var(--sec)}
.m{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:14px;padding:12px 18px;border-top:1px solid var(--sep)}
.mn{font-size:15px;font-weight:500}.mn .tag{font-weight:400;color:var(--sec);font-size:13px}
.q{font-size:13px;color:var(--sec);margin:3px 0 0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;cursor:pointer}
.q.open{-webkit-line-clamp:unset}
.note{font-size:13px;margin:5px 0 0}.note.warn{color:var(--warn)}
details.why{font-size:13px;margin:4px 0 0;color:var(--sec)}details.why summary{cursor:pointer;color:var(--accent);list-style:none;display:inline}
details.why summary::-webkit-details-marker{display:none}details.why p{margin:4px 0 0}
.act{display:flex;flex-direction:column;align-items:flex-end;gap:6px}
.vb{display:inline-flex;background:var(--fill);border-radius:999px;padding:2px}
.vb button{border:0;background:none;font:inherit;font-size:16px;font-weight:600;width:46px;height:30px;border-radius:999px;cursor:pointer;color:var(--sec)}
.vb button.ok.on{background:var(--ok);color:#fff}.vb button.bad.on{background:var(--bad);color:#fff}
.act select{font:inherit;font-size:12px;max-width:210px;border:0;background:var(--fill);border-radius:8px;padding:4px 6px;color:var(--label)}
.act input{font:inherit;font-size:12px;width:210px;border:0;background:var(--fill);border-radius:8px;padding:4px 8px;color:var(--label)}
a.pg{color:var(--accent);text-decoration:none;font-size:13px;font-weight:400}
.empty-state{color:var(--sec);margin-top:30px}
button:focus-visible,a:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
</style></head><body>
<header><h1>Categories</h1>
<div class="seg" id="seg"><button data-f="all" class="on">All</button><button data-f="flag">Needs a look</button><button data-f="s30">30 papers</button></div>
<span class="count" id="prog"></span><span style="flex:1"></span>
<div class="seg" id="role"><button data-r="both" class="on">Both</button><button data-r="varied">Tested</button><button data-r="described">Setup</button></div>
<input class="search" id="q" placeholder="Search" aria-label="Search">
<button class="btn" id="loadb">Open…</button><input type="file" id="load" accept=".csv" hidden>
<button class="btn primary" id="save">Save</button></header>
<main><nav id="nav"></nav><div id="main"></div></main>
<script>
const D=__DATA__,KEY="__KEY__",I=D.items,C=D.cats,CN=Object.fromEntries(C.map(c=>[c.code,c]));
let V={};try{V=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
let WHO="";try{WHO=localStorage.getItem(KEY+"-who")||""}catch(e){}
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let cur=C[0].code,F="all",Q="",R="both";
const cat=i=>(V[i.id]&&V[i.id].c)||i.code, nm=c=>(CN[c]||{}).name||c;
function vis(i){if(R!=="both"&&i.role!==R)return false;if(F==="flag"&&!i.flags)return false;if(F==="s30"&&!i.s30)return false;
 if(Q){const q=Q.toLowerCase();if(!(i.name+" "+i.t+" "+i.quote).toLowerCase().includes(q))return false}return true}
function save(){try{localStorage.setItem(KEY,JSON.stringify(V))}catch(e){}prog();nav()}
function prog(){const xs=I.filter(vis);document.getElementById("prog").textContent=xs.filter(i=>V[i.id]&&V[i.id].v).length+" of "+xs.length+" checked"}
function nav(){let h="",part=null;
 for(const c of C){const n=I.filter(i=>cat(i)===c.code&&vis(i)).length,p=c.part||"Not classified";
  if(p!==part){if(part!==null)h+="</div>";h+=`<h2>${esc(p)}</h2><div class="group">`;part=p}
  h+=`<div class="row ${c.code===cur?"on":""} ${n?"":"empty"}" data-c="${c.code}" tabindex="0"><span>${esc(c.name)}</span><span>${n}</span></div>`}
 h+=`</div><div class="who"><input id="who" placeholder="Your name" value="${esc(WHO)}" aria-label="Your name"></div>`;
 const el=document.getElementById("nav");el.innerHTML=h;
 el.querySelectorAll(".row").forEach(r=>{r.onclick=()=>{cur=r.dataset.c;nav();show()};r.onkeydown=e=>{if(e.key==="Enter")r.click()}});
 el.querySelector("#who").oninput=e=>{WHO=e.target.value;try{localStorage.setItem(KEY+"-who",WHO)}catch(_){}}}
const opts=sel=>`<option value="">Choose the right category</option>`+C.map(c=>`<option value="${c.code}" ${c.code===sel?"selected":""}>${esc(c.part?c.part+" · ":"")}${esc(c.name)}</option>`).join("");
function line(i){if(i.s===i.h)return `<div class="note" style="color:var(--sec)">Both models agree.</div>`;
 return `<div class="note warn">Models differ: Sonnet says ${esc(nm(i.s))}, Haiku says ${esc(nm(i.h))}.</div>`}
function show(){const c=CN[cur],xs=I.filter(i=>cat(i)===cur&&vis(i)),by={};xs.forEach(i=>(by[i.rid]=by[i.rid]||[]).push(i));
 let h=`<div class="wrap"><p class="part">${esc(c.part||"")}</p><h2 class="title">${esc(c.name)}</h2><p class="def">${esc(c.def)}</p>`+
  (c.decide?`<details class="rule"><summary>How to tell it apart</summary><p>${esc(c.decide)}</p></details>`:"");
 if(!xs.length)h+=`<p class="empty-state">Nothing here with this filter.</p>`;
 for(const [rid,ms] of Object.entries(by)){
  h+=`<section class="paper"><div class="ph"><a href="papers/${rid}.pdf" target="_blank">${esc(ms[0].t)}</a><div class="meta">${esc(ms[0].st)}${ms[0].st?" · ":""}${esc(ms[0].y)}</div></div>`;
  for(const i of ms){const x=V[i.id]||{};const moved=i.fpart!==i.part?` · moved from ${esc(i.part)}`:"";
   h+=`<div class="m"><div><div class="mn">${esc(i.name)} <span class="tag">${i.role==="varied"?"tested":"setup"}${moved}</span>
    ${i.page?` <a class="pg" href="papers/${rid}.pdf#page=${esc(i.page)}" target="_blank">p.&nbsp;${esc(i.page)}</a>`:""}</div>
    ${i.quote?`<div class="q" title="Click to expand">${esc(i.quote)}</div>`:""}${line(i)}
    <details class="why"><summary>Why?</summary><p><b>Sonnet</b> (${esc(i.sc)}): ${esc(i.sr)}${i.s2?` Second choice: ${esc(nm(i.s2))}.`:""}</p><p><b>Haiku</b> (${esc(i.hc)}): ${esc(i.hr)}</p></details></div>
    <div class="act" data-id="${esc(i.id)}"><div class="vb" role="group" aria-label="Verdict"><button class="ok ${x.v==="correct"?"on":""}" data-v="correct" aria-label="Correct" title="Correct">✓</button><button class="bad ${x.v==="wrong"?"on":""}" data-v="wrong" aria-label="Wrong" title="Wrong">✗</button></div>
    ${x.v==="wrong"?`<select>${opts(x.c||"")}</select><input placeholder="Note" value="${esc(x.n||"")}">`:""}</div></div>`}
  h+=`</section>`}
 h+="</div>";const m=document.getElementById("main");m.innerHTML=h;m.scrollTop=0;bind()}
function bind(){const m=document.getElementById("main");
 m.querySelectorAll(".q").forEach(q=>q.onclick=()=>q.classList.toggle("open"));
 m.querySelectorAll(".act").forEach(a=>{const id=a.dataset.id;
  a.querySelectorAll(".vb button").forEach(b=>b.onclick=()=>{V[id]=V[id]||{};V[id].v=V[id].v===b.dataset.v?"":b.dataset.v;if(V[id].v!=="wrong"){delete V[id].c}save();
   const y=m.scrollTop;show();m.scrollTop=y});
  const s=a.querySelector("select");if(s)s.onchange=()=>{V[id].c=s.value;save()};
  const n=a.querySelector("input");if(n)n.onchange=e=>{V[id].n=e.target.value;save()}})}
document.querySelectorAll("#seg button").forEach(b=>b.onclick=()=>{F=b.dataset.f;document.querySelectorAll("#seg button").forEach(z=>z.classList.toggle("on",z===b));prog();nav();show()});
document.querySelectorAll("#role button").forEach(b=>b.onclick=()=>{R=b.dataset.r;document.querySelectorAll("#role button").forEach(z=>z.classList.toggle("on",z===b));prog();nav();show()});
document.getElementById("q").oninput=e=>{Q=e.target.value;prog();nav();show()};
document.getElementById("save").onclick=()=>{const rows=[["id","rid","name","model_code","verdict","correct_code","note","checker"]];
 I.forEach(i=>{const x=V[i.id];if(x&&(x.v||x.n))rows.push([i.id,i.rid,i.name,i.code,x.v||"",x.c||"",x.n||"",WHO])});
 const csv=rows.map(r=>r.map(c=>'"'+String(c).replace(/"/g,'""')+'"').join(",")).join("\n");
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.download="category_check_"+D.set+".csv";a.click()};
document.getElementById("loadb").onclick=()=>document.getElementById("load").click();
document.getElementById("load").onchange=e=>{const r=new FileReader();r.onload=()=>{r.result.split("\n").slice(1).forEach(l=>{const m=l.match(/"((?:[^"]|"")*)"/g);if(!m)return;
 const c=m.map(x=>x.slice(1,-1).replace(/""/g,'"'));if(c[0])V[c[0]]={v:c[4],c:c[5],n:c[6]}});save();show()};r.readAsText(e.target.files[0])};
prog();nav();show();
</script></body></html>"""

def comparison_items() -> list[dict]:
    """One item per harness comparison used for effects or cost (keys from results/rq2_deltas_used.csv and
    rq3_cost_points.csv), described by what the variant changes, for subtopic labelling."""
    from ..stage4_synthesis.evidence import CHK, OUT as ROUT, PARTS, ckey_table, ckey_text
    want = {r["ckey"] for r in read_csv(ROUT / "rq2_deltas_used.csv") if r["row"] in PARTS and r.get("ckey")}
    want |= {r["ckey"] for r in read_csv(ROUT / "rq3_cost_points.csv") if r.get("ckey")}
    items = {}
    for q in read_csv(CHK / "table_pairs_checked.csv"):
        k = ckey_table(q)
        if k in want and k not in items:
            var = q["variant"].replace(q["model"], "").strip() if q["model"] else q["variant"]
            items[k] = {"id": k, "rid": q["rid"], "part": PART_FIX.get(q["harness_part"], q["harness_part"]), "name": q["mechanism"],
                        "role": "varied", "page": q["page"], "quote": f"{q['location']}: baseline '{q['baseline']}' vs variant '{var}' ({q['mechanism']})"}
    for c in read_csv(CHK / "comparisons_checked.csv"):
        k = ckey_text(c)
        if k in want and k not in items:
            items[k] = {"id": k, "rid": c["rid"], "part": PART_FIX.get(c["harness_part"], c["harness_part"]), "name": c["mechanism"],
                        "role": "varied", "page": c["page"], "quote": f"baseline '{c['baseline']}' vs variant '{c['variant']}' ({c['mechanism']}): {c['quote'][:250]}"}
    return [items[k] for k in sorted(items)]


def run_comparisons() -> None:
    """Label every harness comparison (not only the paper's mechanism list) with one subtopic, so Table A's effects use only
    the comparisons that change that subtopic. Same codebook, prompt and two models as the mechanisms; cached."""
    items = comparison_items()
    say(f"comparisons: {len(items)} to label, codebook {rel(codebook_path())}, models {', '.join(MODELS)}")
    a = label(items, MODELS[0], CAT / "comparisons_sonnet.jsonl"); b = label(items, MODELS[1], CAT / "comparisons_haiku.jsonl")
    rows = combine(items, a, b)
    write_csv(CAT / "comparison_subtopics.csv", rows, FIELDS)
    agree = sum(1 for r in rows if r["sonnet"] == r["haiku"]) / max(len(rows), 1)
    say(f"-> {rel(CAT / 'comparison_subtopics.csv')} ({len(rows)} rows; models agree {agree:.0%}; final code = Sonnet's, as for mechanisms)")
