// Wall Street Toolkit frontend: plain JavaScript, no build step.
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (v, d = 2) => (v == null || isNaN(v) ? "–" : (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }));
const mm = (v) => money(v / 1e6, 0) + "M";
const big = (v) => (v >= 1e12 ? money(v / 1e12) + "T" : v >= 1e9 ? money(v / 1e9) + "B" : v >= 1e6 ? money(v / 1e6, 0) + "M" : money(v, 0));
const pct = (v, d = 1, sign = false) => (v == null || isNaN(v) ? "–" : (sign && v > 0 ? "+" : "") + (v * 100).toFixed(d) + "%");
const cls = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "muted");
const tag = (label) => `<span class="tag ${esc(String(label).split(" ")[0])}">${esc(label)}</span>`;
const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");

async function api(path, body) {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : `Request failed (${res.status})`);
  return data;
}

function busy(out, form, msg) {
  out.innerHTML = `<p class="loading">${esc(msg)}</p>`;
  form.querySelector("button[type=submit]").disabled = true;
}
function done(form) { form.querySelector("button[type=submit]").disabled = false; }
function fail(out, e) { out.innerHTML = `<div class="error">${esc(e.message)}</div>`; }

// ------------------------------------------------------------------ tabs + status
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));
function switchTab(name) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
}
let lastSymbol = "";
function shareSymbol(sym) {
  lastSymbol = sym;
  document.querySelectorAll("input[name=symbol]").forEach((i) => {
    if (i.value) return;
    i.value = sym;
    if (i.form?.dataset.form === "earnings") loadCalls();
  });
}

api("/api/status").then((s) => {
  $("#status").innerHTML =
    `<span><i class="dot" style="background:${s.is_demo ? "var(--warn)" : "var(--pos)"}"></i>${esc(s.data_source)}</span>` +
    `<span><i class="dot" style="background:${s.ai_enabled ? "var(--pos)" : "var(--muted)"}"></i>AI ${s.ai_enabled ? "on" : "off"}</span>`;
  $("#demo-banner").hidden = !s.is_demo;
}).catch(() => ($("#status").textContent = "Backend not reachable"));

// ------------------------------------------------------------------ 1. research
$("[data-form=research]").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const form = ev.target, out = $("#research-out"), sym = form.symbol.value.trim().toUpperCase();
  busy(out, form, `Pulling news, ratings and announcements for ${sym}…`);
  try { const r = await api(`/api/research/${encodeURIComponent(sym)}`); shareSymbol(r.symbol); renderResearch(r); }
  catch (e) { fail(out, e); } finally { done(form); }
});

function renderResearch(r) {
  const p = r.profile, a = r.analyst || {}, d = r.derived || {}, b = r.brief || {};
  const errs = Object.entries(r.errors || {}).map(([k, v]) => `<p class="note">${esc(k)} unavailable: ${esc(v)}</p>`).join("");
  $("#research-out").innerHTML = `
  <div class="grid">
    <div class="card span-12">
      <div class="hero">
        <div><h2>${esc(p.name)} <span class="muted">${esc(p.symbol)}</span></h2>
          <div class="sub">${esc([p.exchange, p.sector, p.industry].filter(Boolean).join(" · "))}</div></div>
        <div><span class="big">${money(p.price)}</span><span class="chg ${cls(p.change_pct)}">${p.change_pct > 0 ? "+" : ""}${(+p.change_pct || 0).toFixed(2)}%</span></div>
      </div>
      <dl class="kv" style="margin-top:14px;max-width:520px">
        <dt>Market cap</dt><dd>${big(p.market_cap)}</dd><dt>Beta</dt><dd>${(+p.beta || 0).toFixed(2)}</dd>
        ${p.ceo ? `<dt>CEO</dt><dd>${esc(p.ceo)}</dd>` : ""}${p.employees ? `<dt>Employees</dt><dd>${Number(p.employees).toLocaleString()}</dd>` : ""}
      </dl>
      ${p.description ? `<p class="desc">${esc(p.description)}</p>` : ""}
    </div>

    <div class="card span-12">
      <h3>Brief ${tag(b.mode === "ai" ? "ai" : "rules")}</h3>
      ${b.headline ? `<p style="margin:0 0 10px;font-weight:600">${esc(b.headline)}</p>` : ""}
      <ul class="points">${(b.takeaways || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
      ${b.bull_points?.length ? `<div class="cols3" style="margin-top:16px">
        <div><h3 class="pos">Bull case</h3><ul class="points">${b.bull_points.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>
        <div><h3 class="neg">Bear case</h3><ul class="points">${b.bear_points.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>
        <div><h3>Watch</h3><ul class="points">${b.watch_list.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div></div>` : ""}
    </div>

    <div class="card span-5">
      <h3>Analyst ratings</h3>${ratingsBlock(a, d, p.price)}
    </div>
    <div class="card span-7">
      <h3>Recent rating changes</h3>
      ${(a.recent_actions || []).length ? `<div class="scroll"><table>
        <tr><th>Date</th><th>Firm</th><th>Action</th><th>Rating</th></tr>
        ${a.recent_actions.slice(0, 10).map((x) => `<tr><td>${esc(x.date)}</td><td class="txt">${esc(x.firm)}</td>
          <td class="${x.action.includes("up") ? "pos" : x.action.includes("down") ? "neg" : "muted"}">${esc(x.action || "–")}</td>
          <td class="txt">${x.from && x.from !== x.to ? esc(x.from) + " → " : ""}${esc(x.to)}</td></tr>`).join("")}
      </table></div>` : `<p class="empty">No recent rating changes.</p>`}
    </div>

    <div class="card span-7"><h3>Latest news</h3>${feed(r.news)}</div>
    <div class="card span-5"><h3>Company announcements</h3>${feed(r.announcements)}</div>
  </div>${errs}`;
}

function ratingsBlock(a, d, price) {
  let html = "";
  const c = a.consensus;
  if (c) {
    const parts = [["Strong buy", c.strong_buy, "#1f9d6b"], ["Buy", c.buy, "#3ecf8e"], ["Hold", c.hold, "#8a99b0"], ["Sell", c.sell, "#f0646c"], ["Strong sell", c.strong_sell, "#b0303a"]];
    const tot = parts.reduce((s, x) => s + x[1], 0) || 1;
    html += `<div style="display:flex;justify-content:space-between;align-items:baseline"><span class="big" style="font-size:22px">${esc(c.label || "–")}</span>
      <span class="muted" style="font-size:12px">${tot} analysts</span></div>
      <div class="stack">${parts.map(([, n, col]) => `<div style="width:${(n / tot) * 100}%;background:${col}"></div>`).join("")}</div>
      <div class="legend">${parts.map(([l, n, col]) => `<span><i style="background:${col}"></i>${l} ${n}</span>`).join("")}</div>`;
  }
  const t = a.price_target;
  if (t && t.high > t.low) {
    const lo = Math.min(t.low, price), hi = Math.max(t.high, price), pos = (v) => ((v - lo) / (hi - lo || 1)) * 100;
    html += `<h3 style="margin-top:22px">Price targets</h3>
      <div class="range"><div class="track"></div>
        <div class="mk" style="left:${pos(price)}%;color:var(--text)"><span>Now ${money(price)}</span></div>
        <div class="mk" style="left:${pos(t.consensus)}%;color:var(--accent);top:auto;bottom:-8px"></div></div>
      <div class="range-ends"><span>Low ${money(t.low)}</span><span style="color:var(--accent)">Consensus ${money(t.consensus)}
        <b class="${cls(d.upside_to_consensus)}">(${pct(d.upside_to_consensus, 1, true)})</b></span><span>High ${money(t.high)}</span></div>`;
  }
  if (d.upgrades_90d != null) html += `<p class="note">Last 90 days: <span class="pos">${d.upgrades_90d} upgrade(s)</span>, <span class="neg">${d.downgrades_90d} downgrade(s)</span></p>`;
  return html || `<p class="empty">No analyst data available.</p>`;
}

function feed(items) {
  if (!items || !items.length) return `<p class="empty">Nothing available.</p>`;
  return `<ul class="feed">${items.map((n) => {
    const u = safeUrl(n.url);
    const title = u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(n.title)}</a>` : esc(n.title);
    return `<li>${title}<div class="meta">${esc(n.date)}${n.source ? " · " + esc(n.source) : ""}</div></li>`;
  }).join("")}</ul>`;
}

// ------------------------------------------------------------------ 2. model builder
let currentModel = null;
$("[data-form=model]").addEventListener("submit", (ev) => { ev.preventDefault(); buildModel(ev.target.symbol.value.trim().toUpperCase(), null); });

async function buildModel(sym, overrides) {
  const form = $("[data-form=model]"), out = $("#model-out");
  busy(out, form, overrides ? "Rebuilding with your assumptions…" : `Pulling financials and building the ${sym} model…`);
  try { currentModel = await api("/api/model", { symbol: sym, overrides }); shareSymbol(currentModel.symbol); renderModel(currentModel); }
  catch (e) { fail(out, e); } finally { done(form); }
}

function renderModel(m) {
  const a = m.assumptions, v = m.valuation, p = m.profile;
  const pctIn = (k, label, val) => `<label>${label}<input data-k="${k}" type="number" step="0.1" value="${(val * 100).toFixed(2)}" /></label>`;
  const years = m.historicals.map((h) => h.year), lastY = +years[years.length - 1] || new Date().getFullYear() - 1;
  const proj = v.rows;
  const hist = m.historicals;

  $("#model-out").innerHTML = `
  <div class="grid">
    <div class="card span-12">
      <div class="hero"><div><h2>${esc(p.name)} <span class="muted">${esc(p.symbol)}</span></h2>
        <div class="sub">5-year DCF · ${esc(m.source)}</div></div>
        <a class="btn" href="/api/model/download/${encodeURIComponent(m.file)}">Download Excel model</a></div>
      <div class="tiles" style="margin-top:16px">
        <div class="tile"><div class="l">Implied value / share</div><div class="v">${money(v.implied_price)}</div></div>
        <div class="tile"><div class="l">Current price</div><div class="v">${money(a.price)}</div></div>
        <div class="tile"><div class="l">Upside / downside</div><div class="v ${cls(v.upside)}">${pct(v.upside, 1, true)}</div></div>
        <div class="tile"><div class="l">WACC · terminal g</div><div class="v" style="font-size:18px">${pct(v.wacc)} · ${pct(v.terminal_growth)}</div></div>
      </div>
    </div>

    <div class="card span-12">
      <h3>Assumptions <span class="muted" style="text-transform:none;letter-spacing:0">(all in %, except beta)</span></h3>
      <div class="assume" id="assume">
        ${pctIn("ebit_margin", "EBIT margin", a.ebit_margin)}${pctIn("tax_rate", "Tax rate", a.tax_rate)}
        ${pctIn("da_pct", "D&A % revenue", a.da_pct)}${pctIn("capex_pct", "Capex % revenue", a.capex_pct)}
        ${pctIn("nwc_pct", "NWC % of Δrevenue", a.nwc_pct)}${pctIn("risk_free", "Risk-free rate", a.risk_free)}
        <label>Beta<input data-k="beta" type="number" step="0.05" value="${a.beta}" /></label>
        ${pctIn("erp", "Equity risk premium", a.erp)}${pctIn("cost_of_debt", "Pre-tax cost of debt", a.cost_of_debt)}
        ${pctIn("terminal_growth", "Terminal growth", a.terminal_growth)}
        <label>WACC override<input data-k="wacc_override" type="number" step="0.1" placeholder="auto ${(wacc(a) * 100).toFixed(2)}" value="${a.wacc_override ? (a.wacc_override * 100).toFixed(2) : ""}" /></label>
      </div>
      <div class="growth-row">${a.growth.map((g, i) => `<label class="muted" style="font-size:12px;display:grid;gap:4px">Growth ${lastY + i + 1}E
        <input data-g="${i}" type="number" step="0.1" value="${(g * 100).toFixed(2)}" /></label>`).join("")}</div>
      <div class="actions"><button class="btn" id="rebuild">Rebuild model</button><button class="btn ghost" id="reset">Reset to defaults</button></div>
    </div>

    <div class="card span-12"><h3>Projections ($M)</h3><div class="scroll"><table>
      <tr><th></th>${hist.slice(-2).map((h) => `<th>${esc(h.year)}A</th>`).join("")}${proj.map((r, i) => `<th>${lastY + i + 1}E</th>`).join("")}</tr>
      ${projRow("Revenue", hist.slice(-2).map((h) => h.revenue / 1e6), proj.map((r) => r.revenue), true)}
      ${projRow("EBIT", hist.slice(-2).map((h) => h.operating_income / 1e6), proj.map((r) => r.ebit))}
      ${projRow("NOPAT", ["", ""], proj.map((r) => r.nopat))}
      ${projRow("+ D&A", hist.slice(-2).map((h) => h.da / 1e6), proj.map((r) => r.da))}
      ${projRow("− Capex", hist.slice(-2).map((h) => -h.capex / 1e6), proj.map((r) => -r.capex))}
      ${projRow("− Δ NWC", ["", ""], proj.map((r) => -r.dnwc))}
      ${projRow("Free cash flow", hist.slice(-2).map((h) => h.fcf / 1e6), proj.map((r) => r.fcf), true)}
      ${projRow("PV of FCF", ["", ""], proj.map((r) => r.pv))}
    </table></div>
    <dl class="kv" style="max-width:420px;margin-top:14px">
      <dt>Sum of PV (FCF)</dt><dd>${money(v.sum_pv, 0)}M</dd><dt>PV of terminal value</dt><dd>${money(v.pv_tv, 0)}M</dd>
      <dt>Enterprise value</dt><dd>${money(v.ev, 0)}M</dd><dt>− Debt + cash</dt><dd>${money(-a.debt_mm + a.cash_mm, 0)}M</dd>
      <dt>Equity value</dt><dd>${money(v.equity, 0)}M</dd><dt>Terminal value % of EV</dt><dd>${pct(v.tv_share)}</dd></dl></div>

    <div class="card span-5"><h3>Scenarios</h3><table>
      <tr><th>Case</th><th>Growth</th><th>Margin</th><th>WACC</th><th>Value</th><th>vs price</th></tr>
      ${m.scenarios.map((s) => `<tr><td>${s.name}</td><td>${pct(s.growth_shift, 0, true)}</td><td>${pct(s.margin_shift, 0, true)}</td>
        <td>${pct(s.wacc)}</td><td>${money(s.implied_price)}</td><td class="${cls(s.upside)}">${pct(s.upside, 0, true)}</td></tr>`).join("")}
    </table><p class="note">Bull/bear shift every year's growth and the EBIT margin by the amounts shown and move WACC by 0.5 points.</p></div>

    <div class="card span-7"><h3>Sensitivity: value per share</h3><div class="scroll">${heatmap(m.sensitivity, a.price)}</div>
      <p class="note">Rows: WACC. Columns: terminal growth. Green is above today's price, red below.</p></div>

    <div class="card span-12"><h3>Risk breakdown ${m.ai_used ? tag("ai") : ""}</h3>
      ${m.risks.length ? m.risks.map((r) => `<div class="risk"><div>${tag(r.severity)}</div><div><b>${esc(r.risk)}
        <span class="muted" style="font-weight:400;font-size:12px">· ${esc(r.category)} · ${esc(r.source)}</span></b><p>${esc(r.detail)}</p></div></div>`).join("")
        : `<p class="empty">No quantitative red flags triggered.</p>`}
    </div>
  </div>`;

  $("#rebuild").addEventListener("click", () => buildModel(m.symbol, readOverrides()));
  $("#reset").addEventListener("click", () => buildModel(m.symbol, null));
}

function wacc(a) {
  const ke = a.risk_free + a.beta * a.erp, eq = a.price * a.shares_mm, we = eq + a.debt_mm ? eq / (eq + a.debt_mm) : 1;
  return we * ke + (1 - we) * a.cost_of_debt * (1 - a.tax_rate);
}

function readOverrides() {
  const o = {};
  document.querySelectorAll("#assume input").forEach((i) => {
    if (i.value === "") return;
    const n = parseFloat(i.value);
    if (!isNaN(n)) o[i.dataset.k] = i.dataset.k === "beta" ? n : n / 100;
  });
  o.growth = [...document.querySelectorAll("[data-g]")].map((i) => (parseFloat(i.value) || 0) / 100);
  return o;
}

function projRow(label, histVals, projVals, bold) {
  const f = (x) => (x === "" ? "" : money(x, 0));
  return `<tr class="${bold ? "total" : ""}"><td>${label}</td>${histVals.map((x) => `<td class="muted">${f(x)}</td>`).join("")}${projVals.map((x) => `<td>${f(x)}</td>`).join("")}</tr>`;
}

function heatmap(s, price) {
  const flat = s.grid.flat(), max = Math.max(...flat.map((x) => Math.abs(x / price - 1))) || 1;
  const color = (v) => {
    const u = v / price - 1, t = Math.min(1, Math.abs(u) / max) * 0.55;
    return u >= 0 ? `rgba(62,207,142,${t})` : `rgba(240,100,108,${t})`;
  };
  return `<table class="heat"><tr><th>WACC \\ g</th>${s.growth.map((g) => `<th style="text-align:center">${pct(g)}</th>`).join("")}</tr>
    ${s.grid.map((row, i) => `<tr><td>${pct(s.wacc[i])}</td>${row.map((v, j) =>
      `<td class="${i === 2 && j === 2 ? "base" : ""}" style="background:${color(v)}">${money(v)}</td>`).join("")}</tr>`).join("")}</table>`;
}

// ------------------------------------------------------------------ 3. earnings reviewer
const ef = $("[data-form=earnings]");
let tTimer;
ef.symbol.addEventListener("input", () => { clearTimeout(tTimer); tTimer = setTimeout(loadCalls, 500); });
async function loadCalls() {
  const sym = ef.symbol.value.trim().toUpperCase(), sel = ef.call;
  if (!sym) { sel.disabled = true; sel.innerHTML = `<option value="">Enter a ticker first</option>`; return; }
  sel.disabled = true; sel.innerHTML = `<option>Loading calls…</option>`;
  try {
    const r = await api(`/api/earnings/transcripts/${encodeURIComponent(sym)}`);
    if (!r.transcripts.length) { sel.innerHTML = `<option value="">${esc(r.error ? "Transcripts unavailable: paste one below" : "No calls found: paste one below")}</option>`; return; }
    sel.innerHTML = r.transcripts.map((t) => `<option value="${t.year}-${t.quarter}">Q${t.quarter} ${t.year}${t.date ? " · " + esc(t.date) : ""}</option>`).join("");
    sel.disabled = false;
  } catch { sel.innerHTML = `<option value="">Couldn't load calls: paste one below</option>`; }
}

ef.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const out = $("#earnings-out"), [year, quarter] = (ef.call.value || "-").split("-").map((x) => parseInt(x) || null);
  const body = { symbol: ef.symbol.value.trim(), year, quarter, transcript_text: ef.transcript_text.value, thesis: ef.thesis.value };
  busy(out, ef, "Reading the call and testing your thesis… this can take up to a minute.");
  try { renderEarnings(await api("/api/earnings/review", body)); } catch (e) { fail(out, e); } finally { done(ef); }
});

function renderEarnings(r) {
  const t = r.tone || {}, tv = r.thesis_verdict || {}, meta = r.meta || {};
  const list = (arr, fn) => (arr && arr.length ? arr.map(fn).join("") : `<p class="empty">None found.</p>`);
  $("#earnings-out").innerHTML = `
  <div class="grid">
    <div class="card span-8"><h3>${esc(meta.symbol || "")} ${esc(meta.label || "")} call ${tag(r.mode === "ai" ? "ai" : "rules")}</h3>
      <p style="margin:0">${esc(r.summary)}</p>
      ${r.truncated ? `<p class="note">The transcript was long, so only the first part was analyzed.</p>` : ""}
      ${r.ai_error ? `<p class="note warn">AI analysis failed (${esc(r.ai_error)}), showing basic analysis instead.</p>` : ""}
      ${meta.is_demo ? `<p class="note warn">Demo transcript: synthetic text for trying the tool.</p>` : ""}</div>
    <div class="card span-4"><h3>Management tone</h3><div class="big" style="font-size:22px">${esc(t.label)}</div>
      <div class="meter"><b style="left:${((+t.score || 0) + 1) * 50}%"></b></div>
      <p class="note" style="margin:0">${esc(t.explanation)}</p></div>

    <div class="card span-12"><h3>Thesis check</h3>
      ${r.thesis_check?.length ? `<p style="margin:0 0 12px">${tag(tv.label)} ${esc(tv.explanation)}</p>
        ${r.thesis_check.map((c) => `<div class="risk"><div>${tag(c.verdict)}</div><div><b>${esc(c.point)}</b>
          ${c.evidence ? `<blockquote>${esc(c.evidence)}</blockquote>` : ""}<p>${esc(c.explanation)}</p></div></div>`).join("")}`
        : `<p class="empty">Add your thesis above (one point per line) to test it against this call.</p>`}</div>

    <div class="card span-6"><h3>Key numbers</h3>${list(r.key_numbers, (k) =>
      `<div class="risk" style="grid-template-columns:1fr"><div>${k.metric ? `<b>${esc(k.metric)}: <span class="pos">${esc(k.value)}</span></b>` : ""}<p>${esc(k.context)}</p></div></div>`)}</div>
    <div class="card span-6"><h3>Guidance</h3>${list(r.guidance, (g) =>
      `<div class="risk"><div>${tag(g.direction || "Unclear")}</div><div>${g.item ? `<b>${esc(g.item)}</b>` : ""}<p>${esc(g.detail)}</p></div></div>`)}</div>

    <div class="card span-6"><h3>What management actually said</h3>${list(r.management_claims, (c) =>
      `<div class="risk"><div>${tag(c.read || "Hedged")}</div><div><b>${esc(c.claim)}</b>${c.quote ? `<blockquote>“${esc(c.quote)}”</blockquote>` : ""}</div></div>`)}</div>
    <div class="card span-6"><h3>Red flags</h3>${r.red_flags?.length ? `<ul class="points">${r.red_flags.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="empty">None found.</p>`}</div>

    <div class="card span-12"><h3>Q&amp;A highlights</h3>${list(r.qa_highlights, (q) =>
      `<div class="risk"><div>${q.evasive ? tag("Evasive") : tag("Answered")}</div><div><b>${esc(q.question)}</b><p>${esc(q.answer)}</p></div></div>`)}</div>

    <div class="card span-12"><h3>Follow-up questions to dig into</h3>${r.follow_up_questions?.length
      ? `<ul class="points">${r.follow_up_questions.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="empty">None.</p>`}</div>
  </div>`;
}
