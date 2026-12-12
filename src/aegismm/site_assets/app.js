/* AegisMM Inspector. Reads window.AEGIS (written by `python -m aegismm site`) and draws tables and SVG charts.
   Rule: no statistics are computed here. Every number comes from the evidence files; the only arithmetic is
   per-fill display arithmetic whose formula is printed next to the result. */
(function () {
  "use strict";
  const D = window.AEGIS;
  const $ = (id) => document.getElementById(id);
  if (!D) { document.querySelector("main").innerHTML = "<p class='callout bad'>data.js is missing or failed to load. Rebuild with <code>python -m aegismm site</code>.</p>"; return; }

  // ---------------------------------------------------------------- formatting
  const ok = (x) => x !== null && x !== undefined && !Number.isNaN(x);
  const f = (x, d = 1, sign = false) => !ok(x) ? "—" : (sign && x > 0 ? "+" : "") + Number(x).toFixed(d).replace("-", "−");
  const pct = (x, d = 0) => ok(x) ? (100 * x).toFixed(d) + "%" : "—";
  const cls = (x) => !ok(x) ? "" : x > 0 ? "pos" : x < 0 ? "neg" : "";
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  function table(cols, rows, rowCls) {
    const head = "<tr>" + cols.map((c) => `<th title="${esc(c.title || "")}">${esc(c.h)}</th>`).join("") + "</tr>";
    const body = rows.map((r, i) => `<tr class="${rowCls ? rowCls(r, i) : ""}">` + cols.map((c) => `<td class="${c.cls ? c.cls(r) : ""}">${c.v(r)}</td>`).join("") + "</tr>").join("");
    return `<table>${head}${body}</table>`;
  }
  const ORDER = ["idle", "s0", "s1", "s2", "s2_fee", "s3_alpha", "s3_loss", "s3", "s3_guarded", "s4", "s4_joint"];
  const byOrder = (names) => names.slice().sort((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b));

  // ---------------------------------------------------------------- SVG helpers
  const lin = (d0, d1, r0, r1) => (x) => r0 + ((x - d0) / ((d1 - d0) || 1)) * (r1 - r0);
  function pathOf(xs, ys, sx, sy, step) {
    let p = "", pen = false;
    for (let i = 0; i < xs.length; i++) {
      if (!ok(ys[i])) { pen = false; continue; }
      const X = sx(xs[i]).toFixed(1), Y = sy(ys[i]).toFixed(1);
      if (!pen) { p += `M${X},${Y}`; pen = true; }
      else if (step) p += `H${X}V${Y}`; else p += `L${X},${Y}`;
    }
    return p;
  }
  function niceStep(span, n) {
    const raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    return [1, 2, 5, 10].map((m) => m * mag).find((x) => x >= raw) || raw;
  }
  function yAxis(sy, lo, hi, x0, x1, n = 4, d = 0) {
    let s = "";
    const step = niceStep(hi - lo, n);
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) {
      const y = sy(v).toFixed(1);
      s += `<line x1="${x0}" x2="${x1}" y1="${y}" y2="${y}" stroke="var(--grid)"/><text x="${x0 - 4}" y="${+y + 4}" text-anchor="end">${f(v, d)}</text>`;
    }
    return s;
  }

  // ---------------------------------------------------------------- verdict
  function renderVerdict() {
    const v = D.verdict, p = v.primary;
    const inc0 = p.ci_seed_cluster[0] <= 0 && p.ci_seed_cluster[1] >= 0 && p.ci_regime_stratified[0] <= 0 && p.ci_regime_stratified[1] >= 0;
    const head = inc0
      ? `<div class="callout"><b>Central hypothesis not supported.</b> With the forecast held fixed, adding the side-specific fill-conditioned loss changes P&amp;L by <b>${f(p.mean, 1, true)}</b> ticks (95% CI ${f(p.ci_seed_cluster[0], 1, true)} to ${f(p.ci_seed_cluster[1], 1, true)}, n=${p.n}). The interval includes zero.</div>`
      : `<div class="callout ${p.mean > 0 ? "ok" : "bad"}"><b>Primary contrast ${esc(p.a)} − ${esc(p.b)}:</b> ${f(p.mean, 1, true)} ticks (95% CI ${f(p.ci_seed_cluster[0], 1, true)} to ${f(p.ci_seed_cluster[1], 1, true)}, n=${p.n}).</div>`;
    const rows = [{ ...p, primary: true }].concat(v.secondary);
    const lim = Math.max(...rows.flatMap((r) => [Math.abs(r.ci_seed_cluster[0]), Math.abs(r.ci_seed_cluster[1]), Math.abs(r.ci_regime_stratified[0]), Math.abs(r.ci_regime_stratified[1])])) * 1.1;
    const W = 760, rowH = 26, L = 180, R = 230, H = rows.length * rowH + 34;
    const sx = lin(-lim, lim, L, W - R);
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Forest plot of paired differences">`;
    svg += `<line x1="${sx(0)}" x2="${sx(0)}" y1="6" y2="${H - 22}" stroke="var(--muted)" stroke-dasharray="3 3"/>`;
    [-lim, -lim / 2, 0, lim / 2, lim].forEach((t) => (svg += `<text x="${sx(t)}" y="${H - 6}" text-anchor="middle">${f(t, 0, true)}</text>`));
    rows.forEach((r, i) => {
      const y = 18 + i * rowH, c = r.primary ? "var(--fg)" : "var(--muted)";
      svg += `<text x="6" y="${y + 4}" style="fill:${c};font-weight:${r.primary ? 700 : 400}">${esc(r.a)} − ${esc(r.b)}</text>`;
      svg += `<line x1="${sx(r.ci_regime_stratified[0])}" x2="${sx(r.ci_regime_stratified[1])}" y1="${y}" y2="${y}" stroke="${c}" stroke-width="1"/>`;
      svg += `<line x1="${sx(r.ci_seed_cluster[0])}" x2="${sx(r.ci_seed_cluster[1])}" y1="${y}" y2="${y}" stroke="${c}" stroke-width="4" opacity="0.55"/>`;
      svg += `<circle cx="${sx(r.mean)}" cy="${y}" r="4" fill="${c}"/>`;
      const pv = r.primary ? `p=${f(r.p_seed_cluster, 3)} (primary)` : `Holm p=${f(r.p_holm, 3)}`;
      svg += `<text x="${W - R + 10}" y="${y + 4}">${f(r.mean, 1, true)} [${f(r.ci_seed_cluster[0], 1, true)}, ${f(r.ci_seed_cluster[1], 1, true)}]  ${pv}</text>`;
    });
    svg += "</svg>";
    $("verdict-body").innerHTML = head +
      `<p>Mean paired difference in terminal liquidation P&amp;L (ticks) on ${v.test_seeds.length} untouched test seeds × ${v.regimes.length} regimes (stress families never used for fitting or selection: ${v.stress_regimes.join(", ")}). Thick bar: seed-cluster 95% interval; thin bar: regime-stratified. The wider one governs.</p>` +
      svg + `<p class="note">Deployment candidate chosen on validation by the predeclared objective: <b>${esc(v.deployment_candidate)}</b>. ${esc(v.note)}</p>`;
  }

  // ---------------------------------------------------------------- policies
  function renderPolicies() {
    const P = D.policies, names = byOrder(Object.keys(P));
    const cols = [
      { h: "policy", v: (n) => `<b>${esc(n)}</b>` },
      { h: "mean", v: (n) => f(P[n].pnl_mean), cls: (n) => cls(P[n].pnl_mean) },
      { h: "median", v: (n) => f(P[n].pnl_median) },
      { h: "win %", v: (n) => pct(P[n].win_frac) },
      { h: "worst 5%", v: (n) => `${f(P[n].worst5_mean)} <span class="muted">n=${P[n].worst5_n}</span>`, title: "mean of the worst 5% of episodes, with the number of episodes behind it" },
      { h: "Sharpe-like", v: (n) => f(P[n].sharpe_like, 2), title: "mean / sd of episode P&L; not annualized" },
      { h: "fills", v: (n) => f(P[n].fills, 0) },
      { h: "RMS inv", v: (n) => f(P[n].rms_inv, 2) },
      { h: "max |q|", v: (n) => P[n].max_abs_inv },
      { h: "uptime", v: (n) => f(P[n].uptime, 2), title: "two-sided quoting time / eligible time" },
      { h: "max DD", v: (n) => f(P[n].max_dd) },
      { h: "violations", v: (n) => P[n].hard_violations + P[n].violation_events, cls: (n) => (P[n].hard_violations + P[n].violation_events ? "neg" : "pos") },
    ];
    $("policies-body").innerHTML = `<p>Terminal liquidation P&amp;L in ticks, score <code>${esc(P[names[0]].score_version)}</code>, ${P[names[0]].episodes} episodes per policy. Raw P&amp;L alone is not a ranking: read it with inventory, uptime and the Sharpe-like ratio.</p>` +
      table(cols, names, (n) => (n === D.verdict.deployment_candidate ? "hl" : "")) +
      `<h3>Markouts (5 s horizon)</h3><p class="note">Signed move after the fill (negative = adverse) and lot-weighted markout net of the maker fee.</p>` +
      table([{ h: "policy", v: (r) => esc(r.policy) }, { h: "side", v: (r) => `<span class="${r.side}">${r.side}</span>` },
        { h: "signed move", v: (r) => f(+r.signed_move, 3, true), cls: (r) => cls(+r.signed_move) },
        { h: "net markout / lot", v: (r) => f(+r.net_markout_lot_weighted, 3, true) },
        { h: "covered lots", v: (r) => `${r.covered_lots} / ${r.lots}` }],
        D.markouts.filter((r) => ["s2", "s2_fee", "s3_alpha", "s3", "s4_joint"].includes(r.policy)));
  }

  // ---------------------------------------------------------------- regimes
  function renderRegimes() {
    const pols = ["s2", "s2_fee", "s3_alpha", "s3_loss", "s3", "s3_guarded", "s4_joint"];
    const m = {}; D.by_regime.forEach((r) => { (m[r.regime] = m[r.regime] || { stress: r.stress_family === "True" })[r.policy] = +r.pnl_mean; });
    const regimes = Object.keys(m);
    const cols = [{ h: "regime", v: (g) => esc(g) + (m[g].stress ? ' <span class="warn">stress</span>' : "") }].concat(
      pols.map((p) => ({ h: p, v: (g) => f(m[g][p]), cls: (g) => (p === "s2_fee" || Math.abs(m[g][p] - m[g].s2_fee) < 0.05 ? "" : cls(m[g][p] - m[g].s2_fee)),
        title: "coloured by the difference to the matched baseline s2_fee in the same regime" })));
    $("regimes-body").innerHTML = `<p>Mean P&amp;L per regime (ticks). Green/red: better/worse than the matched baseline <code>s2_fee</code> in that regime. The forecast pays where the price trends and costs where it does not.</p>` + table(cols, regimes);
  }

  // ---------------------------------------------------------------- safety
  function renderSafety() {
    const R = D.risk, names = byOrder(Object.keys(R));
    const totalViol = names.reduce((a, n) => a + R[n].hard_violations + R[n].violation_events + R[n].integrity_incidents + R[n].unclean_shutdowns + R[n].unscorable, 0);
    const head = `<div class="callout ${totalViol ? "bad" : "ok"}">${totalViol ? `<b>${totalViol} safety events recorded.</b>` : "<b>No hard-limit breaches, invariant violations, integrity incidents, unclean shutdowns or unscorable episodes</b> on the holdout."} Invariant checks executed: ${names.reduce((a, n) => a + R[n].invariant_checks_total, 0).toLocaleString()}.</div>`;
    const t1 = table([{ h: "policy", v: (n) => esc(n) }, { h: "hard", v: (n) => R[n].hard_violations }, { h: "invariant", v: (n) => R[n].violation_events },
      { h: "integrity", v: (n) => R[n].integrity_incidents }, { h: "unclean stop", v: (n) => R[n].unclean_shutdowns }, { h: "unscorable", v: (n) => R[n].unscorable },
      { h: "unliquidated lots", v: (n) => R[n].unliquidated }, { h: "max |q|", v: (n) => R[n].max_abs_inv }, { h: "checks run", v: (n) => R[n].invariant_checks_total.toLocaleString() }], names);
    const arms = Object.keys(D.arms), apols = Object.keys(D.arms[arms[0]]);
    const t2 = table([{ h: "arm", v: (a) => esc(a) }].concat(apols.map((p) => ({ h: p, v: (a) => { const x = D.arms[a][p]; return `${f(x.pnl_mean)} <span class="muted">${x.hard_violations + x.violation_events ? "VIOLATION" : "max|q| " + x.max_abs_inv}</span>`; } }))), arms);
    $("safety-body").innerHTML = head + t1 + `<h3>Stress arms</h3><p class="note">Fee stress (zero, high, rebate), a tight limit (Q = 4) and injected faults (4 s of lost private messages plus 20% duplicate fills). Mean P&amp;L, ticks.</p>` + t2;
  }

  // ---------------------------------------------------------------- head-to-head
  function renderH2H() {
    const H = D.h2h;
    $("h2h-body").innerHTML = `<p>Frozen bundles against four rule-based opponents never used in tuning. Each row is ${H[0].matches} matches (seats swapped); interval clustered by (regime, seed); tie rule <code>${esc(H[0].tie_rule)}</code>. A positive mean with an even win count means a few large wins.</p>` +
      table([{ h: "bot", v: (r) => esc(r.bot.replace("bundle_", "")) }, { h: "opponent", v: (r) => esc(r.opponent) }, { h: "scenario", v: (r) => esc(r.scenario.replace(/_/g, " ")) },
        { h: "mean diff", v: (r) => f(r.mean_diff, 1, true), cls: (r) => cls(r.mean_diff) }, { h: "95% CI", v: (r) => `[${f(r.lo, 1, true)}, ${f(r.hi, 1, true)}]` },
        { h: "W/T/L", v: (r) => `${r.win}/${r.tie}/${r.loss}` }, { h: "paired W/T/L", v: (r) => `${r.paired_win}/${r.paired_tie}/${r.paired_loss}` },
        { h: "own violations", v: (r) => r.ours_violations.hard + r.ours_violations.gate, cls: (r) => (r.ours_violations.hard + r.ours_violations.gate ? "neg" : "pos") }], H);
  }

  // ---------------------------------------------------------------- models
  function renderModels() {
    const M = D.models, va = M.alpha.validation, c = M.calibration;
    const t1 = table([{ h: "fit", v: (k) => esc(k) + (k === M.alpha.chosen ? " <b>(chosen)</b>" : "") }, { h: "RMSE gain vs zero", v: (k) => f(va[k].rmse_gain_pct, 2) + "%" },
      { h: "correlation", v: (k) => f(va[k].corr, 3) }, { h: "direction accuracy", v: (k) => pct(va[k].directional_accuracy, 1) }, { h: "n", v: (k) => va[k].n.toLocaleString() }], Object.keys(va));
    const W = 360, H = 260, P = 40, top = Math.max(...c.bins.map((b) => Math.max(b.predicted, b.observed))) * 1.15;
    const sx = lin(0, top, P, W - 10), sy = lin(0, top, H - 30, 10);
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Fill-model reliability">` + yAxis(sy, 0, top, P, W - 10, 4, 2);
    svg += `<line x1="${sx(0)}" y1="${sy(0)}" x2="${sx(top)}" y2="${sy(top)}" stroke="var(--muted)" stroke-dasharray="3 3"/>`;
    c.bins.forEach((b) => (svg += `<circle cx="${sx(b.predicted)}" cy="${sy(b.observed)}" r="${3 + Math.sqrt(b.n) / 30}" fill="var(--bid)" opacity="0.75"><title>predicted ${f(b.predicted, 3)}, observed ${f(b.observed, 3)}, n=${b.n}</title></circle>`));
    svg += `<text x="${W / 2}" y="${H - 6}" text-anchor="middle">predicted fill probability</text></svg>`;
    const fm = M.fill_model;
    $("models-body").innerHTML = `<div class="grid2"><div><h3>Price forecast (validation seeds)</h3>${t1}<p class="note">Accuracy figures, not significance tests: overlapping 5 s labels are not independent. A 1–2% RMSE gain is small, which is why the forecast does not pay on average.</p></div>` +
      `<div><h3>Fill-probability calibration (held-out probe windows)</h3>${svg}<p class="note">Dots on the diagonal are well calibrated (dot size ~ count). Brier ${f(c.brier, 4)} vs pooled ${f(c.brier_pooled_baseline, 4)}; log loss ${f(c.log_loss, 4)} vs ${f(c.log_loss_pooled_baseline, 4)}; ${c.windows.toLocaleString()} windows. Training windows: ${fm.windows.toLocaleString()} (filled ${fm.outcomes.filled.toLocaleString()}, no fill ${fm.outcomes.no_fill.toLocaleString()}, rejected ${fm.outcomes.rejected}, censored ${fm.outcomes.censored}).</p></div></div>` +
      `<h3>Parameters selected on validation</h3>` + table([{ h: "policy", v: (n) => esc(n) }, { h: "status", v: (n) => esc(M.selected[n].status), cls: (n) => (M.selected[n].status === "FEASIBLE" ? "pos" : "warn") },
        { h: "objective J", v: (n) => f(M.selected[n].J) }, { h: "parameters", v: (n) => `<span class="mono">${esc(Object.entries(M.selected[n].params).filter(([k]) => k !== "policy" && k !== "beta").map(([k, x]) => `${k}=${x}`).join(" "))}</span>` }],
        byOrder(Object.keys(M.selected)));
  }

  // ---------------------------------------------------------------- episode explorer
  let EP = null, decIdx = 0, showF = false;
  function renderEpisodeShell() {
    $("episode-body").innerHTML = `<div class="controls"><label>Episode <select id="ep-sel">${D.episodes.map((e, i) => `<option value="${i}">${esc(e.label)}: ${esc(e.regime)} / seed ${e.seed}</option>`).join("")}</select></label>` +
      `<label><input type="checkbox" id="ep-f"> reveal hidden fundamental F (simulator-only; the agent never sees it)</label></div>` +
      `<div id="ep-summary"></div><svg id="ep-price"></svg><svg id="ep-inv"></svg><svg id="ep-eq"></svg>` +
      `<div class="controls"><label>Decision <input type="range" id="ep-dec" min="0" value="0"></label><span id="ep-dec-label" class="mono"></span><span class="note">click a fill marker (▲ buy, ▼ sell) to explain it</span></div>` +
      `<div class="grid2"><div class="panel" id="ep-wf"></div><div class="panel" id="ep-fill"><p class="note">No fill selected.</p></div></div>`;
    $("ep-sel").onchange = (e) => loadEpisode(+e.target.value);
    $("ep-f").onchange = (e) => { showF = e.target.checked; drawEpisode(); };
    $("ep-dec").oninput = (e) => { decIdx = +e.target.value; drawEpisode(); renderWaterfall(); };
    loadEpisode(0);
  }
  function loadEpisode(i) {
    EP = D.episodes[i]; decIdx = 0;
    const r = $("ep-dec"); r.max = EP.decisions.length - 1; r.value = 0;
    const e = EP.episode, a = EP.fills.attribution, l = EP.fills.liquidation;
    $("ep-summary").innerHTML = `<p>Policy <b>${esc(e.policy)}</b>, ${e.durationSec} s, ${EP.fills.fills.length} fills, terminal P&amp;L <b class="${cls(l.terminalPnl)}">${f(l.terminalPnl, 1, true)}</b> ticks ` +
      `(${l.unliquidated} lots unliquidated). Replay <b class="${e.replayOk ? "pos" : "neg"}">${e.replayOk ? "verified" : "FAILED"}</b>, digest <span class="mono">${esc(e.digest.slice(0, 12))}</span>, hard violations ${e.hardViolations}.<br>` +
      `<span class="note">Marked wealth at the last valid mark, decomposed exactly (ticks): execution ${f(a.execution, 2, true)} + fees ${f(a.fees, 2, true)} + revaluation ${f(a.revaluation, 2, true)} + first mark ${f(a.firstMark, 2, true)} = ${f(a.wealth, 2, true)} (residual ${ok(a.residual) ? a.residual.toExponential(1) : "—"}). ` +
      `Terminal P&amp;L is lower by ${f(a.wealth - l.terminalPnl, 2)}: the cost of unwinding the final inventory against the book with taker fees (score local_v2).</span></p>`;
    $("ep-fill").innerHTML = `<p class="note">No fill selected.</p>`;
    drawEpisode(); renderWaterfall();
  }
  function drawEpisode() {
    const e = EP.episode, T = e.durationSec, W = 1000, L = 58, R = 12;
    const sx = lin(0, T, L, W - R), dec = EP.decisions;
    const dt = dec.map((d) => d.t / 1e6), mids = dec.map((d) => d.mid);
    const qs = EP.quotes, fills = EP.fills.fills, now = dec[decIdx] ? dec[decIdx].t / 1e6 : 0;
    const prices = mids.filter(ok).concat(qs.map((q) => q.price));
    let lo = Math.min(...prices), hi = Math.max(...prices);
    if (showF && e.hiddenFundamental) { lo = Math.min(lo, ...e.hiddenFundamental.F); hi = Math.max(hi, ...e.hiddenFundamental.F); }
    const H1 = 300, sy = lin(lo - 1, hi + 1, H1 - 22, 8);
    let s = yAxis(sy, lo - 1, hi + 1, L, W - R, 5, 0);
    qs.forEach((q) => (s += `<line x1="${sx(q.t0)}" x2="${sx(Math.max(q.t1, q.t0 + 0.05))}" y1="${sy(q.price)}" y2="${sy(q.price)}" stroke="var(--${q.side > 0 ? "bid" : "ask"})" stroke-width="2" opacity="0.55"/>`));
    s += `<path d="${pathOf(dt, mids, sx, sy, true)}" fill="none" stroke="var(--fg)" stroke-width="1.2"/>`;
    if (showF && e.hiddenFundamental) s += `<path d="${pathOf(e.hiddenFundamental.t, e.hiddenFundamental.F, sx, sy, false)}" fill="none" stroke="var(--warn)" stroke-width="1" stroke-dasharray="4 3"/>`;
    fills.forEach((fl, i) => {
      const x = sx(fl.t), y = sy(fl.price), up = fl.side > 0;
      const pts = up ? `${x},${y - 7} ${x - 6},${y + 4} ${x + 6},${y + 4}` : `${x},${y + 7} ${x - 6},${y - 4} ${x + 6},${y - 4}`;
      s += `<polygon class="fill-mk" data-i="${i}" points="${pts}" fill="var(--${up ? "bid" : "ask"})" style="cursor:pointer"><title>${up ? "buy" : "sell"} ${fl.qty} @ ${fl.price} at ${f(fl.t, 2)} s</title></polygon>`;
    });
    s += `<line x1="${sx(now)}" x2="${sx(now)}" y1="0" y2="${H1}" stroke="var(--muted)" stroke-dasharray="2 2"/>`;
    s += `<text x="${L}" y="${H1 - 4}">price (ticks): midpoint, our resting bids/asks, fills</text>`;
    const svg = $("ep-price"); svg.setAttribute("viewBox", `0 0 ${W} ${H1}`); svg.innerHTML = s;
    svg.querySelectorAll(".fill-mk").forEach((m) => (m.onclick = () => renderFill(+m.dataset.i)));
    // inventory with the hard limit
    const Q = e.Q, H2 = 130, sq = lin(-Q, Q, H2 - 20, 8);
    let s2 = yAxis(sq, -Q, Q, L, W - R, 4, 0);
    s2 += `<rect x="${L}" y="${sq(Q)}" width="${W - R - L}" height="${sq(-Q) - sq(Q)}" fill="none" stroke="var(--bad)" stroke-dasharray="4 3"/>`;
    s2 += `<path d="${pathOf(dt, dec.map((d) => d.q), sx, sq, true)}" fill="none" stroke="var(--fg)" stroke-width="1.4"/>`;
    s2 += `<line x1="${sx(now)}" x2="${sx(now)}" y1="0" y2="${H2}" stroke="var(--muted)" stroke-dasharray="2 2"/><text x="${L}" y="${H2 - 4}">inventory (lots); dashed box = hard limit ±${Q}</text>`;
    const g2 = $("ep-inv"); g2.setAttribute("viewBox", `0 0 ${W} ${H2}`); g2.innerHTML = s2;
    // marked equity from the venue ledger (1 s samples)
    const se = EP.series, eq = se.equity.filter(ok), H3 = 130;
    const elo = Math.min(0, ...eq), ehi = Math.max(0, ...eq), sE = lin(elo, ehi, H3 - 20, 8);
    let s3 = yAxis(sE, elo, ehi, L, W - R, 4, 0) + `<path d="${pathOf(se.t, se.equity, sx, sE, false)}" fill="none" stroke="var(--ok)" stroke-width="1.4"/>`;
    s3 += `<line x1="${sx(now)}" x2="${sx(now)}" y1="0" y2="${H3}" stroke="var(--muted)" stroke-dasharray="2 2"/><text x="${L}" y="${H3 - 4}">marked wealth (ticks, venue ledger, 1 s samples)</text>`;
    const g3 = $("ep-eq"); g3.setAttribute("viewBox", `0 0 ${W} ${H3}`); g3.innerHTML = s3;
  }
  function renderWaterfall() {
    const d = EP.decisions[decIdx]; if (!d) return;
    $("ep-dec-label").textContent = `#${decIdx} t=${f(d.t / 1e6, 2)} s  q=${d.q}  book ${d.bid ?? "—"}/${d.ask ?? "—"}  ${(d.gate || []).join(" ")}${d.paused ? " PAUSED" : ""}`;
    const e = d.edges;
    if (!e) { $("ep-wf").innerHTML = `<h3>Quote at decision #${decIdx}</h3><p class="note">No quote: ${esc((d.gate || []).join(", ") || "paused or no fresh book")}.</p>`; return; }
    let h = `<h3>Quote at decision #${decIdx}, explained in ticks</h3>`;
    if (e.policy === "s4") {
      h += `<p>S4 compared keep / join / improve / deeper / withdraw for each side by expected value G = P(fill) × (edge − loss − fee − inventory cost) and chose <b>bid: ${esc((e.acts || ["—"])[0])}</b>, <b>ask: ${esc((e.acts || ["—", "—"])[1])}</b> with G = ${f(e.G, 3)} ticks.</p>` +
        `<p>Posted: <span class="bid">bid ${d.desired_bid ?? "none"}</span>, <span class="ask">ask ${d.desired_ask ?? "none"}</span> (book ${d.bid}/${d.ask}, mid ${f(d.mid, 1)}).</p>`;
      $("ep-wf").innerHTML = h; return;
    }
    if (!ok(e.r_prime)) { $("ep-wf").innerHTML = h + `<p class="note">No price components were logged for this decision.</p>`; return; }
    const row = (label, delta, value, c = "") => `<tr><td class="${c}">${label}</td><td>${delta === null ? "" : f(delta, 3, true)}</td><td>${f(value, 3)}</td></tr>`;
    let t = `<table><tr><th>step</th><th>change</th><th>price</th></tr>` + row("midpoint m", null, d.mid) +
      row("inventory term (−γVτq or −ηq)", e.r - d.mid, e.r) +
      (e.soft ? row("guard penalty −soft", -e.soft, e.r - e.soft) : "") + row("forecast +α", e.alpha, e.r_prime) + row("<b>reservation r′</b>", null, e.r_prime);
    for (const [side, sg, edge, L, posted] of [["bid", -1, e.bid_edge, e.L_bid, d.desired_bid], ["ask", +1, e.ask_edge, e.L_ask, d.desired_ask]]) {
      let v = e.r_prime;
      const step = (label, x) => { if (!x) return ""; v += sg * x; return row(label, sg * x, v, side); };
      t += step(`${side}: half-width h`, e.half) + step(`${side}: maker fee c`, e.fee) + step(`${side}: volatility term`, e.vol) +
        step(`${side}: fill-conditioned loss w·L (L=${f(L, 3)})`, e.w * L) + step(`${side}: widen to min width`, e.extra);
      t += row(`<b>${side}: unrounded</b>`, null, e.r_prime + sg * edge, side);
      t += posted === null || posted === undefined ? `<tr><td class="${side}">${side}: posted</td><td colspan="2">not quoted (${esc((e.withdrawn || []).join(", ") || "gate/terminal")})</td></tr>`
        : row(`<b>${side}: posted</b> (rounded ${sg < 0 ? "down" : "up"}, kept passive)`, posted - (e.r_prime + sg * edge), posted, side);
    }
    $("ep-wf").innerHTML = h + t + "</table>" + `<p class="note">Components come from the policy itself (logged at the decision); only the running total is added up here.</p>`;
  }
  function renderFill(i) {
    const fl = EP.fills.fills[i], d = fl.side, m0 = fl.preMid;
    const exec = ok(m0) ? d * fl.qty * (m0 - fl.price) : null;
    let h = `<h3>Fill #${fl.id}: <span class="${d > 0 ? "bid" : "ask"}">${d > 0 ? "buy" : "sell"}</span> ${fl.qty} @ ${fl.price} at ${f(fl.t, 2)} s</h3><table>` +
      `<tr><td>midpoint before the fill m₀</td><td>${f(m0, 1)}</td></tr>` +
      `<tr><td>execution edge d·v·(m₀ − p)</td><td class="${cls(exec)}">${f(exec, 3, true)}</td></tr>` +
      `<tr><td>maker fee</td><td class="neg">${f(-fl.feeTicks, 3)}</td></tr></table>` +
      `<table><tr><th>horizon</th><th>signed move d·(m_h − m₀)</th><th>markout d·(m_h − p)</th></tr>`;
    for (const k of ["1", "5", "10"]) {
      const m = fl.markout[k];
      h += `<tr><td>${k} s</td><td class="${m ? cls(m.signedMove) : ""}">${m ? f(m.signedMove, 2, true) : "censored"}</td><td class="${m ? cls(m.markout) : ""}">${m ? f(m.markout, 2, true) : "censored"}</td></tr>`;
    }
    h += `</table>` + (fl.decisionIndex >= 0 ? `<button id="go-dec">show the decision that placed this order (#${fl.decisionIndex})</button>` : `<p class="note">No decision record (adopted order).</p>`);
    $("ep-fill").innerHTML = h;
    if (fl.decisionIndex >= 0) $("go-dec").onclick = () => { decIdx = fl.decisionIndex; $("ep-dec").value = decIdx; drawEpisode(); renderWaterfall(); };
  }

  // ---------------------------------------------------------------- provenance
  function renderProvenance() {
    const m = D.provenance.research_manifest, R = D.regression, P = D.performance;
    const kv = (k, v) => `<tr><td>${esc(k)}</td><td class="mono">${esc(v)}</td></tr>`;
    let h = `<table>${kv("git commit", (m.git_sha || "—") + (m.git_dirty ? " (dirty)" : " (clean)"))}${kv("code hash", m.code_hash)}${kv("config hash", m.config_hash)}${kv("lockfile", m.lockfile_sha)}` +
      `${kv("seeds", `train ${m.seeds.train.length}, validation ${m.seeds.val.length}, test ${m.seeds.test.length} (${m.seeds.test[0]}–${m.seeds.test[m.seeds.test.length - 1]})`)}${kv("python / platform", `${m.python} / ${m.platform}`)}${kv("risk failures", JSON.stringify(m.risk_failures))}</table>`;
    h += `<h3>Phase 1 regression</h3><p class="note">${esc(R.label)}: Phase 1 parameters re-run with the fixed code.</p>` +
      table([{ h: "policy", v: (n) => n }, { h: "reported (Phase 1)", v: (n) => f(R.results[n].pnl_mean_phase1_reported) }, { h: "Phase 2 code", v: (n) => f(R.results[n].pnl_mean_phase2_code) },
        { h: "difference", v: (n) => f(R.results[n].delta, 2, true) }], Object.keys(R.results));
    h += `<h3>Performance</h3><p class="note">${esc(P[Object.keys(P)[0]].platform)}, Python ${esc(P[Object.keys(P)[0]].python)}; wall-clock, one machine, noisy.</p>` +
      table([{ h: "policy · load", v: (r) => r[0] + " · " + r[1] }, { h: "events/s", v: (r) => Math.round(P[r[0]][r[1]].checks_on.events_per_s).toLocaleString() },
        { h: "decision p50 / p99 µs", v: (r) => `${f(P[r[0]][r[1]].checks_on.decision_us.p50, 0)} / ${f(P[r[0]][r[1]].checks_on.decision_us.p99, 0)}` },
        { h: "peak MB", v: (r) => f(P[r[0]][r[1]].peak_memory_mb_one_episode, 1) }],
        Object.keys(P).flatMap((p) => [[p, "1x"], [p, "10x"]]));
    $("provenance-body").innerHTML = h;
  }

  for (const [name, fn] of [["verdict", renderVerdict], ["policies", renderPolicies], ["regimes", renderRegimes], ["safety", renderSafety],
    ["h2h", renderH2H], ["models", renderModels], ["episode", renderEpisodeShell], ["provenance", renderProvenance]]) {
    try { fn(); } catch (err) { $(name + "-body").innerHTML = `<p class="callout bad">Could not render this section from data.js: ${esc(err.message)}</p>`; console.error(err); }
  }
})();
