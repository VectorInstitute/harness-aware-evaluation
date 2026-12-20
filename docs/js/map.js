/* Paper map. Left: components -> categories -> studies, with the review's effect and cost numbers (Tables IV and V).
   Right: the co-occurrence network of the paper's Fig. E (same layout), with each study as a dot placed near the
   categories it varies. Data: data/map.json, built by docs/build_site_data.py. */
(() => {
  const svg = d3.select("#map");
  const stage = document.getElementById("map-stage");
  const results = document.getElementById("results");
  const card = document.getElementById("paper-card");
  const banner = document.getElementById("banner");
  const tip = document.getElementById("map-tip");
  const legend = document.getElementById("map-legend");
  const search = document.getElementById("search");
  const showFixed = document.getElementById("show-fixed");
  const selects = {
    domain: document.getElementById("f-domain"),
    type: document.getElementById("f-type"),
    year: document.getElementById("f-year"),
    status: document.getElementById("f-status"),
  };

  let SX = 700, SY = 420, NONE;

  const root = svg.append("g");
  const L = {};
  ["links", "spokes", "cats", "dots", "hits", "catLabels", "partLabels"].forEach((k) => (L[k] = root.append("g").attr("class", `pm-${k}`)));
  const zoom = d3.zoom().scaleExtent([0.5, 8]).on("zoom", (e) => {
    root.attr("transform", e.transform);
    svg.classed("is-close", e.transform.k >= 1.5);
    L.catLabels.selectAll("text").attr("font-size", (c) => (c ? c.fs : 11) / Math.sqrt(e.transform.k));
    L.partLabels.selectAll("text").attr("font-size", 24 / Math.sqrt(e.transform.k));
  });
  svg.call(zoom).on("dblclick.zoom", null);

  let data, info, parts, cats, catBy, papers, byId, links;
  // selection drives the list and the map; hover only touches the map
  const sel = { part: null, cat: null, paper: null, open: new Set() };

  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const catR = (c) => 5 + Math.sqrt(c.size) * 1.9;
  const signed = (v, unit = "") => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(unit === "%" ? 0 : 1)}${unit}`);

  function filtered() {
    const q = search.value.trim().toLowerCase();
    return papers.filter((p) => {
      if (selects.domain.value && p.domain !== selects.domain.value) return false;
      if (selects.type.value && p.type !== selects.type.value) return false;
      if (selects.year.value && String(p.year) !== selects.year.value) return false;
      if (selects.status.value && p.status !== selects.status.value) return false;
      if (q && !q.split(/\s+/).every((w) => `${p.title} ${p.authors} ${p.venue} ${p.key}`.toLowerCase().includes(w))) return false;
      return true;
    });
  }
  const filtersOn = () => !!(search.value.trim() || Object.values(selects).some((s) => s.value));

  /* ---------------- layout (once) ---------------- */
  function layout() {
    const r = stage.getBoundingClientRect();
    SY = Math.round(SX * Math.min(1.05, Math.max(0.55, (r.height - 120) / r.width)));
    NONE = { x: 0.92 * SX, y: 1.0 * SY };
    info = {};
    parts = data.components.map((c) => ({ ...c, cats: c.categories.map((k) => k.code) }));
    parts.forEach((p) => p.categories.forEach((c) => (info[c.code] = { ...c, part: p.name, colour: p.colour })));
    cats = data.graph.nodes.map((n) => ({ ...n, ...info[n.code], x: n.x * SX, y: -n.y * SY, fx: n.x * SX, fy: -n.y * SY }));
    const inGraph = new Set(cats.map((c) => c.code));
    Object.values(info).forEach((c) => {   // categories with < 3 studies are not in Fig. E: put them beside their component
      if (inGraph.has(c.code) || !c.varied_n) return;
      const mates = cats.filter((m) => m.part === c.part);
      const mx = d3.mean(mates, (m) => m.x) ?? 0, my = d3.mean(mates, (m) => m.y) ?? 0;
      const far = d3.greatest(mates, (m) => Math.hypot(m.x - mx, m.y - my)) || { x: mx, y: my };
      const x = far.x + (far.x >= mx ? 40 : -40), y = far.y + 30;
      cats.push({ ...c, size: c.varied_n, short: c.name.split(" / ")[0], x, y, fx: x, fy: y });
    });
    const maxSize = d3.max(cats, (c) => c.size);
    cats.forEach((c) => (c.fs = 10 + 6 * (c.size / maxSize) ** 0.8));
    catBy = Object.fromEntries(cats.map((c) => [c.code, c]));
    links = data.graph.links.map((l) => ({ ...l, s: catBy[l.a], t: catBy[l.b] }));

    const rand = d3.randomLcg(3);
    papers = data.papers.map((p) => {
      const mine = p.varied.map((c) => catBy[c]).filter(Boolean);
      const x = mine.length ? d3.mean(mine, (c) => c.x) : NONE.x, y = mine.length ? d3.mean(mine, (c) => c.y) : NONE.y;
      return { ...p, cats: mine, parts: [...new Set(p.varied.map((c) => info[c].part))], x: x + (rand() - 0.5) * 24, y: y + (rand() - 0.5) * 24 };
    });
    byId = Object.fromEntries(papers.map((p) => [p.id, p]));
    const spokes = papers.flatMap((p) => p.cats.map((c) => ({ source: p, target: c, k: p.cats.length })));
    const sim = d3.forceSimulation([...cats, ...papers]).randomSource(rand)
      .force("link", d3.forceLink(spokes).distance((l) => catR(l.target) + 16 + 6 * l.k).strength((l) => 0.6 / l.k))
      .force("collide", d3.forceCollide((d) => (d.fx != null ? catR(d) + 4 : 5.2)).iterations(2))
      .force("nx", d3.forceX(NONE.x).strength((d) => (d.cats && !d.cats.length ? 0.5 : 0)))
      .force("ny", d3.forceY(NONE.y).strength((d) => (d.cats && !d.cats.length ? 0.5 : 0)))
      .stop();
    d3.range(320).forEach(() => sim.tick());
    parts.forEach((p) => {   // label position: centre of the component's categories
      const cs = cats.filter((c) => c.part === p.name);
      p.x = d3.mean(cs, (c) => c.x); p.y = d3.mean(cs, (c) => c.y) - 6;
      p.varied = new Set(papers.filter((x) => x.parts.includes(p.name)).map((x) => x.id));
    });
  }

  /* ---------------- map drawing (once) ---------------- */
  function draw() {
    const wmax = d3.max(links, (l) => l.n) || 1;
    const curve = (a, b) => {
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, vx = b.x - a.x, vy = b.y - a.y;
      return `M${a.x},${a.y} Q${mx - 0.18 * vy},${my + 0.18 * vx} ${b.x},${b.y}`;
    };
    L.links.selectAll("path").data(links).join("path").attr("class", "pm-link")
      .attr("d", (l) => curve(l.s, l.t))
      .attr("stroke", (l) => (l.s.part === l.t.part ? l.s.colour : d3.interpolateRgb(l.s.colour, l.t.colour)(0.5)))
      .attr("stroke-width", (l) => 0.4 + 3.2 * (l.n / wmax) ** 1.2)
      .style("--o", (l) => (l.s.part === l.t.part ? 0.16 : 0.08) + 0.45 * (l.n / wmax));

    L.cats.selectAll("circle").data(cats).join("circle").attr("class", "pm-cat")
      .attr("cx", (c) => c.x).attr("cy", (c) => c.y).attr("r", catR).attr("fill", (c) => c.colour)
      .on("pointerenter", (e, c) => { hoverCat(c.code); showTip(e, `<b>${esc(c.name)}</b><br>${c.varied_n} studies vary it · ${c.fixed_n} keep it fixed`); })
      .on("pointermove", moveTip)
      .on("pointerleave", () => { hoverCat(null); hideTip(); })
      .on("click", (e, c) => selectCat(c.code, true));

    L.dots.selectAll("circle").data(papers, (p) => p.id).join("circle").attr("class", "pm-dot")
      .attr("cx", (p) => p.x).attr("cy", (p) => p.y).attr("r", 4);
    // larger invisible targets so small dots are easy to hover
    L.hits.selectAll("circle").data(papers, (p) => p.id).join("circle").attr("class", "pm-hit")
      .attr("cx", (p) => p.x).attr("cy", (p) => p.y).attr("r", 7)
      .on("pointerenter", (e, p) => { hoverPaper(p.id); showTip(e, `${esc(p.title)}<br><span>${esc(p.authors)} · ${p.year} · ${esc(p.type)}</span>`); })
      .on("pointermove", moveTip)
      .on("pointerleave", () => { hoverPaper(null); hideTip(); })
      .on("click", (e, p) => selectPaper(p.id, false));

    L.catLabels.selectAll("text").data(cats).join("text").attr("class", (c) => `pm-catlabel${c.size >= 20 ? " is-big" : ""}`)
      .attr("x", (c) => c.x).attr("y", (c) => c.y + catR(c) + 11).attr("text-anchor", "middle")
      .attr("font-size", (c) => c.fs).text((c) => c.short);
    L.partLabels.append("text").attr("class", "pm-nonelabel").attr("x", NONE.x).attr("y", NONE.y + 30)
      .attr("text-anchor", "middle").attr("font-size", 11).text("Vary no category");

    legend.innerHTML = parts.map((c) => `<span><i style="background:${c.colour}"></i>${esc(c.name)}</span>`).join("");
  }

  /* ---------------- map state ---------------- */
  // focus = {cats, papers, fixed, spokesOf, cat}; null = everything at rest
  function focusOf(catCode, paperId) {
    if (paperId) {
      const p = byId[paperId];
      return { cats: new Set(p.varied), papers: new Set([p.id]), fixed: new Set(), spokesOf: p.id };
    }
    if (catCode) {
      const ps = papers.filter((p) => p.varied.includes(catCode));
      const fixed = showFixed.checked ? papers.filter((p) => p.fixed.includes(catCode)) : [];
      return { cats: new Set([catCode]), papers: new Set(ps.map((p) => p.id)), fixed: new Set(fixed.map((p) => p.id)), spokesOf: null, cat: catCode };
    }
    if (sel.part === "__none") {
      return { cats: new Set(), papers: new Set(papers.filter((p) => !p.varied.length).map((p) => p.id)), fixed: new Set(), spokesOf: null };
    }
    if (sel.part) {
      const part = parts.find((p) => p.name === sel.part);
      return { cats: new Set(part.cats), papers: part.varied, fixed: new Set(), spokesOf: null };
    }
    return null;
  }

  function paint(f) {
    const vis = new Set(filtered().map((p) => p.id));
    const filt = filtersOn();
    L.dots.selectAll("circle")
      .classed("is-dim", (p) => (filt && !vis.has(p.id)) || (f && !f.papers.has(p.id) && !f.fixed.has(p.id)))
      .classed("is-on", (p) => !!f && f.papers.has(p.id) && (!filt || vis.has(p.id)))
      .classed("is-hollow", (p) => !!f && f.fixed.has(p.id) && !f.papers.has(p.id))
      .classed("is-sel", (p) => p.id === sel.paper)
      .attr("r", (p) => (p.id === sel.paper ? 7 : f && f.papers.has(p.id) ? 5 : 4));
    L.cats.selectAll("circle").classed("is-dim", (c) => !!f && !f.cats.has(c.code)).classed("is-sel", (c) => c.code === sel.cat);
    L.catLabels.selectAll("text").classed("is-dim", (c) => !!f && !f.cats.has(c.code)).classed("is-show", (c) => !!f && f.cats.has(c.code));
    L.partLabels.selectAll("text.pm-partlabel").classed("is-dim", () => !!f);
    L.links.selectAll("path").classed("is-dim", () => !!f)
      .classed("is-on", (l) => !!f && !!f.cat && (l.a === f.cat || l.b === f.cat));
    const sp = f && f.spokesOf ? byId[f.spokesOf].cats.map((c) => ({ p: byId[f.spokesOf], c })) : [];
    L.spokes.selectAll("line").data(sp).join("line").attr("class", "pm-spoke")
      .attr("x1", (d) => d.p.x).attr("y1", (d) => d.p.y).attr("x2", (d) => d.c.x).attr("y2", (d) => d.c.y).attr("stroke", (d) => d.c.colour);
  }

  const restFocus = () => focusOf(sel.cat, sel.paper);
  function hoverCat(code) { paint(code ? focusOf(code, null) : restFocus()); }
  function hoverPaper(id) { paint(id ? focusOf(null, id) : restFocus()); }

  /* ---------------- list ---------------- */
  function paperRow(p, fixed = false) {
    return `<li><button type="button" data-paper="${p.id}" class="pm-paper${fixed ? " is-fixed" : ""}${sel.paper === p.id ? " is-sel" : ""}">
      <span class="t">${esc(p.title)}</span>
      <span class="m">${esc(p.authors)} · ${p.year} · ${esc(p.domain)}${fixed ? " · keeps it fixed" : ""}</span></button></li>`;
  }

  function catCard(code, vis) {
    const c = info[code];
    const open = sel.open.has(code);
    const ps = papers.filter((p) => p.varied.includes(code) && vis.has(p.id));
    const fx = showFixed.checked ? papers.filter((p) => p.fixed.includes(code) && vis.has(p.id)) : [];
    return `<article class="pm-cat-card${sel.cat === code ? " is-sel" : ""}${open ? " is-open" : ""}" style="--c:${c.colour}">
      <button type="button" class="pm-cat-head" data-cat="${code}" aria-expanded="${open}">
        <span class="pm-cat-name"><span class="pm-caret" aria-hidden="true">${open ? "▾" : "▸"}</span>${esc(c.name)}</span>
        <span class="pm-count-chip">${c.varied_n}</span>
      </button>
      ${open ? `<ul class="pm-papers">${ps.map((p) => paperRow(p)).join("")}${fx.map((p) => paperRow(p, true)).join("")}${ps.length + fx.length ? "" : "<li class='pm-empty'>No study matches the filters.</li>"}</ul>` : ""}
    </article>`;
  }

  function renderList() {
    const vis = new Set(filtered().map((p) => p.id));
    if (filtersOn()) {   // flat list of matching studies
      const rows = papers.filter((p) => vis.has(p.id)).sort((a, b) => b.year - a.year || a.title.localeCompare(b.title));
      results.innerHTML = `<p class="pm-count"><b>${rows.length}</b> of ${papers.length} studies match</p><ul class="pm-papers flat">${rows.map((p) => paperRow(p)).join("")}</ul>`;
      return;
    }
    const none = papers.filter((p) => !p.varied.length);
    results.innerHTML = parts.map((p) => {
      const open = sel.part === p.name;
      const e = p.effect || {};
      return `<article class="pm-part${open ? " is-open" : ""}" style="--c:${p.colour}">
        <button type="button" class="pm-part-head" data-part="${esc(p.name)}" aria-expanded="${open}">
          <span class="pm-part-name"><span class="pm-caret" aria-hidden="true">${open ? "▾" : "▸"}</span>${esc(p.name)}</span>
          <span class="pm-count-chip">${p.varied.size}</span>
        </button>
        ${open ? `<div class="pm-cat-grid">${p.cats.map((c) => catCard(c, vis)).join("")}</div>` : ""}
      </article>`;
    }).join("") + `<article class="pm-part${sel.part === "__none" ? " is-open" : ""}" style="--c:#9aa5b1">
        <button type="button" class="pm-part-head" data-part="__none" aria-expanded="${sel.part === "__none"}">
          <span class="pm-part-name"><span class="pm-caret" aria-hidden="true">${sel.part === "__none" ? "▾" : "▸"}</span>Vary no category</span>
          <span class="pm-count-chip">${none.length}</span>
        </button>
        ${sel.part === "__none" ? `<ul class="pm-papers">${none.map((p) => paperRow(p)).join("")}</ul>` : ""}
      </article>`;
  }

  function renderBanner() {
    const nums = (n, acc, cost) => [`${n} studies vary it`,
      acc != null ? `success ${signed(acc)} pts` : "", cost != null ? `cost ${signed(cost, "%")}` : ""].filter(Boolean).join(" · ");
    let head = "", sub = "";
    if (sel.cat) {
      const c = info[sel.cat];
      head = `<b>${esc(c.name)}</b> · ${nums(c.varied_n, c.acc, c.cost)}`;
      sub = `${esc(c.part)}: ${esc(c.what)}`;
    } else if (sel.part === "__none") {
      head = `<b>Vary no category</b> · ${papers.filter((p) => !p.varied.length).length} studies`;
      sub = "These studies keep the whole harness fixed.";
    } else if (sel.part) {
      const p = parts.find((x) => x.name === sel.part), e = p.effect || {};
      head = `<b>${esc(p.name)}</b> · ${nums(p.varied.size, e.median, e.cost)}`;
      sub = esc(p.about);
    }
    banner.hidden = !head;
    banner.innerHTML = head ? `<div>${head}<span>${sub}</span></div><button type="button" class="pm-clear">× Clear</button>` : "";
  }

  function refresh() { renderList(); renderBanner(); paint(restFocus()); }

  /* ---------------- selection ---------------- */
  function selectPart(name) {
    sel.part = sel.part === name ? null : name;
    sel.cat = null; sel.paper = null; card.hidden = true;
    refresh();
    if (sel.part === "__none") zoomTo(papers.filter((p) => !p.varied.length), 2.5);
    else if (sel.part) zoomTo(parts.find((p) => p.name === sel.part).cats.map((c) => catBy[c]).filter(Boolean));
    else fit();
  }

  function selectCat(code, fromMap) {
    const same = sel.cat === code;
    sel.cat = same ? null : code;
    sel.paper = null; card.hidden = true;
    if (!same) { sel.part = info[code].part; sel.open.add(code); }
    refresh();
    if (!same) {
      zoomTo([catBy[code], ...papers.filter((p) => p.varied.includes(code))]);
      if (fromMap) results.querySelector(`[data-cat="${code}"]`)?.scrollIntoView({ block: "start", behavior: "smooth" });
    }
  }

  function selectPaper(id, centre) {
    const p = byId[id];
    sel.paper = id;
    card.hidden = false;
    const tag = (code) => `<span class="tag" style="--tag:${info[code].colour}" title="${esc(info[code].part)}">${esc(info[code].name)}</span>`;
    card.innerHTML = `<button class="close" type="button" aria-label="Close">×</button>
      <h3>${esc(p.title)}</h3>
      <p class="meta">${esc(p.authors)} · ${p.year}</p>
      <dl>
        <dt>Venue</dt><dd>${esc(p.venue || "—")}</dd>
        <dt>Status</dt><dd>${esc(p.status)}</dd>
        <dt>Domain</dt><dd>${esc(p.domain)}</dd>
        <dt>Study type</dt><dd>${esc(p.type)}</dd>
        <dt>Varies</dt><dd class="tags">${p.varied.map(tag).join("") || "No harness category"}</dd>
        ${p.fixed.length ? `<dt>Keeps fixed</dt><dd class="tags">${p.fixed.map(tag).join("")}</dd>` : ""}
      </dl>
      ${p.link ? `<a class="open" href="${esc(p.link)}" target="_blank" rel="noopener">Open paper ↗</a>` : ""}`;
    card.querySelector(".close").addEventListener("click", () => { sel.paper = null; card.hidden = true; refresh(); });
    results.querySelectorAll(".pm-paper.is-sel").forEach((b) => b.classList.remove("is-sel"));
    results.querySelectorAll(`[data-paper="${id}"]`).forEach((b) => b.classList.add("is-sel"));
    paint(restFocus());
    if (centre) zoomTo([p, ...p.cats], 2.2);
  }

  /* ---------------- zoom helpers ---------------- */
  function zoomTo(nodes, maxK = 3, duration = 600) {
    if (!nodes.length) return;
    const { width, height } = stage.getBoundingClientRect();
    const x0 = d3.min(nodes, (n) => n.x) - 60, x1 = d3.max(nodes, (n) => n.x) + 60;
    const y0 = d3.min(nodes, (n) => n.y) - 60, y1 = d3.max(nodes, (n) => n.y) + 60;
    const k = Math.min(maxK, 0.92 * Math.min(width / (x1 - x0), (height - 150) / (y1 - y0)));
    const t = d3.zoomIdentity.translate(width / 2 - (k * (x0 + x1)) / 2, 60 + (height - 150) / 2 - (k * (y0 + y1)) / 2).scale(k);
    (duration ? svg.transition().duration(duration) : svg).call(zoom.transform, t);
  }
  const all = () => [...cats, ...papers, { x: NONE.x, y: NONE.y + 30 }];
  const fit = (duration = 600) => zoomTo(all(), 1.6, duration);

  /* ---------------- tooltip ---------------- */
  function showTip(e, html) { tip.innerHTML = html; tip.hidden = false; moveTip(e); }
  function moveTip(e) {
    const r = stage.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    let x = e.clientX - r.left + 14, y = e.clientY - r.top + 14;
    if (x + w > r.width - 8) x = e.clientX - r.left - w - 14;
    if (y + h > r.height - 8) y = e.clientY - r.top - h - 14;
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  }
  function hideTip() { tip.hidden = true; }

  /* ---------------- boot ---------------- */
  d3.json("data/map.json").then((json) => {
    data = json;
    layout();
    draw();
    const uniq = (f) => [...new Set(data.papers.map(f))].filter(Boolean);
    const fill = (s, vals) => vals.forEach((v) => s.insertAdjacentHTML("beforeend", `<option value="${esc(v)}">${esc(v)}</option>`));
    fill(selects.domain, uniq((p) => p.domain).sort());
    fill(selects.type, uniq((p) => p.type).sort());
    fill(selects.year, uniq((p) => p.year).sort((a, b) => b - a));
    fill(selects.status, ["Conference", "Journal", "Workshop", "Preprint only"].filter((s) => uniq((p) => p.status).includes(s)));
    refresh();
    requestAnimationFrame(() => requestAnimationFrame(() => fit(0)));
    let rt;
    window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => fit(0), 150); });
  });

  results.addEventListener("click", (e) => {
    const part = e.target.closest("[data-part]");
    const cat = e.target.closest("[data-cat]");
    const paper = e.target.closest("[data-paper]");
    if (paper) return selectPaper(paper.dataset.paper, true);
    if (cat) {
      const code = cat.dataset.cat;
      if (sel.open.has(code) && sel.cat === code) { sel.open.delete(code); sel.cat = null; refresh(); return; }
      return selectCat(code, false);
    }
    if (part) return selectPart(part.dataset.part);
  });
  results.addEventListener("pointerover", (e) => {
    const c = e.target.closest("[data-cat]"), p = e.target.closest("[data-paper]");
    if (p) hoverPaper(p.dataset.paper); else if (c) hoverCat(c.dataset.cat);
  });
  results.addEventListener("pointerleave", () => paint(restFocus()));
  banner.addEventListener("click", (e) => {
    if (!e.target.closest(".pm-clear")) return;
    sel.part = sel.cat = sel.paper = null; card.hidden = true; refresh(); fit();
  });
  Object.values(selects).forEach((s) => s.addEventListener("change", refresh));
  showFixed.addEventListener("change", refresh);
  let qt;
  search.addEventListener("input", () => { clearTimeout(qt); qt = setTimeout(refresh, 120); });
  svg.on("click", (e) => { if (e.target === svg.node() && sel.paper) { sel.paper = null; card.hidden = true; refresh(); } });
  document.getElementById("zoom-in").addEventListener("click", () => svg.transition().call(zoom.scaleBy, 1.4));
  document.getElementById("zoom-out").addEventListener("click", () => svg.transition().call(zoom.scaleBy, 1 / 1.4));
  document.getElementById("zoom-fit").addEventListener("click", () => fit());
})();
