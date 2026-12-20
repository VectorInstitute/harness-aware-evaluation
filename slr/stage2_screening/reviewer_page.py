"""Full-text screening, human review of the candidates: a self-contained folder to share.

  fulltext review   slr_data/06_full_text_screening/review/  (index.html + papers/<rid>.pdf + README.txt)
Open index.html in a browser, pick Reviewer 1 or 2, mark Include/Exclude. Progress is kept in the browser;
'Save file' downloads review_reviewer<N>.csv (also the way to move to another computer: 'Load file').
"""
from __future__ import annotations

import json
import os
import re
import shutil

from ..core import FULLTEXT, SCREEN, log, read_csv, rel, say

OUT = FULLTEXT / "review"


def parts(excerpt: str) -> dict[str, str]:
    """[LABEL] blocks of an excerpt -> {label: text}."""
    out, cur = {}, None
    for line in excerpt.split("\n"):
        m = re.fullmatch(r"\[([A-Z ]+)\]", line.strip())
        if m:
            cur = m.group(1)
            out[cur] = ""
        elif cur:
            out[cur] += line + "\n"
    return {k: v.strip() for k, v in out.items()}


def paragraphs(text: str) -> str:
    """PDF line breaks joined into paragraphs; a new paragraph only before a heading or a table/figure line."""
    text = re.sub(r"\n(?=(?:\d+\.\d+(?:\.\d+)*\.?|\d+\.)\s+[A-Z]|(?:Table|Figure|Fig\.)\s*\d+[.:])", "\n\n", text)
    return "\n\n".join(re.sub(r"\s*\n\s*", " ", b).strip() for b in text.split("\n\n") if b.strip())


def review() -> None:
    from .full_text_screening import EXCERPT, MECHS, PDFS, final_decisions, prompt
    cand = read_csv(FULLTEXT / "candidates.csv")
    dec = final_decisions(prompt()[1])
    meta = {r["rid"]: r for r in read_csv(SCREEN / "ta_final.csv")}
    (OUT / "papers").mkdir(parents=True, exist_ok=True)
    items = []
    for i, r in enumerate(cand, 1):
        src, dst = PDFS / f"{r['rid']}.pdf", OUT / "papers" / f"{r['rid']}.pdf"
        if src.exists() and not dst.exists():
            try:
                os.link(src, dst)                  # no extra disk; a real file when zipped or shared
            except OSError:
                shutil.copy2(src, dst)
        m = meta.get(r["rid"], {})
        d = dec.get(r["rid"], {})
        ex = parts((EXCERPT / f"{r['rid']}.txt").read_text(encoding="utf-8")) if (EXCERPT / f"{r['rid']}.txt").exists() else {}
        mech = d.get("mechanisms") or {}
        online = (f"https://arxiv.org/abs/{r['arxiv_id']}" if r["arxiv_id"] else
                  f"https://doi.org/{r['doi']}" if r["doi"] else r["url"])
        items.append({"n": i, "rid": r["rid"], "t": r["title"], "a": r["authors"][:200], "y": r["year"], "v": r["venue"],
                      "ab": m.get("abstract", ""), "q": r["quality_score"], "why": r["llm_reason"], "m": r["llm_model"][:160],
                      "pdf": f"papers/{r['rid']}.pdf" if dst.exists() else "", "web": online,
                      "i2": d.get("i2", ""), "qi": d.get("quality") or {},
                      "var": [k for k in MECHS if mech.get(k) == "varied"], "des": [k for k in MECHS if mech.get(k) == "described"],
                      "ev": [{"c": e.get("claim", ""), "s": e.get("section", ""), "q": e.get("quote", "")} for e in d.get("evidence") or []][:14],
                      "setup": paragraphs((ex.get("EXPERIMENTAL SETUP") or ex.get("METHOD") or "")[:2500]),
                      "res": paragraphs(ex.get("RESULTS", "")[:1500]),
                      "caps": [c for c in ex.get("CAPTIONS", "").split("\n") if c.strip()][:30],
                      "cost": [c for c in ex.get("COST LINES", "").split("\n") if c.strip()][:8]})
    page = PAGE.replace("__DATA__", json.dumps(items, ensure_ascii=False).replace("</", "<\\/"))
    (OUT / "index.html").write_text(page, encoding="utf-8")
    (OUT / "README.txt").write_text(README.format(n=len(items)), encoding="utf-8")
    log("fulltext_review_folder", n=len(items))
    say(f"{len(items)} candidates -> {rel(OUT)} (open index.html)")


README = """Candidate review ({n} papers)

1. Open index.html in Chrome, Firefox or Safari (double-click). Everything works offline.
2. Choose Reviewer 1 or Reviewer 2 (each person picks a different one).
3. For each paper: read, open the PDF if needed, click Include (key I) or Exclude (key E).
   Exclude asks for one reason (click it, or keys 1-4). A note is optional.
   Include = the study belongs in the review (answers RQ1-RQ3). Exclude = it does not.
   Work independently: do not discuss papers with the other reviewer until both are done.
4. Progress is saved in this browser automatically. Close and reopen any time; it continues where you stopped.
5. When done (or to move to another computer): click "Save file". It downloads review_reviewer<N>.csv.
   On another computer: open index.html, choose the same reviewer, click "Load file" and pick that csv.
6. Send the csv back.
"""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Candidate review</title><style>
:root{--fg:#1d1d1f;--mu:#6e6e73;--bg:#f5f5f7;--sep:rgba(0,0,0,.1);--fill:rgba(120,120,128,.12);color-scheme:light}
*{box-sizing:border-box}html,body{margin:0;background:#fff;color:var(--fg);
font:16px/1.55 -apple-system,BlinkMacSystemFont,"SF Pro Text","Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
button{font:inherit;border:0;border-radius:999px;padding:7px 16px;background:var(--fill);color:var(--fg);cursor:pointer;min-height:34px}
button:hover{filter:brightness(.96)}button:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid #0071e3;outline-offset:2px}
.txt{background:none;color:var(--mu);padding:6px 10px}
#go{width:96px;font:inherit;font-size:14px;border:0;border-radius:999px;padding:7px 12px;background:var(--fill);color:var(--fg)}
/* top bar */
.bar{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.88);backdrop-filter:saturate(180%) blur(20px);-webkit-backdrop-filter:saturate(180%) blur(20px);border-bottom:1px solid var(--sep)}
.bar .in{max-width:1400px;margin:0 auto;padding:10px max(20px,env(safe-area-inset-left));display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.pos{font-size:15px;font-weight:600;font-variant-numeric:tabular-nums}.pos span{color:var(--mu);font-weight:400}
.prog{flex:1;min-width:120px;height:4px;background:var(--fill);border-radius:2px}.prog i{display:block;height:100%;background:var(--fg);border-radius:2px;transition:width .25s ease-out}
.dec{display:flex;gap:8px}.dec button{min-width:118px;font-weight:600}
#bi.on{background:var(--fg);color:#fff}#be.on{background:var(--fg);color:#fff}
.dec button .k{font-weight:400;color:var(--mu);margin-left:4px;font-size:13px}.dec button.on .k{color:#c7c7cc}
.rs{border-top:1px solid var(--sep)}.rs .in{max-width:1400px;margin:0 auto;padding:8px max(20px,env(safe-area-inset-left));display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.rl{font-size:14px;font-weight:600;margin-right:4px}.rs button{font-size:14px;padding:6px 12px;min-height:30px}.rs button.on{background:var(--fg);color:#fff}
.rs button .k{color:var(--mu);margin-right:5px;font-size:12px}.rs button.on .k{color:#c7c7cc}
.rsn{color:var(--mu);font-size:14px;margin-left:6px}
/* layout */
.w{max-width:1400px;margin:0 auto;padding:24px max(20px,env(safe-area-inset-left)) 80px;display:grid;grid-template-columns:minmax(0,820px) 400px;justify-content:center;gap:48px}
@media(max-width:1000px){.w{grid-template-columns:1fr}.side{position:static!important;max-height:none!important}}
h1{font-size:26px;line-height:1.25;font-weight:700;letter-spacing:-.015em;margin:0 0 8px;text-wrap:balance}
.meta{color:var(--mu);font-size:15px}.meta b{color:var(--fg);font-weight:500}
.links{display:flex;gap:8px;margin:14px 0 6px}
h2{font-size:19px;font-weight:600;margin:30px 0 10px;letter-spacing:-.01em}
.j{text-align:justify;hyphens:auto;margin:0 0 12px}
#setup,#res{white-space:pre-line}
.caps{margin:0;padding:0;list-style:none;columns:2 360px;column-gap:28px}
.caps li{break-inside:avoid;font-size:14.5px;padding:7px 0;border-bottom:1px solid var(--sep)}
.caps li b{font-weight:600}
details{margin:8px 0}summary{cursor:pointer;color:var(--mu);font-size:15px;padding:4px 0}
/* inspector */
.side{position:sticky;top:76px;align-self:start;max-height:calc(100vh - 92px);overflow:auto;background:var(--bg);border-radius:20px;padding:18px}
.score{display:flex;align-items:baseline;gap:10px;margin:2px 4px 14px}.score b{font-size:36px;font-weight:600;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.score span{color:var(--mu);font-size:14px}
.grp{background:#fff;border-radius:14px;margin:0 0 14px;overflow:hidden}
.gt{font-size:13px;color:var(--mu);margin:0 6px 6px;font-weight:500}
.row{display:flex;justify-content:space-between;gap:12px;padding:9px 14px;font-size:14.5px;border-bottom:1px solid var(--sep)}
.row:last-child{border-bottom:0}.row .v{text-align:right;font-weight:500}
.row.long{display:block}.row.long .l{display:block;font-size:13px}.row.long .v{display:block;text-align:left;font-weight:400;margin-top:1px;color:var(--fg)}
.row .l{color:var(--mu)}
.m{display:inline-flex;align-items:center;gap:6px}.m i{width:11px;height:11px;border-radius:50%;border:1.6px solid var(--fg);display:inline-block}
.m.y i{background:var(--fg)}.m.p i{background:linear-gradient(90deg,var(--fg) 50%,transparent 50%)}.m.u{color:var(--mu)}.m.u i{border-style:dotted;border-color:var(--mu)}
.side{top:76px}.why{font-size:15px;line-height:1.5;margin:0 4px 14px;text-align:justify}
.ev{font-size:13.5px;padding:8px 14px;border-bottom:1px solid var(--sep)}.ev:last-child{border-bottom:0}.ev b{font-weight:600}.ev span{color:var(--mu)}
#note{width:100%;font:inherit;font-size:15px;border:0;border-radius:12px;padding:10px 12px;background:#fff;margin-top:4px}
#start{max-width:520px;margin:18vh auto;text-align:center}#start h1{font-size:34px}#start p{color:var(--mu)}
#start button{margin:6px;padding:10px 22px;font-weight:600}
</style></head><body>
<div id="start"><h1>Candidate review</h1><p>Choose a reviewer. Progress stays in this browser.</p><p><button data-r="1">Reviewer 1</button><button data-r="2">Reviewer 2</button></p></div>
<div id="app" hidden>
<div class="bar"><div class="in">
<div class="pos" id="pos"></div><div class="prog"><i id="pb"></i></div>
<input id="go" type="number" min="1" placeholder="Go to #" aria-label="Go to paper number">
<button id="prev" aria-label="Previous">&larr;</button><button id="next" aria-label="Next">&rarr;</button>
<div class="dec"><button id="bi">Include<span class="k">I</span></button><button id="be">Exclude<span class="k">E</span></button></div>
<button class="txt" id="first">Next unmarked</button><button class="txt" id="save">Save file</button><button class="txt" id="load">Load file</button>
<input type="file" id="file" accept=".csv" hidden></div>
<div class="rs" id="rs" hidden><div class="in"><span class="rl">Reason for excluding</span><span id="rbtn"></span></div></div></div>
<div class="w">
<main>
<h1 id="t"></h1>
<div class="meta" id="meta"></div>
<div class="links"><a id="pdf" target="_blank"><button>Open PDF</button></a><a id="web" target="_blank" rel="noopener"><button>Open online</button></a></div>
<h2>Abstract</h2><p class="j" id="ab"></p>
<h2>Experiments</h2><p class="j" id="setup"></p>
<details id="resd"><summary>Results, start of section</summary><p class="j" id="res"></p></details>
<details id="costd"><summary>Cost, tokens and steps mentioned</summary><ul id="cost"></ul></details>
<h2>Tables and figures</h2><ul class="caps" id="caps"></ul>
</main>
<aside class="side">
<div class="score"><b id="q"></b><span>quality score</span></div>
<p class="why" id="why"></p>
<div class="gt">Study</div><div class="grp" id="study"></div>
<div class="gt">Relevance to the research questions</div><div class="grp" id="rel"></div>
<div class="gt">Quality</div><div class="grp" id="qual"></div>
<details><summary>Evidence quoted by the AI</summary><div class="grp" id="ev"></div></details>
<div class="gt" style="margin-top:12px">Note</div><input id="note" placeholder="Optional">
</aside></div></div>
<script>
const D=__DATA__;let R=null,S={},i=0;const $=s=>document.getElementById(s);
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const TY={a:"Benchmark or evaluator",b:"Evaluation-protocol study",c:"Controlled comparison",d:"Harness component on a benchmark"};
const MN={WHOLE:"whole harness",LOOP:"agent loop",STOP:"stopping rule",TOOL:"tools",ERR:"error handling",CTX:"context and memory",PROMPT:"prompts",CHECK:"self-checks",ENV:"environment",GOV:"permissions",BUDGET:"budgets",SAMPLE:"sampling",OTHER:"other"};
const REL={R1:"Harness varied",R2:"Controlled comparison",R3:"Accuracy and cost"};
const REASONS=["Low relevance to the research questions","Weak evidence (unclear setup, no real comparison, thin results)","Not eligible after all (not agentic, no results, survey or duplicate)","Other (see note)"];
const QUAL={C1:"Configuration specified",C2:"Code or data released",C3:"Repeated runs",B1:"Task construction",B2:"Task checks",B3:"Grader validated",P1:"Protocol factor isolated",P2:"Several models, benchmarks",K1:"One factor varied",K2:"Reusable baseline"};
const mark3=v=>v===2?'<span class="m y"><i></i>Yes</span>':v===1?'<span class="m p"><i></i>Partly</span>':v===0?'<span class="m"><i></i>No</span>':'<span class="m u"><i></i>Unknown</span>';
const row=(l,v,long)=>'<div class="row'+(long?' long':'')+'"><span class="l">'+l+'</span><span class="v">'+v+'</span></div>';
const key=()=>"review_r"+R;const load=()=>{try{S=JSON.parse(localStorage.getItem(key())||"{}")}catch(e){S={}}};
const store=()=>{try{localStorage.setItem(key(),JSON.stringify(S))}catch(e){}};
function show(){const x=D[i],s=S[x.rid]||{};const done=D.filter(p=>ok(S[p.rid])).length;
$("pos").innerHTML=x.n+" <span>of "+D.length+" · "+done+" marked</span>";$("pb").style.width=(100*done/D.length)+"%";
$("t").textContent=x.t;$("meta").innerHTML=[x.a?esc(x.a):"",x.y?"<b>"+esc(x.y)+"</b>":"",x.v?esc(x.v):""].filter(Boolean).join(" · ");
$("pdf").hidden=!x.pdf;$("pdf").href=x.pdf;$("web").hidden=!x.web;$("web").href=x.web;
$("ab").textContent=x.ab||"No abstract in the record.";$("setup").textContent=x.setup||"No setup section found in the text.";
$("res").textContent=x.res;$("resd").hidden=!x.res;$("cost").innerHTML=x.cost.map(c=>"<li>"+esc(c)+"</li>").join("");$("costd").hidden=!x.cost.length;
$("caps").innerHTML=x.caps.map(c=>{const m=c.match(/^((?:Table|TABLE|Figure|FIGURE|Fig\.)\s*[\dIVXLC]+[:.|]?)(.*)$/);return "<li>"+(m?"<b>"+esc(m[1])+"</b>"+esc(m[2]):esc(c))+"</li>"}).join("")||"<li>No captions found.</li>";
$("q").textContent=Math.round(100*x.q)+"%";$("why").textContent=x.why;
const ty=[...new Set((x.i2||"").replace(/[^a-d]/g,""))].map(c=>TY[c]).join(", ");
$("study").innerHTML=row("Type",esc(ty||"–"),true)+(x.m?row("Models",esc(x.m),true):"")+row("Harness varied",esc(x.var.map(k=>MN[k]||k).join(", ")||"none"),true)+row("Harness described",esc(x.des.map(k=>MN[k]||k).join(", ")||"none"),true);
$("rel").innerHTML=Object.keys(REL).map(k=>row(REL[k],mark3(x.qi[k]))).join("");
$("qual").innerHTML=Object.keys(QUAL).filter(k=>x.qi[k]!==undefined&&!(x.qi[k]==="NA"&&k!=="C2")).map(k=>row(QUAL[k],mark3(x.qi[k]))).join("");
$("ev").innerHTML=x.ev.map(e=>'<div class="ev"><b>'+esc(e.c)+'</b> <span>'+esc(e.s)+'</span><br>“'+esc(e.q)+'”</div>').join("")||'<div class="ev">None</div>';
$("bi").classList.toggle("on",s.d==="include");$("be").classList.toggle("on",s.d==="exclude");$("note").value=s.n||"";
$("be").innerHTML="Exclude"+(s.d==="exclude"&&s.r?'<span class="k">· '+esc(s.r)+'</span>':'<span class="k">E</span>');
reasons(s.d==="exclude"&&!s.r);
scrollTo(0,0);document.querySelector(".side").scrollTop=0}
function reasons(open){const s=S[D[i].rid]||{};$("rs").hidden=!open;
$("rbtn").innerHTML=REASONS.map((r,k)=>'<button data-k="'+k+'" class="'+(s.r===r?"on":"")+'"><span class="k">'+(k+1)+'</span>'+esc(r)+'</button>').join("")}
function mark(d){const x=D[i];
 if(d==="exclude"){S[x.rid]={...(S[x.rid]||{}),d,r:"",ts:new Date().toISOString()};store();show();return}   // wait for a reason
 S[x.rid]={...(S[x.rid]||{}),d,r:"",ts:new Date().toISOString()};store();nextUnmarked(true)}
function reason(k){const x=D[i];S[x.rid]={...(S[x.rid]||{}),d:"exclude",r:REASONS[k],ts:new Date().toISOString()};store();
 if(k===REASONS.length-1){show();$("note").focus();return}nextUnmarked(true)}
const ok=s=>!!(s&&(s.d==="include"||(s.d==="exclude"&&s.r)));
function nextUnmarked(after){for(let k=1;k<=D.length;k++){const j=(after?i+k:k-1)%D.length;if(!ok(S[D[j].rid])){i=j;return show()}}show()}
$("bi").onclick=()=>mark("include");$("be").onclick=()=>mark("exclude");
$("rbtn").onclick=e=>{const b=e.target.closest("button");if(b)reason(+b.dataset.k)};
$("note").oninput=e=>{const x=D[i];S[x.rid]={...(S[x.rid]||{}),n:e.target.value};store()};
$("prev").onclick=()=>{i=Math.max(0,i-1);show()};
$("go").onkeydown=e=>{if(e.key==="Enter"){const n=parseInt(e.target.value,10);if(n>=1&&n<=D.length){i=n-1;show()}e.target.value="";e.target.blur()}};$("next").onclick=()=>{i=Math.min(D.length-1,i+1);show()};$("first").onclick=()=>nextUnmarked(false);
document.addEventListener("keydown",e=>{if(!R||e.target.tagName==="INPUT")return;const k=e.key.toLowerCase();
if(!$("rs").hidden&&/^[1-4]$/.test(e.key)){reason(+e.key-1);return}
if(k==="i")mark("include");else if(k==="e")mark("exclude");else if(e.key==="ArrowRight")$("next").click();else if(e.key==="ArrowLeft")$("prev").click()});
const q=v=>'"'+String(v??"").replace(/"/g,'""')+'"';
$("save").onclick=()=>{const rows=[["rid","title","decision","reason","note","marked_at"].join(",")].concat(D.map(x=>{const s=S[x.rid]||{};return [x.rid,x.t,s.d||"",s.r||"",s.n||"",s.ts||""].map(q).join(",")}));
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([rows.join("\n")],{type:"text/csv"}));a.download="review_reviewer"+R+".csv";a.click()};
$("load").onclick=()=>$("file").click();
$("file").onchange=e=>{const f=e.target.files[0];if(!f)return;f.text().then(txt=>{const all=txt.split(/\r?\n/);const hasR=/(^|,)"?reason"?(,|$)/.test(all[0]);const lines=all.slice(1);
for(const ln of lines){const c=[];let cur="",qq=false;for(let k=0;k<ln.length;k++){const ch=ln[k];if(qq){if(ch=='"'&&ln[k+1]=='"'){cur+='"';k++}else if(ch=='"')qq=false;else cur+=ch}else if(ch=='"')qq=true;else if(ch==","){c.push(cur);cur=""}else cur+=ch}c.push(cur);
if(c[0]&&(c[2]||c[3]||c[4]))S[c[0]]=hasR?{d:c[2],r:c[3],n:c[4],ts:c[5]}:{d:c[2],n:c[3],ts:c[4]}}store();nextUnmarked(false)})};
document.querySelectorAll("#start button").forEach(b=>b.onclick=()=>{R=b.dataset.r;$("start").hidden=true;$("app").hidden=false;load();nextUnmarked(false)});
</script></body></html>"""
