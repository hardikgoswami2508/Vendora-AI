// ════════════════════════════════════════════════════════════════════════════
// Vendora AI 1.5.0: role based access, ATS (pipeline, offers, scorecards) and HR modules
// Loaded after the main script in index.html. The server enforces every permission;
// this file only adapts the interface to what the signed-in role may see and do.
// ════════════════════════════════════════════════════════════════════════════

// ── Permissions ──
function can(perm) {
  if (!USER) return false;
  if (!Array.isArray(USER.permissions)) return USER.role === 'admin' || !USER.role; // pre 1.5 session
  return USER.permissions.includes(perm);
}
function isRole(...roles) { return !!USER && roles.includes(USER.role); }

// Pages shared by several roles load the vendor list for filters and forms; roles without
// vendor access get an empty list instead of an error.
const _v14ApiFetch = window.apiFetch;
window.apiFetch = function (method, path, body, showErr = true) {
  if (method === 'GET' && /^\/api\/vendors(\?|$)/.test(path) && USER && !can('vendors.read')) return Promise.resolve([]);
  return _v14ApiFetch(method, path, body, showErr);
};

let _metaCache = null;
async function getMeta() {
  if (!_metaCache) _metaCache = await GET('/api/meta');
  return _metaCache;
}

// ── Small helpers ──
const V15 = {
  stageColor: { sourced: 'var(--t3)', screening: 'var(--cyan)', shortlisted: 'var(--violet)', interview: 'var(--amber)',
                offer: 'var(--acid)', hired: '#059669', rejected: 'var(--rose)' },
  stageLabel: { sourced: 'Sourced', screening: 'Screening', shortlisted: 'Shortlisted', interview: 'Interview',
                offer: 'Offer', hired: 'Hired', rejected: 'Rejected' },
  stages: ['sourced', 'screening', 'shortlisted', 'interview', 'offer', 'hired', 'rejected'],
  recLabel: { strong_yes: 'Strong yes', yes: 'Yes', no: 'No', strong_no: 'Strong no' },
  recColor: { strong_yes: '#059669', yes: 'var(--acid)', no: 'var(--amber)', strong_no: 'var(--rose)' },
};
function stageBadge(stage) {
  const s = stage || 'sourced';
  const c = V15.stageColor[s] || 'var(--t3)';
  return `<span class="badge" style="color:${c};border-color:${c};background:transparent">${V15.stageLabel[s] || s}</span>`;
}
function val(id) { const el = document.getElementById(id); return el ? String(el.value).trim() : ''; }
function checked(id) { return !!document.getElementById(id)?.checked; }
function fmtNum(n) { return n === null || n === undefined || n === '' ? '—' : Number(n).toLocaleString('en-US', { maximumFractionDigits: 2 }); }
function money(n, cur) { return n === null || n === undefined || n === '' ? '—' : `${cur || ''} ${fmtNum(n)}`.trim(); }
function isoDate(d) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }
function plural(n, w) { return `${n} ${w}${n === 1 ? '' : 's'}`; }
function pageHead(title, sub, actions = '') {
  return `<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;gap:12px;flex-wrap:wrap">
    <div><h1 style="font-family:'Plus Jakarta Sans',sans-serif;font-size:21px;font-weight:800;letter-spacing:-.02em">${title}</h1>
    <p style="font-size:13px;color:var(--t3);margin-top:3px">${sub}</p></div>
    <div style="display:flex;gap:8px;flex-wrap:wrap">${actions}</div></div>`;
}
function statTile(label, value, sub = '', color = 'var(--acid)', onclick = '') {
  return `<div class="v15-tile"${onclick ? ` onclick="${onclick}" style="cursor:pointer"` : ''}>
    <div class="kpi-label">${label}</div>
    <div class="kpi-val" style="font-size:26px;color:${color}">${value}</div>
    ${sub ? `<div class="kpi-sub">${sub}</div>` : ''}</div>`;
}
function mhead(title, sub = '') {
  return `<div class="modal-head"><div><h3 style="font-family:'Plus Jakarta Sans',sans-serif;font-size:17px;font-weight:800">${title}</h3>
    ${sub ? `<p style="font-size:12px;color:var(--t3);margin-top:2px">${sub}</p>` : ''}</div>${closeBtn()}</div>`;
}
function emptyBox(msg) { return `<div class="empty" style="padding:36px;text-align:center;font-size:13px;color:var(--t3)">${msg}</div>`; }
function opt(value, label, sel) { return `<option value="${esc(value)}"${String(sel) === String(value) ? ' selected' : ''}>${label}</option>`; }

// Generic "confirm with an optional note" dialog
let _noteCb = null;
function askNote({ title, sub = '', label = 'Note (optional)', confirm = 'Confirm', danger = false, required = false, placeholder = '' }, cb) {
  _noteCb = { cb, required };
  openModal(`<div class="modal-box modal-in" style="max-width:440px">${mhead(title, sub)}
    <div class="modal-body"><div class="form-group"><label class="form-label">${label}</label>
      <textarea id="note-in" class="form-input" placeholder="${esc(placeholder)}"></textarea></div>
      <div id="note-err" class="form-err">Please add a note.</div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button>
      <button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" id="note-btn" onclick="_submitNote()">${confirm}</button></div></div>`);
  setTimeout(() => document.getElementById('note-in')?.focus(), 50);
}
async function _submitNote() {
  if (!_noteCb) return;
  const note = val('note-in');
  if (_noteCb.required && !note) { document.getElementById('note-err').style.display = 'block'; return; }
  const btn = document.getElementById('note-btn'); btn.disabled = true;
  try { await _noteCb.cb(note); } finally { if (document.getElementById('note-btn')) btn.disabled = false; }
}

// ── Styles for the new modules ──
(function v15Styles() {
  const st = document.createElement('style');
  st.textContent = `
  .v15-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:18px}
  .v15-tile{background:#fff;border:1px solid var(--b);border-radius:12px;padding:14px 16px;box-shadow:0 1px 3px rgba(30,40,80,.05);transition:border-color .15s}
  .v15-tile:hover{border-color:var(--ab)}
  .v15-grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  @media (max-width:900px){.v15-grid2{grid-template-columns:1fr}}
  .pipe-wrap{display:flex;gap:12px;overflow-x:auto;padding-bottom:12px;align-items:flex-start}
  .pipe-col{flex:1 0 190px;max-width:260px;background:#f8f9fc;border:1px solid var(--b);border-radius:12px;display:flex;flex-direction:column;max-height:calc(100vh - 230px)}
  .pipe-col.drop-ok{outline:2px dashed var(--acid);outline-offset:-2px;background:rgba(45,91,227,.04)}
  .pipe-col.drop-no{opacity:.45}
  .pipe-col-head{padding:10px 12px;border-bottom:1px solid var(--b);display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:700}
  .pipe-col-body{padding:8px;overflow-y:auto;display:grid;gap:8px;min-height:80px}
  .pipe-card{background:#fff;border:1px solid var(--b);border-radius:10px;padding:10px;cursor:pointer;box-shadow:0 1px 2px rgba(30,40,80,.05)}
  .pipe-card:hover{border-color:var(--ab)}
  .pipe-card[draggable=true]{cursor:grab}
  .pipe-card .pc-meta{font-size:10px;color:var(--t3);margin-top:3px}
  .pc-chips{display:flex;flex-wrap:wrap;gap:4px;margin-top:7px}
  .pc-chip{font-size:9px;font-weight:700;padding:2px 6px;border-radius:99px;background:var(--s3);color:var(--t2)}
  .stage-track{display:flex;flex-wrap:wrap;gap:5px}
  .stage-pill{font-size:10px;font-weight:700;padding:4px 10px;border-radius:99px;border:1px solid var(--b);background:#fff;color:var(--t3)}
  .stage-pill.clickable{cursor:pointer}
  .stage-pill.clickable:hover{border-color:var(--acid);color:var(--acid)}
  .stage-pill.cur{color:#fff}
  .tl-item{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--b2)}
  .tl-item:last-child{border-bottom:none}
  .tl-dot{width:8px;height:8px;border-radius:50%;margin-top:5px;flex-shrink:0}
  .v15-tabs{display:flex;gap:4px;border-bottom:1px solid var(--b);padding:0 22px;flex-shrink:0}
  .v15-tab{padding:10px 12px;font-size:12px;font-weight:600;color:var(--t3);cursor:pointer;border-bottom:2px solid transparent;margin-bottom:-1px}
  .v15-tab.on{color:var(--acid);border-bottom-color:var(--acid)}
  .task-row{display:flex;align-items:center;gap:10px;padding:8px 10px;border:1px solid var(--b);border-radius:9px}
  .task-row.done .task-title{text-decoration:line-through;color:var(--t3)}
  .ts-in{width:52px;padding:6px 4px;text-align:center;font-size:12px}
  .rating-row{display:flex;align-items:center;justify-content:space-between;gap:8px}
  .rate-btns{display:flex;gap:4px}
  .rate-btn{width:28px;height:28px;border-radius:7px;border:1px solid var(--b);background:#fff;font-size:12px;font-weight:700;cursor:pointer;color:var(--t2)}
  .rate-btn.on{background:var(--acid);color:#fff;border-color:var(--acid)}
  .role-chip{display:inline-block;font-size:9px;font-weight:700;letter-spacing:.04em;padding:2px 7px;border-radius:99px;background:var(--adim);color:var(--acid);border:1px solid var(--ab);text-transform:uppercase}
  .alert-row{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:9px;font-size:12px;border:1px solid}
  .b-pending_approval,.b-submitted,.b-on_notice{background:var(--adm);color:var(--amber);border-color:var(--amb)}
  .b-approved,.b-accepted{background:var(--adim);color:var(--acid);border-color:var(--ab)}
  .b-sent,.b-onboarding{background:var(--cdim);color:var(--cyan);border-color:var(--cb)}
  .b-declined{background:var(--rdim);color:var(--rose);border-color:var(--rb)}
  .b-draft,.b-withdrawn,.b-ended,.b-cancelled,.b-exited{background:var(--s3);color:var(--t3);border-color:var(--b)}
  `;
  document.head.appendChild(st);
})();

// ── Status badges for the new records ──
const _v14Badge = window.badge;
window.badge = function (status = '') {
  const extra = { pending_approval: '◌ Pending approval', approved: '✓ Approved', sent: '➤ Sent', accepted: '✓ Accepted',
    declined: '✕ Declined', withdrawn: '○ Withdrawn', draft: '✎ Draft', submitted: '◌ Submitted', onboarding: '◷ Onboarding',
    on_notice: '◌ On notice', exited: '○ Exited', ended: '○ Ended', cancelled: '○ Cancelled' };
  if (extra[status]) return `<span class="badge b-${status}">${extra[status]}</span>`;
  return _v14Badge(status);
};

// Score is hidden from vendor partners; show a neutral ring instead of "undefined"
const _v14ScoreRing = window.scoreRing;
window.scoreRing = function (score, size = 36) {
  if (score === null || score === undefined || score === '' || isNaN(Number(score))) {
    return `<div style="width:${size}px;height:${size}px;border-radius:50%;border:3px solid var(--s3);display:flex;align-items:center;justify-content:center;font-size:${Math.floor(size * .3)}px;color:var(--t4);font-weight:700;flex-shrink:0" title="Score not shared">—</div>`;
  }
  return _v14ScoreRing(score, size);
};

// ════════════════════════════════════════
// NAVIGATION
// ════════════════════════════════════════
(function addNavItems() {
  const icon = (p) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">${p}</svg>`;
  const item = (id, label, svg, badgeCls = '') =>
    `<div class="nav-item" id="nav-${id}" onclick="goTo('${id}')">${icon(svg)}<span class="nav-label" id="nl-${id}">${label}</span>${badgeCls !== null ? `<span class="nav-badge ${badgeCls}" id="nb-${id}" style="display:none">0</span>` : ''}</div>`;
  const ats = item('pipeline', 'Pipeline', '<rect x="3" y="4" width="5" height="16" rx="1"/><rect x="10" y="4" width="5" height="11" rx="1"/><rect x="17" y="4" width="4" height="7" rx="1"/>', null)
    + item('offers', 'Offers', '<path d="M20 12v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8"/><rect x="2" y="7" width="20" height="5" rx="1"/><path d="M12 22V7M12 7c-2-4-6-4-6-1s4 1 6 1zm0 0c2-4 6-4 6-1s-4 1-6 1z"/>', 'amber');
  const hr = `<div class="nav-sec" id="nav-sec-people" style="margin-top:10px">People</div>`
    + item('employees', 'Employees', '<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/>', null)
    + item('onboarding', 'Onboarding', '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>', 'cyan')
    + item('leave', 'Leave', '<path d="M8 2v4M16 2v4"/><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M9 15l2 2 4-4"/>', 'amber')
    + item('placements', 'Placements', '<path d="M3 21h18M5 21V7l7-4 7 4v14"/><path d="M9 21v-6h6v6"/>', 'violet')
    + item('timesheets', 'Timesheets', '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/>', 'amber');
  const admin = `<div class="nav-sec" id="nav-sec-admin" style="margin-top:10px">Admin</div>`
    + item('users', 'Users & Roles', '<circle cx="9" cy="8" r="4"/><path d="M2 21v-1a7 7 0 0 1 14 0v1"/><path d="M19 8v6M22 11h-6"/>', null);
  document.getElementById('nav-interviews')?.insertAdjacentHTML('afterend', ats + hr);
  document.getElementById('nav-settings')?.insertAdjacentHTML('afterend', admin);
  const reports = [...document.querySelectorAll('.sidebar .nav-sec')].find(e => e.textContent.trim() === 'Reports');
  if (reports) reports.id = 'nav-sec-reports';
  const ws = [...document.querySelectorAll('.sidebar .nav-sec')].find(e => e.textContent.trim() === 'Workspace');
  if (ws) ws.id = 'nav-sec-workspace';
})();

// Who may open which page (the server checks again on every request)
const PAGE_ACCESS = {
  dashboard: () => true,
  vendors: () => can('vendors.read') && !isRole('vendor'),
  requirements: () => can('requirements.read'),
  candidates: () => can('candidates.read'),
  interviews: () => can('interviews.read'),
  pipeline: () => can('candidates.read') && !isRole('vendor'),
  offers: () => can('offers.read'),
  employees: () => can('hr.read'),
  onboarding: () => can('hr.read'),
  leave: () => can('hr.read') || can('leave.apply'),
  placements: () => can('hr.read'),
  timesheets: () => can('hr.read'),
  analytics: () => can('analytics.read'),
  settings: () => true,
  users: () => can('users.manage'),
};
const EXTRA_PAGES = {}; // filled by the module sections below: key -> {label, render}

function applyRoleNav() {
  Object.keys(PAGE_ACCESS).forEach(p => {
    const el = document.getElementById('nav-' + p);
    if (el) el.style.display = PAGE_ACCESS[p]() ? '' : 'none';
  });
  const anyVisible = ids => ids.some(p => PAGE_ACCESS[p]());
  const sec = (id, ids) => { const el = document.getElementById(id); if (el) el.style.display = anyVisible(ids) ? '' : 'none'; };
  sec('nav-sec-people', ['employees', 'onboarding', 'leave', 'placements', 'timesheets']);
  sec('nav-sec-reports', ['analytics', 'settings']);
  sec('nav-sec-admin', ['users']);
  const nl = document.getElementById('nl-leave');
  if (nl) nl.textContent = can('hr.read') ? 'Leave' : 'My Leave';
  PAGE_LABELS.leave = can('hr.read') ? 'Leave' : 'My Leave';
  const roleEl = document.getElementById('sidebar-role');
  if (roleEl && USER) roleEl.textContent = (USER.role_label || 'User') + (USER.vendor_name ? ' · ' + USER.vendor_name : '');
  const pd = document.getElementById('pd-email');
  if (pd && USER) pd.innerHTML = `${esc(USER.email || '')}<div style="margin-top:4px"><span class="role-chip">${esc(USER.role_label || USER.role || '')}</span></div>`;
}

const _v14StartApp = window.startApp;
window.startApp = function () {
  _metaCache = null;
  applyRoleNav();
  _v14StartApp();
};

// Navigation with the new pages and a permission check
window.goTo = function (page, afterRender) {
  if (!PAGE_LABELS[page]) page = 'dashboard';
  if (PAGE_ACCESS[page] && !PAGE_ACCESS[page]()) page = 'dashboard';
  document.querySelectorAll('.nav-item').forEach(el => el.classList.remove('active'));
  document.getElementById('nav-' + page)?.classList.add('active');
  document.getElementById('breadcrumb').textContent = PAGE_LABELS[page];
  document.getElementById('global-search').value = '';
  if (page !== currentPage) clearFloatingBars();
  currentPage = page;
  if (typeof _reqViewMode !== 'undefined') _reqViewMode = 'cards';
  if (typeof _intViewMode !== 'undefined') _intViewMode = 'list';
  const seq = ++_navSeq;
  const area = document.getElementById('page-area');
  area.style.opacity = '0';
  area.style.transform = 'translateY(8px)';
  area.innerHTML = loader();
  setTimeout(async () => {
    if (seq !== _navSeq) return;
    const renders = {
      dashboard: () => window.renderDashboard(), vendors: () => window.renderVendors(), requirements: () => window.renderRequirements(),
      candidates: () => window.renderCandidates(), interviews: () => window.renderInterviews(), analytics: () => window.renderAnalytics(),
      settings: () => window.renderSettings(),
    };
    Object.keys(EXTRA_PAGES).forEach(k => { renders[k] = () => EXTRA_PAGES[k].render(); });
    try {
      await renders[page]();
      if (typeof afterRender === 'function') afterRender();
    } catch (e) {
      if (!e.handled) console.error(e);
      area.innerHTML = `<div class="empty" style="padding:60px">Could not load this page. <button class="btn btn-ghost btn-sm" style="margin-left:8px" onclick="goTo('${page}')">Retry</button></div>`;
    }
    area.style.transition = 'all .28s cubic-bezier(.16,1,.3,1)';
    area.style.opacity = '1';
    area.style.transform = 'translateY(0)';
  }, 80);
};

function registerPage(key, label, render) {
  EXTRA_PAGES[key] = { label, render };
  PAGE_LABELS[key] = label;
}

const _v14Refresh = window.refreshCurrentPage;
window.refreshCurrentPage = function () {
  if (EXTRA_PAGES[currentPage]) { updateBadges(); return EXTRA_PAGES[currentPage].render(); }
  return _v14Refresh();
};

// Sidebar counters for approvers
const _v14UpdateBadges = window.updateBadges;
window.updateBadges = async function () {
  await _v14UpdateBadges();
  if (!TOKEN) return;
  try {
    const d = await apiFetch('GET', '/api/my-dashboard', null, false);
    const setB = (id, n) => { const el = document.getElementById('nb-' + id); if (el) { el.textContent = n; el.style.display = n ? '' : 'none'; } };
    setB('offers', can('offers.approve') && d.offers ? d.offers.pending_approval : 0);
    setB('leave', can('leave.approve') && d.hr ? d.hr.pending_leaves : 0);
    setB('timesheets', can('timesheets.approve') && d.hr ? d.hr.timesheets_to_approve : 0);
    setB('onboarding', d.hr ? d.hr.onboarding : 0);
    setB('placements', d.hr ? d.hr.contracts_ending : 0);
  } catch {}
};

// ════════════════════════════════════════
// HIDE CONTROLS THE ROLE CANNOT USE
// ════════════════════════════════════════
const UI_GUARDS = [
  [/\b(openAddVendorModal|openEditVendorModal|toggleVendorStatus|openRatingModal)\(/, 'vendors.write'],
  [/\b(openAddReqModal|openEditReqModal)\(/, 'requirements.write'],
  [/\bopenAddCandModal\(/, 'candidates.create'],
  [/\bopenUploadCvModal\(/, 'cv.upload'],
  [/\b(openEditCandModal|updateCandStatus|openBulkCandModal|toggleCandSelect|rescoreCv|updateBulkBar)\(/, 'candidates.write'],
  [/\b(openScheduleModal|deleteInterview)\(/, 'interviews.write'],
  [/\b(saveIntFeedback|updateIntStatus)\(/, 'interviews.feedback'],
  [/\b(exportData|exportAnalyticsCSV)\(/, 'analytics.read'],
  [/\btoggleCompare\(|openCompareModal\(/, 'vendors.read'],
];
const DELETE_PERM = { vendors: 'vendors.write', requirements: 'requirements.write', candidates: 'candidates.write', interviews: 'interviews.write' };

function guardNode(root) {
  if (!USER || !root || !root.querySelectorAll) return;
  const els = [...root.querySelectorAll('[onclick],[onchange]')];
  if (root.matches && root.matches('[onclick],[onchange]')) els.unshift(root);
  els.forEach(el => {
    const code = (el.getAttribute('onclick') || '') + ' ' + (el.getAttribute('onchange') || '');
    let perm = null;
    for (const [rx, p] of UI_GUARDS) if (rx.test(code)) { perm = p; break; }
    const del = /\bdeleteEntity\('(\w+)'/.exec(code);
    if (del) perm = DELETE_PERM[del[1]] || 'users.manage';
    if (perm && !can(perm)) {
      const cell = (el.tagName === 'INPUT' && el.type === 'checkbox') ? el.closest('td,th') : null;
      (cell || el).style.display = 'none';
      (cell || el).setAttribute('data-guarded', '1');
    }
  });
  // Hide a "Update Status" block when none of its buttons is usable
  document.querySelectorAll('#cand-status-btns,#int-status-btns').forEach(box => {
    if (box.children.length && [...box.children].every(b => b.style.display === 'none')) box.parentElement.style.display = 'none';
  });
  // The feedback box is only useful to someone who can save it
  if (!can('interviews.feedback')) document.querySelectorAll('textarea[id^="int-fb-"]').forEach(t => { const g = t.closest('.form-group'); if (g) g.style.display = 'none'; });
}
(function startGuards() {
  const obs = new MutationObserver(muts => {
    for (const m of muts) m.addedNodes.forEach(n => { if (n.nodeType === 1) guardNode(n); });
  });
  ['page-area', 'modal-root'].forEach(id => { const el = document.getElementById(id); if (el) obs.observe(el, { childList: true, subtree: true }); });
  // bulk/compare bars are appended to body
  new MutationObserver(muts => muts.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1 && /bulk-bar|compare-bar/.test(n.id || '')) guardNode(n); })))
    .observe(document.body, { childList: true });
})();

// ════════════════════════════════════════
// DASHBOARDS PER ROLE
// ════════════════════════════════════════
const _v14RenderDash = window.renderDashboard;
window.renderDashboard = async function () {
  if (isRole('vendor')) return renderVendorDashboard();
  if (isRole('hiring_manager')) return renderManagerDashboard();
  await _v14RenderDash();
  if (currentPage !== 'dashboard') return;
  const d = await apiFetch('GET', '/api/my-dashboard', null, false).catch(() => null);
  const wrap = document.querySelector('#page-area > div');
  if (!d || !wrap || document.getElementById('mywork-panel')) return;
  const parts = [];
  if (d.pipeline) {
    parts.push(`<div class="card"><div class="card-head"><div class="card-title">Hiring pipeline</div>
      ${PAGE_ACCESS.pipeline() ? `<button class="btn btn-ghost btn-xs" onclick="goTo('pipeline')">Open board ›</button>` : ''}</div>
      <div class="card-body" style="display:flex;gap:6px;flex-wrap:wrap">
      ${V15.stages.map(s => `<div style="flex:1;min-width:78px;text-align:center;padding:8px 4px;border-radius:9px;background:#f8f9fc;border:1px solid var(--b)">
        <div style="font-family:'Plus Jakarta Sans',sans-serif;font-size:20px;font-weight:800;color:${V15.stageColor[s]}">${d.pipeline[s] || 0}</div>
        <div style="font-size:10px;color:var(--t3);font-weight:600">${V15.stageLabel[s]}</div></div>`).join('')}
      </div></div>`);
  }
  const tiles = [];
  if (d.offers) {
    tiles.push(statTile('Offers to approve', d.offers.pending_approval, can('offers.approve') ? 'Needs your decision' : 'Awaiting approval', 'var(--amber)', "goTo('offers')"));
    tiles.push(statTile('Offers out', d.offers.awaiting_candidate, 'Waiting for the candidate', 'var(--cyan)', "goTo('offers')"));
  }
  if (d.hr) {
    tiles.push(statTile('Headcount', d.hr.headcount, `${plural(d.hr.consultants, 'active placement')}`, 'var(--acid)', "goTo('employees')"));
    tiles.push(statTile('Onboarding', d.hr.onboarding, 'New joiners in progress', 'var(--cyan)', "goTo('onboarding')"));
    tiles.push(statTile('Leave requests', d.hr.pending_leaves, 'Pending approval', 'var(--amber)', "goTo('leave')"));
    tiles.push(statTile('Timesheets', d.hr.timesheets_to_approve, 'Submitted for approval', 'var(--violet)', "goTo('timesheets')"));
    tiles.push(statTile('Contracts ending', d.hr.contracts_ending, 'In the next 30 days', d.hr.contracts_ending ? 'var(--rose)' : 'var(--t3)', "goTo('placements')"));
  }
  if (tiles.length) parts.push(`<div class="v15-tiles" style="margin:0">${tiles.join('')}</div>`);
  if (!parts.length) return;
  const panel = document.createElement('div');
  panel.id = 'mywork-panel';
  panel.style.cssText = 'display:grid;gap:14px;margin-bottom:18px';
  panel.innerHTML = parts.join('');
  wrap.insertBefore(panel, wrap.children[1] || null);
};

async function renderVendorDashboard() {
  const d = await GET('/api/my-dashboard');
  const area = document.getElementById('page-area');
  const c = d.counts || {};
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead(`Good ${getGreeting()}, ${esc((USER.name || '').split(' ')[0])}`, `Vendor partner portal${d.vendor ? ' · ' + d.vendor.name : ''}`,
      can('cv.upload') ? `<button class="btn btn-primary" onclick="openUploadCvModal()">⬆ Submit CVs</button>` : '')}
    <div class="v15-tiles">
      ${statTile('Open requirements', c.requirements || 0, 'Assigned to you', 'var(--acid)', "goTo('requirements')")}
      ${statTile('Candidates submitted', c.submitted || 0, 'All time', 'var(--violet)', "goTo('candidates')")}
      ${statTile('In process', c.in_process || 0, 'Shortlisted, interview or offer', 'var(--cyan)')}
      ${statTile('Interviews', c.interviews || 0, 'Scheduled', 'var(--amber)', "goTo('interviews')")}
      ${statTile('Hired', c.hired || 0, 'Placed with the client', '#059669')}
    </div>
    <div class="card" style="margin-bottom:16px"><div class="card-head"><div class="card-title">Open requirements</div></div>
      ${(d.requirements || []).length ? `<table class="tbl"><thead><tr><th>Role</th><th>Client</th><th>Location</th><th>Skills</th><th>Deadline</th><th>Your submissions</th><th></th></tr></thead><tbody>
      ${d.requirements.map(r => `<tr onclick="openReqDetail(${r.id})">
        <td><div style="font-weight:700;font-size:13px">${r.title}</div><div style="margin-top:3px">${badge(r.priority)}</div></td>
        <td style="font-size:12px">${r.client || '—'}</td><td style="font-size:12px">${r.location || '—'}</td>
        <td>${(r.stack || []).slice(0, 4).map(techTag).join('')}</td>
        <td style="font-size:12px">${fmt(r.deadline)}</td><td style="font-weight:700">${r.my_submissions}</td>
        <td onclick="event.stopPropagation()">${can('cv.upload') ? `<button class="btn btn-primary btn-xs" onclick="openUploadCvModal({requirementId:${r.id}})">Submit CV</button>` : ''}</td></tr>`).join('')}
      </tbody></table>` : emptyBox('No open requirements are assigned to your company at the moment.')}</div>
    <div class="v15-grid2">
      <div class="card"><div class="card-head"><div class="card-title">Your recent candidates</div><button class="btn btn-ghost btn-xs" onclick="goTo('candidates')">All ›</button></div>
        <div class="card-body" style="display:grid;gap:8px">
        ${(d.candidates || []).map(x => `<div style="display:flex;align-items:center;gap:10px;cursor:pointer" onclick="openCandidateDetail(${x.id})">
          ${ava(unesc(x.name) || '?', 30)}<div style="flex:1;min-width:0"><div style="font-size:13px;font-weight:600">${x.name}</div>
          <div style="font-size:11px;color:var(--t3)">${x.req_title || x.role || '—'}</div></div>${stageBadge(x.stage)}</div>`).join('') || emptyBox('No candidates submitted yet.')}
        </div></div>
      <div class="card"><div class="card-head"><div class="card-title">Upcoming interviews</div></div>
        <div class="card-body" style="display:grid;gap:8px">
        ${(d.interviews || []).map(i => `<div style="display:flex;justify-content:space-between;gap:10px;cursor:pointer" onclick="openInterviewDetail(${i.id})">
          <div><div style="font-size:13px;font-weight:600">${i.candidate_name || '—'}</div><div style="font-size:11px;color:var(--t3)">${i.interview_type} · ${i.mode || ''}</div></div>
          <div style="text-align:right;font-size:11px;color:var(--t2)">${fmt(i.interview_date)}<div style="color:var(--t3)">${i.interview_time || ''}</div></div></div>`).join('') || emptyBox('No interviews scheduled.')}
        </div></div>
    </div></div>`;
}

async function renderManagerDashboard() {
  const d = await GET('/api/my-dashboard');
  const area = document.getElementById('page-area');
  const reqs = d.requirements || [];
  const sum = k => reqs.reduce((a, r) => a + (r[k] || 0), 0);
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead(`Good ${getGreeting()}, ${esc((USER.name || '').split(' ')[0])}`, 'Your requirements, candidates to review and interviews')}
    <div class="v15-tiles">
      ${statTile('My requirements', reqs.filter(r => r.status !== 'closed').length, 'Open or in progress', 'var(--acid)', "goTo('requirements')")}
      ${statTile('To review', (d.to_review || []).length, 'Screening and shortlisted', 'var(--violet)', "goTo('pipeline')")}
      ${statTile('Interviewing', sum('interviewing'), 'Candidates in interview', 'var(--amber)', "goTo('pipeline')")}
      ${statTile('Scorecards due', (d.pending_scorecards || []).length, 'Interviews you took', (d.pending_scorecards || []).length ? 'var(--rose)' : 'var(--t3)')}
      ${statTile('Offers', sum('offers'), 'Offer or hired', '#059669', "goTo('offers')")}
    </div>
    <div class="card" style="margin-bottom:16px"><div class="card-head"><div class="card-title">My requirements</div></div>
      ${reqs.length ? `<table class="tbl"><thead><tr><th>Role</th><th>Status</th><th>Candidates</th><th>Shortlisted</th><th>Interview</th><th>Offer / hired</th><th>Deadline</th></tr></thead><tbody>
      ${reqs.map(r => `<tr onclick="_pipeReq='${r.id}';goTo('pipeline')" title="Open in the pipeline">
        <td><div style="font-weight:700;font-size:13px">${r.title}</div><div style="font-size:11px;color:var(--t3)">${r.client || ''}</div></td>
        <td>${badge(r.status)}</td><td style="font-weight:700">${r.total}</td><td>${r.shortlisted}</td><td>${r.interviewing}</td><td>${r.offers}</td>
        <td style="font-size:12px">${fmt(r.deadline)}</td></tr>`).join('')}
      </tbody></table>` : emptyBox('No requirements are assigned to you as hiring manager yet.')}</div>
    <div class="v15-grid2">
      <div class="card"><div class="card-head"><div class="card-title">Candidates to review</div></div>
        <div class="card-body" style="display:grid;gap:8px">
        ${(d.to_review || []).map(x => `<div style="display:flex;align-items:center;gap:10px;cursor:pointer" onclick="openCandidateDetail(${x.id})">
          ${scoreRing(x.score, 32)}<div style="flex:1;min-width:0"><div style="font-size:13px;font-weight:600">${x.name}</div>
          <div style="font-size:11px;color:var(--t3)">${x.req_title || ''}</div></div>${stageBadge(x.stage)}</div>`).join('') || emptyBox('Nothing waiting for review.')}
        </div></div>
      <div class="card"><div class="card-head"><div class="card-title">Interviews</div></div>
        <div class="card-body" style="display:grid;gap:8px">
        ${(d.pending_scorecards || []).map(i => `<div class="alert-row" style="border-color:var(--rb);background:var(--rdim);cursor:pointer" onclick="openInterviewDetail(${i.id})">
          <span>📝</span><div style="flex:1"><b>Scorecard due:</b> ${i.candidate_name || ''} · ${i.interview_type} (${fmt(i.interview_date)})</div></div>`).join('')}
        ${(d.interviews || []).map(i => `<div style="display:flex;justify-content:space-between;gap:10px;cursor:pointer" onclick="openInterviewDetail(${i.id})">
          <div><div style="font-size:13px;font-weight:600">${i.candidate_name || '—'}</div><div style="font-size:11px;color:var(--t3)">${i.interview_type} · ${i.req_title || ''}</div></div>
          <div style="text-align:right;font-size:11px;color:var(--t2)">${fmt(i.interview_date)}<div style="color:var(--t3)">${i.interview_time || ''}</div></div></div>`).join('')}
        ${!(d.interviews || []).length && !(d.pending_scorecards || []).length ? emptyBox('No upcoming interviews.') : ''}
        </div></div>
    </div></div>`;
}

// ════════════════════════════════════════
// PIPELINE (kanban)
// ════════════════════════════════════════
let _pipeReq = 'all';
let _pipeData = null;
registerPage('pipeline', 'Pipeline', renderPipeline);

async function renderPipeline() {
  const d = await GET(`/api/pipeline?requirement=${encodeURIComponent(_pipeReq)}`);
  _pipeData = d;
  const area = document.getElementById('page-area');
  const canMove = can('pipeline.move');
  const total = d.stages.reduce((a, s) => a + s.candidates.length, 0);
  area.innerHTML = `<div class="fade-up">
    ${pageHead('Hiring Pipeline', canMove ? 'Drag a candidate card to move it to another stage. Every move is recorded on the candidate timeline.' : 'Candidates by hiring stage',
      `<select class="form-input" style="height:34px;font-size:12px;width:260px" onchange="_pipeReq=this.value;renderPipeline()">
        ${opt('all', `All requirements (${total})`, _pipeReq)}
        ${d.requirements.map(r => opt(r.id, `${r.title} · ${r.client || ''} (${r.cand_count})`, _pipeReq)).join('')}
      </select>`)}
    <div class="pipe-wrap">
      ${d.stages.map(st => `<div class="pipe-col" data-stage="${st.key}"
          ondragover="pipeDragOver(event,'${st.key}')" ondragleave="this.classList.remove('drop-ok')" ondrop="pipeDrop(event,'${st.key}')">
        <div class="pipe-col-head"><span style="color:${V15.stageColor[st.key]}">● ${st.label}</span><span class="pc-chip">${st.candidates.length}</span></div>
        <div class="pipe-col-body">
          ${st.candidates.map(c => pipeCard(c, canMove)).join('') || '<div style="font-size:11px;color:var(--t4);text-align:center;padding:14px 0">No candidates</div>'}
        </div></div>`).join('')}
    </div></div>`;
}

function pipeCard(c, canMove) {
  const chips = [];
  if (c.interview_count) chips.push(`📅 ${c.interview_count}`);
  if (c.scorecard_avg) chips.push(`★ ${c.scorecard_avg}/5`);
  if (c.offer_status) chips.push(`Offer: ${String(c.offer_status).replace('_', ' ')}`);
  if (c.cv_filename) chips.push('CV');
  if (c.source === 'careers') chips.push('Careers page');
  if (c.days_in_stage !== null && c.days_in_stage !== undefined) chips.push(`${c.days_in_stage}d in stage`);
  return `<div class="pipe-card" draggable="${canMove}" ondragstart="pipeDragStart(event,${c.id},'${c.stage || 'sourced'}')" ondragend="pipeDragEnd()"
      onclick="openCandidateDetail(${c.id})">
    <div style="display:flex;gap:8px;align-items:flex-start">
      <div style="flex:1;min-width:0"><div style="font-size:12px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${c.name}</div>
        <div class="pc-meta">${c.req_title || c.role || '—'}</div><div class="pc-meta">${c.vendor_name || 'Direct'}</div></div>
      ${scoreRing(c.score, 30)}
    </div>
    <div class="pc-chips">${chips.map(x => `<span class="pc-chip">${x}</span>`).join('')}</div></div>`;
}

let _drag = null;
function pipeDragStart(e, id, from) {
  _drag = { id, from };
  e.dataTransfer.effectAllowed = 'move';
  try { e.dataTransfer.setData('text/plain', String(id)); } catch {}
  const allowed = _pipeData?.allowed_stages || [];
  document.querySelectorAll('.pipe-col').forEach(col => { if (!allowed.includes(col.dataset.stage)) col.classList.add('drop-no'); });
}
function pipeDragEnd() { document.querySelectorAll('.pipe-col').forEach(c => c.classList.remove('drop-ok', 'drop-no')); }
function pipeDragOver(e, stage) {
  if (!_drag || !(_pipeData?.allowed_stages || []).includes(stage) || stage === _drag.from) return;
  e.preventDefault();
  e.currentTarget.classList.add('drop-ok');
}
function pipeDrop(e, stage) {
  e.preventDefault();
  pipeDragEnd();
  if (!_drag || stage === _drag.from) return;
  const id = _drag.id; _drag = null;
  moveStage(id, stage);
}

// Move a candidate to a stage (asks for a note where it matters)
async function moveStage(cid, stage, after) {
  const done = async (note) => {
    await POST(`/api/candidates/${cid}/stage`, { stage, note });
    closeModal();
    toast(`Moved to ${V15.stageLabel[stage]}`, V15.stageColor[stage]);
    if (typeof after === 'function') after(); else refreshCurrentPage();
  };
  if (stage === 'offer' && can('offers.write')) return openOfferModal({ candidateId: cid });
  if (stage === 'rejected') return askNote({ title: 'Reject candidate', sub: 'The reason is kept on the candidate timeline', label: 'Reason', confirm: 'Reject', danger: true, required: true, placeholder: 'For example: skills gap in system design' }, done);
  if (stage === 'hired') return askNote({ title: 'Mark as hired', sub: 'An employee record with an onboarding checklist is created automatically', confirm: 'Mark hired' }, done);
  try { await done(''); } catch {}
}

// ════════════════════════════════════════
// CANDIDATE DETAIL: stage, offer, timeline, notes
// ════════════════════════════════════════
const _v14AiPanel = window.aiAssessmentPanel;
window.aiAssessmentPanel = function (c) { return can('ai.read') ? _v14AiPanel(c) : ''; };
const _v14CandDetail = window.openCandidateDetail;
window.openCandidateDetail = async function (id) {
  await _v14CandDetail(id);
  const body = document.querySelector('#modal-root .modal-body');
  if (!body) return;
  body.dataset.cand = id;
  if (!can('ai.read')) {  // vendor partners: no AI score in the header
    const lbl = [...document.querySelectorAll('#modal-root .detail-hero div')].find(d => d.textContent.trim() === 'AI SCORE');
    if (lbl) lbl.parentElement.remove();
  }
  const [c, tl, offers] = await Promise.all([
    GET(`/api/candidates/${id}`),
    apiFetch('GET', `/api/candidates/${id}/timeline`, null, false).catch(() => []),
    can('offers.read') ? apiFetch('GET', `/api/offers?candidate=${id}`, null, false).catch(() => []) : Promise.resolve([]),
  ]);
  if (document.querySelector('#modal-root .modal-body')?.dataset.cand !== String(id)) return; // closed or replaced
  const stage = c.stage || 'sourced';
  const allowed = isRole('hiring_manager') ? ['screening', 'shortlisted', 'interview', 'rejected'] : V15.stages;
  const canMove = can('pipeline.move');
  const openOffer = offers.find(o => ['draft', 'pending_approval', 'approved', 'sent'].includes(o.status));
  const lastOffer = offers[0];
  const top = document.createElement('div');
  top.innerHTML = `<div class="section-label">Hiring stage</div>
    <div class="stage-track">${V15.stages.map(s => {
      const cur = s === stage, click = canMove && !cur && allowed.includes(s);
      return `<span class="stage-pill${cur ? ' cur' : ''}${click ? ' clickable' : ''}" style="${cur ? `background:${V15.stageColor[s]};border-color:${V15.stageColor[s]}` : ''}"
        ${click ? `onclick="moveStage(${c.id},'${s}',()=>{openCandidateDetail(${c.id});refreshCurrentPage()})"` : ''}>${V15.stageLabel[s]}</span>`;
    }).join('')}</div>
    ${(lastOffer || (can('offers.write') && !openOffer && !['hired', 'rejected'].includes(stage))) ? `<div style="display:flex;align-items:center;gap:10px;margin-top:10px;flex-wrap:wrap">
      ${lastOffer ? `<span style="font-size:12px;color:var(--t2)">Latest offer: ${badge(lastOffer.status)} ${lastOffer.offer_type} · ${money(lastOffer.compensation, lastOffer.currency)} ${lastOffer.compensation_unit || ''}</span>
        <button class="btn btn-ghost btn-xs" onclick="closeModal();goTo('offers')">Offers ›</button>` : ''}
      ${can('offers.write') && !openOffer && !['hired', 'rejected'].includes(stage) ? `<button class="btn btn-primary btn-xs" onclick="openOfferModal({candidateId:${c.id}})">+ Create offer</button>` : ''}
    </div>` : ''}`;
  body.insertBefore(top, body.firstChild);

  const icons = { stage: ['➜', 'var(--acid)'], note: ['✎', 'var(--violet)'], offer: ['₹', '#059669'], scorecard: ['★', 'var(--amber)'], interview: ['📅', 'var(--cyan)'] };
  const tlBox = document.createElement('div');
  tlBox.innerHTML = `<div class="section-label">Timeline and notes</div>
    ${can('notes.write') ? `<div style="display:flex;gap:8px;margin-bottom:8px"><input id="cand-note-in" class="form-input" placeholder="Add a note for the hiring team…" onkeydown="if(event.key==='Enter')addCandNote(${c.id})"/>
      <button class="btn btn-ghost btn-sm" onclick="addCandNote(${c.id})">Add</button></div>` : ''}
    <div style="max-height:260px;overflow-y:auto">${tl.map(t => {
      const [ic, col] = icons[t.type] || ['•', 'var(--t3)'];
      return `<div class="tl-item"><div class="tl-dot" style="background:${col}"></div><div style="flex:1;min-width:0">
        <div style="font-size:12px;color:var(--t)"><span style="opacity:.7">${ic}</span> ${t.text}</div>
        ${t.note ? `<div style="font-size:11px;color:var(--t2);margin-top:2px;white-space:pre-line">${t.note}</div>` : ''}
        <div style="font-size:10px;color:var(--t4);margin-top:2px">${fmt(t.at)}${t.by ? ' · ' + t.by : ''}</div></div></div>`;
    }).join('') || '<div style="font-size:12px;color:var(--t3)">No activity yet</div>'}</div>`;
  body.appendChild(tlBox);
  guardNode(body);
};

async function addCandNote(cid) {
  const text = val('cand-note-in');
  if (!text) return;
  await POST(`/api/candidates/${cid}/notes`, { body: text });
  toast('Note added');
  openCandidateDetail(cid);
}

// ════════════════════════════════════════
// INTERVIEWS: platform interviewer and scorecards
// ════════════════════════════════════════
const _v14OpenSchedule = window.openScheduleModal;
window.openScheduleModal = async function (candId = null) {
  await _v14OpenSchedule(candId);
  const meta = await getMeta().catch(() => ({}));
  const anchor = document.getElementById('si-interviewer')?.closest('.g2');
  if (!anchor || document.getElementById('si-user')) return;
  const div = document.createElement('div');
  div.className = 'form-group';
  div.innerHTML = `<label class="form-label">Panel member (platform user)</label>
    <select id="si-user" class="form-input" onchange="if(this.value){const n=this.options[this.selectedIndex].dataset.name;const f=document.getElementById('si-interviewer');if(f&&!f.value)f.value=n;}">
      <option value="">Not linked</option>
      ${(meta.users || []).map(u => `<option value="${u.id}" data-name="${u.name}">${u.name} · ${(meta.roles || {})[u.role] || u.role}</option>`).join('')}
    </select>
    <div style="font-size:11px;color:var(--t3)">Linked users see the interview on their dashboard and can submit a scorecard.</div>`;
  anchor.insertAdjacentElement('afterend', div);
};

window.saveSchedule = async function () {
  const cid = parseInt(document.getElementById('si-cand').value);
  const date = document.getElementById('si-date').value;
  if (!cid || !date) { document.getElementById('si-err').style.display = 'block'; return; }
  const btn = document.getElementById('si-btn'); btn.disabled = true; btn.textContent = 'Scheduling…';
  const timeVal = document.getElementById('si-time').value;
  const fmtTime = timeVal ? new Date('1970-01-01T' + timeVal).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }) : 'TBD';
  try {
    await POST('/api/interviews', {
      candidate_id: cid, interview_type: document.getElementById('si-type').value,
      interview_date: date, interview_time: fmtTime,
      duration: parseInt(document.getElementById('si-dur').value),
      mode: document.getElementById('si-mode').value,
      interviewer: document.getElementById('si-interviewer').value.trim(),
      interviewer_user_id: parseInt(val('si-user')) || null,
      client: document.getElementById('si-client').value.trim(),
      notes: document.getElementById('si-notes').value.trim(),
    });
    closeModal(); refreshCurrentPage(); toast('Interview scheduled!', 'var(--amber)');
  } finally { btn.disabled = false; btn.textContent = 'Schedule'; }
};

const _v14IntDetail = window.openInterviewDetail;
window.openInterviewDetail = async function (id) {
  await _v14IntDetail(id);
  const body = document.querySelector('#modal-root .modal-body');
  if (!body || isRole('vendor')) return;
  body.dataset.int = id;
  const [iv, sc] = await Promise.all([GET(`/api/interviews/${id}`), GET(`/api/interviews/${id}/scorecards`)]);
  if (document.querySelector('#modal-root .modal-body')?.dataset.int !== String(id)) return;
  const mbox = body.closest('.modal-box'); if (mbox) mbox.style.maxWidth = '680px';
  const mine = sc.scorecards.find(s => s.user_id === USER.id);
  const box = document.createElement('div');
  const dims = [['technical', 'Technical skills'], ['communication', 'Communication'], ['problem_solving', 'Problem solving'], ['culture_fit', 'Culture fit']];
  box.innerHTML = `<div class="section-label">Scorecards ${iv.interviewer_user_name ? `<span style="text-transform:none;font-weight:500;color:var(--t3)">· panel: ${iv.interviewer_user_name}</span>` : ''}</div>
    ${sc.averages ? `<div class="v15-tiles" style="grid-template-columns:repeat(auto-fit,minmax(105px,1fr));margin-bottom:10px">
      ${dims.map(([k, l]) => statTile(l, sc.averages[k], '', 'var(--violet)')).join('')}${statTile('Overall', sc.averages.overall, plural(sc.scorecards.length, 'scorecard'), 'var(--acid)')}</div>` : ''}
    ${sc.scorecards.map(s => `<div style="border:1px solid var(--b);border-radius:9px;padding:10px;margin-bottom:8px">
      <div style="display:flex;justify-content:space-between;align-items:center"><b style="font-size:12px">${s.user_name || 'Interviewer'}</b>
        <span class="badge" style="color:${V15.recColor[s.recommendation]};border-color:${V15.recColor[s.recommendation]}">${V15.recLabel[s.recommendation] || s.recommendation}</span></div>
      <div style="font-size:11px;color:var(--t3);margin-top:4px">${dims.map(([k, l]) => `${l}: <b style="color:var(--t2)">${s[k]}</b>/5`).join(' · ')}</div>
      ${s.comments ? `<div style="font-size:12px;color:var(--t2);margin-top:6px;white-space:pre-line">${s.comments}</div>` : ''}</div>`).join('')
      || '<div style="font-size:12px;color:var(--t3);margin-bottom:8px">No scorecards yet.</div>'}
    ${can('scorecards.write') ? `<details ${mine || !sc.scorecards.length ? 'open' : ''} style="border:1px solid var(--ab);border-radius:9px;padding:10px;background:var(--adim)">
      <summary style="font-size:12px;font-weight:700;cursor:pointer;color:var(--acid)">${mine ? 'Update your scorecard' : 'Add your scorecard'}</summary>
      <div style="display:grid;gap:8px;margin-top:10px">
        ${dims.map(([k, l]) => `<div class="rating-row"><span style="font-size:12px">${l}</span><div class="rate-btns" data-dim="${k}">
          ${[1, 2, 3, 4, 5].map(n => `<button type="button" class="rate-btn${mine && mine[k] === n ? ' on' : ''}" onclick="pickRating(this,${n})">${n}</button>`).join('')}</div></div>`).join('')}
        <div class="form-group"><label class="form-label">Recommendation</label><select id="sc-rec" class="form-input">
          ${Object.keys(V15.recLabel).map(r => opt(r, V15.recLabel[r], mine ? mine.recommendation : 'yes')).join('')}</select></div>
        <div class="form-group"><label class="form-label">Comments</label><textarea id="sc-comments" class="form-input" placeholder="Strengths, concerns and evidence">${mine ? mine.comments || '' : ''}</textarea></div>
        <div id="sc-err" class="form-err">Please rate all four areas.</div>
        <div><button class="btn btn-primary btn-sm" onclick="saveScorecard(${id})">Save scorecard</button></div>
      </div></details>` : ''}`;
  body.appendChild(box);
};

function pickRating(btn, n) {
  btn.parentElement.querySelectorAll('.rate-btn').forEach(b => b.classList.remove('on'));
  btn.classList.add('on');
  btn.parentElement.dataset.val = n;
}
async function saveScorecard(iid) {
  const data = {};
  for (const g of document.querySelectorAll('.rate-btns')) {
    const on = g.querySelector('.rate-btn.on');
    if (!on) { document.getElementById('sc-err').style.display = 'block'; return; }
    data[g.dataset.dim] = parseInt(on.textContent);
  }
  data.recommendation = val('sc-rec');
  data.comments = val('sc-comments');
  await POST(`/api/interviews/${iid}/scorecards`, data);
  toast('Scorecard saved', 'var(--violet)');
  openInterviewDetail(iid);
  if (currentPage === 'dashboard') refreshCurrentPage();
}

// ════════════════════════════════════════
// REQUIREMENTS: hiring manager, careers page, employment type
// ════════════════════════════════════════
function reqExtraFields(prefix, r = {}) {
  const meta = _metaCache || {};
  const managers = (meta.users || []);
  return `<div class="g2" data-v15-req>
      <div class="form-group"><label class="form-label">Hiring Manager</label>
        <select id="${prefix}-hm" class="form-input"><option value="">None</option>
          ${managers.map(u => opt(u.id, `${u.name} · ${(meta.roles || {})[u.role] || u.role}`, r.hiring_manager_id)).join('')}</select></div>
      <div class="form-group"><label class="form-label">Employment Type</label>
        <select id="${prefix}-etype" class="form-input">${['Contract', 'Full-time', 'Contract-to-hire'].map(t => opt(t, t, r.employment_type || 'Contract')).join('')}</select></div>
    </div>
    <label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--t2);cursor:pointer" data-v15-req>
      <input type="checkbox" id="${prefix}-public" ${r.is_public ? 'checked' : ''} style="width:15px;height:15px;accent-color:var(--acid)"/>
      Publish on the careers page (client name and budget are never shown publicly)</label>`;
}

const _v14OpenAddReq = window.openAddReqModal;
window.openAddReqModal = async function () {
  await getMeta().catch(() => {});
  _v14OpenAddReq();
  const err = document.getElementById('ar-err');
  if (err && !document.getElementById('ar-hm')) err.insertAdjacentHTML('beforebegin', reqExtraFields('ar', { is_public: 1 }));
};
window.saveReq = async function () {
  const title = val('ar-title'), client = val('ar-client');
  if (!title || !client) { document.getElementById('ar-err').style.display = 'block'; return; }
  const btn = document.getElementById('ar-btn'); btn.disabled = true; btn.textContent = 'Posting…';
  try {
    await POST('/api/requirements', {
      title, client,
      vendor_id: parseInt(val('ar-vendor')) || null,
      budget: val('ar-budget'), location: val('ar-loc') || 'Remote',
      priority: val('ar-priority'), deadline: val('ar-deadline'),
      stack: val('ar-stack').split(',').map(s => s.trim()).filter(Boolean),
      description: val('ar-desc'),
      hiring_manager_id: parseInt(val('ar-hm')) || null,
      employment_type: val('ar-etype') || 'Contract',
      is_public: checked('ar-public'),
    });
    closeModal(); refreshCurrentPage(); toast(`"${title}" posted!`, 'var(--violet)');
  } finally { btn.disabled = false; btn.textContent = 'Post Requirement'; }
};

const _v14OpenEditReq = window.openEditReqModal;
window.openEditReqModal = async function (id) {
  const [r] = await Promise.all([GET(`/api/requirements/${id}`), getMeta().catch(() => {})]);
  await _v14OpenEditReq(id);
  const desc = document.getElementById('er-desc')?.closest('.form-group');
  if (desc && !document.getElementById('er-hm')) desc.insertAdjacentHTML('afterend', reqExtraFields('er', r));
};
window.saveEditReq = async function (id) {
  if (!val('er-title') || !val('er-client')) { toast('Title and client are required', 'var(--rose)'); return; }
  const btn = document.getElementById('er-btn'); btn.disabled = true; btn.textContent = 'Saving…';
  try {
    await PATCH(`/api/requirements/${id}`, {
      title: val('er-title'), client: val('er-client'),
      vendor_id: parseInt(val('er-vendor')) || null,
      budget: val('er-budget'), location: val('er-loc'),
      status: val('er-status'), priority: val('er-priority'), deadline: val('er-deadline'),
      submissions: parseInt(val('er-subs')) || 0,
      stack: val('er-stack').split(',').map(s => s.trim()).filter(Boolean),
      description: val('er-desc'),
      hiring_manager_id: parseInt(val('er-hm')) || null,
      employment_type: val('er-etype') || 'Contract',
      is_public: checked('er-public'),
    });
    closeModal(); refreshCurrentPage(); toast('Requirement updated!');
  } finally { btn.disabled = false; btn.textContent = 'Save Changes'; }
};

// Careers page shortcut on the Requirements page; hiring manager shown on the requirement detail
const _v14RenderReqs = window.renderRequirements;
window.renderRequirements = async function (q = '') {
  await _v14RenderReqs(q);
  if (isRole('vendor')) return;
  const head = document.querySelector('#page-area h1')?.parentElement?.parentElement;
  if (head && !document.getElementById('careers-link')) {
    const a = document.createElement('a');
    a.id = 'careers-link'; a.className = 'btn btn-ghost'; a.href = 'careers.html'; a.target = '_blank'; a.rel = 'noopener';
    a.textContent = '🌐 Careers page';
    const btn = head.querySelector('button');
    if (btn) { const box = document.createElement('div'); box.style.cssText = 'display:flex;gap:8px'; btn.replaceWith(box); box.append(a, btn); }
    else head.appendChild(a);
  }
};
const _v14ReqDetail = window.openReqDetail;
window.openReqDetail = async function (id) {
  await _v14ReqDetail(id);
  const body = document.querySelector('#modal-root .modal-body');
  if (!body || isRole('vendor')) return;
  const r = await GET(`/api/requirements/${id}`);
  const row = document.createElement('div');
  row.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:12px;color:var(--t2)';
  row.innerHTML = `<span class="pc-chip">${r.employment_type || 'Contract'}</span>
    <span class="pc-chip">Hiring manager: ${r.hiring_manager_name || 'not set'}</span>
    ${r.is_public ? `<a class="pc-chip" style="color:var(--acid);text-decoration:none" href="careers.html#job-${r.id}" target="_blank" rel="noopener">🌐 On careers page</a>` : '<span class="pc-chip">Not on careers page</span>'}
    ${PAGE_ACCESS.pipeline() ? `<button class="btn btn-ghost btn-xs" onclick="closeModal();_pipeReq='${r.id}';goTo('pipeline')">Pipeline ›</button>` : ''}`;
  body.insertBefore(row, body.firstChild);
};

// ════════════════════════════════════════
// OFFERS
// ════════════════════════════════════════
let _offerFilter = 'all';
registerPage('offers', 'Offers', renderOffers);

async function renderOffers() {
  const all = await GET('/api/offers');
  const area = document.getElementById('page-area');
  const groups = [['all', 'All'], ['pending_approval', 'Pending approval'], ['approved', 'Approved'], ['sent', 'Sent'], ['accepted', 'Accepted'], ['closed', 'Closed']];
  const inGroup = (o, g) => g === 'all' || (g === 'closed' ? ['declined', 'rejected', 'withdrawn'].includes(o.status) : o.status === g || (g === 'pending_approval' && o.status === 'draft'));
  const list = all.filter(o => inGroup(o, _offerFilter));
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Offers', can('offers.approve') ? 'Create, approve and track offers. Accepting an offer marks the candidate as hired and starts onboarding.' : 'Offers raised for candidates',
      can('offers.write') ? `<button class="btn btn-primary" onclick="openOfferModal()">+ New Offer</button>` : '')}
    <div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap">
      ${groups.map(([k, l]) => `<button class="chip${_offerFilter === k ? ' sel' : ''}" onclick="_offerFilter='${k}';renderOffers()">${l} <span style="font-size:10px;opacity:.7">${all.filter(o => inGroup(o, k)).length}</span></button>`).join('')}
    </div>
    <div class="card">${list.length ? `<table class="tbl"><thead><tr><th>Candidate</th><th>Requirement</th><th>Type</th><th>Compensation</th><th>Joining</th><th>Status</th><th>Raised by</th><th style="text-align:right">Actions</th></tr></thead><tbody>
      ${list.map(o => `<tr onclick="openCandidateDetail(${o.candidate_id})">
        <td><div style="font-weight:700;font-size:13px">${o.candidate_name || '—'}</div><div style="margin-top:2px">${stageBadge(o.candidate_stage)}</div></td>
        <td style="font-size:12px">${o.req_title || '—'}<div style="font-size:11px;color:var(--t3)">${o.req_client || ''}</div></td>
        <td style="font-size:12px">${o.offer_type}</td>
        <td style="font-size:12px;font-weight:600">${money(o.compensation, o.currency)}<div style="font-size:10px;color:var(--t3);font-weight:500">${o.compensation_unit || ''}${o.bill_rate ? ' · bill ' + fmtNum(o.bill_rate) : ''}</div></td>
        <td style="font-size:12px">${fmt(o.joining_date)}</td>
        <td>${badge(o.status)}${o.decision_note ? `<div style="font-size:10px;color:var(--t3);margin-top:3px;max-width:160px">${o.decision_note}</div>` : ''}</td>
        <td style="font-size:11px;color:var(--t2)">${o.created_by_name || '—'}${o.approved_by_name ? `<div style="color:var(--t3)">${o.status === 'rejected' ? 'Rejected' : 'Approved'} by ${o.approved_by_name}</div>` : ''}</td>
        <td style="text-align:right;white-space:nowrap" onclick="event.stopPropagation()">${offerActions(o)}</td></tr>`).join('')}
    </tbody></table>` : emptyBox('No offers in this view.')}</div></div>`;
}

function offerActions(o) {
  const b = [];
  const mineCreated = o.created_by === USER.id && !isRole('admin');
  const btn = (label, act, cls = 'btn-ghost') => `<button class="btn ${cls} btn-xs" onclick="offerAction(${o.id},'${act}')">${label}</button>`;
  if (can('offers.approve') && o.status === 'pending_approval' && !mineCreated) { b.push(btn('Approve', 'approve', 'btn-primary')); b.push(btn('Reject', 'reject', 'btn-danger')); }
  if (can('offers.write')) {
    if (['draft', 'rejected'].includes(o.status)) b.push(btn('Submit', 'submit', 'btn-primary'));
    if (o.status === 'approved') b.push(btn('Mark sent', 'send', 'btn-primary'));
    if (['approved', 'sent'].includes(o.status)) { b.push(btn('Accepted', 'accept')); b.push(btn('Declined', 'decline')); }
    if (['draft', 'pending_approval', 'rejected'].includes(o.status)) b.push(`<button class="btn btn-ghost btn-xs" onclick="openOfferModal({offerId:${o.id}})">Edit</button>`);
    if (['draft', 'pending_approval', 'approved', 'sent'].includes(o.status)) b.push(btn('Withdraw', 'withdraw'));
  }
  if (can('offers.approve') && o.status === 'pending_approval' && mineCreated) b.push('<span style="font-size:10px;color:var(--t3)">Another approver must decide</span>');
  return `<div style="display:inline-flex;gap:4px;flex-wrap:wrap;justify-content:flex-end">${b.join('')}</div>`;
}

async function offerAction(id, act) {
  const run = async (note) => {
    await POST(`/api/offers/${id}/${act}`, { note });
    closeModal();
    const msgs = { approve: 'Offer approved', reject: 'Offer rejected', submit: 'Submitted for approval', send: 'Offer marked as sent',
      accept: 'Offer accepted. Candidate hired and onboarding started', decline: 'Offer declined', withdraw: 'Offer withdrawn' };
    toast(msgs[act] || 'Done', act === 'accept' ? '#059669' : 'var(--violet)');
    refreshCurrentPage();
  };
  if (act === 'reject') return askNote({ title: 'Reject offer', label: 'Reason', required: true, confirm: 'Reject', danger: true }, run);
  if (act === 'approve') return askNote({ title: 'Approve offer', confirm: 'Approve' }, run);
  if (act === 'decline') return askNote({ title: 'Candidate declined the offer', label: 'Reason given by the candidate', confirm: 'Record decline', danger: true }, run);
  if (act === 'withdraw') return askNote({ title: 'Withdraw offer', confirm: 'Withdraw', danger: true }, run);
  if (act === 'accept') return askNote({ title: 'Candidate accepted the offer', sub: 'The candidate moves to Hired. An employee record, onboarding checklist and (for contracts) a placement are created.', confirm: 'Confirm acceptance' }, run);
  try { await run(''); } catch {}
}

async function openOfferModal({ candidateId = null, offerId = null } = {}) {
  const meta = await getMeta();
  let o = null, cands = [];
  if (offerId) o = await GET(`/api/offers/${offerId}`);
  else cands = (await GET('/api/candidates')).filter(c => !['hired', 'rejected'].includes(c.stage) || c.id === candidateId);
  const pre = o || {};
  openModal(`<div class="modal-box modal-in" style="max-width:520px">
    ${mhead(o ? 'Edit Offer' : 'New Offer', o ? `${o.candidate_name} · ${o.req_title || ''}` : 'The offer goes to an HR Manager or Admin for approval')}
    <div class="modal-body">
      ${o ? '' : `<div class="form-group"><label class="form-label">Candidate *</label><select id="of-cand" class="form-input">
        <option value="">Select candidate…</option>${cands.map(c => opt(c.id, `${c.name}${c.req_title ? ' · ' + c.req_title : ''}`, candidateId)).join('')}</select></div>`}
      <div class="g2">
        <div class="form-group"><label class="form-label">Offer Type</label><select id="of-type" class="form-input" onchange="document.getElementById('of-bill-g').style.display=this.value==='Contract'?'':'none'">
          ${meta.offer_types.map(t => opt(t, t, pre.offer_type || 'Full-time')).join('')}</select></div>
        <div class="form-group"><label class="form-label">Joining Date</label><input id="of-join" type="date" class="form-input" value="${pre.joining_date || ''}"/></div>
      </div>
      <div class="g2">
        <div class="form-group"><label class="form-label">Compensation *</label><input id="of-comp" type="number" min="0" step="any" class="form-input" value="${pre.compensation ?? ''}" placeholder="1800000"/></div>
        <div class="form-group"><label class="form-label">Unit</label><select id="of-unit" class="form-input">${meta.comp_units.map(u => opt(u, u, pre.compensation_unit || 'per annum')).join('')}</select></div>
      </div>
      <div class="g2">
        <div class="form-group"><label class="form-label">Currency</label><input id="of-cur" class="form-input" maxlength="5" value="${pre.currency || 'INR'}"/></div>
        <div class="form-group" id="of-bill-g" style="${(pre.offer_type || 'Full-time') === 'Contract' ? '' : 'display:none'}"><label class="form-label">Client Bill Rate</label><input id="of-bill" type="number" min="0" step="any" class="form-input" value="${pre.bill_rate ?? ''}"/></div>
      </div>
      <div class="form-group"><label class="form-label">Notes</label><textarea id="of-notes" class="form-input" placeholder="Benefits, notice period, conditions…">${pre.notes || ''}</textarea></div>
      ${o ? '' : `<label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--t2)"><input type="checkbox" id="of-draft" style="accent-color:var(--acid)"/> Save as draft (do not send for approval yet)</label>`}
      <div id="of-err" class="form-err"></div>
    </div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="of-btn" onclick="saveOffer(${offerId || 'null'})">${o ? 'Save' : 'Create Offer'}</button></div></div>`);
}

async function saveOffer(offerId) {
  const err = document.getElementById('of-err');
  const body = { offer_type: val('of-type'), compensation: val('of-comp'), compensation_unit: val('of-unit'), currency: val('of-cur'),
    bill_rate: val('of-type') === 'Contract' ? val('of-bill') : '', joining_date: val('of-join'), notes: val('of-notes') };
  if (!offerId) { body.candidate_id = parseInt(val('of-cand')); body.draft = checked('of-draft'); }
  if ((!offerId && !body.candidate_id) || !body.compensation) { err.textContent = 'Please choose a candidate and enter the compensation.'; err.style.display = 'block'; return; }
  const btn = document.getElementById('of-btn'); btn.disabled = true;
  try {
    if (offerId) await PATCH(`/api/offers/${offerId}`, body); else await POST('/api/offers', body);
    closeModal(); toast(offerId ? 'Offer updated' : (body.draft ? 'Offer saved as draft' : 'Offer sent for approval'), 'var(--violet)');
    refreshCurrentPage();
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; }
  finally { if (document.getElementById('of-btn')) btn.disabled = false; }
}

// ════════════════════════════════════════
// EMPLOYEES
// ════════════════════════════════════════
let _empFilter = 'current';
registerPage('employees', 'Employees', renderEmployees);

async function renderEmployees() {
  const all = await GET('/api/employees');
  const q = (document.getElementById('emp-q')?.value || '').toLowerCase();
  const area = document.getElementById('page-area');
  const filt = e => (_empFilter === 'all' || (_empFilter === 'current' ? e.status !== 'exited' : e.status === _empFilter));
  const cnt = s => all.filter(e => e.status === s).length;
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Employees', 'Staff and consultants. Hired candidates are added here automatically with an onboarding checklist.',
      can('hr.write') ? `<button class="btn btn-primary" onclick="openEmployeeForm()">+ Add Employee</button>` : '')}
    <div class="v15-tiles">
      ${statTile('Headcount', all.filter(e => e.status !== 'exited').length, 'Excluding exited', 'var(--acid)')}
      ${statTile('Onboarding', cnt('onboarding'), 'Checklist in progress', 'var(--cyan)', "goTo('onboarding')")}
      ${statTile('Consultants', all.filter(e => e.employment_type === 'Consultant' && e.status !== 'exited').length, 'Billed to clients', 'var(--violet)', "goTo('placements')")}
      ${statTile('On notice', cnt('on_notice'), 'Serving notice', 'var(--amber)')}
    </div>
    <div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap;align-items:center">
      ${[['current', 'Current'], ['onboarding', 'Onboarding'], ['active', 'Active'], ['on_notice', 'On notice'], ['exited', 'Exited'], ['all', 'All']].map(([k, l]) =>
        `<button class="chip${_empFilter === k ? ' sel' : ''}" onclick="_empFilter='${k}';renderEmployees()">${l}</button>`).join('')}
      <input id="emp-q" class="form-input" style="margin-left:auto;width:220px;height:32px;font-size:12px" placeholder="Search name, role, department…" value="${esc(q)}"
        oninput="clearTimeout(window._empT);window._empT=setTimeout(()=>{renderEmployees().then(()=>{const e=document.getElementById('emp-q');e.focus();e.setSelectionRange(e.value.length,e.value.length)})},250)"/>
    </div>
    <div class="card">${(() => {
      const list = all.filter(filt).filter(e => !q || [e.name, e.designation, e.department, e.employee_code].join(' ').toLowerCase().includes(q));
      return list.length ? `<table class="tbl"><thead><tr><th>Employee</th><th>Designation</th><th>Type</th><th>Status</th><th>Joined</th><th>Client</th><th>Onboarding</th></tr></thead><tbody>
      ${list.map(e => `<tr onclick="openEmployee(${e.id})">
        <td><div style="display:flex;align-items:center;gap:9px">${ava(unesc(e.name) || '?', 30)}<div><div style="font-weight:700;font-size:13px">${e.name}</div>
          <div style="font-size:11px;color:var(--t3)">${e.employee_code || ''}${e.user_id ? ' · has login' : ''}</div></div></div></td>
        <td style="font-size:12px">${e.designation || '—'}<div style="font-size:11px;color:var(--t3)">${e.department || ''}</div></td>
        <td style="font-size:12px">${e.employment_type}</td><td>${badge(e.status)}</td><td style="font-size:12px">${fmt(e.join_date)}</td>
        <td style="font-size:12px">${e.current_client || '—'}</td>
        <td style="width:140px">${e.tasks_total ? progBar(Math.round(e.tasks_done / e.tasks_total * 100), e.tasks_done === e.tasks_total ? '#059669' : 'var(--cyan)') : '<span style="font-size:11px;color:var(--t4)">—</span>'}</td></tr>`).join('')}
      </tbody></table>` : emptyBox('No employees match this view.');
    })()}</div></div>`;
}

let _empTab = 'profile';
async function openEmployee(id, tab) {
  if (tab) _empTab = tab;
  const e = await GET(`/api/employees/${id}`);
  const tabs = [['profile', 'Profile'], ['onboarding', `Onboarding (${e.onboarding.filter(t => t.done).length}/${e.onboarding.length})`], ['leave', 'Leave'], ['placements', `Placements (${e.placements.length})`]];
  openModal(`<div class="modal-box modal-in" style="max-width:680px">
    <div class="modal-head"><div style="display:flex;gap:12px;align-items:center">${ava(unesc(e.name) || '?', 44)}<div>
      <h3 style="font-family:'Plus Jakarta Sans',sans-serif;font-size:17px;font-weight:800">${e.name}</h3>
      <p style="font-size:12px;color:var(--t3);margin-top:2px">${e.designation || '—'} · ${e.employment_type} · ${e.employee_code || ''}</p>
      <div style="margin-top:5px">${badge(e.status)}</div></div></div>${closeBtn()}</div>
    <div class="v15-tabs">${tabs.map(([k, l]) => `<div class="v15-tab${_empTab === k ? ' on' : ''}" onclick="openEmployee(${e.id},'${k}')">${l}</div>`).join('')}</div>
    <div class="modal-body">${empTabBody(e)}</div>
    <div class="modal-foot">
      ${can('hr.write') ? `<button class="btn btn-danger btn-sm" style="margin-right:auto" onclick="deleteEmployee(${e.id},'${jsq(unesc(e.name))}')">Delete</button>` : ''}
      <button class="btn btn-ghost" onclick="closeModal()">Close</button>
      ${can('hr.write') && _empTab === 'profile' ? `<button class="btn btn-primary" onclick="openEmployeeForm(${e.id})">Edit</button>` : ''}
    </div></div>`);
}

function empTabBody(e) {
  if (_empTab === 'onboarding') {
    return `${e.onboarding.length ? progBar(Math.round(e.onboarding.filter(t => t.done).length / e.onboarding.length * 100), '#059669') : ''}
      <div style="display:grid;gap:6px">${e.onboarding.map(t => {
        const overdue = !t.done && t.due_date && t.due_date < todayISO();
        return `<div class="task-row${t.done ? ' done' : ''}">
          <input type="checkbox" ${t.done ? 'checked' : ''} ${can('hr.write') ? '' : 'disabled'} style="width:16px;height:16px;accent-color:#059669"
            onchange="toggleTask(${t.id},this.checked,${e.id})"/>
          <div style="flex:1"><div class="task-title" style="font-size:12px;font-weight:600">${t.title}</div>
            <div style="font-size:10px;color:${overdue ? 'var(--rose)' : 'var(--t3)'}">${t.category || ''}${t.due_date ? ' · due ' + fmt(t.due_date) : ''}${overdue ? ' · overdue' : ''}${t.done ? ` · done${t.done_by ? ' by ' + t.done_by : ''}` : ''}</div></div>
          ${can('hr.write') ? `<button class="btn btn-ghost btn-xs" title="Remove task" onclick="deleteTask(${t.id},${e.id})">✕</button>` : ''}</div>`;
      }).join('') || emptyBox('No onboarding tasks.')}</div>
      ${can('hr.write') ? `<div style="display:flex;gap:8px"><input id="task-new" class="form-input" placeholder="Add a task, for example: Sign NDA"/>
        <input id="task-due" type="date" class="form-input" style="width:150px"/>
        <button class="btn btn-ghost btn-sm" onclick="addTask(${e.id})">Add</button></div>` : ''}`;
  }
  if (_empTab === 'leave') {
    return `<div class="v15-tiles" style="margin:0">${Object.values(e.leave_balance).map(b => statTile(b.label, b.available === null ? '∞' : fmtNum(b.available),
        `${fmtNum(b.used)} used${b.pending ? ' · ' + fmtNum(b.pending) + ' pending' : ''}${b.allocated !== null ? ' of ' + b.allocated : ''}`, 'var(--acid)')).join('')}</div>
      ${e.leaves.length ? `<table class="tbl"><thead><tr><th>Type</th><th>Dates</th><th>Days</th><th>Status</th></tr></thead><tbody>
        ${e.leaves.map(l => `<tr><td style="font-size:12px">${(e.leave_balance[l.leave_type] || {}).label || l.leave_type}</td>
          <td style="font-size:12px">${fmt(l.start_date)}${l.end_date !== l.start_date ? ' – ' + fmt(l.end_date) : ''}</td><td>${fmtNum(l.days)}</td><td>${badge(l.status)}</td></tr>`).join('')}
      </tbody></table>` : emptyBox('No leave taken this year.')}
      ${can('hr.write') ? `<div><button class="btn btn-ghost btn-sm" onclick="openLeaveForm(${e.id})">+ Record leave</button></div>` : ''}`;
  }
  if (_empTab === 'placements') {
    return e.placements.map(p => `<div style="border:1px solid var(--b);border-radius:10px;padding:12px">
        <div style="display:flex;justify-content:space-between;align-items:center"><b>${p.client}</b>${badge(p.status)}</div>
        <div style="font-size:12px;color:var(--t2);margin-top:4px">${p.role || ''} · ${fmt(p.start_date)} to ${fmt(p.end_date)}${placementEndNote(p)}</div>
        <div style="font-size:12px;color:var(--t3);margin-top:4px">Bill ${money(p.bill_rate, p.currency)} / ${p.rate_unit} · Pay ${money(p.pay_rate, p.currency)} · Margin ${p.margin_pct !== null ? p.margin_pct + '%' : '—'}</div>
      </div>`).join('') || emptyBox('No client placements.')
      + (can('hr.write') ? `<div><button class="btn btn-ghost btn-sm" onclick="openPlacementForm(null,${e.id})">+ New placement</button></div>` : '');
  }
  const row = (k, v) => `<div class="info-row"><span class="ik">${k}</span><span class="iv">${v || '—'}</span></div>`;
  return `<div class="g2"><div>
      ${row('Email', e.email)}${row('Phone', e.phone)}${row('Department', e.department)}${row('Location', e.location)}</div><div>
      ${row('Join date', fmt(e.join_date))}${row('Exit date', e.exit_date ? fmt(e.exit_date) : '')}${row('Manager', e.manager_name)}${row('Compensation', e.compensation)}</div></div>
    ${e.candidate_id && PAGE_ACCESS.candidates() ? `<div><button class="btn btn-ghost btn-xs" onclick="closeModal();goTo('candidates',()=>openCandidateDetail(${e.candidate_id}))">View hiring record ›</button></div>` : ''}
    ${e.notes ? `<div style="font-size:12px;color:var(--t2);white-space:pre-line">${e.notes}</div>` : ''}`;
}

async function toggleTask(tid, done, eid) {
  const r = await PATCH(`/api/onboarding/${tid}`, { done });
  if (r.onboarding_completed) toast('Onboarding completed. Employee is now active.', '#059669');
  openEmployee(eid);
  if (['employees', 'onboarding', 'dashboard'].includes(currentPage)) refreshCurrentPage(); else updateBadges();
}
async function deleteTask(tid, eid) { await DELETE(`/api/onboarding/${tid}`); openEmployee(eid); }
async function addTask(eid) {
  const title = val('task-new');
  if (!title) return;
  await POST(`/api/employees/${eid}/onboarding`, { title, due_date: val('task-due') || null });
  openEmployee(eid);
}
async function deleteEmployee(id, name) {
  if (!confirm(`Delete employee "${name}" with their onboarding, leave and placement records? This cannot be undone.`)) return;
  await DELETE(`/api/employees/${id}`);
  closeModal(); toast(`${name} deleted`, 'var(--rose)'); refreshCurrentPage();
}

async function openEmployeeForm(id = null) {
  const e = id ? await GET(`/api/employees/${id}`) : {};
  const meta = await getMeta();
  const f = (k, label, type = 'text', ph = '') => `<div class="form-group"><label class="form-label">${label}</label><input id="em-${k}" type="${type}" class="form-input" value="${e[k] || ''}" placeholder="${ph}"/></div>`;
  openModal(`<div class="modal-box modal-in" style="max-width:560px">${mhead(id ? 'Edit Employee' : 'Add Employee', id ? e.name : 'An onboarding checklist is created for new joiners')}
    <div class="modal-body">
      <div class="g2">${f('name', 'Full Name *')}${f('employee_code', 'Employee Code', 'text', 'Auto if empty')}</div>
      <div class="g2">${f('email', 'Email', 'email')}${f('phone', 'Phone')}</div>
      <div class="g2">${f('designation', 'Designation')}${f('department', 'Department')}</div>
      <div class="g2">
        <div class="form-group"><label class="form-label">Employment Type</label><select id="em-employment_type" class="form-input">${meta.employment_types.map(t => opt(t, t, e.employment_type || 'Full-time')).join('')}</select></div>
        <div class="form-group"><label class="form-label">Status</label><select id="em-status" class="form-input">${[['onboarding', 'Onboarding'], ['active', 'Active'], ['on_notice', 'On notice'], ['exited', 'Exited']].map(([k, l]) => opt(k, l, e.status || 'onboarding')).join('')}</select></div>
      </div>
      <div class="g2">${f('join_date', 'Join Date', 'date')}${f('exit_date', 'Exit Date', 'date')}</div>
      <div class="g2">${f('location', 'Location')}${f('manager_name', 'Reporting Manager')}</div>
      ${f('compensation', 'Compensation', 'text', 'For example: INR 18,00,000 per annum')}
      <div class="form-group"><label class="form-label">Notes</label><textarea id="em-notes" class="form-input">${e.notes || ''}</textarea></div>
      <div id="em-err" class="form-err"></div>
    </div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="em-btn" onclick="saveEmployee(${id || 'null'})">${id ? 'Save' : 'Add Employee'}</button></div></div>`);
}
async function saveEmployee(id) {
  const keys = ['name', 'employee_code', 'email', 'phone', 'designation', 'department', 'employment_type', 'status', 'join_date', 'exit_date', 'location', 'manager_name', 'compensation', 'notes'];
  const body = {}; keys.forEach(k => { body[k] = val('em-' + k); });
  const err = document.getElementById('em-err');
  if (!body.name) { err.textContent = 'Name is required.'; err.style.display = 'block'; return; }
  const btn = document.getElementById('em-btn'); btn.disabled = true;
  try {
    const r = id ? await PATCH(`/api/employees/${id}`, body) : await POST('/api/employees', body);
    toast(id ? 'Employee updated' : 'Employee added');
    refreshCurrentPage();
    openEmployee(r.id || id, 'profile');
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; }
  finally { if (document.getElementById('em-btn')) btn.disabled = false; }
}

// ════════════════════════════════════════
// ONBOARDING
// ════════════════════════════════════════
registerPage('onboarding', 'Onboarding', renderOnboarding);
async function renderOnboarding() {
  const list = await GET('/api/onboarding');
  const area = document.getElementById('page-area');
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Onboarding', 'New joiners with an open checklist. When every task is done, the employee becomes Active automatically.')}
    ${list.length ? `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px">
      ${list.map(e => {
        const pct = e.tasks_total ? Math.round(e.tasks_done / e.tasks_total * 100) : 0;
        return `<div class="card" style="cursor:pointer" onclick="openEmployee(${e.id},'onboarding')"><div class="card-body">
          <div style="display:flex;gap:10px;align-items:center;margin-bottom:10px">${ava(unesc(e.name) || '?', 36)}<div style="flex:1;min-width:0">
            <div style="font-weight:700;font-size:14px">${e.name}</div><div style="font-size:11px;color:var(--t3)">${e.designation || '—'} · ${e.employment_type}</div></div></div>
          ${progBar(pct, pct === 100 ? '#059669' : 'var(--cyan)')}
          <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--t3);margin-top:8px">
            <span>${e.tasks_done} of ${e.tasks_total} tasks</span><span>Joining ${fmt(e.join_date)}</span></div>
          ${e.overdue ? `<div style="font-size:11px;color:var(--rose);font-weight:600;margin-top:6px">⚠ ${plural(e.overdue, 'task')} overdue</div>` : ''}
        </div></div>`;
      }).join('')}</div>` : emptyBox('Nobody is onboarding right now. Hired candidates appear here automatically.')}</div>`;
}

// ════════════════════════════════════════
// LEAVE
// ════════════════════════════════════════
let _leaveFilter = 'pending';
registerPage('leave', 'Leave', renderLeave);
async function renderLeave() {
  const mineOnly = !can('hr.read');
  const d = await GET('/api/leaves' + (mineOnly ? '' : ''));
  const meta = await getMeta();
  const area = document.getElementById('page-area');
  const list = mineOnly || _leaveFilter === 'all' ? d.leaves : d.leaves.filter(l => _leaveFilter === 'mine' ? l.employee_id === d.my_employee_id : l.status === _leaveFilter);
  const canApplySelf = can('leave.apply') && d.my_employee_id;
  area.innerHTML = `<div style="max-width:1200px" class="fade-up">
    ${pageHead(mineOnly ? 'My Leave' : 'Leave Management', mineOnly ? 'Your balance and requests' : 'Approve requests and track balances for the whole team',
      `${canApplySelf ? `<button class="btn btn-primary" onclick="openLeaveForm()">+ Apply for Leave</button>` : ''}
       ${d.can_apply_for_others ? `<button class="btn btn-ghost" onclick="openLeaveForm('pick')">Record for an employee</button>` : ''}`)}
    ${d.my_balance ? `<div class="section-label">My balance (${new Date().getFullYear()})</div><div class="v15-tiles">
      ${Object.values(d.my_balance).map(b => statTile(b.label, b.available === null ? '∞' : fmtNum(b.available),
        `${fmtNum(b.used)} used${b.pending ? ' · ' + fmtNum(b.pending) + ' pending' : ''}${b.allocated !== null ? ' of ' + b.allocated : ''}`)).join('')}</div>`
      : (can('leave.apply') && !d.my_employee_id ? `<div class="alert-row" style="border-color:var(--amb);background:var(--adm);margin-bottom:14px">ℹ Your login is not linked to an employee record, so you cannot apply for leave yet. Ask an Admin to link it under Users & Roles.</div>` : '')}
    ${mineOnly ? '' : `<div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap">
      ${[['pending', 'Pending'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['cancelled', 'Cancelled'], ['all', 'All']].concat(d.my_employee_id ? [['mine', 'Mine']] : []).map(([k, l]) =>
        `<button class="chip${_leaveFilter === k ? ' sel' : ''}" onclick="_leaveFilter='${k}';renderLeave()">${l}${k === 'pending' ? ` <span style="font-size:10px;opacity:.7">${d.leaves.filter(x => x.status === 'pending').length}</span>` : ''}</button>`).join('')}</div>`}
    <div class="card">${list.length ? `<table class="tbl"><thead><tr>${mineOnly ? '' : '<th>Employee</th>'}<th>Type</th><th>Dates</th><th>Days</th><th>Reason</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead><tbody>
      ${list.map(l => {
        const own = l.employee_id === d.my_employee_id;
        const acts = [];
        if (d.can_approve && l.status === 'pending' && (!own || isRole('admin'))) {
          acts.push(`<button class="btn btn-primary btn-xs" onclick="leaveAction(${l.id},'approve')">Approve</button>`);
          acts.push(`<button class="btn btn-danger btn-xs" onclick="leaveAction(${l.id},'reject')">Reject</button>`);
        }
        if ((own || can('hr.write')) && ['pending', 'approved'].includes(l.status) && l.end_date >= todayISO()) acts.push(`<button class="btn btn-ghost btn-xs" onclick="leaveAction(${l.id},'cancel')">Cancel</button>`);
        return `<tr style="cursor:default">${mineOnly ? '' : `<td><div style="font-weight:700;font-size:13px">${l.employee_name || '—'}</div><div style="font-size:11px;color:var(--t3)">${l.designation || ''}</div></td>`}
          <td style="font-size:12px">${meta.leave_types[l.leave_type] || l.leave_type}</td>
          <td style="font-size:12px">${fmt(l.start_date)}${l.end_date !== l.start_date ? ' – ' + fmt(l.end_date) : ''}</td>
          <td style="font-weight:700">${fmtNum(l.days)}</td><td style="font-size:12px;color:var(--t2);max-width:220px">${l.reason || '—'}</td>
          <td>${badge(l.status)}${l.decided_by_name ? `<div style="font-size:10px;color:var(--t3);margin-top:3px">by ${l.decided_by_name}</div>` : ''}${l.decision_note ? `<div style="font-size:10px;color:var(--t3)">${l.decision_note}</div>` : ''}</td>
          <td style="text-align:right"><div style="display:inline-flex;gap:4px">${acts.join('')}</div></td></tr>`;
      }).join('')}
    </tbody></table>` : emptyBox('No leave requests in this view.')}</div></div>`;
}

async function leaveAction(id, act) {
  const run = async (note) => {
    await POST(`/api/leaves/${id}/${act}`, { note });
    closeModal(); toast({ approve: 'Leave approved', reject: 'Leave rejected', cancel: 'Leave cancelled' }[act], act === 'approve' ? '#059669' : 'var(--violet)');
    refreshCurrentPage();
  };
  if (act === 'reject') return askNote({ title: 'Reject leave request', label: 'Reason', required: true, confirm: 'Reject', danger: true }, run);
  if (act === 'cancel') return askNote({ title: 'Cancel leave', confirm: 'Cancel leave', danger: true }, run);
  return askNote({ title: 'Approve leave request', confirm: 'Approve' }, run);
}

async function openLeaveForm(employeeId = null) {
  const meta = await getMeta();
  const pick = employeeId === 'pick';
  const emps = pick ? (await GET('/api/employees')).filter(e => e.status !== 'exited') : [];
  openModal(`<div class="modal-box modal-in" style="max-width:460px">${mhead(pick || employeeId ? 'Record Leave' : 'Apply for Leave', 'Weekends are not counted')}
    <div class="modal-body">
      ${pick ? `<div class="form-group"><label class="form-label">Employee *</label><select id="lv-emp" class="form-input"><option value="">Select…</option>${emps.map(e => opt(e.id, `${e.name} · ${e.designation || ''}`)).join('')}</select></div>` : ''}
      <div class="form-group"><label class="form-label">Leave Type</label><select id="lv-type" class="form-input">${Object.entries(meta.leave_types).map(([k, l]) => opt(k, l, 'casual')).join('')}</select></div>
      <div class="g2"><div class="form-group"><label class="form-label">From *</label><input id="lv-start" type="date" class="form-input" value="${todayISO()}"/></div>
        <div class="form-group"><label class="form-label">To</label><input id="lv-end" type="date" class="form-input" value="${todayISO()}"/></div></div>
      <label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--t2)"><input type="checkbox" id="lv-half" style="accent-color:var(--acid)"/> Half day (single date only)</label>
      <div class="form-group"><label class="form-label">Reason</label><textarea id="lv-reason" class="form-input" placeholder="Optional"></textarea></div>
      ${(pick || employeeId) && can('leave.approve') ? `<label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--t2)"><input type="checkbox" id="lv-auto" checked style="accent-color:var(--acid)"/> Mark as approved</label>` : ''}
      <div id="lv-err" class="form-err"></div>
    </div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="lv-btn" onclick="saveLeave(${pick ? "'pick'" : (employeeId || 'null')})">Submit</button></div></div>`);
}
async function saveLeave(employeeId) {
  const err = document.getElementById('lv-err');
  const emp = employeeId === 'pick' ? parseInt(val('lv-emp')) : employeeId;
  if (employeeId === 'pick' && !emp) { err.textContent = 'Please choose the employee.'; err.style.display = 'block'; return; }
  const btn = document.getElementById('lv-btn'); btn.disabled = true;
  try {
    await POST('/api/leaves', { employee_id: emp || null, leave_type: val('lv-type'), start_date: val('lv-start'), end_date: val('lv-end') || val('lv-start'),
      half_day: checked('lv-half'), reason: val('lv-reason'), auto_approve: checked('lv-auto') });
    closeModal(); toast('Leave request saved');
    if (currentPage === 'employees' && employeeId && employeeId !== 'pick') openEmployee(employeeId, 'leave');
    refreshCurrentPage();
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; }
  finally { if (document.getElementById('lv-btn')) btn.disabled = false; }
}

// ════════════════════════════════════════
// PLACEMENTS AND CONTRACTS
// ════════════════════════════════════════
let _plFilter = 'active';
registerPage('placements', 'Placements', renderPlacements);
function placementEndNote(p) {
  if (p.overdue_end) return ` <b style="color:var(--rose)">· ended ${-p.days_left} day(s) ago, still active</b>`;
  if (p.ending_soon) return ` <b style="color:var(--amber)">· ends in ${p.days_left} day(s)</b>`;
  return '';
}
async function renderPlacements() {
  const d = await GET('/api/placements');
  const area = document.getElementById('page-area');
  const list = d.placements.filter(p => _plFilter === 'all' || p.status === _plFilter);
  const alerts = d.placements.filter(p => p.ending_soon || p.overdue_end);
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Placements & Contracts', 'Consultants placed with clients: rates, margin and contract end dates',
      can('hr.write') ? `<button class="btn btn-primary" onclick="openPlacementForm()">+ New Placement</button>` : '')}
    <div class="v15-tiles">
      ${statTile('Active placements', d.summary.active, 'Billing now', 'var(--acid)')}
      ${statTile('Ending in 30 days', d.summary.ending_soon, 'Plan extension or replacement', d.summary.ending_soon ? 'var(--amber)' : 'var(--t3)')}
      ${statTile('Average margin', d.summary.avg_margin_pct + '%', 'Across active placements', 'var(--violet)')}
    </div>
    ${alerts.length ? `<div style="display:grid;gap:8px;margin-bottom:16px">${alerts.map(p => `<div class="alert-row" style="${p.overdue_end ? 'border-color:var(--rb);background:var(--rdim)' : 'border-color:var(--amb);background:var(--adm)'};cursor:pointer" onclick="openPlacementForm(${p.id})">
      <span>${p.overdue_end ? '⛔' : '⏳'}</span><div style="flex:1"><b>${p.employee_name || 'Consultant'}</b> at ${p.client}: contract ${p.overdue_end ? `ended ${-p.days_left} day(s) ago but is still marked active` : `ends on ${fmt(p.end_date)} (${p.days_left} day(s))`}</div>
      ${can('hr.write') ? '<span style="font-size:11px;font-weight:700">Review ›</span>' : ''}</div>`).join('')}</div>` : ''}
    <div style="display:flex;gap:8px;margin-bottom:14px">${[['active', 'Active'], ['ended', 'Ended'], ['cancelled', 'Cancelled'], ['all', 'All']].map(([k, l]) =>
      `<button class="chip${_plFilter === k ? ' sel' : ''}" onclick="_plFilter='${k}';renderPlacements()">${l}</button>`).join('')}</div>
    <div class="card">${list.length ? `<table class="tbl"><thead><tr><th>Consultant</th><th>Client / Role</th><th>Vendor</th><th>Period</th><th>Bill rate</th><th>Pay rate</th><th>Margin</th><th>Status</th></tr></thead><tbody>
      ${list.map(p => `<tr onclick="${can('hr.write') ? `openPlacementForm(${p.id})` : (p.employee_id ? `openEmployee(${p.employee_id},'placements')` : '')}">
        <td><div style="font-weight:700;font-size:13px">${p.employee_name || '—'}</div><div style="font-size:11px;color:var(--t3)">${p.employee_code || ''}</div></td>
        <td style="font-size:12px"><b>${p.client}</b><div style="color:var(--t3)">${p.role || ''}</div></td>
        <td style="font-size:12px">${p.vendor_name || 'Direct'}</td>
        <td style="font-size:12px">${fmt(p.start_date)} – ${fmt(p.end_date)}${p.status === 'active' && p.days_left !== null ? `<div style="font-size:10px;font-weight:700;color:${p.overdue_end ? 'var(--rose)' : p.ending_soon ? 'var(--amber)' : 'var(--t3)'}">${p.days_left >= 0 ? p.days_left + ' days left' : 'Past end date'}</div>` : ''}</td>
        <td style="font-size:12px">${money(p.bill_rate, p.currency)}<div style="font-size:10px;color:var(--t3)">per ${p.rate_unit}</div></td>
        <td style="font-size:12px">${money(p.pay_rate, p.currency)}</td>
        <td style="font-size:12px;font-weight:700;color:${(p.margin_pct || 0) < 15 ? 'var(--rose)' : '#059669'}">${p.margin !== null ? fmtNum(p.margin) : '—'}<div style="font-size:10px">${p.margin_pct !== null ? p.margin_pct + '%' : ''}</div></td>
        <td>${badge(p.status)}</td></tr>`).join('')}
    </tbody></table>` : emptyBox('No placements in this view.')}</div></div>`;
}

async function openPlacementForm(id = null, employeeId = null) {
  const [p, emps, vendors, reqs] = await Promise.all([
    id ? GET(`/api/placements/${id}`) : Promise.resolve({ employee_id: employeeId, status: 'active', rate_unit: 'hour', currency: 'USD' }),
    GET('/api/employees'), GET('/api/vendors'), GET('/api/requirements')]);
  const ro = !can('hr.write');
  openModal(`<div class="modal-box modal-in" style="max-width:560px">${mhead(id ? 'Placement' : 'New Placement', id ? `${p.employee_name || ''} at ${p.client}` : 'Link a consultant to a client contract')}
    <div class="modal-body">
      <div class="g2">
        <div class="form-group"><label class="form-label">Consultant *</label><select id="pl-emp" class="form-input"><option value="">Select…</option>${emps.map(e => opt(e.id, `${e.name}${e.status === 'exited' ? ' (exited)' : ''}`, p.employee_id)).join('')}</select></div>
        <div class="form-group"><label class="form-label">Client *</label><input id="pl-client" class="form-input" value="${p.client || ''}"/></div>
      </div>
      <div class="g2">
        <div class="form-group"><label class="form-label">Role</label><input id="pl-role" class="form-input" value="${p.role || ''}"/></div>
        <div class="form-group"><label class="form-label">Vendor</label><select id="pl-vendor" class="form-input"><option value="">Direct</option>${vendors.map(v => opt(v.id, v.name, p.vendor_id)).join('')}</select></div>
      </div>
      <div class="form-group"><label class="form-label">Requirement</label><select id="pl-req" class="form-input"><option value="">None</option>${reqs.map(r => opt(r.id, `${r.title} · ${r.client}`, p.requirement_id)).join('')}</select></div>
      <div class="g2"><div class="form-group"><label class="form-label">Start Date</label><input id="pl-start" type="date" class="form-input" value="${p.start_date || ''}"/></div>
        <div class="form-group"><label class="form-label">End Date</label><input id="pl-end" type="date" class="form-input" value="${p.end_date || ''}"/></div></div>
      <div class="g3" style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px">
        <div class="form-group"><label class="form-label">Bill Rate</label><input id="pl-bill" type="number" min="0" step="any" class="form-input" value="${p.bill_rate ?? ''}" oninput="plMargin()"/></div>
        <div class="form-group"><label class="form-label">Pay Rate</label><input id="pl-pay" type="number" min="0" step="any" class="form-input" value="${p.pay_rate ?? ''}" oninput="plMargin()"/></div>
        <div class="form-group"><label class="form-label">Per</label><select id="pl-unit" class="form-input">${['hour', 'day', 'month'].map(u => opt(u, u, p.rate_unit)).join('')}</select></div>
      </div>
      <div class="g2"><div class="form-group"><label class="form-label">Currency</label><input id="pl-cur" class="form-input" maxlength="5" value="${p.currency || 'USD'}"/></div>
        <div class="form-group"><label class="form-label">Status</label><select id="pl-status" class="form-input">${[['active', 'Active'], ['ended', 'Ended'], ['cancelled', 'Cancelled']].map(([k, l]) => opt(k, l, p.status)).join('')}</select></div></div>
      <div id="pl-margin" style="font-size:12px;color:var(--t2)"></div>
      <div class="form-group"><label class="form-label">Notes</label><textarea id="pl-notes" class="form-input">${p.notes || ''}</textarea></div>
      <div id="pl-err" class="form-err"></div>
    </div>
    <div class="modal-foot">
      ${id && !ro ? `<button class="btn btn-danger btn-sm" style="margin-right:auto" onclick="deletePlacement(${id})">Delete</button>` : ''}
      <button class="btn btn-ghost" onclick="closeModal()">${ro ? 'Close' : 'Cancel'}</button>
      ${ro ? '' : `<button class="btn btn-primary" id="pl-btn" onclick="savePlacement(${id || 'null'})">${id ? 'Save' : 'Create'}</button>`}</div></div>`);
  if (ro) document.querySelectorAll('#modal-root .modal-body input,#modal-root .modal-body select,#modal-root .modal-body textarea').forEach(el => el.disabled = true);
  plMargin();
}
function plMargin() {
  const b = parseFloat(val('pl-bill')), p = parseFloat(val('pl-pay')), el = document.getElementById('pl-margin');
  if (!el) return;
  el.innerHTML = !isNaN(b) && !isNaN(p) && b > 0 ? `Margin: <b style="color:${(b - p) / b < .15 ? 'var(--rose)' : '#059669'}">${fmtNum(b - p)} (${((b - p) / b * 100).toFixed(1)}%)</b> per ${val('pl-unit')}` : '';
}
async function savePlacement(id) {
  const body = { employee_id: val('pl-emp'), client: val('pl-client'), role: val('pl-role'), vendor_id: val('pl-vendor'), requirement_id: val('pl-req'),
    start_date: val('pl-start'), end_date: val('pl-end'), bill_rate: val('pl-bill'), pay_rate: val('pl-pay'), rate_unit: val('pl-unit'),
    currency: val('pl-cur'), status: val('pl-status'), notes: val('pl-notes') };
  const err = document.getElementById('pl-err');
  if (!body.employee_id || !body.client) { err.textContent = 'Consultant and client are required.'; err.style.display = 'block'; return; }
  const btn = document.getElementById('pl-btn'); btn.disabled = true;
  try {
    if (id) await PATCH(`/api/placements/${id}`, body); else await POST('/api/placements', body);
    closeModal(); toast(id ? 'Placement updated' : 'Placement created'); refreshCurrentPage();
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; }
  finally { if (document.getElementById('pl-btn')) btn.disabled = false; }
}
async function deletePlacement(id) {
  if (!confirm('Delete this placement and its timesheets? This cannot be undone.')) return;
  await DELETE(`/api/placements/${id}`);
  closeModal(); toast('Placement deleted', 'var(--rose)'); refreshCurrentPage();
}

// ════════════════════════════════════════
// TIMESHEETS
// ════════════════════════════════════════
let _tsWeek = '';
let _tsData = null;
registerPage('timesheets', 'Timesheets', renderTimesheets);
function tsShift(days) {
  const d = parseDate(_tsWeek || todayISO());
  d.setDate(d.getDate() + days);
  _tsWeek = isoDate(d);
  renderTimesheets();
}
async function renderTimesheets() {
  const d = await GET('/api/timesheets' + (_tsWeek ? `?week=${_tsWeek}` : ''));
  _tsData = d; _tsWeek = d.week_start;
  const area = document.getElementById('page-area');
  const dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const sun = d.days[6];
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Timesheets', 'Weekly hours for consultants on active placements. Approved hours feed client billing.',
      `<button class="btn btn-ghost btn-sm" onclick="tsShift(-7)">‹ Previous</button>
       <button class="btn btn-ghost btn-sm" onclick="_tsWeek='';renderTimesheets()">This week</button>
       <button class="btn btn-ghost btn-sm" onclick="tsShift(7)">Next ›</button>`)}
    <div class="v15-tiles">
      ${statTile('Week', `${fmt(d.week_start).replace(/, \d{4}$/, '')} – ${fmt(sun).replace(/, \d{4}$/, '')}`, '', 'var(--t)')}
      ${statTile('Hours logged', fmtNum(d.totals.hours), plural(d.rows.length, 'consultant'), 'var(--acid)')}
      ${statTile('Billable amount', fmtNum(d.totals.billable), 'Hourly and daily rates', '#059669')}
      ${statTile('Awaiting approval', d.totals.submitted, 'Submitted timesheets', d.totals.submitted ? 'var(--amber)' : 'var(--t3)')}
    </div>
    <div class="card" style="overflow-x:auto">${d.rows.length ? `<table class="tbl"><thead><tr><th>Consultant</th>
      ${d.days.map((x, i) => `<th style="text-align:center">${dayNames[i]}<div style="font-weight:500">${parseDate(x).getDate()}</div></th>`).join('')}
      <th style="text-align:center">Total</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead><tbody>
      ${d.rows.map((r, idx) => {
        const t = r.timesheet, p = r.placement;
        const editable = can('timesheets.write') && ['draft', 'rejected'].includes(t.status);
        const acts = [];
        if (editable) { acts.push(`<button class="btn btn-ghost btn-xs" onclick="saveTimesheet(${idx},false)">Save</button>`); acts.push(`<button class="btn btn-primary btn-xs" onclick="saveTimesheet(${idx},true)">Submit</button>`); }
        if (can('timesheets.approve') && t.status === 'submitted') {
          acts.push(`<button class="btn btn-primary btn-xs" onclick="tsAction(${t.id},'approve')">Approve</button>`);
          acts.push(`<button class="btn btn-danger btn-xs" onclick="tsAction(${t.id},'reject')">Reject</button>`);
        }
        return `<tr style="cursor:default"><td><div style="font-weight:700;font-size:13px">${p.employee_name || '—'}</div><div style="font-size:11px;color:var(--t3)">${p.client} · ${money(p.bill_rate, p.currency)}/${p.rate_unit}</div></td>
          ${t.hours.map((h, i) => `<td style="text-align:center;padding:8px 4px"><input class="form-input ts-in" type="number" min="0" max="24" step="0.5" data-row="${idx}" data-day="${i}"
            value="${h || ''}" placeholder="0" ${editable ? '' : 'disabled'} oninput="tsRecalc(${idx})" style="${i > 4 ? 'background:#f8f9fc' : ''}"/></td>`).join('')}
          <td style="text-align:center;font-weight:800" id="ts-total-${idx}">${fmtNum(t.total)}</td>
          <td>${badge(t.status)}${t.approved_by_name ? `<div style="font-size:10px;color:var(--t3);margin-top:3px">by ${t.approved_by_name}</div>` : ''}${t.note && t.status === 'rejected' ? `<div style="font-size:10px;color:var(--rose)">${t.note}</div>` : ''}</td>
          <td style="text-align:right;white-space:nowrap">${acts.join(' ')}</td></tr>`;
      }).join('')}
    </tbody></table>` : emptyBox('No consultants on active placements this week.')}</div></div>`;
}
function tsRecalc(idx) {
  const tot = [...document.querySelectorAll(`.ts-in[data-row="${idx}"]`)].reduce((a, el) => a + (parseFloat(el.value) || 0), 0);
  const el = document.getElementById('ts-total-' + idx); if (el) el.textContent = fmtNum(tot);
}
async function saveTimesheet(idx, submit) {
  const r = _tsData.rows[idx];
  const hours = [...document.querySelectorAll(`.ts-in[data-row="${idx}"]`)].map(el => parseFloat(el.value) || 0);
  if (submit && !hours.some(h => h > 0)) return toast('Enter the hours before submitting', 'var(--rose)');
  await POST('/api/timesheets', { placement_id: r.placement.id, week_start: _tsData.week_start, hours, submit });
  toast(submit ? 'Timesheet submitted for approval' : 'Timesheet saved', 'var(--violet)');
  refreshCurrentPage();
}
async function tsAction(id, act) {
  const run = async (note) => {
    await POST(`/api/timesheets/${id}/${act}`, note ? { note } : {});
    closeModal(); toast(act === 'approve' ? 'Timesheet approved' : 'Timesheet rejected', act === 'approve' ? '#059669' : 'var(--rose)'); refreshCurrentPage();
  };
  if (act === 'reject') return askNote({ title: 'Reject timesheet', label: 'Reason (shown to the submitter)', required: true, confirm: 'Reject', danger: true }, run);
  try { await run(''); } catch {}
}

// ════════════════════════════════════════
// USERS AND ROLES (admin)
// ════════════════════════════════════════
registerPage('users', 'Users & Roles', renderUsers);
const ROLE_HELP = {
  admin: 'Full access, including user management.',
  recruiter: 'Vendors, requirements, candidates, CV upload, interviews and offers (cannot approve offers). No HR records.',
  hr: 'Approves offers, manages employees, onboarding, leave, placements and timesheets. Read access to recruiting.',
  hiring_manager: 'Sees only requirements where they are the hiring manager. Reviews candidates, moves them to screening, shortlist, interview or rejected, and submits scorecards.',
  vendor: 'External partner. Sees only requirements assigned to their company and their own candidates; can submit CVs. AI scores and internal notes are hidden.',
  management: 'Read-only view of every module, including HR and analytics.',
  employee: 'Staff or consultant self-service: own profile, onboarding and exit tasks, documents, leave and timesheets only.',
};
async function renderUsers() {
  const [users, meta] = await Promise.all([GET('/api/users'), getMeta()]);
  const area = document.getElementById('page-area');
  const byRole = r => users.filter(u => u.role === r && u.active).length;
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Users & Roles', 'Create logins, assign roles and link users to an employee or vendor record', `<button class="btn btn-primary" onclick="openUserForm()">+ Add User</button>`)}
    <div class="v15-tiles">${Object.entries(meta.roles).map(([k, l]) => statTile(l, byRole(k), '', 'var(--acid)')).join('')}</div>
    <div class="card"><table class="tbl"><thead><tr><th>User</th><th>Role</th><th>Linked to</th><th>Last sign-in</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead><tbody>
      ${users.map(u => `<tr onclick="openUserForm(${u.id})" style="${u.active ? '' : 'opacity:.55'}">
        <td><div style="display:flex;align-items:center;gap:9px">${ava(unesc(u.name) || '?', 30)}<div><div style="font-weight:700;font-size:13px">${u.name}${u.id === USER.id ? ' <span style="font-size:10px;color:var(--t3)">(you)</span>' : ''}</div>
          <div style="font-size:11px;color:var(--t3)">${u.email}</div></div></div></td>
        <td><span class="role-chip">${meta.roles[u.role] || u.role}</span><div style="font-size:11px;color:var(--t3);margin-top:3px">${u.title || ''}</div></td>
        <td style="font-size:12px">${u.vendor_name ? '🏢 ' + u.vendor_name : ''}${u.employee_name ? '👤 ' + u.employee_name : ''}${!u.vendor_name && !u.employee_name ? '—' : ''}</td>
        <td style="font-size:12px">${u.last_login ? fmt(u.last_login) : 'Never'}</td>
        <td>${badge(u.active ? 'active' : 'inactive')}</td>
        <td style="text-align:right;white-space:nowrap" onclick="event.stopPropagation()">
          <button class="btn btn-ghost btn-xs" onclick="openResetPassword(${u.id},'${jsq(unesc(u.name))}')">Reset password</button>
          ${u.id !== USER.id ? `<button class="btn btn-ghost btn-xs" onclick="toggleUserActive(${u.id},${u.active ? 0 : 1})">${u.active ? 'Deactivate' : 'Activate'}</button>` : ''}</td></tr>`).join('')}
    </tbody></table></div>
    <div class="card" style="margin-top:16px"><div class="card-head"><div class="card-title">What each role can do</div></div><div class="card-body" style="display:grid;gap:8px">
      ${Object.entries(meta.roles).map(([k, l]) => `<div style="display:flex;gap:10px;font-size:12px"><span class="role-chip" style="min-width:110px;text-align:center">${l}</span><span style="color:var(--t2)">${ROLE_HELP[k] || ''}</span></div>`).join('')}
    </div></div></div>`;
}
async function openUserForm(id = null) {
  const [meta, vendors, emps, users] = await Promise.all([getMeta(), GET('/api/vendors'), GET('/api/employees'), id ? GET('/api/users') : Promise.resolve([])]);
  const u = id ? users.find(x => x.id === id) || {} : { role: 'recruiter', active: 1 };
  openModal(`<div class="modal-box modal-in" style="max-width:520px">${mhead(id ? 'Edit User' : 'Add User', id ? u.email : 'The user signs in with this email and password')}
    <div class="modal-body">
      <div class="g2"><div class="form-group"><label class="form-label">Full Name *</label><input id="us-name" class="form-input" value="${u.name || ''}"/></div>
        <div class="form-group"><label class="form-label">Email *</label><input id="us-email" type="email" class="form-input" value="${u.email || ''}"/></div></div>
      <div class="g2"><div class="form-group"><label class="form-label">Role *</label><select id="us-role" class="form-input" onchange="userRoleChanged()" ${id === USER.id ? 'disabled' : ''}>
          ${Object.entries(meta.roles).map(([k, l]) => opt(k, l, u.role)).join('')}</select></div>
        <div class="form-group"><label class="form-label">Job Title</label><input id="us-title" class="form-input" value="${u.title || ''}"/></div></div>
      <div id="us-role-help" style="font-size:11px;color:var(--t3);margin-top:-6px"></div>
      <div class="form-group" id="us-vendor-g"><label class="form-label">Vendor Company *</label><select id="us-vendor" class="form-input"><option value="">Select…</option>${vendors.map(v => opt(v.id, v.name, u.vendor_id)).join('')}</select></div>
      <div class="form-group" id="us-emp-g"><label class="form-label">Employee Record</label><select id="us-emp" class="form-input"><option value="">Not linked</option>${emps.map(e => opt(e.id, `${e.name} · ${e.employee_code || ''}`, u.employee_id)).join('')}</select>
        <div style="font-size:11px;color:var(--t3)">Needed to apply for leave.</div></div>
      ${id ? '' : `<div class="form-group"><label class="form-label">Password *</label><input id="us-pw" type="text" class="form-input" placeholder="At least 6 characters"/></div>`}
      <div id="us-err" class="form-err"></div>
    </div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="us-btn" onclick="saveUser(${id || 'null'})">${id ? 'Save' : 'Create User'}</button></div></div>`);
  userRoleChanged();
}
function userRoleChanged() {
  const r = val('us-role');
  document.getElementById('us-vendor-g').style.display = r === 'vendor' ? '' : 'none';
  document.getElementById('us-emp-g').style.display = r === 'vendor' ? 'none' : '';
  document.getElementById('us-role-help').textContent = ROLE_HELP[r] || '';
}
async function saveUser(id) {
  const role = val('us-role');
  const body = { name: val('us-name'), email: val('us-email'), title: val('us-title'),
    vendor_id: role === 'vendor' ? val('us-vendor') : null, employee_id: role === 'vendor' ? null : val('us-emp') };
  if (id !== USER.id) body.role = role;
  if (!id) body.password = val('us-pw');
  const err = document.getElementById('us-err');
  const btn = document.getElementById('us-btn'); btn.disabled = true;
  try {
    if (id) await PATCH(`/api/users/${id}`, body); else await POST('/api/users', body);
    closeModal(); toast(id ? 'User updated' : 'User created'); _metaCache = null; refreshCurrentPage();
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; }
  finally { if (document.getElementById('us-btn')) btn.disabled = false; }
}
async function toggleUserActive(id, active) {
  await PATCH(`/api/users/${id}`, { active: !!active });
  toast(active ? 'User activated' : 'User deactivated and signed out', active ? '#059669' : 'var(--rose)');
  _metaCache = null; refreshCurrentPage();
}
function openResetPassword(id, name) {
  openModal(`<div class="modal-box modal-in" style="max-width:420px">${mhead('Reset Password', esc(name))}
    <div class="modal-body"><div class="form-group"><label class="form-label">New Password</label><input id="rp-pw" type="text" class="form-input" placeholder="At least 6 characters"/></div>
      <div style="font-size:11px;color:var(--t3)">The user is signed out of all devices.</div><div id="rp-err" class="form-err"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="doResetPassword(${id})">Reset</button></div></div>`);
}
async function doResetPassword(id) {
  const pw = val('rp-pw');
  const err = document.getElementById('rp-err');
  if (pw.length < 6) { err.textContent = 'Password must be at least 6 characters.'; err.style.display = 'block'; return; }
  try { await POST(`/api/users/${id}/reset-password`, { password: pw }); closeModal(); toast('Password reset'); }
  catch (e) { err.textContent = e.message; err.style.display = 'block'; }
}

// Re-apply the nav when this file loads after an auto sign-in
if (USER && document.getElementById('root')?.style.display !== 'none') applyRoleNav();
console.log('Vendora AI 1.5.0 modules loaded (roles, ATS, HR)');
