// ════════════════════════════════════════════════════════════════════════
// Vendora AI, design round 3: main dashboard
// Admin, Recruiter, HR and Management get the new layout (pastel KPI tiles, weekly hiring chart,
// submitted vs progressed chart, hiring-in-progress card, recent candidates, upcoming interviews).
// Vendor partners, hiring managers and employees keep their own dashboards, restyled by theme.js.
// All figures come from /api/stats (dashboard block) and /api/my-dashboard; nothing is estimated.
// ════════════════════════════════════════════════════════════════════════

(function dashStyles() {
  const st = document.createElement('style');
  st.id = 'dash-round3';
  st.textContent = `
  .dash{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:18px;align-items:start;max-width:1500px;container-type:inline-size}
  .dash-main{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px;min-width:0}
  .dash-side{display:grid;gap:18px;min-width:0}
  .dash .span2{grid-column:span 2}.dash .span4{grid-column:1/-1}
  @container (max-width: 1160px){.dash-wrap .dash{grid-template-columns:minmax(0,1fr)}.dash-wrap .dash-side{grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}}
  .dash-wrap{container-type:inline-size}
  @container (max-width: 860px){.dash-main{grid-template-columns:repeat(2,minmax(0,1fr))}.dash .span2{grid-column:1/-1}}
  @container (max-width: 520px){.dash-main{grid-template-columns:minmax(0,1fr)}}

  .dash-head{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;margin:4px 0 20px}
  .dash-head > div:first-child{flex:1 1 380px;min-width:0}
  .dash-head{flex-wrap:wrap}
  @container (max-width: 760px){.dash-head{flex-wrap:wrap}}
  .dash-head h1{font-size:28px !important;font-weight:600 !important;letter-spacing:-.02em !important}
  .dash-attn{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;align-items:center}
  .dash-attn .lead{font-size:13px;color:var(--t3)}
  .attn-chip{display:inline-flex;align-items:center;gap:7px;height:30px;padding:0 12px 0 10px;border-radius:99px;background:#fff;border:0;box-shadow:var(--shadow);font-size:12px;font-weight:500;color:var(--t);cursor:pointer;font-family:var(--font)}
  .attn-chip:hover{background:#f7f7fc}
  .attn-chip i{width:7px;height:7px;border-radius:50%;background:var(--rose);display:inline-block}
  .attn-chip b{font-weight:600}
  .dash-actions{display:flex;gap:10px;align-items:center}
  .sq-btn{width:42px;height:42px;padding:0;justify-content:center;border-radius:13px}

  .kpi3{border-radius:var(--r-lg);padding:18px 20px 16px;min-height:140px;display:flex;flex-direction:column;gap:6px;position:relative;cursor:default;transition:transform .18s,box-shadow .18s}
  .kpi3[onclick]{cursor:pointer}
  .kpi3[onclick]:hover{transform:translateY(-2px);box-shadow:0 10px 24px rgba(28,30,60,.08)}
  .kpi3.lav{background:var(--p-lav)}.kpi3.blue{background:var(--p-blue)}.kpi3.mint{background:var(--p-mint)}.kpi3.sky{background:var(--p-sky)}
  .kpi3-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
  .kpi3-label{font-size:14px;font-weight:500;color:var(--ink)}
  .kpi3-top svg{color:var(--ink)}
  .kpi3-val{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin-top:6px}
  .kpi3-val b{font-size:30px;font-weight:600;letter-spacing:-.02em;color:var(--ink);line-height:1.1}
  .kpi3-val span{font-size:11px;color:#3d4050}
  .kpi3-trend{display:flex;align-items:center;gap:5px;font-size:11px;color:#3d4050;margin-top:auto}
  .kpi3-trend svg{flex-shrink:0}

  .dcard{background:#fff;border-radius:var(--r-lg);box-shadow:var(--shadow);padding:20px;min-width:0;position:relative}
  .dcard-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px;flex-wrap:wrap}
  .dcard-title{font-size:16px;font-weight:600;letter-spacing:-.01em}
  .dcard-sub{font-size:12px;color:var(--t3);margin-top:2px}
  .dcard-sub.up{color:var(--green);font-weight:500}
  .legend{display:flex;gap:14px;align-items:center;font-size:12px;color:var(--t2)}
  .legend i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px}
  .legend .sep{width:1px;height:16px;background:var(--b)}
  .chart-box{position:relative}
  .chart-box svg{display:block;width:100%;height:auto;overflow:visible}
  .chart-tip{position:absolute;pointer-events:none;background:var(--ink);color:#fff;font-size:11px;font-weight:500;padding:6px 10px;border-radius:9px;white-space:nowrap;transform:translate(-50%,-100%);opacity:0;transition:opacity .12s;box-shadow:0 6px 16px rgba(0,0,0,.18);line-height:1.45;z-index:2}
  .chart-tip.on{opacity:1}
  .chart-tip small{color:#c9cbe0;font-weight:400}
  .trend-foot{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:12px;background:var(--s3);border-radius:14px;padding:12px 14px}
  .trend-foot b{display:block;font-size:18px;font-weight:600;letter-spacing:-.01em}
  .trend-foot span{display:block;font-size:10.5px;color:var(--t3);line-height:1.35;margin-top:2px}
  @container (max-width: 520px){.trend-foot{grid-template-columns:repeat(2,minmax(0,1fr))}}
  .chart-empty{display:flex;align-items:center;justify-content:center;height:190px;color:var(--t3);font-size:13px;text-align:center;padding:0 20px}

  .dark-panel{background:var(--ink);border-radius:14px;padding:6px 14px;margin-top:10px}
  .dp-row{display:flex;align-items:center;gap:12px;padding:9px 0}
  .dp-row + .dp-row{border-top:1px solid rgba(255,255,255,.08)}
  .dp-ico{width:32px;height:32px;border-radius:10px;display:flex;align-items:center;justify-content:center;flex-shrink:0}
  .dp-ico.mint{background:rgba(174,234,197,.16);color:#aeeac5}.dp-ico.lav{background:rgba(211,203,250,.16);color:#d3cbfa}
  .dp-txt{flex:1;min-width:0}.dp-txt b{display:block;color:#fff;font-size:12px;font-weight:500}.dp-txt small{color:#a9abc0;font-size:10px}
  .dp-val{font-size:16px;font-weight:600}.dp-val.lime{color:var(--lime)}.dp-val.lav{color:#c9bff8}

  .teal-card{background:linear-gradient(160deg,#0e7c7e 0%,#0b6b6e 100%);color:#fff;border-radius:var(--r-lg);padding:20px;box-shadow:0 10px 30px rgba(11,107,110,.25);position:relative;overflow:hidden}
  .teal-card::after{content:'';position:absolute;right:-70px;bottom:-80px;width:200px;height:200px;border-radius:50%;background:rgba(214,242,107,.12)}
  .teal-card > *{position:relative;z-index:1}
  .tc-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
  .tc-title{font-size:17px;font-weight:500}
  .tc-pager{display:flex;align-items:center;gap:4px;font-size:11px;color:#d7efee}
  .tc-pager button{width:24px;height:24px;border-radius:8px;border:0;background:rgba(255,255,255,.14);color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center}
  .tc-pager button:hover{background:rgba(255,255,255,.24)}
  .tc-role{margin-top:14px;font-size:15px;font-weight:600;line-height:1.3}
  .tc-client{font-size:12px;color:#d7efee;margin-top:2px}
  .tc-stage{display:flex;justify-content:space-between;font-size:12px;margin:14px 0 7px;color:#eafaf9}
  .tc-bar{height:9px;border-radius:99px;background:rgba(255,255,255,.92);overflow:hidden}
  .tc-bar > div{height:100%;border-radius:99px;background:var(--lime)}
  .tc-note{font-size:12px;line-height:1.55;color:#eafaf9;text-align:center;margin:14px 6px 16px}
  .tc-btn{width:100%;height:44px;border-radius:12px;border:0;background:var(--lime);color:var(--ink);font-weight:600;font-size:14px;cursor:pointer;font-family:var(--font)}
  .tc-btn:hover{background:var(--lime2)}

  .ppl{display:flex;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--b2);cursor:pointer}
  .ppl:last-child{border-bottom:0}
  .ppl:hover .ppl-name{color:var(--acid)}
  .ppl-txt{flex:1;min-width:0}
  .ppl-name{font-size:13px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .ppl-sub{font-size:11px;color:var(--t3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:1px}
  .ppl-dot{width:7px;height:7px;border-radius:50%;background:var(--rose);flex-shrink:0;align-self:flex-start;margin-top:6px}
  .act-ico{width:32px;height:32px;border-radius:10px;display:flex;align-items:center;justify-content:center;flex-shrink:0}

  .stage-row{display:grid;grid-template-columns:92px 1fr 28px;align-items:center;gap:10px;font-size:12px;padding:5px 0}
  .stage-row .sr-lbl{color:var(--t2)}
  .stage-row .sr-track{height:10px;border-radius:99px;background:var(--s3);overflow:hidden}
  .stage-row .sr-track > div{height:100%;border-radius:99px}
  .stage-row .sr-n{text-align:right;font-weight:600}
  .rank{width:18px;text-align:center;font-size:12px;font-weight:600;color:var(--t4)}
  .dash .tbl td{padding:12px 14px}
  .dash .tbl th:first-child,.dash .tbl td:first-child{padding-left:0}
  .dash .tbl th:last-child,.dash .tbl td:last-child{padding-right:0}
  `;
  document.head.appendChild(st);
})();

const DASH = { reqs: [], ri: 0, trend: null };

function dashShortDate(iso) {
  const d = parseDate(iso);
  return d ? d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : '';
}
function dashDayLabel(iso) {
  const d = parseDate(iso);
  if (!d) return '';
  const t = new Date(); t.setHours(0, 0, 0, 0);
  const x = new Date(d); x.setHours(0, 0, 0, 0);
  const diff = Math.round((x - t) / 86400000);
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Tomorrow';
  return d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
}
function dashDaysUntil(iso) {
  const d = parseDate(iso);
  if (!d) return null;
  const t = new Date(); t.setHours(0, 0, 0, 0);
  d.setHours(0, 0, 0, 0);
  return Math.round((d - t) / 86400000);
}
function niceMax(v) {
  const steps = [4, 8, 12, 16, 20, 40, 60, 80, 100, 200, 400, 800, 1000, 2000, 5000, 10000];
  return steps.find(s => s >= v) || Math.ceil(v / 4) * 4;
}

// Smooth curve through points (Catmull-Rom converted to cubic Bezier), returned as one segment per gap
function curveSegments(pts, top, bottom) {
  const clamp = y => Math.max(top, Math.min(bottom, y));
  const seg = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
    const c1x = p1[0] + (p2[0] - p0[0]) / 6, c1y = clamp(p1[1] + (p2[1] - p0[1]) / 6);
    const c2x = p2[0] - (p3[0] - p1[0]) / 6, c2y = clamp(p2[1] - (p3[1] - p1[1]) / 6);
    seg.push(`C${c1x.toFixed(1)},${c1y.toFixed(1)} ${c2x.toFixed(1)},${c2y.toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`);
  }
  return seg;
}

// Chart geometry follows the card width (measured after render), so text stays at its real size
const TR = { H: 240, L: 34, R: 12, T: 14, B: 30 };
function trendGeom(t, W) {
  const n = t.weeks.length;
  const max = niceMax(Math.max(4, ...t.candidates, ...t.interviews));
  return {
    n, max,
    x: i => TR.L + (W - TR.L - TR.R) * (n === 1 ? 0.5 : i / (n - 1)),
    y: v => TR.T + (TR.H - TR.T - TR.B) * (1 - v / max),
  };
}
function trendSvg(t, W) {
  const { H, L, R, T, B } = TR;
  const { n, max, x, y } = trendGeom(t, W);
  const cur = t.current;
  const every = (W - L - R) / Math.max(1, n - 1) < 56 ? 2 : 1;
  const grid = [0, 1, 2, 3, 4].map(k => {
    const v = max * k / 4, yy = y(v);
    return `<line x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}" stroke="#eceef6" stroke-width="1"/>
      <text x="${L - 10}" y="${yy + 4}" text-anchor="end" font-size="11" fill="#666a7e">${Math.round(v)}</text>`;
  }).join('');
  const labels = t.weeks.map((w, i) => ((cur - i) % every === 0) ? `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" font-size="11" fill="${i === cur ? '#1b1c24' : '#666a7e'}" font-weight="${i === cur ? 600 : 400}">${i === cur ? 'This week' : dashShortDate(w)}</text>` : '').join('');
  const cPts = t.candidates.slice(0, cur + 1).map((v, i) => [x(i), y(v)]);
  const iPts = t.interviews.map((v, i) => [x(i), y(v)]);
  const cSeg = curveSegments(cPts, T, H - B), iSeg = curveSegments(iPts, T, H - B);
  const cPath = cPts.length ? `M${cPts[0][0]},${cPts[0][1]} ${cSeg.join(' ')}` : '';
  const cArea = cPts.length > 1 ? `${cPath} L${cPts[cPts.length - 1][0]},${H - B} L${cPts[0][0]},${H - B} Z` : '';
  const iSolid = `M${iPts[0][0]},${iPts[0][1]} ${iSeg.slice(0, cur).join(' ')}`;
  const iDot = cur < n - 1 ? `M${iPts[cur][0]},${iPts[cur][1]} ${iSeg.slice(cur).join(' ')}` : '';
  const fx = cur < n - 1 ? (x(cur) + x(cur + 1)) / 2 : 0;
  const future = cur < n - 1 ? `<rect x="${fx}" y="${T}" width="${W - R - fx}" height="${H - T - B}" rx="10" fill="url(#dg-future)"/>` : '';
  const summary = `Weekly hiring activity. This week: ${plural(t.candidates[cur], 'new candidate')} and ${plural(t.interviews[cur], 'interview')}.`;
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${summary}">
      <defs>
        <linearGradient id="dg-cand" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#b9a9f4" stop-opacity=".35"/><stop offset="1" stop-color="#b9a9f4" stop-opacity="0"/></linearGradient>
        <linearGradient id="dg-future" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#d6f26b" stop-opacity=".22"/><stop offset="1" stop-color="#d6f26b" stop-opacity="0"/></linearGradient>
      </defs>
      ${grid}${future}
      ${cArea ? `<path d="${cArea}" fill="url(#dg-cand)"/>` : ''}
      ${cPath ? `<path d="${cPath}" fill="none" stroke="#a593f2" stroke-width="2.6" stroke-linecap="round"/>` : ''}
      <path d="${iSolid}" fill="none" stroke="#bfe04a" stroke-width="2.6" stroke-linecap="round"/>
      ${iDot ? `<path d="${iDot}" fill="none" stroke="#bfe04a" stroke-width="2.6" stroke-linecap="round" stroke-dasharray="1 7"/>` : ''}
      ${labels}
      <line class="tr-guide" x1="0" x2="0" y1="${T}" y2="${H - B}" stroke="#c9cbe0" stroke-dasharray="3 4" opacity="0"/>
      <circle class="tr-dot-c" r="5" fill="#fff" stroke="#a593f2" stroke-width="2.5" opacity="0"/>
      <circle class="tr-dot-i" r="5" fill="#fff" stroke="#9cc12a" stroke-width="2.5" opacity="0"/>
    </svg><div class="chart-tip"></div>`;
}
function initTrendHover(box, W) {
  const t = DASH.trend;
  const svg = box.querySelector('svg'), tip = box.querySelector('.chart-tip');
  const { n, x, y } = trendGeom(t, W);
  const cur = t.current, H = TR.H;
  const guide = svg.querySelector('.tr-guide'), dc = svg.querySelector('.tr-dot-c'), di = svg.querySelector('.tr-dot-i');
  const show = i => {
    const xv = x(i);
    guide.setAttribute('x1', xv); guide.setAttribute('x2', xv); guide.setAttribute('opacity', 1);
    di.setAttribute('cx', xv); di.setAttribute('cy', y(t.interviews[i])); di.setAttribute('opacity', 1);
    if (i <= cur) { dc.setAttribute('cx', xv); dc.setAttribute('cy', y(t.candidates[i])); dc.setAttribute('opacity', 1); } else dc.setAttribute('opacity', 0);
    const top = Math.min(y(t.interviews[i]), i <= cur ? y(t.candidates[i]) : H);
    const week = i === cur ? 'This week' : `Week of ${dashShortDate(t.weeks[i])}`;
    const lines = i <= cur
      ? `${plural(t.candidates[i], 'new candidate')} · ${plural(t.interviews[i], 'interview')}${t.hires[i] ? ' · ' + plural(t.hires[i], 'hire') : ''}`
      : `${plural(t.interviews[i], 'interview')} scheduled`;
    tip.innerHTML = `${lines}<br><small>${week}</small>`;
    tip.style.left = Math.max(70, Math.min(W - 70, xv)) + 'px';
    tip.style.top = (top - 12) + 'px';
    tip.classList.add('on');
  };
  const hide = () => { tip.classList.remove('on'); [guide, dc, di].forEach(e => e.setAttribute('opacity', 0)); };
  svg.addEventListener('mousemove', e => {
    const r = svg.getBoundingClientRect();
    const vx = (e.clientX - r.left) / r.width * W;
    show(Math.max(0, Math.min(n - 1, Math.round((vx - TR.L) / ((W - TR.L - TR.R) / Math.max(1, n - 1))))));
  });
  svg.addEventListener('mouseleave', hide);
}

function progressSvg(reqs, W) {
  const H = 200, L = 28, R = 6, T = 10, B = 30;
  const max = niceMax(Math.max(4, ...reqs.map(r => r.submitted)));
  const gw = (W - L - R) / reqs.length, bw = Math.max(8, Math.min(18, gw * 0.24)), gap = 6;
  const y = v => T + (H - T - B) * (1 - v / max);
  const chars = Math.max(6, Math.floor(gw / 7));
  const grid = [0, 1, 2, 3, 4].map(k => { const v = max * k / 4; return `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#eceef6"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="#666a7e">${Math.round(v)}</text>`; }).join('');
  const bars = reqs.map((r, i) => {
    const cx = L + gw * i + gw / 2;
    const raw = unesc(r.title);
    const short = raw.length > chars ? raw.slice(0, chars - 1).trim() + '…' : raw;
    const bar = (v, xx, fill, label) => {
      const h = Math.max(4, (H - T - B) * v / max);
      return `<rect x="${xx}" y="${H - B - h}" width="${bw}" height="${h}" rx="${Math.min(6, bw / 2)}" fill="${fill}"><title>${r.title}: ${v} ${label}</title></rect>`;
    };
    return `<g style="cursor:pointer" onclick="openReqDetail(${r.id})">${bar(r.submitted, cx - bw - gap / 2, '#c6bbf6', 'submitted')}${bar(r.progressed, cx + gap / 2, '#86dca8', 'shortlisted or later')}
      <text x="${cx}" y="${H - 9}" text-anchor="middle" font-size="11" fill="#666a7e">${esc(short)}</text></g>`;
  }).join('');
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Candidates submitted and progressed for ${reqs.length} open requirements">${grid}${bars}</svg>`;
}
function progressPanel(reqs) {
  const sub = reqs.reduce((a, r) => a + r.submitted, 0), prog = reqs.reduce((a, r) => a + r.progressed, 0);
  return `<div class="dark-panel">
      <div class="dp-row"><span class="dp-ico mint">${VIcon('check', 16)}</span><div class="dp-txt"><b>Progressed</b><small>Shortlisted, interview, offer or hired</small></div><span class="dp-val lime">${prog}</span></div>
      <div class="dp-row"><span class="dp-ico lav">${VIcon('users', 16)}</span><div class="dp-txt"><b>Submitted</b><small>Across these open roles</small></div><span class="dp-val lav">${sub}</span></div>
    </div>`;
}
function drawDashCharts() {
  const tb = document.getElementById('trend-box');
  if (tb && DASH.trend && DASH.trend.weeks && DASH.trend.weeks.length) {
    const W = Math.max(260, Math.floor(tb.clientWidth));
    tb.innerHTML = trendSvg(DASH.trend, W);
    initTrendHover(tb, W);
  }
  const pb = document.getElementById('prog-box');
  if (pb && DASH.reqs.length) pb.innerHTML = progressSvg(DASH.reqs, Math.max(260, Math.floor(pb.clientWidth)));
}
let _dashRO = null;
function watchDashCharts() {
  if (_dashRO) _dashRO.disconnect();
  const boxes = ['trend-box', 'prog-box'].map(id => document.getElementById(id)).filter(Boolean);
  if (!boxes.length || typeof ResizeObserver === 'undefined') return;
  let raf = null, last = boxes.map(b => b.clientWidth);
  _dashRO = new ResizeObserver(() => {
    const now = boxes.map(b => b.clientWidth);
    if (now.every((w, i) => Math.abs(w - last[i]) < 2)) return;
    last = now;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(drawDashCharts);
  });
  boxes.forEach(b => _dashRO.observe(b));
}

function kpiTile(cls, label, icon, value, detail, pair, nounNew, onclick) {
  let trend = '';
  if (Array.isArray(pair)) {
    const [c, p] = pair;
    const ic = c > p ? 'arrowUpRight' : c < p ? 'arrowDownRight' : 'arrowRight';
    trend = `<div class="kpi3-trend">${VIcon(ic, 13)}<span>${c}${nounNew ? ' ' + nounNew : ''} this month${p ? ` · ${p} last month` : ''}</span></div>`;
  }
  return `<div class="kpi3 ${cls}"${onclick ? ` onclick="${onclick}" role="link" tabindex="0"` : ''}>
    <div class="kpi3-top"><span class="kpi3-label">${label}</span>${VIcon(icon, 20)}</div>
    <div class="kpi3-val"><b>${value ?? 0}</b><span>${detail}</span></div>${trend}</div>`;
}

function tealCard() {
  const reqs = DASH.reqs;
  if (!reqs.length) {
    return `<div class="tc-top"><span class="tc-title">Hiring in progress</span></div>
      <div class="tc-note" style="margin-top:22px">There are no open requirements right now.</div>
      ${PAGE_ACCESS.requirements() ? `<button class="tc-btn" onclick="goTo('requirements')">Go to requirements</button>` : ''}`;
  }
  const r = reqs[DASH.ri];
  const order = V15.stages.filter(s => s !== 'rejected');
  const idx = r.furthest_stage ? order.indexOf(r.furthest_stage) : -1;
  const pct = idx < 0 ? 0 : Math.round((idx + 1) / order.length * 100);
  const days = dashDaysUntil(r.deadline);
  const when = r.deadline ? (days === null ? '' : days < 0 ? `Deadline passed ${-days} ${-days === 1 ? 'day' : 'days'} ago.` : days === 0 ? 'Deadline is today.' : `Deadline ${fmt(r.deadline)}, ${days} ${days === 1 ? 'day' : 'days'} left.`) : 'No deadline set.';
  const pager = reqs.length > 1 ? `<div class="tc-pager"><button type="button" onclick="dashReq(-1)" aria-label="Previous requirement">${VIcon('chevronDown', 14, 'style="transform:rotate(90deg)"')}</button>
      <span>${DASH.ri + 1} / ${reqs.length}</span><button type="button" onclick="dashReq(1)" aria-label="Next requirement">${VIcon('chevronDown', 14, 'style="transform:rotate(-90deg)"')}</button></div>` : '';
  return `<div class="tc-top"><span class="tc-title">Hiring in progress</span>${pager}</div>
    <div class="tc-role">${r.title}</div><div class="tc-client">${r.client || 'No client set'} · ${plural(r.headcount, 'position')}</div>
    <div class="tc-stage"><span>${idx < 0 ? 'No candidates yet' : 'Furthest stage: ' + V15.stageLabel[r.furthest_stage]}</span><span>${pct}%</span></div>
    <div class="tc-bar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="Hiring progress"><div style="width:${pct}%"></div></div>
    <div class="tc-note">${plural(r.submitted, 'candidate')} submitted, ${r.progressed} shortlisted or later${r.hired ? `, ${r.hired} hired` : ''}.<br>${when}</div>
    <button class="tc-btn" onclick="openReqDetail(${r.id})">View details</button>`;
}
function dashReq(step) {
  if (!DASH.reqs.length) return;
  DASH.ri = (DASH.ri + step + DASH.reqs.length) % DASH.reqs.length;
  const el = document.getElementById('teal-card');
  if (el) el.innerHTML = tealCard();
}

const ACT_ICON = {
  created: ['plus', 'var(--adim)', 'var(--acid)'], updated: ['refresh', 'var(--s3)', 'var(--t2)'], deleted: ['userMinus', 'var(--rdim)', 'var(--rose)'],
  submitted: ['upload', 'var(--vdim)', 'var(--violet)'], placed: ['target', 'var(--gdim)', 'var(--green)'], scheduled: ['calendar', '#e6edfe', '#3d63c9'],
  completed: ['check', 'var(--gdim)', 'var(--green)'], feedback: ['chat', 'var(--adm)', 'var(--amber)'],
};

async function renderMainDashboard() {
  const area = document.getElementById('page-area');
  const [s, d] = await Promise.all([GET('/api/stats'), apiFetch('GET', '/api/my-dashboard', null, false).catch(() => null)]);
  if (currentPage !== 'dashboard') return;
  const x = s.dashboard || {};
  const m = x.month || {};
  DASH.reqs = x.requirements || [];
  DASH.ri = Math.min(DASH.ri, Math.max(0, DASH.reqs.length - 1));
  DASH.trend = x.trend || null;
  const first = esc((USER?.name || 'there').split(' ')[0]);

  // Items that need the user's attention (only what this role can act on or see)
  const attn = [];
  const chip = (n, one, many, go) => n ? attn.push(`<button type="button" class="attn-chip" onclick="goTo('${go}')"><i></i><b>${n}</b> ${n === 1 ? one : many}</button>`) : 0;
  if (d?.offers && PAGE_ACCESS.offers()) {
    if (can('offers.approve')) chip(d.offers.pending_approval, 'offer to approve', 'offers to approve', 'offers');
    chip(d.offers.awaiting_candidate, 'offer awaiting the candidate', 'offers awaiting candidates', 'offers');
  }
  if (d?.hr) {
    if (can('leave.approve')) chip(d.hr.pending_leaves, 'leave request', 'leave requests', 'leave');
    if (can('timesheets.approve')) chip(d.hr.timesheets_to_approve, 'timesheet to approve', 'timesheets to approve', 'timesheets');
    chip(d.hr.contracts_ending, 'contract ending in 30 days', 'contracts ending in 30 days', 'placements');
    chip(d.hr.onboarding, 'new joiner onboarding', 'new joiners onboarding', 'onboarding');
  }

  const t = x.trend;
  const newThisWeek = t ? t.candidates[t.current] : 0;
  const recent = s.recent_candidates || [];
  const ups = s.upcoming_interviews || [];
  const acts = (s.activity || []).slice(0, 6);
  const pipe = d?.pipeline;
  const pipeColors = { sourced: '#d9dbe8', screening: '#9fdcd9', shortlisted: '#cbb8f8', interview: '#ffcf9f', offer: '#b7cbfb', hired: '#9fe3b9', rejected: '#f6b8c6' };
  const pipeMax = pipe ? Math.max(1, ...V15.stages.map(k => pipe[k] || 0)) : 1;

  area.innerHTML = `<div class="dash-wrap fade-up">
    <div class="dash-head">
      <div>
        <h1>Good ${getGreeting()}, ${first}</h1>
        <div class="dash-attn">${attn.length ? `<span class="lead">Needs your attention:</span>${attn.join('')}` : `<span class="lead">Your vendor intelligence overview. Nothing is waiting for you right now.</span>`}</div>
      </div>
      <div class="dash-actions">
        <button class="btn btn-ghost sq-btn" id="dash-refresh-btn" onclick="dashRefresh(this)" aria-label="Refresh dashboard" title="Refresh dashboard">${VIcon('refresh', 17)}</button>
        ${can('vendors.write') ? `<button class="btn btn-ghost" onclick="openAddVendorModal()">${VIcon('plus', 16)}Add vendor</button>` : ''}
        ${PAGE_ACCESS.requirements() ? `<button class="btn btn-primary" onclick="goTo('requirements')">Requirements ${VIcon('arrowRight', 16)}</button>` : ''}
      </div>
    </div>

    <div class="dash">
      <div class="dash-main">
        ${kpiTile('lav', 'Vendors', 'building', s.total_vendors, `${s.active_vendors} active · ${s.inactive_vendors} inactive`, m.vendors, 'new', PAGE_ACCESS.vendors() ? "goTo('vendors')" : '')}
        ${kpiTile('blue', 'Open requirements', 'briefcase', s.open_requirements, `${s.inprogress_requirements} in progress`, m.requirements, 'new', PAGE_ACCESS.requirements() ? "goTo('requirements')" : '')}
        ${kpiTile('mint', 'Candidates', 'users', s.total_candidates, `${s.placed_candidates} placed · ${s.review_candidates} in review`, m.candidates, 'new', PAGE_ACCESS.candidates() ? "goTo('candidates')" : '')}
        ${kpiTile('sky', 'Interviews', 'chat', s.total_interviews, `${s.scheduled_interviews} scheduled · ${s.completed_interviews} done`, m.interviews, '', PAGE_ACCESS.interviews() ? "goTo('interviews')" : '')}

        <div class="dcard span2">
          <div class="dcard-head"><div><div class="dcard-title">Hiring activity</div><div class="dcard-sub">Weekly, with interviews already scheduled ahead</div></div>
            <div class="legend"><span><i style="background:#bfe04a"></i>Interviews</span><span class="sep"></span><span><i style="background:#a593f2"></i>New candidates</span></div></div>
          ${t && t.weeks && t.weeks.length ? `<div class="chart-box" id="trend-box" style="height:240px"></div>
            <div class="trend-foot">
              <div><b>${t.candidates[t.current]}</b><span>New candidates this week</span></div>
              <div><b>${t.interviews[t.current]}</b><span>Interviews this week</span></div>
              <div><b>${t.interviews.slice(t.current + 1).reduce((a, v) => a + v, 0)}</b><span>Interviews in the next ${t.weeks.length - t.current - 1} weeks</span></div>
              <div><b>${t.hires.slice(0, t.current + 1).reduce((a, v) => a + v, 0)}</b><span>Hires in the last ${t.current + 1} weeks</span></div>
            </div>` : '<div class="chart-empty">No activity data yet.</div>'}
        </div>
        <div class="dcard span2">
          <div class="dcard-head"><div><div class="dcard-title">Submitted vs progressed</div><div class="dcard-sub">Open roles, nearest deadline first</div></div>
            <div class="legend"><span><i style="background:#c6bbf6"></i>Submitted</span><span><i style="background:#86dca8"></i>Progressed</span></div></div>
          ${DASH.reqs.length ? `<div class="chart-box" id="prog-box" style="height:200px"></div>${progressPanel(DASH.reqs)}` : '<div class="chart-empty">No open requirements. New requirements appear here with their submissions.</div>'}
        </div>

        <div class="dcard span4">
          <div class="dcard-head"><div><div class="dcard-title">Recent candidates</div>
            <div class="dcard-sub${newThisWeek ? ' up' : ''}">${newThisWeek ? `+${newThisWeek} new this week` : 'No new candidates this week'}</div></div>
            ${PAGE_ACCESS.candidates() ? `<button class="btn btn-primary btn-sm" onclick="goTo('candidates')">Go to candidates ${VIcon('arrowRight', 15)}</button>` : ''}</div>
          ${recent.length ? `<div style="overflow-x:auto"><table class="tbl"><thead><tr><th>Candidate</th><th>Requirement</th><th>AI score</th><th>Added</th><th>Status</th></tr></thead><tbody>
            ${recent.map(c => `<tr onclick="openCandidateDetail(${c.id})">
              <td><div style="display:flex;align-items:center;gap:10px">${ava(unesc(c.name) || '?', 34)}<div style="min-width:0"><div style="font-size:13px;font-weight:500">${c.name}</div><div style="font-size:11px;color:var(--t3)">${c.vendor_name || 'Direct'}</div></div></div></td>
              <td style="font-size:12px;color:var(--t2);max-width:220px"><div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${c.req_title || c.role || '—'}</div></td>
              <td>${c.score === null || c.score === undefined ? '<span style="color:var(--t4);font-size:12px">Not scored</span>' : scoreRing(c.score, 32)}</td>
              <td style="font-size:12px;color:var(--t3);white-space:nowrap">${fmt(c.created_at)}</td>
              <td>${c.stage ? stageBadge(c.stage) : badge(c.status)}</td></tr>`).join('')}
          </tbody></table></div>` : emptyBox('No candidates yet.')}
        </div>

        ${pipe ? `<div class="dcard span2">
          <div class="dcard-head"><div class="dcard-title">Hiring pipeline</div>${PAGE_ACCESS.pipeline() ? `<button class="btn btn-ghost btn-xs" onclick="goTo('pipeline')">Open board ${VIcon('arrowRight', 13)}</button>` : ''}</div>
          ${V15.stages.map(k => `<div class="stage-row"><span class="sr-lbl">${V15.stageLabel[k]}</span><div class="sr-track"><div style="width:${Math.round((pipe[k] || 0) / pipeMax * 100)}%;background:${pipeColors[k]}"></div></div><span class="sr-n">${pipe[k] || 0}</span></div>`).join('')}
        </div>` : ''}
        <div class="dcard ${pipe ? 'span2' : 'span4'}">
          <div class="dcard-head"><div class="dcard-title">Top vendors</div>${PAGE_ACCESS.vendors() ? `<button class="btn btn-ghost btn-xs" onclick="goTo('vendors')">All vendors ${VIcon('arrowRight', 13)}</button>` : ''}</div>
          ${(s.top_vendors || []).map((v, i) => `<div class="ppl" onclick="${PAGE_ACCESS.vendors() ? `goTo('vendors');setTimeout(()=>openVendorDetail(${v.id}),200)` : ''}">
            <span class="rank">${i + 1}</span>${ava(unesc(v.name), 34)}<div class="ppl-txt"><div class="ppl-name">${v.name}</div><div class="ppl-sub">${v.location || '—'}</div></div>${stars(v.rating)}</div>`).join('') || emptyBox('No vendors yet.')}
        </div>
      </div>

      <div class="dash-side">
        <div class="teal-card" id="teal-card">${tealCard()}</div>
        <div class="dcard">
          <div class="dcard-head"><div class="dcard-title">Upcoming interviews</div>${PAGE_ACCESS.interviews() ? `<button class="btn btn-ghost btn-xs" onclick="goTo('interviews')">All</button>` : ''}</div>
          ${ups.map(i => { const dd = dashDaysUntil(i.interview_date); return `<div class="ppl" onclick="openInterviewDetail(${i.id})">${ava(unesc(i.candidate_name || '?'), 38)}
            <div class="ppl-txt"><div class="ppl-name">${i.candidate_name || 'Unknown candidate'}</div><div class="ppl-sub">${i.interview_type} · ${dashDayLabel(i.interview_date)}${i.interview_time ? ' · ' + i.interview_time : ''}</div></div>
            ${dd !== null && dd >= 0 && dd <= 1 ? '<span class="ppl-dot" title="Today or tomorrow"></span>' : ''}</div>`; }).join('') || emptyBox('No upcoming interviews.')}
        </div>
        <div class="dcard">
          <div class="dcard-head"><div class="dcard-title">Recent activity</div></div>
          ${acts.map(a => { const [ic, bg, fg] = ACT_ICON[a.action] || ['sparkle', 'var(--s3)', 'var(--t2)']; return `<div class="ppl" style="cursor:default">
            <span class="act-ico" style="background:${bg};color:${fg}">${VIcon(ic, 16)}</span>
            <div class="ppl-txt"><div class="ppl-name" style="white-space:normal;font-size:12px">${a.description}</div><div class="ppl-sub">${relTime(a.created_at)}</div></div></div>`; }).join('') || emptyBox('No activity yet.')}
        </div>
      </div>
    </div>
  </div>`;
  drawDashCharts();
  watchDashCharts();
  updateBadges();
}

async function dashRefresh(btn) {
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner" style="width:15px;height:15px;border-width:2px;margin:0"></span>'; }
  await renderDashboard();
}

window.renderDashboard = async function () {
  if (isRole('employee')) return renderEmployeeDashboard();
  if (isRole('vendor')) return renderVendorDashboard();
  if (isRole('hiring_manager')) return renderManagerDashboard();
  return renderMainDashboard();
};
