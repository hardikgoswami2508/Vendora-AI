// ════════════════════════════════════════════════════════════════════════════
// Vendora AI 1.6.0: notifications, audit, privacy, ATS and HR extensions (UI)
// Loaded after modules.js. The server enforces every permission and rule.
// ════════════════════════════════════════════════════════════════════════════

// ── Extra helpers ──
function v16Download(name, text, mime = 'application/json') {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a'); a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
async function v16FetchFile(path, fallbackName) {
  const res = await fetch(API + path, { headers: { 'Authorization': `Bearer ${TOKEN}` } });
  if (res.status === 401) return sessionExpired();
  if (!res.ok) { let m = 'Download failed'; try { m = (await res.json()).error || m; } catch {} toast(m, 'var(--rose)'); return null; }
  const blob = await res.blob();
  const cd = res.headers.get('Content-Disposition') || '';
  return { blob, name: (/filename="([^"]+)"/.exec(cd) || [])[1] || fallbackName };
}
async function v16DownloadFile(path, fallbackName) {
  const f = await v16FetchFile(path, fallbackName);
  if (!f) return;
  const url = URL.createObjectURL(f.blob);
  const a = document.createElement('a'); a.href = url; a.download = f.name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
// Open a full HTML document (letter, invoice) in a new tab for viewing and printing
function v16OpenHtml(html) {
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
  const w = window.open(url, '_blank');
  if (!w) toast('Allow pop-ups to open the document in a new tab', 'var(--amber)');
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
function v16Csv(rows) { return csvJoin(rows); }  // csvCell/csvJoin are defined in index.html
function relTime(d) {
  const dt = parseDate(d); if (!dt) return '';
  const s = (Date.now() - dt.getTime()) / 1000;
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)} d ago`;
  return fmt(d);
}
function v16Tabs(id, tabs, cur, onclick) {
  return `<div class="v15-tabs" id="${id}" style="padding:0;margin-bottom:14px">${tabs.map(([k, l]) =>
    `<div class="v15-tab${cur === k ? ' on' : ''}" onclick="${onclick}('${k}')">${l}</div>`).join('')}</div>`;
}

(function v16Styles() {
  const st = document.createElement('style');
  st.textContent = `
  .np-tabs{display:flex;gap:2px;padding:0 10px;border-bottom:1px solid var(--b)}
  .np-tab{padding:9px 10px;font-size:12px;font-weight:600;color:var(--t3);cursor:pointer;border-bottom:2px solid transparent;margin-bottom:-1px}
  .np-tab.on{color:var(--acid);border-bottom-color:var(--acid)}
  .np-item{display:flex;gap:9px;padding:10px 12px;border-bottom:1px solid var(--b2);cursor:pointer}
  .np-item:hover{background:#f8faff}.np-item.unread{background:rgba(45,91,227,.04)}
  .np-item.unread .np-title{font-weight:700}.np-title{font-size:12px;color:var(--t)}.np-body{font-size:11px;color:var(--t3);margin-top:2px}
  .np-dot{width:7px;height:7px;border-radius:50%;margin-top:5px;flex-shrink:0;background:transparent}.np-item.unread .np-dot{background:var(--acid)}
  #notif-count{position:absolute;top:2px;right:1px;min-width:16px;height:16px;padding:0 4px;border-radius:99px;background:var(--rose);color:#fff;font-size:9px;font-weight:600;display:none;align-items:center;justify-content:center;border:1.5px solid #fff}
  .kv{display:grid;grid-template-columns:150px 1fr;gap:6px 12px;font-size:12px}.kv>div:nth-child(odd){color:var(--t3)}
  .v16-bar{height:8px;border-radius:99px;background:var(--s3);overflow:hidden}.v16-bar>div{height:100%;background:var(--acid);border-radius:99px}
  .chg{font-size:11px;color:var(--t2)}.chg b{color:var(--t)}.chg del{color:var(--rose);text-decoration:line-through}.chg ins{color:#237a46;text-decoration:none}
  .warn-box{border:1px solid var(--amb);background:var(--adm);color:#92400e;border-radius:9px;padding:9px 12px;font-size:12px}
  .err-box{border:1px solid var(--rb);background:var(--rdim);color:var(--rose);border-radius:9px;padding:9px 12px;font-size:12px}
  .ok-box{border:1px solid rgba(5,150,105,.25);background:rgba(5,150,105,.06);color:#047857;border-radius:9px;padding:9px 12px;font-size:12px}
  .mini-tbl{width:100%;border-collapse:collapse;font-size:12px}.mini-tbl th{text-align:left;font-size:9px;text-transform:uppercase;letter-spacing:.06em;color:var(--t3);padding:6px 8px;border-bottom:1px solid var(--b)}
  .mini-tbl td{padding:7px 8px;border-bottom:1px solid var(--b2);vertical-align:top}
  .set-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media(max-width:800px){.set-grid{grid-template-columns:1fr}}
  .ph{font-family:monospace;font-size:11px;background:var(--s3);padding:1px 5px;border-radius:4px;cursor:pointer}
  .b-in_progress{background:var(--vdim);color:var(--violet);border-color:var(--vb)}
  .b-issued{background:var(--cdim);color:var(--cyan);border-color:var(--cb)}.b-paid{background:rgba(5,150,105,.08);color:#237a46;border-color:rgba(5,150,105,.25)}
  .b-verified,.b-sent_mail{background:rgba(5,150,105,.08);color:#237a46;border-color:rgba(5,150,105,.25)}
  .b-logged,.b-queued{background:var(--s3);color:var(--t2);border-color:var(--b)}
  @media (max-width:900px){#page-area .card-body[style*="grid-template-columns"]{grid-template-columns:1fr 1fr !important}.kv{grid-template-columns:110px 1fr}#notif-panel{width:calc(100vw - 24px) !important;right:12px !important}}
  @media (max-width:600px){#page-area .card-body[style*="grid-template-columns"]{grid-template-columns:1fr !important}}
  `;
  document.head.appendChild(st);
})();

const _v15Badge2 = window.badge;
window.badge = function (status = '') {
  const extra = { in_progress: '◉ In progress', issued: '➤ Issued', paid: '✓ Paid', verified: '✓ Verified', logged: '○ Not sent (no SMTP)',
    queued: '◌ Queued', failed: '✕ Failed', open_req: '● Open' };
  if (status === 'sent_mail') return `<span class="badge b-sent_mail">✓ Sent</span>`;
  if (extra[status]) return `<span class="badge b-${status}">${extra[status]}</span>`;
  return _v15Badge2(status);
};

// ════════════════════════════════════════
// NAVIGATION (new pages)
// ════════════════════════════════════════
(function addNavV16() {
  const icon = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">${p}</svg>`;
  const item = (id, label, svg, badge = '') => `<div class="nav-item" id="nav-${id}" onclick="goTo('${id}')">${icon(svg)}<span class="nav-label" id="nl-${id}">${label}</span>${badge !== null ? `<span class="nav-badge ${badge}" id="nb-${id}" style="display:none">0</span>` : ''}</div>`;
  const mine = `<div class="nav-sec" id="nav-sec-mine" style="margin-top:10px">My Workspace</div>`
    + item('myprofile', 'My Profile', '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a8 8 0 0 1 16 0v1"/>', 'amber')
    + item('mytimesheets', 'My Timesheets', '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/>', null);
  document.getElementById('nav-sec-workspace')?.insertAdjacentHTML('beforebegin', mine);
  document.getElementById('nav-offers')?.insertAdjacentHTML('afterend',
    item('requisitions', 'Requisitions', '<path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/><path d="M9 14l2 2 4-4"/>', 'amber')
    + item('talent', 'Talent Pool', '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/><path d="M8 11h6M11 8v6"/>', null));
  document.getElementById('nav-onboarding')?.insertAdjacentHTML('afterend',
    item('offboarding', 'Offboarding', '<path d="M16 17l5-5-5-5M21 12H9"/><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>', 'violet'));
  document.getElementById('nav-leave')?.insertAdjacentHTML('afterend',
    item('holidays', 'Holidays', '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/><path d="M12 14l1 2 2 .3-1.5 1.4.4 2.1-1.9-1-1.9 1 .4-2.1L9 16.3l2-.3z"/>', null));
  document.getElementById('nav-timesheets')?.insertAdjacentHTML('afterend',
    item('invoices', 'Invoices', '<path d="M6 2h9l5 5v15H6z"/><path d="M14 2v6h6M9 13h6M9 17h6"/>', 'rose'));
  document.getElementById('nav-analytics')?.insertAdjacentHTML('afterend',
    item('reports', 'Recruitment Reports', '<path d="M3 3v18h18"/><rect x="7" y="12" width="3" height="5"/><rect x="12" y="8" width="3" height="9"/><rect x="17" y="5" width="3" height="12"/>', null));
  document.getElementById('nav-users')?.insertAdjacentHTML('afterend',
    item('adminsettings', 'Admin Settings', '<path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>', null)
    + item('templates', 'Email Templates', '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>', null)
    + item('audit', 'Audit Trail', '<path d="M12 8v4l3 3"/><path d="M3.05 11a9 9 0 1 1 .5 4M3 4v5h5"/>', null)
    + item('privacy', 'Data Privacy', '<path d="M12 2l8 4v6c0 5-3.5 9-8 10-4.5-1-8-5-8-10V6z"/><path d="M9 12l2 2 4-4"/>', 'amber')
    + item('outbox', 'Email Outbox', '<path d="M22 2L11 13"/><path d="M22 2l-7 20-4-9-9-4z"/>', 'rose'));
  const adminSec = document.getElementById('nav-sec-admin');
  if (adminSec) adminSec.textContent = 'Admin & Compliance';
})();

Object.assign(PAGE_ACCESS, {
  myprofile: () => can('self.service') && !!USER?.employee_id,
  mytimesheets: () => isRole('employee') && !!USER?.employee_id,
  requisitions: () => can('requisitions.read'),
  talent: () => can('talent.read'),
  offboarding: () => can('hr.read'),
  holidays: () => !isRole('vendor'),
  invoices: () => can('invoices.read'),
  reports: () => can('analytics.read'),
  adminsettings: () => can('settings.manage'),
  templates: () => can('templates.manage'),
  audit: () => can('audit.read'),
  privacy: () => can('privacy.manage'),
  outbox: () => can('settings.manage'),
});

const _v15ApplyRoleNav = window.applyRoleNav;
window.applyRoleNav = function () {
  _v15ApplyRoleNav();
  const anyVisible = ids => ids.some(p => PAGE_ACCESS[p] && PAGE_ACCESS[p]());
  const sec = (id, ids) => { const el = document.getElementById(id); if (el) el.style.display = anyVisible(ids) ? '' : 'none'; };
  sec('nav-sec-mine', ['myprofile', 'mytimesheets']);
  sec('nav-sec-people', ['employees', 'onboarding', 'offboarding', 'leave', 'holidays', 'placements', 'timesheets', 'invoices']);
  sec('nav-sec-reports', ['analytics', 'reports', 'settings']);
  sec('nav-sec-admin', ['users', 'adminsettings', 'templates', 'audit', 'privacy', 'outbox']);
  // Employees: the workspace section only holds the dashboard
  const ws = document.getElementById('nav-sec-workspace');
  if (ws) (ws.querySelector('span') || ws).textContent = isRole('employee') ? 'Overview' : 'Workspace';  // keep the section toggle's chevron
};
// Re-run with the new items in place
if (USER && document.getElementById('root')?.style.display !== 'none') applyRoleNav();

// Sidebar counters for the new modules
const _v15UpdateBadges = window.updateBadges;
window.updateBadges = async function () {
  await _v15UpdateBadges();
  if (!TOKEN || !USER) return;
  const setB = (id, n) => { const el = document.getElementById('nb-' + id); if (el) { el.textContent = n; el.style.display = n ? '' : 'none'; } };
  try {
    if (can('requisitions.approve')) {
      const r = await apiFetch('GET', '/api/requisitions?status=pending_approval', null, false);
      setB('requisitions', r.filter(x => x.requested_by !== USER.id || isRole('admin')).length);
    }
    if (can('hr.read')) {
      const o = await apiFetch('GET', '/api/offboarding', null, false);
      setB('offboarding', o.filter(x => x.status === 'in_progress').length);
    }
    if (can('invoices.read')) {
      const i = await apiFetch('GET', '/api/invoices', null, false);
      setB('invoices', i.summary.overdue);
    }
    if (can('privacy.manage')) {
      const p = await apiFetch('GET', '/api/privacy/overview', null, false);
      setB('privacy', p.open_requests + (p.retention_due.length ? 1 : 0));
    }
    if (can('settings.manage')) {
      const ob = await apiFetch('GET', '/api/outbox?status=failed', null, false);
      setB('outbox', ob.counts.failed || 0);
    }
    if (PAGE_ACCESS.myprofile()) {
      const d = await apiFetch('GET', '/api/my/dashboard', null, false);
      setB('myprofile', d.tasks.length);
    }
  } catch {}
};

// ════════════════════════════════════════
// NOTIFICATIONS (bell)
// ════════════════════════════════════════
let _npTab = 'notifications';
let _notifCache = [];
(function setupBell() {
  const btn = document.getElementById('notif-btn');
  if (btn && !document.getElementById('notif-count')) {
    btn.insertAdjacentHTML('beforeend', '<span id="notif-count">0</span>');
    const dot = document.getElementById('notif-dot'); if (dot) dot.remove();
  }
  const panel = document.getElementById('notif-panel');
  if (panel) {
    panel.style.width = '380px';
    panel.innerHTML = `<div style="padding:10px 12px;display:flex;justify-content:space-between;align-items:center">
        <div style="font-family:'Poppins',sans-serif;font-weight:700;font-size:13px">Notifications</div>
        <span style="font-size:11px;color:var(--acid);font-weight:700;cursor:pointer" onclick="markAllNotifs()">Mark all as read</span></div>
      <div class="np-tabs" id="np-tabs"></div><div id="notif-body" style="max-height:420px;overflow-y:auto"></div>`;
  }
})();
window.toggleNotif = function () {
  const p = document.getElementById('notif-panel');
  const shown = p.style.display === 'block';
  document.getElementById('profile-drop').style.display = 'none';
  p.style.display = shown ? 'none' : 'block';
  if (!shown) renderNotifPanel();
};
async function renderNotifPanel() {
  const tabs = document.getElementById('np-tabs');
  if (tabs) tabs.innerHTML = [['notifications', 'For you'], ...(can('activity.read') ? [['activity', 'Activity']] : [])]
    .map(([k, l]) => `<div class="np-tab${_npTab === k ? ' on' : ''}" onclick="_npTab='${k}';renderNotifPanel()">${l}</div>`).join('');
  const body = document.getElementById('notif-body');
  body.innerHTML = loader();
  if (_npTab === 'activity') { await loadActivity(); return; }
  const d = await apiFetch('GET', '/api/notifications', null, false).catch(() => ({ items: [], unread: 0 }));
  _notifCache = d.items;
  setNotifCount(d.unread);
  const icons = { offer: '🎁', leave: '🌴', timesheet: '⏱', interview: '📅', candidate: '👤', requisition: '📋', requirement: '📄', document: '📎',
    placement: '🏢', privacy: '🛡', invoice: '🧾', offboarding: '🚪', profile: '🙂', employee: '👥' };
  body.innerHTML = d.items.map(n => `<div class="np-item${n.read_at ? '' : ' unread'}" onclick="openNotif(${n.id})">
      <div class="np-dot"></div><div style="font-size:14px">${icons[n.type] || '🔔'}</div>
      <div style="flex:1;min-width:0"><div class="np-title">${n.title}</div>${n.body ? `<div class="np-body">${n.body}</div>` : ''}
      <div class="np-body" style="color:var(--t4)">${relTime(n.created_at)}</div></div></div>`).join('')
    || '<div style="padding:30px;text-align:center;font-size:12px;color:var(--t3)">You are all caught up.</div>';
}
function setNotifCount(n) {
  const el = document.getElementById('notif-count');
  if (!el) return;
  el.textContent = n > 99 ? '99+' : n;
  el.style.display = n ? 'flex' : 'none';
  document.getElementById('notif-btn')?.setAttribute('aria-label', n ? 'Notifications, ' + (n > 99 ? '99+' : n) + ' unread' : 'Notifications');
}
async function markAllNotifs() {
  await apiFetch('POST', '/api/notifications/read', { all: true }, false).catch(() => {});
  renderNotifPanel();
}
async function openNotif(id) {
  const n = _notifCache.find(x => x.id === id);
  if (!n) return;
  if (!n.read_at) apiFetch('POST', '/api/notifications/read', { ids: [id] }, false).then(() => updateNotifBadge()).catch(() => {});
  document.getElementById('notif-panel').style.display = 'none';
  const page = n.link_page, rid = n.link_id;
  const openers = {
    candidates: () => openCandidateDetail(rid), interviews: () => openInterviewDetail(rid), employees: () => openEmployee(rid),
    invoices: () => openInvoice(rid), requisitions: () => openRequisition(rid), offboarding: () => openOffboarding(rid),
  };
  if (page && PAGE_ACCESS[page] && !PAGE_ACCESS[page]()) return toast('You no longer have access to this item', 'var(--amber)');
  goTo(page || 'dashboard', rid && openers[page] ? openers[page] : undefined);
}
window.updateNotifBadge = async function () {
  if (!TOKEN) return;
  try { const d = await apiFetch('GET', '/api/notifications?limit=1', null, false); setNotifCount(d.unread); } catch {}
};

// ════════════════════════════════════════
// SIGN-IN: forced password change, forgot and reset password
// ════════════════════════════════════════
const _v15StartApp2 = window.startApp;
window.startApp = function () {
  if (USER && USER.must_change_password) return showForcedPasswordChange();
  _v15StartApp2();
};
function showForcedPasswordChange() {
  document.getElementById('auth-screen').style.display = 'none';
  document.getElementById('root').style.display = 'flex';
  document.getElementById('page-area').innerHTML = '';
  openModal(`<div class="modal-box modal-in" style="max-width:420px">
    <div class="modal-head"><div><h3 style="font-family:'Poppins',sans-serif;font-size:17px;font-weight:600">Choose a new password</h3>
      <p style="font-size:12px;color:var(--t3);margin-top:2px">You signed in with a temporary password. Please set your own to continue.</p></div></div>
    <div class="modal-body">
      <div class="form-group"><label class="form-label">New password</label><input id="fp-1" type="password" class="form-input" autocomplete="new-password"/></div>
      <div class="form-group"><label class="form-label">Confirm new password</label><input id="fp-2" type="password" class="form-input" autocomplete="new-password" onkeydown="if(event.key==='Enter')saveForcedPassword()"/></div>
      <div id="fp-err" class="form-err"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="doLogout()">Sign out</button><button class="btn btn-primary" onclick="saveForcedPassword()">Save and continue</button></div></div>`);
  document.querySelector('#modal-root .modal-overlay').onclick = null;
}
async function saveForcedPassword() {
  const a = val('fp-1'), b = val('fp-2'), err = document.getElementById('fp-err');
  if (a.length < 10) { err.textContent = 'Password must be at least 10 characters.'; err.style.display = 'block'; return; }
  if (a !== b) { err.textContent = 'The passwords do not match.'; err.style.display = 'block'; return; }
  try {
    await apiFetch('PATCH', '/api/me', { password: a }, false);
    USER.must_change_password = false; lsSet('vendora_user', JSON.stringify(USER));
    closeModal(); toast('Password updated'); _v15StartApp2();
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; }
}
// Escape must not close the forced password dialog
document.addEventListener('keydown', e => { if (e.key === 'Escape' && USER && USER.must_change_password && TOKEN) setTimeout(showForcedPasswordChange, 0); }, true);

(function authExtras() {
  const btn = document.getElementById('login-btn');
  if (btn && !document.getElementById('forgot-link')) {
    btn.insertAdjacentHTML('afterend', `<div style="text-align:center"><a id="forgot-link" href="#" style="font-size:12px;color:var(--acid);font-weight:600;text-decoration:none" onclick="event.preventDefault();openForgot()">Forgot your password?</a></div>`);
  }
  const demo = document.getElementById('demo-logins');
  if (demo && !demo.querySelector('[data-consultant]')) {
    demo.insertAdjacentHTML('beforeend', `<button type="button" class="demo-login" data-consultant onclick="fillDemo('consultant@vendora.ai','demo123')" style="grid-column:1/-1"><b>Employee (consultant self-service)</b><span>consultant@vendora.ai</span></button>`);
  }
  const m = /^#reset=([A-Za-z0-9_-]+)/.exec(location.hash);
  if (m) setTimeout(() => openResetForm(m[1]), 200);
})();
function authModal(html) {
  const host = document.createElement('div');
  host.id = 'auth-modal';
  host.innerHTML = `<div class="modal-overlay fade-in" style="z-index:10000" onclick="if(event.target===this)this.parentElement.remove()">${html}</div>`;
  document.getElementById('auth-modal')?.remove();
  document.body.appendChild(host);
}
function openForgot() {
  authModal(`<div class="modal-box modal-in" style="max-width:400px"><div class="modal-head"><div><h3 style="font-family:'Poppins',sans-serif;font-size:17px;font-weight:600">Reset your password</h3>
    <p style="font-size:12px;color:var(--t3);margin-top:2px">We will email you a link that is valid for one hour.</p></div>
    <button class="close-btn" onclick="document.getElementById('auth-modal').remove()">✕</button></div>
    <div class="modal-body"><div class="form-group"><label class="form-label">Email</label><input id="fg-email" type="email" class="form-input" value="${esc(document.getElementById('login-email').value)}"/></div>
    <div id="fg-msg"></div></div>
    <div class="modal-foot"><button class="btn btn-primary" id="fg-btn" onclick="sendForgot()">Send reset link</button></div></div>`);
}
async function sendForgot() {
  const email = val('fg-email'), msg = document.getElementById('fg-msg');
  if (!email) return;
  document.getElementById('fg-btn').disabled = true;
  try {
    const r = await fetch(API + '/api/auth/forgot', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email }) });
    const d = await r.json();
    msg.innerHTML = `<div class="${r.ok ? 'ok-box' : 'err-box'}">${esc(d.message || d.error)}</div>
      ${r.ok ? '<div style="font-size:11px;color:var(--t3);margin-top:8px">If email delivery is not set up yet, an Admin can find the link in Admin and Compliance, Email Outbox.</div>' : ''}`;
  } catch { msg.innerHTML = '<div class="err-box">Cannot reach the server.</div>'; }
  document.getElementById('fg-btn').disabled = false;
}
function openResetForm(token) {
  authModal(`<div class="modal-box modal-in" style="max-width:400px"><div class="modal-head"><div><h3 style="font-family:'Poppins',sans-serif;font-size:17px;font-weight:600">Choose a new password</h3></div>
    <button class="close-btn" onclick="document.getElementById('auth-modal').remove()">✕</button></div>
    <div class="modal-body"><div class="form-group"><label class="form-label">New password</label><input id="rs-1" type="password" class="form-input"/></div>
    <div class="form-group"><label class="form-label">Confirm</label><input id="rs-2" type="password" class="form-input"/></div><div id="rs-msg"></div></div>
    <div class="modal-foot"><button class="btn btn-primary" onclick="submitReset('${jsq(token)}')">Reset password</button></div></div>`);
}
async function submitReset(token) {
  const a = val('rs-1'), b = val('rs-2'), msg = document.getElementById('rs-msg');
  if (a !== b) { msg.innerHTML = '<div class="err-box">The passwords do not match.</div>'; return; }
  const r = await fetch(API + '/api/auth/reset', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token, password: a }) }).catch(() => null);
  const d = r ? await r.json() : { error: 'Cannot reach the server.' };
  msg.innerHTML = `<div class="${r && r.ok ? 'ok-box' : 'err-box'}">${esc(d.message || d.error)}</div>`;
  if (r && r.ok) { history.replaceState(null, '', location.pathname); setTimeout(() => document.getElementById('auth-modal')?.remove(), 1600); }
}

// Personal settings: notification email preference
const _v15RenderSettings = window.renderSettings;
window.renderSettings = async function () {
  await _v15RenderSettings();
  const wrap = document.querySelector('#page-area > div');
  if (!wrap || document.getElementById('pref-card')) return;
  const p = await apiFetch('GET', '/api/me/preferences', null, false).catch(() => null);
  if (!p) return;
  const card = document.createElement('div');
  card.className = 'card'; card.id = 'pref-card'; card.style.marginBottom = '14px';
  card.innerHTML = `<div class="card-head"><span class="card-title">Notifications</span></div><div class="card-body">
    <label style="display:flex;align-items:center;gap:10px;font-size:13px;cursor:pointer"><input type="checkbox" ${p.email_notifications ? 'checked' : ''}
      style="width:16px;height:16px;accent-color:var(--acid)" onchange="savePref(this.checked)"/> Email me a copy of my notifications (approvals, interviews, leave and timesheet decisions)</label></div>`;
  wrap.insertBefore(card, wrap.children[2] || null);
};
async function savePref(v) { await PATCH('/api/me/preferences', { email_notifications: v }); toast(v ? 'Notification emails switched on' : 'Notification emails switched off'); }

// ════════════════════════════════════════
// EMPLOYEE DASHBOARD (self-service role)
// ════════════════════════════════════════
const _v15RenderDash2 = window.renderDashboard;
window.renderDashboard = async function () {
  if (isRole('employee')) return renderEmployeeDashboard();
  return _v15RenderDash2();
};
async function renderEmployeeDashboard() {
  const area = document.getElementById('page-area');
  if (!USER.employee_id) {
    area.innerHTML = `<div class="fade-up">${pageHead(`Good ${getGreeting()}, ${esc((USER.name || '').split(' ')[0])}`, 'Employee portal')}${emptyBox('Your login is not linked to an employee record yet. Please contact HR.')}</div>`;
    return;
  }
  const d = await GET('/api/my/dashboard');
  const b = d.leave_balance;
  const ts = d.timesheets.rows;
  area.innerHTML = `<div style="max-width:1200px" class="fade-up">
    ${pageHead(`Good ${getGreeting()}, ${esc((USER.name || '').split(' ')[0])}`, `${d.employee.designation || ''} · ${d.employee.employment_type} · ${d.employee.employee_code || ''}`,
      `<button class="btn btn-ghost" onclick="goTo('leave')">🌴 Apply for leave</button>${ts.length ? `<button class="btn btn-primary" onclick="goTo('mytimesheets')">⏱ Fill timesheet</button>` : ''}`)}
    <div class="v15-tiles">
      ${['casual', 'sick', 'earned'].map(k => b[k] ? statTile(b[k].label, fmtNum(b[k].available), `of ${fmtNum(b[k].allocated)}${b[k].carried_forward ? ' (incl. ' + fmtNum(b[k].carried_forward) + ' carried forward)' : ''}`, 'var(--acid)', "goTo('leave')") : '').join('')}
      ${statTile('Open tasks', d.tasks.length, 'Onboarding or exit tasks', d.tasks.length ? 'var(--amber)' : 'var(--t3)', "goTo('myprofile')")}
      ${ts.length ? statTile('This week', ts.map(r => r.timesheet.status === 'draft' ? 'Draft' : r.timesheet.status.charAt(0).toUpperCase() + r.timesheet.status.slice(1)).join(', '), `${fmtNum(ts.reduce((a, r) => a + r.timesheet.total, 0))} hours logged`, 'var(--violet)', "goTo('mytimesheets')") : ''}
    </div>
    <div class="v15-grid2">
      <div class="card"><div class="card-head"><div class="card-title">Your tasks</div><button class="btn btn-ghost btn-xs" onclick="goTo('myprofile')">Open ›</button></div>
        <div class="card-body" style="display:grid;gap:8px">${d.tasks.map(t => `<div class="task-row" style="cursor:pointer" onclick="goTo('myprofile')">
          <span>${t.kind === 'offboarding' ? '🚪' : (t.doc_required ? '📎' : '☐')}</span><div style="flex:1"><div style="font-size:12px;font-weight:600">${t.title}</div>
          <div style="font-size:10px;color:${t.due_date && t.due_date < todayISO() ? 'var(--rose)' : 'var(--t3)'}">${t.kind === 'offboarding' ? 'Exit' : 'Onboarding'}${t.due_date ? ' · due ' + fmt(t.due_date) : ''}${t.doc_required ? ' · upload required' : ''}</div></div></div>`).join('') || emptyBox('No open tasks. You are all set.')}</div></div>
      <div class="card"><div class="card-head"><div class="card-title">Upcoming holidays</div><button class="btn btn-ghost btn-xs" onclick="goTo('holidays')">Calendar ›</button></div>
        <div class="card-body" style="display:grid;gap:8px">${d.upcoming_holidays.map(h => `<div style="display:flex;justify-content:space-between;font-size:13px"><span>${h.name}</span><span style="color:var(--t3)">${fmt(h.holiday_date)}</span></div>`).join('') || emptyBox('No upcoming holidays.')}</div></div>
    </div></div>`;
}

// ════════════════════════════════════════
// CANDIDATE DETAIL: email, communications, privacy, history
// ════════════════════════════════════════
const _v15CandDetail2 = window.openCandidateDetail;
window.openCandidateDetail = async function (id) {
  await _v15CandDetail2(id);
  const body = document.querySelector('#modal-root .modal-body');
  if (!body || body.dataset.cand !== String(id)) return;
  const foot = document.querySelector('#modal-root .modal-foot');
  const c = await GET(`/api/candidates/${id}`);
  if (document.querySelector('#modal-root .modal-body')?.dataset.cand !== String(id)) return;
  if (foot && can('comms.send') && c.email && !c.anonymised_at) {
    foot.insertAdjacentHTML('afterbegin', `<button class="btn btn-ghost btn-sm" onclick="openEmailCandidate(${id})">✉ Email</button>`);
  }
  if (foot && can('audit.read')) foot.insertAdjacentHTML('afterbegin', `<button class="btn btn-ghost btn-sm" onclick="openHistory('candidates',${id},'${jsq(unesc(c.name))}')">History</button>`);
  if (c.anonymised_at) body.insertAdjacentHTML('afterbegin', `<div class="warn-box">🛡 This record was anonymised on ${fmt(c.anonymised_at)}. Personal data has been removed; hiring statistics are kept.</div>`);
  if (!isRole('vendor')) {
    const comms = await apiFetch('GET', `/api/candidates/${id}/communications`, null, false).catch(() => []);
    const box = document.createElement('div');
    box.innerHTML = `<div class="section-label">Emails to the candidate (${comms.length})</div>
      ${comms.length ? `<table class="mini-tbl"><thead><tr><th>Subject</th><th>Status</th><th>Sent by</th><th>When</th></tr></thead><tbody>
        ${comms.slice(0, 8).map(m => `<tr style="cursor:pointer" onclick="viewEmail(${m.id},'candidate',${id})"><td>${m.subject}</td><td>${badge(m.status === 'sent' ? 'sent_mail' : m.status)}</td>
          <td>${m.created_by_name || 'System'}</td><td>${relTime(m.created_at)}</td></tr>`).join('')}</tbody></table>` : '<div style="font-size:12px;color:var(--t3)">No emails yet.</div>'}`;
    window._candComms = comms;
    body.appendChild(box);
  }
  if (can('privacy.manage') && !isRole('vendor')) {
    const src = { careers: 'Given on the careers page', vendor: 'Confirmed by the vendor partner', recruiter: 'Confirmed by the recruiting team' }[c.consent_source] || 'Not recorded';
    const box = document.createElement('div');
    box.innerHTML = `<div class="section-label">Data privacy</div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:12px;color:var(--t2)">
        <span>Consent: <b>${src}</b>${c.consent_at ? ' on ' + fmt(c.consent_at) : ''}</span>
        <button class="btn btn-ghost btn-xs" onclick="exportCandidateData(${id})">Export data (JSON)</button>
        ${c.anonymised_at ? '' : `<button class="btn btn-danger btn-xs" onclick="anonymiseCandidate(${id},'${jsq(unesc(c.name))}')">Anonymise</button>`}
      </div>`;
    body.appendChild(box);
  }
  guardNode(body);
};
function viewEmail(mid, kind, ref) {
  const list = kind === 'candidate' ? (window._candComms || []) : (window._outboxCache || []);
  const m = list.find(x => x.id === mid);
  if (!m) return;
  const back = kind === 'candidate' ? `openCandidateDetail(${ref})` : 'closeModal()';
  openModal(`<div class="modal-box modal-in" style="max-width:620px">${mhead(m.subject, `To ${m.to_email} · ${fmt(m.created_at)}`)}
    <div class="modal-body"><div>${badge(m.status === 'sent' ? 'sent_mail' : m.status)} ${m.error ? `<span style="font-size:11px;color:var(--rose)">${m.error}</span>` : ''}</div>
    <div style="white-space:pre-wrap;font-size:13px;line-height:1.6;border:1px solid var(--b);border-radius:9px;padding:14px;background:#fcfcfe">${m.body_text || ''}</div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="${back}">${kind === 'candidate' ? '← Candidate' : 'Close'}</button></div></div>`);
}

let _tplCache = null;
async function openEmailCandidate(cid, presetKey) {
  _tplCache = await GET('/api/email-templates');
  const pre = presetKey ? _tplCache.find(t => t.key === presetKey) : null;
  openModal(`<div class="modal-box modal-in" style="max-width:620px">${mhead('Email candidate', 'Sent from the platform and kept in the candidate history')}
    <div class="modal-body">
      <div class="form-group"><label class="form-label">Template</label><select id="em-tpl" class="form-input" onchange="applyTemplate(${cid})">
        <option value="">Blank message</option>${_tplCache.map(t => opt(t.id, t.name, pre ? pre.id : '')).join('')}</select></div>
      <div class="form-group"><label class="form-label">Subject</label><input id="em-subject" class="form-input"/></div>
      <div class="form-group"><label class="form-label">Message</label><textarea id="em-body" class="form-input" style="min-height:220px"></textarea></div>
      <div class="form-group"><label class="form-label">CC (optional)</label><input id="em-cc" class="form-input" placeholder="colleague@company.com"/></div>
      <div id="em-err" class="form-err"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="openCandidateDetail(${cid})">Cancel</button>
      <button class="btn btn-primary" id="em-send" onclick="sendCandidateEmail(${cid})">Send email</button></div></div>`);
  if (pre) applyTemplate(cid);
}
async function applyTemplate(cid) {
  const tid = val('em-tpl');
  if (!tid) return;
  const r = await POST(`/api/email-templates/${tid}/render`, { candidate_id: cid });
  document.getElementById('em-subject').value = unesc(r.subject);
  document.getElementById('em-body').value = unesc(r.body);
}
async function sendCandidateEmail(cid) {
  const subject = val('em-subject'), body = document.getElementById('em-body').value.trim(), err = document.getElementById('em-err');
  if (!subject || !body) { err.textContent = 'Subject and message are required.'; err.style.display = 'block'; return; }
  const tpl = _tplCache?.find(t => String(t.id) === val('em-tpl'));
  document.getElementById('em-send').disabled = true;
  try {
    await POST(`/api/candidates/${cid}/email`, { subject, body, cc: val('em-cc'), category: tpl?.key || 'message' });
    toast('Email queued for delivery'); openCandidateDetail(cid);
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; document.getElementById('em-send').disabled = false; }
}

// Rejecting: reason plus optional rejection email
const _v15MoveStage = window.moveStage;
window.moveStage = async function (cid, stage, after) {
  if (stage !== 'rejected') return _v15MoveStage(cid, stage, after);
  const c = await GET(`/api/candidates/${cid}`);
  const canMail = can('comms.send') && c.email && !c.anonymised_at;
  openModal(`<div class="modal-box modal-in" style="max-width:460px">${mhead('Reject candidate', 'The reason is kept on the candidate timeline and in the recruitment reports')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Reason</label><textarea id="rj-reason" class="form-input" placeholder="For example: skills gap in system design"></textarea></div>
      ${canMail ? `<label style="display:flex;gap:8px;align-items:center;font-size:12px;color:var(--t2)"><input type="checkbox" id="rj-mail" checked style="accent-color:var(--acid)"/> Send the "Application not progressed" email to ${c.email}</label>` : ''}
      <div id="rj-err" class="form-err">Please add a reason.</div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-danger" id="rj-btn" onclick="confirmReject(${cid})">Reject</button></div></div>`);
  window._rejectAfter = after;
};
async function confirmReject(cid) {
  const reason = val('rj-reason');
  if (!reason) { document.getElementById('rj-err').style.display = 'block'; return; }
  const mail = checked('rj-mail');
  document.getElementById('rj-btn').disabled = true;
  try {
    await POST(`/api/candidates/${cid}/stage`, { stage: 'rejected', note: reason });
    if (mail) {
      const tpls = await GET('/api/email-templates');
      const t = tpls.find(x => x.key === 'rejection');
      const r = await POST(`/api/email-templates/${t.id}/render`, { candidate_id: cid });
      await POST(`/api/candidates/${cid}/email`, { subject: unesc(r.subject), body: unesc(r.body), category: 'rejection' });
    }
    closeModal(); toast(mail ? 'Candidate rejected and notified by email' : 'Candidate rejected', 'var(--rose)');
    const after = window._rejectAfter; window._rejectAfter = null;
    if (typeof after === 'function') after(); else refreshCurrentPage();
  } catch { const b = document.getElementById('rj-btn'); if (b) b.disabled = false; }
}

// ════════════════════════════════════════
// OFFERS: letter, send with e-sign link
// ════════════════════════════════════════
const _v15OfferActions = window.offerActions;
window.offerActions = function (o) {
  let html = _v15OfferActions(o);
  // "Mark sent" becomes "Send to candidate" (letter + secure signing link)
  html = html.replace(`onclick="offerAction(${o.id},'send')">Mark sent</button>`, `onclick="sendOfferToCandidate(${o.id})">Send to candidate</button>`);
  const extra = `<button class="btn btn-ghost btn-xs" onclick="viewOfferLetter(${o.id})">Letter</button>`
    + (can('offers.write') && o.status === 'sent' ? `<button class="btn btn-ghost btn-xs" onclick="resendOfferLink(${o.id})">New link</button>` : '');
  return html.replace('<div style="display:inline-flex;gap:4px;flex-wrap:wrap;justify-content:flex-end">', `<div style="display:inline-flex;gap:4px;flex-wrap:wrap;justify-content:flex-end">${extra}`);
};
async function viewOfferLetter(id) {
  const d = await GET(`/api/offers/${id}/letter`);
  openModal(`<div class="modal-box modal-in cv-viewer" style="max-width:860px">
    <div class="cvv-head"><div style="flex:1;min-width:0"><div style="font-size:14px;font-weight:700">Offer letter OFFER-${String(id).padStart(5, '0')}</div>
      <div style="font-size:11px;color:var(--t3)">${badge(d.status)} ${d.signed_at ? `Signed by ${d.signed_name} on ${fmt(d.signed_at)} (IP ${d.signed_ip})` : (d.sign_expires ? 'Link valid until ' + fmt(d.sign_expires) : 'Preview with the current template')}</div></div>
      ${d.sign_link ? `<button class="btn btn-ghost btn-sm" onclick="navigator.clipboard.writeText('${jsq(unesc(d.sign_link))}').then(()=>toast('Signing link copied'))">Copy signing link</button>` : ''}
      <button class="btn btn-ghost btn-sm" id="ol-open">Open / print</button>${closeBtn()}</div>
    <div class="cvv-body" id="ol-body"></div></div>`);
  const frame = document.createElement('iframe');
  frame.setAttribute('sandbox', 'allow-modals'); frame.title = 'Offer letter'; frame.srcdoc = unesc(d.html);
  document.getElementById('ol-body').appendChild(frame);
  document.getElementById('ol-open').onclick = () => v16OpenHtml(unesc(d.html));
}
async function sendOfferToCandidate(id) {
  askNote({ title: 'Send offer to the candidate', sub: 'The candidate receives the offer letter and a secure link to accept or decline online.', label: 'Internal note (optional)', confirm: 'Send offer' }, async () => {
    const r = await POST(`/api/offers/${id}/send`, {});
    closeModal();
    showLinkDialog('Offer sent', r.sign_link, 'The email is in the outbox. You can also share this signing link with the candidate directly.');
    refreshCurrentPage();
  });
}
async function resendOfferLink(id) {
  const r = await POST(`/api/offers/${id}/resend-link`, {});
  showLinkDialog('New signing link sent', r.sign_link, 'The previous link no longer works.');
}
function showLinkDialog(title, link, note) {
  openModal(`<div class="modal-box modal-in" style="max-width:520px">${mhead(title)}<div class="modal-body">
    <div class="ok-box">${note}</div><input class="form-input" readonly value="${esc(unesc(link))}" onclick="this.select()"/></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="navigator.clipboard.writeText('${jsq(unesc(link))}').then(()=>toast('Link copied'))">Copy link</button><button class="btn btn-primary" onclick="closeModal()">Done</button></div></div>`);
}

// ════════════════════════════════════════
// INTERVIEWS: meeting link, invites, clash check, reschedule, .ics
// ════════════════════════════════════════
const _v15OpenSchedule2 = window.openScheduleModal;
window.openScheduleModal = async function (candId = null) {
  await _v15OpenSchedule2(candId);
  const notes = document.getElementById('si-notes')?.closest('.form-group');
  if (!notes || document.getElementById('si-link')) return;
  notes.insertAdjacentHTML('beforebegin', `
    <div class="form-group"><label class="form-label">Meeting link</label><input id="si-link" class="form-input" placeholder="https://meet.google.com/..."/></div>
    <div class="form-group"><label class="form-label">Other attendees (emails, comma separated)</label><input id="si-extra" class="form-input" placeholder="client.lead@company.com"/></div>
    <label style="display:flex;gap:8px;align-items:center;font-size:12px;color:var(--t2)"><input type="checkbox" id="si-invite-cand" checked style="accent-color:var(--acid)"/> Email the calendar invite to the candidate as well</label>
    <div id="si-clash"></div>`);
  ['si-date', 'si-time', 'si-dur', 'si-user', 'si-cand'].forEach(i => document.getElementById(i)?.addEventListener('change', checkScheduleClash));
};
async function checkScheduleClash(excludeId) {
  const box = document.getElementById('si-clash') || document.getElementById('rs-clash');
  if (!box) return null;
  const prefix = document.getElementById('si-date') ? 'si' : 'rs';
  const date = val(prefix + '-date');
  if (!date) { box.innerHTML = ''; return null; }
  const t = val(prefix + '-time');
  const time = t ? new Date('1970-01-01T' + t).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }) : '';
  const d = await apiFetch('POST', '/api/interviews/check-clash', { date, time, duration: parseInt(val(prefix + '-dur')) || 60,
    interviewer_user_id: parseInt(val(prefix + '-user')) || null, candidate_id: parseInt(val('si-cand')) || window._rsCand || null,
    exclude_id: typeof excludeId === 'number' ? excludeId : (window._rsId || null) }, false).catch(() => null);
  if (!d) return null;
  box.innerHTML = [...d.clashes.map(x => `<div class="err-box">⚠ ${x}</div>`), ...d.warnings.map(x => `<div class="warn-box">${x}</div>`),
    d.panel_day.length ? `<div style="font-size:11px;color:var(--t3)">Panel member's interviews that day: ${d.panel_day.map(r => `${r.interview_time} (${r.candidate_name})`).join(', ')}</div>` : ''].join('');
  box.style.cssText = 'display:grid;gap:6px';
  return d;
}
window.saveSchedule = async function () {
  const cid = parseInt(val('si-cand')), date = val('si-date');
  if (!cid || !date) { document.getElementById('si-err').style.display = 'block'; return; }
  const clash = await checkScheduleClash();
  if (clash && clash.clashes.length && !confirm('There is a scheduling clash:\n\n' + clash.clashes.join('\n') + '\n\nSchedule anyway?')) return;
  const btn = document.getElementById('si-btn'); btn.disabled = true; btn.textContent = 'Scheduling…';
  const tv = val('si-time');
  try {
    await POST('/api/interviews', {
      candidate_id: cid, interview_type: val('si-type'), interview_date: date,
      interview_time: tv ? new Date('1970-01-01T' + tv).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }) : 'TBD',
      duration: parseInt(val('si-dur')), mode: val('si-mode'), interviewer: val('si-interviewer'),
      interviewer_user_id: parseInt(val('si-user')) || null, client: val('si-client'), notes: val('si-notes'),
      meeting_link: val('si-link'), extra_attendees: val('si-extra'), invite_candidate: checked('si-invite-cand'), send_invites: true,
    });
    closeModal(); refreshCurrentPage(); toast('Interview scheduled and calendar invites queued', 'var(--amber)');
  } finally { btn.disabled = false; btn.textContent = 'Schedule'; }
};

const _v15IntDetail2 = window.openInterviewDetail;
window.openInterviewDetail = async function (id) {
  await _v15IntDetail2(id);
  const foot = document.querySelector('#modal-root .modal-foot');
  const body = document.querySelector('#modal-root .modal-body');
  if (!foot || !body) return;
  const iv = await GET(`/api/interviews/${id}`);
  const info = document.createElement('div');
  info.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;align-items:center';
  info.innerHTML = `${iv.meeting_link ? `<a class="btn btn-primary btn-sm" href="${iv.meeting_link}" target="_blank" rel="noopener">🎥 Join meeting</a>` : ''}
    <button class="btn btn-ghost btn-sm" onclick="v16DownloadFile('/api/interviews/${id}/ics','interview-${id}.ics')">📅 Add to calendar (.ics)</button>
    ${iv.invites_sent_at ? `<span style="font-size:11px;color:var(--t3)">Invites sent ${relTime(iv.invites_sent_at)}</span>` : ''}`;
  body.insertBefore(info, body.firstChild);
  if (can('interviews.write') && iv.status !== 'completed') {
    foot.insertAdjacentHTML('afterbegin', `<button class="btn btn-ghost btn-sm" onclick="openReschedule(${id})">Reschedule</button>
      <button class="btn btn-ghost btn-sm" onclick="resendInvite(${id})">Send invite</button>`);
  }
};
async function resendInvite(id) {
  const r = await POST(`/api/interviews/${id}/send-invite`, {});
  toast(`Invite sent to ${plural(r.sent, 'attendee')}`, 'var(--amber)');
}
async function openReschedule(id) {
  const [iv, meta] = await Promise.all([GET(`/api/interviews/${id}`), getMeta()]);
  window._rsId = id; window._rsCand = iv.candidate_id;
  const toInput = t => { const m = /^(\d{1,2}):(\d{2})\s*(AM|PM)$/i.exec(unesc(t || '')); if (!m) return ''; let h = +m[1] % 12; if (/pm/i.test(m[3])) h += 12; return `${String(h).padStart(2, '0')}:${m[2]}`; };
  openModal(`<div class="modal-box modal-in" style="max-width:500px">${mhead('Reschedule interview', `${iv.candidate_name} · ${iv.interview_type}`)}
    <div class="modal-body">
      <div class="g2"><div class="form-group"><label class="form-label">Date</label><input id="rs-date" type="date" class="form-input" value="${iv.interview_date || ''}"/></div>
        <div class="form-group"><label class="form-label">Time</label><input id="rs-time" type="time" class="form-input" value="${toInput(iv.interview_time)}"/></div></div>
      <div class="g2"><div class="form-group"><label class="form-label">Duration</label><select id="rs-dur" class="form-input">${[30, 45, 60, 90, 120].map(n => opt(n, n + ' min', iv.duration)).join('')}</select></div>
        <div class="form-group"><label class="form-label">Panel member</label><select id="rs-user" class="form-input"><option value="">Not linked</option>
          ${(meta.users || []).map(u => opt(u.id, u.name, iv.interviewer_user_id)).join('')}</select></div></div>
      <div class="form-group"><label class="form-label">Meeting link</label><input id="rs-link" class="form-input" value="${iv.meeting_link || ''}"/></div>
      <div id="rs-clash"></div>
      <div style="font-size:11px;color:var(--t3)">Attendees who already received an invite get an updated calendar entry automatically.</div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="openInterviewDetail(${id})">Cancel</button><button class="btn btn-primary" id="rs-btn" onclick="saveReschedule(${id})">Save</button></div></div>`);
  ['rs-date', 'rs-time', 'rs-dur', 'rs-user'].forEach(i => document.getElementById(i)?.addEventListener('change', () => checkScheduleClash(id)));
  checkScheduleClash(id);
}
async function saveReschedule(id) {
  const tv = val('rs-time');
  const clash = await checkScheduleClash(id);
  if (clash && clash.clashes.length && !confirm('There is a scheduling clash:\n\n' + clash.clashes.join('\n') + '\n\nSave anyway?')) return;
  const user = parseInt(val('rs-user')) || null;
  const meta = await getMeta();
  await PATCH(`/api/interviews/${id}`, { interview_date: val('rs-date'), duration: parseInt(val('rs-dur')),
    interview_time: tv ? new Date('1970-01-01T' + tv).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }) : 'TBD',
    meeting_link: val('rs-link'), interviewer_user_id: user,
    ...(user ? { interviewer: unesc((meta.users || []).find(u => u.id === user)?.name || '') } : {}) });
  window._rsId = null; window._rsCand = null;
  toast('Interview updated', 'var(--amber)');
  openInterviewDetail(id); refreshCurrentPage();
}

// Requirement forms: headcount
const _v15ReqExtra = window.reqExtraFields;
window.reqExtraFields = function (prefix, r = {}) {
  return _v15ReqExtra(prefix, r) + `<div class="form-group" data-v15-req style="max-width:160px"><label class="form-label">Headcount</label>
    <input id="${prefix}-headcount" type="number" min="1" max="500" class="form-input" value="${r.headcount || 1}"/></div>`;
};
const _v15SaveReq = window.saveReq;
window.saveReq = async function () {
  const hc = parseInt(val('ar-headcount')) || 1;
  window._pendingHeadcount = hc;
  await _v15SaveReq();
};
const _v15SaveEditReq = window.saveEditReq;
window.saveEditReq = async function (id) {
  window._pendingHeadcount = parseInt(val('er-headcount')) || 1;
  await _v15SaveEditReq(id);
};
// Attach the headcount to requirement create/update requests
const _v15ApiFetch2 = window.apiFetch;
window.apiFetch = function (method, path, body, showErr = true) {
  if (window._pendingHeadcount && body && ((method === 'POST' && path === '/api/requirements') || (method === 'PATCH' && /^\/api\/requirements\/\d+$/.test(path)))) {
    body = { ...body, headcount: window._pendingHeadcount };
    window._pendingHeadcount = null;
  }
  return _v15ApiFetch2(method, path, body, showErr);
};

// ════════════════════════════════════════
// REQUISITIONS
// ════════════════════════════════════════
let _reqnFilter = 'all';
registerPage('requisitions', 'Requisitions', renderRequisitions);
async function renderRequisitions() {
  const all = await GET('/api/requisitions');
  const area = document.getElementById('page-area');
  const groups = [['all', 'All'], ['pending_approval', 'Pending approval'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['draft', 'Draft'], ['cancelled', 'Cancelled']];
  const list = all.filter(r => _reqnFilter === 'all' || r.status === _reqnFilter);
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Job Requisitions', 'Request new positions with headcount and budget. Approved requisitions become open requirements automatically.',
      can('requisitions.create') ? `<button class="btn btn-primary" onclick="openRequisitionForm()">+ Raise Requisition</button>` : '')}
    <div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap">${groups.map(([k, l]) => `<button class="chip${_reqnFilter === k ? ' sel' : ''}" onclick="_reqnFilter='${k}';renderRequisitions()">${l} <span style="font-size:10px;opacity:.7">${all.filter(r => k === 'all' || r.status === k).length}</span></button>`).join('')}</div>
    <div class="card">${list.length ? `<table class="tbl"><thead><tr><th>Position</th><th>Headcount</th><th>Type</th><th>Budget</th><th>Hiring manager</th><th>Raised by</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead><tbody>
      ${list.map(r => `<tr onclick="openRequisition(${r.id})"><td><div style="font-weight:700;font-size:13px">${r.title}</div><div style="font-size:11px;color:var(--t3)">${[r.department, r.client].filter(Boolean).join(' · ')}</div></td>
        <td style="font-weight:700">${r.headcount}</td><td style="font-size:12px">${r.employment_type}</td><td style="font-size:12px">${r.budget || '—'}</td>
        <td style="font-size:12px">${r.hiring_manager_name || '—'}</td><td style="font-size:12px">${r.requested_by_name || '—'}<div style="font-size:10px;color:var(--t3)">${fmt(r.created_at)}</div></td>
        <td>${badge(r.status)}${r.approved_by_name ? `<div style="font-size:10px;color:var(--t3);margin-top:2px">by ${r.approved_by_name}</div>` : ''}</td>
        <td style="text-align:right" onclick="event.stopPropagation()">${reqnActions(r)}</td></tr>`).join('')}</tbody></table>` : emptyBox('No requisitions in this view.')}</div></div>`;
}
function reqnActions(r) {
  const b = [];
  const own = r.requested_by === USER.id;
  if (can('requisitions.approve') && r.status === 'pending_approval' && (!own || isRole('admin'))) {
    b.push(`<button class="btn btn-primary btn-xs" onclick="reqnAction(${r.id},'approve')">Approve</button>`, `<button class="btn btn-danger btn-xs" onclick="reqnAction(${r.id},'reject')">Reject</button>`);
  }
  if ((own || can('requisitions.approve')) && ['draft', 'rejected'].includes(r.status)) b.push(`<button class="btn btn-ghost btn-xs" onclick="reqnAction(${r.id},'submit')">Submit</button>`);
  if (r.requirement_id && PAGE_ACCESS.requirements()) b.push(`<button class="btn btn-ghost btn-xs" onclick="goTo('requirements',()=>openReqDetail(${r.requirement_id}))">Requirement ›</button>`);
  return `<div style="display:inline-flex;gap:4px">${b.join('')}</div>`;
}
async function reqnAction(id, act) {
  const run = async note => { await POST(`/api/requisitions/${id}/${act}`, { note }); closeModal(); toast({ approve: 'Requisition approved; requirement created', reject: 'Requisition rejected', submit: 'Submitted for approval', cancel: 'Requisition cancelled' }[act], 'var(--violet)'); refreshCurrentPage(); };
  if (act === 'reject') return askNote({ title: 'Reject requisition', label: 'Reason', required: true, confirm: 'Reject', danger: true }, run);
  if (act === 'approve') return askNote({ title: 'Approve requisition', sub: 'An open requirement is created with the hiring manager, headcount and budget.', confirm: 'Approve' }, run);
  if (act === 'cancel') return askNote({ title: 'Cancel requisition', confirm: 'Cancel requisition', danger: true }, run);
  try { await run(''); } catch {}
}
async function openRequisition(id) {
  const r = await GET(`/api/requisitions/${id}`);
  const editable = ['draft', 'pending_approval', 'rejected'].includes(r.status) && (r.requested_by === USER.id || can('requisitions.approve'));
  openModal(`<div class="modal-box modal-in" style="max-width:600px">${mhead(r.title, `${r.department || ''}${r.client ? ' · ' + r.client : ''}`)}
    <div class="modal-body"><div>${badge(r.status)} ${r.decision_note ? `<span style="font-size:12px;color:var(--t2)">“${r.decision_note}”</span>` : ''}</div>
    <div class="kv"><div>Headcount</div><div><b>${r.headcount}</b></div><div>Employment type</div><div>${r.employment_type}</div><div>Budget</div><div>${r.budget || '—'}</div>
      <div>Location</div><div>${r.location || '—'}</div><div>Target date</div><div>${fmt(r.target_date)}</div><div>Priority</div><div>${badge(r.priority)}</div>
      <div>Hiring manager</div><div>${r.hiring_manager_name || '—'}</div><div>Raised by</div><div>${r.requested_by_name || '—'} on ${fmt(r.created_at)}</div>
      <div>Careers page</div><div>${r.is_public ? 'Publish when approved' : 'Internal only'}</div>
      ${r.approved_by_name ? `<div>Decision by</div><div>${r.approved_by_name} on ${fmt(r.approved_at)}</div>` : ''}</div>
    <div><div class="section-label">Skills</div>${(r.stack || []).map(techTag).join('') || '—'}</div>
    <div><div class="section-label">Business justification</div><div style="font-size:13px;white-space:pre-line">${r.justification || '—'}</div></div>
    ${r.description ? `<div><div class="section-label">Role description</div><div style="font-size:13px;white-space:pre-line">${r.description}</div></div>` : ''}</div>
    <div class="modal-foot">${editable && r.status !== 'approved' ? `<button class="btn btn-danger btn-sm" style="margin-right:auto" onclick="reqnAction(${r.id},'cancel')">Cancel requisition</button>` : ''}
      ${can('audit.read') ? `<button class="btn btn-ghost btn-sm" onclick="openHistory('requisitions',${r.id},'${jsq(unesc(r.title))}')">History</button>` : ''}
      <button class="btn btn-ghost" onclick="closeModal()">Close</button>
      ${editable ? `<button class="btn btn-ghost" onclick="openRequisitionForm(${r.id})">Edit</button>` : ''}${reqnActions(r)}</div></div>`);
}
async function openRequisitionForm(id = null) {
  const [r, meta] = await Promise.all([id ? GET(`/api/requisitions/${id}`) : Promise.resolve({ headcount: 1, employment_type: 'Full-time', priority: 'medium', is_public: 1 }), getMeta()]);
  openModal(`<div class="modal-box modal-in" style="max-width:600px">${mhead(id ? 'Edit Requisition' : 'Raise Requisition', 'HR Managers or Admins approve it before recruiting starts')}
    <div class="modal-body">
      <div class="g2"><div class="form-group"><label class="form-label">Job title *</label><input id="rq-title" class="form-input" value="${r.title || ''}"/></div>
        <div class="form-group"><label class="form-label">Department</label><input id="rq-dept" class="form-input" value="${r.department || ''}"/></div></div>
      <div class="g2"><div class="form-group"><label class="form-label">Client (for client roles)</label><input id="rq-client" class="form-input" value="${r.client || ''}"/></div>
        <div class="form-group"><label class="form-label">Location</label><input id="rq-loc" class="form-input" value="${r.location || ''}" placeholder="Remote"/></div></div>
      <div class="g3" style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px">
        <div class="form-group"><label class="form-label">Headcount</label><input id="rq-hc" type="number" min="1" class="form-input" value="${r.headcount || 1}"/></div>
        <div class="form-group"><label class="form-label">Type</label><select id="rq-type" class="form-input">${['Full-time', 'Contract', 'Contract-to-hire'].map(t => opt(t, t, r.employment_type)).join('')}</select></div>
        <div class="form-group"><label class="form-label">Priority</label><select id="rq-pri" class="form-input">${['high', 'medium', 'low'].map(t => opt(t, t[0].toUpperCase() + t.slice(1), r.priority)).join('')}</select></div></div>
      <div class="g2"><div class="form-group"><label class="form-label">Budget</label><input id="rq-budget" class="form-input" value="${r.budget || ''}" placeholder="INR 18-22 LPA or $90/hr"/></div>
        <div class="form-group"><label class="form-label">Target start date</label><input id="rq-date" type="date" class="form-input" value="${r.target_date || ''}"/></div></div>
      <div class="form-group"><label class="form-label">Hiring manager</label><select id="rq-hm" class="form-input"><option value="">${isRole('hiring_manager') ? 'Me' : 'None'}</option>
        ${(meta.users || []).map(u => opt(u.id, `${u.name} · ${(meta.roles || {})[u.role] || u.role}`, r.hiring_manager_id)).join('')}</select></div>
      <div class="form-group"><label class="form-label">Skills (comma separated)</label><input id="rq-stack" class="form-input" value="${(r.stack || []).join(', ')}"/></div>
      <div class="form-group"><label class="form-label">Business justification *</label><textarea id="rq-just" class="form-input" placeholder="Why is this role needed now? Project, backfill, growth…">${r.justification || ''}</textarea></div>
      <div class="form-group"><label class="form-label">Role description</label><textarea id="rq-desc" class="form-input">${r.description || ''}</textarea></div>
      <label style="display:flex;gap:8px;align-items:center;font-size:12px;color:var(--t2)"><input type="checkbox" id="rq-public" ${r.is_public ? 'checked' : ''} style="accent-color:var(--acid)"/> Publish on the careers page once approved</label>
      ${id ? '' : `<label style="display:flex;gap:8px;align-items:center;font-size:12px;color:var(--t2)"><input type="checkbox" id="rq-draft" style="accent-color:var(--acid)"/> Save as draft</label>`}
      <div id="rq-err" class="form-err"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="rq-btn" onclick="saveRequisition(${id || 'null'})">${id ? 'Save' : 'Submit for approval'}</button></div></div>`);
}
async function saveRequisition(id) {
  const body = { title: val('rq-title'), department: val('rq-dept'), client: val('rq-client'), location: val('rq-loc'), headcount: parseInt(val('rq-hc')) || 1,
    employment_type: val('rq-type'), priority: val('rq-pri'), budget: val('rq-budget'), target_date: val('rq-date'),
    hiring_manager_id: parseInt(val('rq-hm')) || null, stack: val('rq-stack').split(',').map(s => s.trim()).filter(Boolean),
    justification: val('rq-just'), description: val('rq-desc'), is_public: checked('rq-public') };
  if (!id) body.draft = checked('rq-draft');
  const err = document.getElementById('rq-err');
  if (!body.title || !body.justification) { err.textContent = 'Job title and business justification are required.'; err.style.display = 'block'; return; }
  document.getElementById('rq-btn').disabled = true;
  try {
    if (id) await PATCH(`/api/requisitions/${id}`, body); else await POST('/api/requisitions', body);
    closeModal(); toast(id ? 'Requisition updated' : (body.draft ? 'Saved as draft' : 'Requisition sent for approval'), 'var(--violet)'); refreshCurrentPage();
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; document.getElementById('rq-btn').disabled = false; }
}

// ════════════════════════════════════════
// TALENT POOL
// ════════════════════════════════════════
let _talentF = { q: '', skills: '', location: '', min_exp: '', stage: 'available', requirement: '' };
registerPage('talent', 'Talent Pool', renderTalent);
async function renderTalent() {
  const qs = new URLSearchParams(Object.entries(_talentF).filter(([, v]) => v)).toString();
  const [d, reqs] = await Promise.all([GET('/api/talent' + (qs ? '?' + qs : '')), GET('/api/requirements')]);
  const area = document.getElementById('page-area');
  const open = reqs.filter(r => r.status !== 'closed');
  window._talentReqs = open;
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Talent Pool', 'Search every candidate you have met before, including rejected and unplaced profiles, and re-engage them for new roles.')}
    <div class="card" style="margin-bottom:14px"><div class="card-body" style="display:grid;grid-template-columns:2fr 1.4fr 1fr 0.8fr 1fr 1.6fr auto;gap:8px;align-items:end">
      <div class="form-group"><label class="form-label">Keyword</label><input id="tp-q" class="form-input" value="${esc(_talentF.q)}" placeholder="Name, title or text in the CV"/></div>
      <div class="form-group"><label class="form-label">Skills (all of)</label><input id="tp-skills" class="form-input" value="${esc(_talentF.skills)}" placeholder="React, AWS"/></div>
      <div class="form-group"><label class="form-label">Location</label><input id="tp-loc" class="form-input" value="${esc(_talentF.location)}"/></div>
      <div class="form-group"><label class="form-label">Min. years</label><input id="tp-exp" type="number" min="0" class="form-input" value="${esc(_talentF.min_exp)}"/></div>
      <div class="form-group"><label class="form-label">Status</label><select id="tp-stage" class="form-input">${[['available', 'Not hired'], ['', 'Everyone'], ['rejected', 'Rejected'], ['sourced', 'Sourced'], ['screening', 'Screening']].map(([k, l]) => opt(k, l, _talentF.stage)).join('')}</select></div>
      <div class="form-group"><label class="form-label">Rank for requirement</label><select id="tp-req" class="form-input"><option value="">No ranking</option>${open.map(r => opt(r.id, `${r.title} · ${r.client}`, _talentF.requirement)).join('')}</select></div>
      <button class="btn btn-primary" onclick="searchTalent()">Search</button></div></div>
    <div style="font-size:12px;color:var(--t3);margin:0 2px 8px">${plural(d.total, 'candidate')}${d.requirement ? ` ranked for <b>${d.requirement.title}</b> (candidates already on it are excluded)` : ''}</div>
    <div class="card">${d.candidates.length ? `<table class="tbl"><thead><tr>${d.requirement ? '<th>Fit</th>' : ''}<th>Candidate</th><th>Skills</th><th>Experience</th><th>Last role applied</th><th>Stage</th><th>Last activity</th><th></th></tr></thead><tbody>
      ${d.candidates.map(c => `<tr onclick="openCandidateDetail(${c.id})">
        ${d.requirement ? `<td><div style="font-weight:600;color:${c.fit >= 70 ? '#237a46' : c.fit >= 40 ? 'var(--amber)' : 'var(--t3)'}">${c.fit}%</div></td>` : ''}
        <td><div style="font-weight:700;font-size:13px">${c.name}</div><div style="font-size:11px;color:var(--t3)">${c.role || ''}${c.location ? ' · ' + c.location : ''}</div></td>
        <td style="max-width:260px">${(c.skills || []).slice(0, 6).map(s => `<span class="tag" style="${(c.matched_skills || []).some(m => m.toLowerCase() === s.toLowerCase() || s.toLowerCase().includes(m.toLowerCase())) ? 'background:rgba(5,150,105,.1);color:#237a46;border-color:rgba(5,150,105,.3)' : 'background:var(--s3);color:var(--t2);border-color:var(--b)'}">${s}</span>`).join('')}</td>
        <td style="font-size:12px">${c.experience || '—'}</td><td style="font-size:12px">${c.req_title || '—'}<div style="font-size:10px;color:var(--t3)">${c.vendor_name || 'Direct'}</div></td>
        <td>${stageBadge(c.stage)}</td><td style="font-size:11px;color:var(--t3)">${relTime(c.updated_at)}</td>
        <td onclick="event.stopPropagation()">${can('candidates.write') && c.stage !== 'hired' ? `<button class="btn btn-ghost btn-xs" onclick="openReengage(${c.id},'${jsq(unesc(c.name))}')">Re-engage</button>` : ''}</td></tr>`).join('')}
    </tbody></table>` : emptyBox('No candidates match these filters.')}</div></div>`;
  ['tp-q', 'tp-skills', 'tp-loc', 'tp-exp'].forEach(i => document.getElementById(i).addEventListener('keydown', e => { if (e.key === 'Enter') searchTalent(); }));
}
function searchTalent() {
  _talentF = { q: val('tp-q'), skills: val('tp-skills'), location: val('tp-loc'), min_exp: val('tp-exp'), stage: val('tp-stage'), requirement: val('tp-req') };
  renderTalent();
}
function openReengage(cid, name) {
  const reqs = window._talentReqs || [];
  openModal(`<div class="modal-box modal-in" style="max-width:460px">${mhead('Re-engage candidate', esc(name))}
    <div class="modal-body"><div class="form-group"><label class="form-label">Requirement</label><select id="re-req" class="form-input">${reqs.map(r => opt(r.id, `${r.title} · ${r.client}`, _talentF.requirement)).join('')}</select></div>
      <div class="form-group"><label class="form-label">Note</label><textarea id="re-note" class="form-input" placeholder="Why this candidate fits"></textarea></div>
      <div style="font-size:11px;color:var(--t3)">The candidate moves to Sourced on the new requirement and is re-scored against it. Their history is kept.</div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="doReengage(${cid})">Re-engage</button></div></div>`);
}
async function doReengage(cid) {
  await POST(`/api/talent/${cid}/reengage`, { requirement_id: parseInt(val('re-req')), note: val('re-note') });
  closeModal(); toast('Candidate re-engaged and added to the pipeline', 'var(--violet)'); refreshCurrentPage();
}

// ════════════════════════════════════════
// RECRUITMENT REPORTS
// ════════════════════════════════════════
let _repFrom = '', _repTo = '';
registerPage('reports', 'Recruitment Reports', renderReports);
async function renderReports() {
  const d = await GET(`/api/reports/recruitment?from=${_repFrom}&to=${_repTo}`);
  _repFrom = d.from; _repTo = d.to;
  window._repData = d;
  const area = document.getElementById('page-area');
  const o = d.overall;
  const funnelRows = (rows, key) => rows.map(r => `<tr><td><b>${r[key]}</b></td><td>${r.candidates}</td><td>${r.shortlisted}</td><td>${r.interviewed}</td><td>${r.offered}</td><td><b>${r.hired}</b></td>
    <td>${r.rejected}</td><td style="min-width:120px"><div style="display:flex;align-items:center;gap:6px"><div class="v16-bar" style="flex:1"><div style="width:${Math.min(100, r.conversion_pct)}%"></div></div>${r.conversion_pct}%</div></td></tr>`).join('');
  const maxDays = Math.max(1, ...Object.values(d.stage_days).filter(v => v !== null));
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Recruitment Reports', 'Funnel, source and vendor effectiveness, time to hire and stage durations',
      `<input id="rp-from" type="date" class="form-input" style="height:34px;width:150px" value="${d.from}"/><input id="rp-to" type="date" class="form-input" style="height:34px;width:150px" value="${d.to}"/>
       <button class="btn btn-ghost" onclick="_repFrom=val('rp-from');_repTo=val('rp-to');renderReports()">Apply</button><button class="btn btn-ghost" onclick="exportReportCsv()">⬇ CSV</button>`)}
    <div class="v15-tiles">
      ${statTile('Candidates', o.candidates, 'Added in the period', 'var(--acid)')}
      ${statTile('Interviewed', o.interviewed, o.interview_rate_pct + '% of candidates', 'var(--amber)')}
      ${statTile('Hired', o.hired, o.conversion_pct + '% conversion', '#237a46')}
      ${statTile('Time to hire', d.time_to_hire.average_days === null ? '—' : d.time_to_hire.average_days + ' d', d.time_to_hire.median_days === null ? 'No hires yet' : 'Median ' + d.time_to_hire.median_days + ' days', 'var(--violet)')}
      ${statTile('Offer acceptance', d.offers.acceptance_rate_pct === null ? '—' : d.offers.acceptance_rate_pct + '%', `${d.offers.by_status.accepted || 0} accepted, ${d.offers.by_status.declined || 0} declined`, 'var(--cyan)')}
    </div>
    <div class="card" style="margin-bottom:16px"><div class="card-head"><div class="card-title">Source effectiveness</div></div>
      <table class="tbl"><thead><tr><th>Source</th><th>Candidates</th><th>Shortlisted</th><th>Interviewed</th><th>Offered</th><th>Hired</th><th>Rejected</th><th>Conversion</th></tr></thead><tbody>${funnelRows(d.sources, 'label') || '<tr><td colspan="8">No data</td></tr>'}</tbody></table></div>
    <div class="card" style="margin-bottom:16px"><div class="card-head"><div class="card-title">Vendor funnel</div></div>
      <table class="tbl"><thead><tr><th>Vendor</th><th>Candidates</th><th>Shortlisted</th><th>Interviewed</th><th>Offered</th><th>Hired</th><th>Rejected</th><th>Conversion</th></tr></thead><tbody>${funnelRows(d.vendors, 'vendor') || '<tr><td colspan="8">No data</td></tr>'}</tbody></table></div>
    <div class="v15-grid2" style="margin-bottom:16px">
      <div class="card"><div class="card-head"><div class="card-title">Average days in each stage</div></div><div class="card-body" style="display:grid;gap:10px">
        ${Object.entries(d.stage_days).map(([s, v]) => `<div style="display:grid;grid-template-columns:100px 1fr 60px;gap:10px;align-items:center;font-size:12px">
          <span style="color:${V15.stageColor[s]};font-weight:700">${V15.stageLabel[s]}</span><div class="v16-bar"><div style="width:${v === null ? 0 : v / maxDays * 100}%;background:${V15.stageColor[s]}"></div></div><span>${v === null ? '—' : v + ' d'}</span></div>`).join('')}</div></div>
      <div class="card"><div class="card-head"><div class="card-title">Recent rejection reasons</div></div><div class="card-body" style="display:grid;gap:8px;max-height:260px;overflow-y:auto">
        ${d.rejection_reasons.map(r => `<div style="font-size:12px"><b>${r.name}</b>: ${r.note}<div style="font-size:10px;color:var(--t3)">${fmt(r.created_at)}</div></div>`).join('') || emptyBox('No reasons recorded yet.')}</div></div>
    </div>
    <div class="card"><div class="card-head"><div class="card-title">Open requirements ageing</div></div>
      <table class="tbl"><thead><tr><th>Requirement</th><th>Status</th><th>Days open</th><th>Headcount</th><th>Candidates</th><th>Hired</th></tr></thead><tbody>
      ${d.requirements.map(r => `<tr onclick="goTo('requirements',()=>openReqDetail(${r.id}))"><td><b>${r.title}</b><div style="font-size:11px;color:var(--t3)">${r.client}</div></td><td>${badge(r.status)}</td>
        <td style="font-weight:700;color:${r.days_open > 45 ? 'var(--rose)' : r.days_open > 21 ? 'var(--amber)' : 'var(--t)'}">${r.days_open ?? '—'}</td><td>${r.headcount}</td><td>${r.candidates}</td><td>${r.hired} / ${r.headcount}</td></tr>`).join('')}</tbody></table></div>
  </div>`;
}
function exportReportCsv() {
  const d = window._repData; if (!d) return;
  const head = ['Group', 'Name', 'Candidates', 'Shortlisted', 'Interviewed', 'Offered', 'Hired', 'Rejected', 'Conversion %'];
  const rows = [head, ...d.sources.map(r => ['Source', unesc(r.label), r.candidates, r.shortlisted, r.interviewed, r.offered, r.hired, r.rejected, r.conversion_pct]),
    ...d.vendors.map(r => ['Vendor', unesc(r.vendor), r.candidates, r.shortlisted, r.interviewed, r.offered, r.hired, r.rejected, r.conversion_pct])];
  v16Download(`recruitment-report-${d.from}-to-${d.to}.csv`, '﻿' + v16Csv(rows), 'text/csv');
}

// ════════════════════════════════════════
// EMPLOYEE DETAIL: documents tab, portal invite, offboarding
// ════════════════════════════════════════
const _v15OpenEmployee = window.openEmployee;
window.openEmployee = async function (id, tab) {
  if (tab) _empTab = tab;
  if (_empTab === 'documents') return openEmployeeDocs(id);
  await _v15OpenEmployee(id, tab);
  decorateEmployeeModal(id);
};
async function decorateEmployeeModal(id) {
  const tabs = document.querySelector('#modal-root .v15-tabs');
  if (!tabs || tabs.querySelector('[data-docs]')) return;
  tabs.insertAdjacentHTML('beforeend', `<div class="v15-tab${_empTab === 'documents' ? ' on' : ''}" data-docs onclick="openEmployee(${id},'documents')">Documents</div>`);
  const foot = document.querySelector('#modal-root .modal-foot');
  if (!foot) return;
  const [e, users] = await Promise.all([GET(`/api/employees/${id}`), can('hr.write') ? apiFetch('GET', '/api/offboarding', null, false).catch(() => []) : Promise.resolve([])]);
  const ob = users.find(o => o.employee_id === id && o.status === 'in_progress');
  const list = await apiFetch('GET', '/api/employees', null, false).catch(() => []);
  const row = list.find(x => x.id === id) || {};
  if (can('audit.read')) foot.insertAdjacentHTML('afterbegin', `<button class="btn btn-ghost btn-sm" onclick="openHistory('employees',${id},'${jsq(unesc(e.name))}')">History</button>`);
  if (can('hr.write') && e.status !== 'exited') {
    if (!row.user_id) foot.insertAdjacentHTML('afterbegin', `<button class="btn btn-ghost btn-sm" onclick="inviteEmployee(${id},'${jsq(unesc(e.email || ''))}')">Invite to portal</button>`);
    foot.insertAdjacentHTML('afterbegin', ob ? `<button class="btn btn-ghost btn-sm" onclick="openOffboarding(${ob.id})">Offboarding ›</button>`
      : `<button class="btn btn-ghost btn-sm" onclick="startOffboarding(${id},'${jsq(unesc(e.name))}','${e.employment_type}')">Start offboarding</button>`);
  }
  if (_empTab === 'leave') {
    const tiles = document.querySelectorAll('#modal-root .modal-body .v15-tiles .kpi-sub');
    Object.values(e.leave_balance).forEach((b, i) => { if (tiles[i]) tiles[i].textContent = balanceSub(b); });
    const adj = await apiFetch('GET', `/api/employees/${id}/leave-adjustments`, null, false).catch(() => []);
    const body = document.querySelector('#modal-root .modal-body');
    if (body && !document.getElementById('adj-box')) {
      body.insertAdjacentHTML('beforeend', `<div id="adj-box"><div class="section-label">Balance adjustments</div>
        ${adj.length ? `<table class="mini-tbl"><thead><tr><th>Year</th><th>Type</th><th>Days</th><th>Reason</th><th>By</th><th></th></tr></thead><tbody>
          ${adj.map(a => `<tr><td>${a.year}</td><td>${(e.leave_balance[a.leave_type] || {}).label || a.leave_type}</td><td style="font-weight:700;color:${a.days < 0 ? 'var(--rose)' : '#237a46'}">${a.days > 0 ? '+' : ''}${fmtNum(a.days)}</td>
            <td>${a.reason}</td><td>${a.created_by_name || ''}<div style="font-size:10px;color:var(--t3)">${fmt(a.created_at)}</div></td>
            <td>${can('hr.write') ? `<button class="btn btn-ghost btn-xs" onclick="deleteLeaveAdj(${a.id},${id})">✕</button>` : ''}</td></tr>`).join('')}</tbody></table>`
          : '<div style="font-size:12px;color:var(--t3)">No adjustments. Use one to enter an opening balance from a previous system, or a correction.</div>'}
        ${can('hr.write') ? `<div style="display:grid;grid-template-columns:1fr 90px 90px 2fr auto;gap:8px;align-items:end;margin-top:8px">
          <div class="form-group"><label class="form-label">Type</label><select id="la-type" class="form-input"><option value="earned">Earned</option><option value="casual">Casual</option><option value="sick">Sick</option></select></div>
          <div class="form-group"><label class="form-label">Year</label><input id="la-year" type="number" class="form-input" value="${new Date().getFullYear()}"/></div>
          <div class="form-group"><label class="form-label">Days (+/-)</label><input id="la-days" type="number" step="0.5" class="form-input"/></div>
          <div class="form-group"><label class="form-label">Reason</label><input id="la-reason" class="form-input" placeholder="Opening balance from previous system"/></div>
          <button class="btn btn-ghost btn-sm" onclick="addLeaveAdj(${id})">Add</button></div>` : ''}</div>`);
    }
  }
  if (_empTab === 'onboarding') {
    document.querySelectorAll('#modal-root .task-row').forEach((r, i) => {
      const t = e.onboarding[i];
      if (t && t.owner === 'employee') r.querySelector('.task-title')?.insertAdjacentHTML('beforeend', ` <span class="pc-chip" style="font-weight:600">Employee task${t.doc_required ? ' · document' : ''}</span>`);
    });
  }
}
async function addLeaveAdj(id) {
  await POST(`/api/employees/${id}/leave-adjustments`, { leave_type: val('la-type'), year: parseInt(val('la-year')), days: parseFloat(val('la-days')), reason: val('la-reason') });
  toast('Leave balance adjusted'); openEmployee(id, 'leave');
}
async function deleteLeaveAdj(aid, id) { if (!confirm('Remove this adjustment?')) return; await DELETE(`/api/leave-adjustments/${aid}`); openEmployee(id, 'leave'); }
async function openEmployeeDocs(id) {
  _empTab = 'documents';
  const [e, docs] = await Promise.all([GET(`/api/employees/${id}`), GET(`/api/employees/${id}/documents`)]);
  const tabs = [['profile', 'Profile'], ['onboarding', `Onboarding (${e.onboarding.filter(t => t.done).length}/${e.onboarding.length})`], ['leave', 'Leave'], ['placements', `Placements (${e.placements.length})`], ['documents', `Documents (${docs.length})`]];
  openModal(`<div class="modal-box modal-in" style="max-width:720px">
    <div class="modal-head"><div style="display:flex;gap:12px;align-items:center">${ava(unesc(e.name) || '?', 44)}<div>
      <h3 style="font-family:'Poppins',sans-serif;font-size:17px;font-weight:600">${e.name}</h3>
      <p style="font-size:12px;color:var(--t3);margin-top:2px">${e.designation || '—'} · ${e.employment_type} · ${e.employee_code || ''}</p><div style="margin-top:5px">${badge(e.status)}</div></div></div>${closeBtn()}</div>
    <div class="v15-tabs">${tabs.map(([k, l]) => `<div class="v15-tab${k === 'documents' ? ' on' : ''}" ${k === 'documents' ? 'data-docs' : ''} onclick="openEmployee(${id},'${k}')">${l}</div>`).join('')}</div>
    <div class="modal-body">${docTable(docs, true)}
      ${can('hr.write') ? `<div class="card" style="box-shadow:none"><div class="card-body" style="display:grid;grid-template-columns:1.3fr 1fr 1.4fr auto;gap:8px;align-items:end">
        <div class="form-group"><label class="form-label">Document type</label><select id="ed-type" class="form-input">${DOC_TYPES_UI.map(t => opt(t, t)).join('')}</select></div>
        <div class="form-group"><label class="form-label">Expiry (optional)</label><input id="ed-exp" type="date" class="form-input"/></div>
        <div class="form-group"><label class="form-label">File (PDF, JPG, PNG, Word; 10 MB)</label><input id="ed-file" type="file" class="form-input" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx"/></div>
        <button class="btn btn-primary" onclick="hrUploadDoc(${id})">Upload</button></div></div>` : ''}</div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Close</button></div></div>`);
}
const DOC_TYPES_UI = ['Signed offer letter', 'ID and address proof', 'Educational certificates', 'Bank details (cancelled cheque or statement)', 'PAN card', 'Passport',
  'Visa or work permit', 'Experience or relieving letter', 'Contract or NDA', 'Other'];
function docTable(docs, hrView) {
  if (!docs.length) return emptyBox('No documents uploaded yet.');
  return `<table class="mini-tbl"><thead><tr><th>Document</th><th>File</th><th>Uploaded</th><th>Expiry</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead><tbody>
    ${docs.map(d => {
      const exp = d.expiry_date ? (d.expiry_date < todayISO() ? `<b style="color:var(--rose)">${fmt(d.expiry_date)} (expired)</b>` : fmt(d.expiry_date)) : '—';
      return `<tr><td><b>${d.doc_type}</b></td><td>${d.filename}<div style="font-size:10px;color:var(--t3)">${Math.ceil((d.size || 0) / 1024)} KB</div></td>
        <td>${d.uploaded_by_name || ''}<div style="font-size:10px;color:var(--t3)">${fmt(d.created_at)}</div></td><td>${exp}</td>
        <td>${badge(d.status)}${d.review_note ? `<div style="font-size:10px;color:var(--rose)">${d.review_note}</div>` : ''}</td>
        <td style="text-align:right;white-space:nowrap"><button class="btn btn-ghost btn-xs" onclick="v16DownloadFile('/api/documents/${d.id}/file','${jsq(unesc(d.filename))}')">Download</button>
          ${hrView && can('hr.write') && d.status !== 'verified' ? `<button class="btn btn-primary btn-xs" onclick="reviewDoc(${d.id},${d.employee_id},'verified')">Verify</button>` : ''}
          ${hrView && can('hr.write') && d.status !== 'rejected' ? `<button class="btn btn-danger btn-xs" onclick="reviewDoc(${d.id},${d.employee_id},'rejected')">Reject</button>` : ''}
          ${hrView && can('hr.write') ? `<button class="btn btn-ghost btn-xs" onclick="deleteDoc(${d.id},${d.employee_id})">✕</button>` : ''}</td></tr>`;
    }).join('')}</tbody></table>`;
}
async function hrUploadDoc(eid) {
  const f = document.getElementById('ed-file').files[0];
  if (!f) return toast('Choose a file first', 'var(--rose)');
  if (f.size > 10 * 1024 * 1024) return toast('The file is larger than 10 MB', 'var(--rose)');
  await POST(`/api/employees/${eid}/documents`, { doc_type: val('ed-type'), expiry_date: val('ed-exp'), filename: f.name, content: await readFileBase64(f) });
  toast('Document uploaded and verified'); openEmployeeDocs(eid);
}
async function reviewDoc(id, eid, status) {
  const run = async note => { await PATCH(`/api/documents/${id}`, { status, review_note: note }); closeModal(); toast(status === 'verified' ? 'Document verified' : 'Document rejected; the employee was notified'); openEmployeeDocs(eid); };
  if (status === 'rejected') return askNote({ title: 'Reject document', label: 'What needs fixing? (shown to the employee)', required: true, confirm: 'Reject', danger: true }, run);
  try { await run(''); } catch {}
}
async function deleteDoc(id, eid) {
  if (!confirm('Delete this document? This cannot be undone.')) return;
  await DELETE(`/api/documents/${id}`); toast('Document deleted', 'var(--rose)'); openEmployeeDocs(eid);
}
function inviteEmployee(id, email) {
  openModal(`<div class="modal-box modal-in" style="max-width:460px">${mhead('Invite to the employee portal', 'The employee signs in to complete onboarding tasks, upload documents, apply for leave and submit timesheets.')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Login email</label><input id="iv-email" type="email" class="form-input" value="${esc(email)}"/></div>
    <div id="iv-res"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="openEmployee(${id})">Cancel</button><button class="btn btn-primary" id="iv-btn" onclick="doInvite(${id})">Create login and send invite</button></div></div>`);
}
async function doInvite(id) {
  document.getElementById('iv-btn').disabled = true;
  try {
    const r = await POST(`/api/employees/${id}/invite`, { email: val('iv-email') });
    document.getElementById('iv-res').innerHTML = `<div class="ok-box">Login created for <b>${r.email}</b>. The invitation email is in the outbox.<br>Temporary password (shown once): <b style="font-family:monospace;font-size:14px">${r.temp_password}</b><br>The employee must change it at first sign-in.</div>`;
    document.getElementById('iv-btn').outerHTML = `<button class="btn btn-primary" onclick="openEmployee(${id})">Done</button>`;
  } catch { const b = document.getElementById('iv-btn'); if (b) b.disabled = false; }
}
function startOffboarding(id, name, type) {
  openModal(`<div class="modal-box modal-in" style="max-width:480px">${mhead('Start offboarding', esc(name))}
    <div class="modal-body"><div class="g2"><div class="form-group"><label class="form-label">Reason</label><select id="ob-reason" class="form-input">
        ${[['resignation', 'Resignation'], ['contract_end', 'Contract end'], ['termination', 'Termination'], ['retirement', 'Retirement'], ['other', 'Other']].map(([k, l]) => opt(k, l, type === 'Consultant' ? 'contract_end' : 'resignation')).join('')}</select></div>
      <div class="form-group"><label class="form-label">Resignation / notice date</label><input id="ob-rd" type="date" class="form-input" value="${todayISO()}"/></div></div>
      <div class="form-group"><label class="form-label">Last working day *</label><input id="ob-lwd" type="date" class="form-input"/></div>
      <div class="form-group"><label class="form-label">Notes</label><textarea id="ob-notes" class="form-input"></textarea></div>
      <div style="font-size:11px;color:var(--t3)">An exit checklist is created${type === 'Consultant' ? ' (including client offboarding and the final timesheet)' : ''}. When every task is done, the employee becomes Exited, active placements end and the portal login is switched off.</div>
      <div id="ob-err" class="form-err"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="openEmployee(${id})">Cancel</button><button class="btn btn-primary" onclick="doStartOffboarding(${id})">Start offboarding</button></div></div>`);
}
async function doStartOffboarding(id) {
  const lwd = val('ob-lwd'); const err = document.getElementById('ob-err');
  if (!lwd) { err.textContent = 'Choose the last working day.'; err.style.display = 'block'; return; }
  const r = await POST(`/api/employees/${id}/offboarding`, { reason: val('ob-reason'), resignation_date: val('ob-rd'), last_working_day: lwd, notes: val('ob-notes') });
  toast('Offboarding started', 'var(--violet)'); refreshCurrentPage(); openOffboarding(r.id);
}

// ════════════════════════════════════════
// OFFBOARDING
// ════════════════════════════════════════
registerPage('offboarding', 'Offboarding', renderOffboarding);
async function renderOffboarding() {
  const list = await GET('/api/offboarding');
  const area = document.getElementById('page-area');
  const active = list.filter(o => o.status === 'in_progress');
  const recent = list.filter(o => o.status !== 'in_progress');
  const reason = { resignation: 'Resignation', contract_end: 'Contract end', termination: 'Termination', retirement: 'Retirement', other: 'Other' };
  const card = o => {
    const pct = o.tasks_total ? Math.round(o.tasks_done / o.tasks_total * 100) : 0;
    const days = Math.round((parseDate(o.last_working_day) - parseDate(todayISO())) / 864e5);
    return `<div class="card" style="cursor:pointer" onclick="openOffboarding(${o.id})"><div class="card-body">
      <div style="display:flex;gap:10px;align-items:center;margin-bottom:10px">${ava(unesc(o.employee_name) || '?', 36)}<div style="flex:1;min-width:0">
        <div style="font-weight:700;font-size:14px">${o.employee_name}</div><div style="font-size:11px;color:var(--t3)">${o.designation || ''} · ${reason[o.reason] || o.reason}</div></div>${badge(o.status)}</div>
      ${progBar(pct, pct === 100 ? '#237a46' : 'var(--violet)')}
      <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--t3);margin-top:8px"><span>${o.tasks_done} of ${o.tasks_total} tasks</span>
        <span>Last day ${fmt(o.last_working_day)}${o.status === 'in_progress' ? ` (${days >= 0 ? 'in ' + days + ' d' : -days + ' d ago'})` : ''}</span></div>
      ${o.overdue ? `<div style="font-size:11px;color:var(--rose);font-weight:600;margin-top:6px">⚠ ${plural(o.overdue, 'task')} overdue</div>` : ''}</div></div>`;
  };
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Offboarding', 'Exit checklists: handover, asset return, access removal, settlement and letters. Start offboarding from an employee record.')}
    ${active.length ? `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px;margin-bottom:20px">${active.map(card).join('')}</div>` : emptyBox('Nobody is offboarding right now.')}
    ${recent.length ? `<div class="section-label" style="margin:18px 0 10px">Recently closed</div><div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px">${recent.map(card).join('')}</div>` : ''}</div>`;
}
async function openOffboarding(id) {
  const o = await GET(`/api/offboarding/${id}`);
  const ro = !can('hr.write') || o.status !== 'in_progress';
  openModal(`<div class="modal-box modal-in" style="max-width:680px">${mhead('Offboarding: ' + o.employee_name, `${o.designation || ''} · last working day ${fmt(o.last_working_day)}`)}
    <div class="modal-body"><div>${badge(o.status)} <span style="font-size:12px;color:var(--t3)">Started by ${o.initiated_by_name || '—'} on ${fmt(o.created_at)}</span></div>
      ${progBar(o.tasks.length ? Math.round(o.tasks.filter(t => t.done).length / o.tasks.length * 100) : 0, 'var(--violet)')}
      <div style="display:grid;gap:6px">${o.tasks.map(t => {
        const overdue = !t.done && t.due_date && t.due_date < todayISO();
        return `<div class="task-row${t.done ? ' done' : ''}"><input type="checkbox" ${t.done ? 'checked' : ''} ${ro ? 'disabled' : ''} style="width:16px;height:16px;accent-color:var(--violet)" onchange="toggleObTask(${t.id},this.checked,${id})"/>
          <div style="flex:1"><div class="task-title" style="font-size:12px;font-weight:600">${t.title} ${t.owner === 'employee' ? '<span class="pc-chip">Employee task</span>' : ''}</div>
          <div style="font-size:10px;color:${overdue ? 'var(--rose)' : 'var(--t3)'}">${t.category || ''}${t.due_date ? ' · due ' + fmt(t.due_date) : ''}${overdue ? ' · overdue' : ''}${t.done ? ' · done by ' + (t.done_by || '') : ''}</div></div>
          ${ro ? '' : `<button class="btn btn-ghost btn-xs" onclick="deleteObTask(${t.id},${id})">✕</button>`}</div>`;
      }).join('')}</div>
      ${ro ? '' : `<div style="display:flex;gap:8px"><input id="obt-new" class="form-input" placeholder="Add a task"/><select id="obt-owner" class="form-input" style="width:150px"><option value="hr">HR task</option><option value="employee">Employee task</option></select>
        <button class="btn btn-ghost btn-sm" onclick="addObTask(${id})">Add</button></div>`}
      <div class="g2"><div class="form-group"><label class="form-label">Last working day</label><input id="obd-lwd" type="date" class="form-input" value="${o.last_working_day || ''}" ${ro ? 'disabled' : ''}/></div>
        <div class="form-group"><label class="form-label">Eligible for rehire</label><select id="obd-rehire" class="form-input" ${ro ? 'disabled' : ''}>${[['', 'Not decided'], ['1', 'Yes'], ['0', 'No']].map(([k, l]) => opt(k, l, o.rehire_eligible === null || o.rehire_eligible === undefined ? '' : String(o.rehire_eligible))).join('')}</select></div></div>
      <div class="form-group"><label class="form-label">Exit interview notes</label><textarea id="obd-exit" class="form-input" ${ro ? 'disabled' : ''} placeholder="Reasons for leaving, feedback, suggestions">${o.exit_interview || ''}</textarea></div>
      ${o.notes ? `<div style="font-size:12px;color:var(--t2)"><b>Notes:</b> ${o.notes}</div>` : ''}</div>
    <div class="modal-foot">${ro ? '' : `<button class="btn btn-danger btn-sm" style="margin-right:auto" onclick="obAction(${id},'cancel')">Cancel offboarding</button>
      <button class="btn btn-ghost" onclick="saveObDetails(${id})">Save details</button><button class="btn btn-primary" onclick="obAction(${id},'complete')">Complete exit</button>`}
      <button class="btn btn-ghost" onclick="closeModal()">Close</button></div></div>`);
}
async function toggleObTask(tid, done, oid) {
  const r = await PATCH(`/api/offboarding-tasks/${tid}`, { done });
  if (r.offboarding_completed) toast('All tasks done: employee exited, login switched off', '#237a46');
  openOffboarding(oid); if (currentPage === 'offboarding') refreshCurrentPage();
}
async function deleteObTask(tid, oid) { await DELETE(`/api/offboarding-tasks/${tid}`); openOffboarding(oid); }
async function addObTask(oid) { const t = val('obt-new'); if (!t) return; await POST(`/api/offboarding/${oid}/tasks`, { title: t, owner: val('obt-owner') }); openOffboarding(oid); }
async function saveObDetails(oid) {
  const rh = val('obd-rehire');
  await PATCH(`/api/offboarding/${oid}`, { last_working_day: val('obd-lwd'), exit_interview: document.getElementById('obd-exit').value, rehire_eligible: rh === '' ? null : rh === '1' });
  toast('Saved'); openOffboarding(oid);
}
async function obAction(oid, act) {
  if (act === 'cancel') return askNote({ title: 'Cancel offboarding', sub: 'Use this if the resignation is withdrawn. The employee becomes Active again.', confirm: 'Cancel offboarding', danger: true }, async () => {
    await POST(`/api/offboarding/${oid}/cancel`, {}); closeModal(); toast('Offboarding cancelled'); refreshCurrentPage();
  });
  try {
    await apiFetch('POST', `/api/offboarding/${oid}/complete`, {}, false);
  } catch (e) {
    if (!confirm(e.message + '\n\nClose the offboarding now anyway?')) return;
    await POST(`/api/offboarding/${oid}/complete`, { force: true });
  }
  toast('Exit completed: employee marked Exited', '#237a46'); closeModal(); refreshCurrentPage();
}

// ════════════════════════════════════════
// HOLIDAYS
// ════════════════════════════════════════
let _holYear = new Date().getFullYear();
registerPage('holidays', 'Holidays', renderHolidays);
async function renderHolidays() {
  const list = await GET(`/api/holidays?year=${_holYear}`);
  const area = document.getElementById('page-area');
  const w = can('hr.write');
  area.innerHTML = `<div style="max-width:900px" class="fade-up">
    ${pageHead('Holiday Calendar', 'Company holidays are excluded from leave days and highlighted on timesheets and interview scheduling.',
      `<button class="btn btn-ghost btn-sm" onclick="_holYear--;renderHolidays()">‹ ${_holYear - 1}</button><button class="btn btn-ghost btn-sm" onclick="_holYear++;renderHolidays()">${_holYear + 1} ›</button>
       ${w ? `<button class="btn btn-primary" onclick="openHolidayForm()">+ Add Holiday</button>` : ''}`)}
    <div class="card"><div class="card-head"><div class="card-title">${_holYear}: ${plural(list.length, 'holiday')}</div></div>
    ${list.length ? `<table class="tbl"><thead><tr><th>Date</th><th>Day</th><th>Holiday</th><th>Type</th>${w ? '<th></th>' : ''}</tr></thead><tbody>
      ${list.map(h => { const d = parseDate(h.holiday_date); const past = h.holiday_date < todayISO();
        return `<tr style="cursor:default;${past ? 'opacity:.55' : ''}"><td style="font-weight:700">${fmt(h.holiday_date)}</td><td>${d.toLocaleDateString('en-US', { weekday: 'long' })}</td><td>${h.name}</td>
        <td>${h.optional ? '<span class="pc-chip">Optional (counted as working day)</span>' : '<span class="pc-chip">Company holiday</span>'}</td>
        ${w ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="openHolidayForm(${h.id},'${h.holiday_date}','${jsq(unesc(h.name))}',${h.optional})">Edit</button><button class="btn btn-ghost btn-xs" onclick="deleteHoliday(${h.id})">✕</button></td>` : ''}</tr>`; }).join('')}
    </tbody></table>` : emptyBox('No holidays for this year yet.' + (w ? ' Add your national, regional and festival holidays.' : ''))}</div></div>`;
}
function openHolidayForm(id = null, d = '', name = '', optional = 0) {
  openModal(`<div class="modal-box modal-in" style="max-width:420px">${mhead(id ? 'Edit Holiday' : 'Add Holiday')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Date</label><input id="hd-date" type="date" class="form-input" value="${d}"/></div>
    <div class="form-group"><label class="form-label">Name</label><input id="hd-name" class="form-input" value="${esc(name)}" placeholder="Diwali"/></div>
    <label style="display:flex;gap:8px;align-items:center;font-size:12px;color:var(--t2)"><input type="checkbox" id="hd-opt" ${optional ? 'checked' : ''} style="accent-color:var(--acid)"/> Optional holiday (employees take it as leave)</label></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveHoliday(${id || 'null'})">Save</button></div></div>`);
}
async function saveHoliday(id) {
  const body = { holiday_date: val('hd-date'), name: val('hd-name'), optional: checked('hd-opt') };
  if (id) await PATCH(`/api/holidays/${id}`, body); else await POST('/api/holidays', body);
  closeModal(); toast('Holiday saved'); _holYear = parseInt(body.holiday_date.slice(0, 4)) || _holYear; refreshCurrentPage();
}
async function deleteHoliday(id) { if (!confirm('Delete this holiday?')) return; await DELETE(`/api/holidays/${id}`); toast('Holiday deleted'); refreshCurrentPage(); }

// Leave balance: show carry forward and pro-rata details
function balanceSub(b) {
  if (b.allocated === null) return `${fmtNum(b.used)} used · no limit`;
  const bits = [`${fmtNum(b.used)} used`];
  if (b.pending) bits.push(`${fmtNum(b.pending)} pending`);
  bits.push(`of ${fmtNum(b.allocated)}`);
  if (b.carried_forward) bits.push(`incl. ${fmtNum(b.carried_forward)} carried forward`);
  if (b.adjustment) bits.push(`${b.adjustment > 0 ? '+' : ''}${fmtNum(b.adjustment)} adjusted`);
  if (b.prorated) bits.push('pro-rata');
  return bits.join(' · ');
}
const _v15RenderLeave = EXTRA_PAGES.leave.render;
registerPage('leave', PAGE_LABELS.leave, async function () {
  await _v15RenderLeave();
  const d = await apiFetch('GET', '/api/leaves', null, false).catch(() => null);
  if (d && d.my_balance) {
    const tiles = document.querySelectorAll('#page-area .v15-tiles')[0]?.querySelectorAll('.kpi-sub') || [];
    Object.values(d.my_balance).forEach((b, i) => { if (tiles[i]) tiles[i].textContent = balanceSub(b); });
  }
  const head = document.querySelector('#page-area h1')?.parentElement?.parentElement?.lastElementChild;
  if (head && !document.getElementById('hol-link')) head.insertAdjacentHTML('afterbegin', `<button id="hol-link" class="btn btn-ghost" onclick="goTo('holidays')">📅 Holidays</button>`);
});

// Timesheets (HR view): holidays and invoiced weeks
const _v15RenderTs = EXTRA_PAGES.timesheets.render;
registerPage('timesheets', 'Timesheets', async function () {
  await _v15RenderTs();
  const d = _tsData; if (!d) return;
  const hol = await apiFetch('GET', `/api/holidays?year=${d.week_start.slice(0, 4)}`, null, false).catch(() => []);
  const hmap = {}; hol.forEach(h => { if (!h.optional) hmap[h.holiday_date] = h.name; });
  document.querySelectorAll('#page-area thead th').forEach((th, i) => {
    const day = d.days[i - 1];
    if (day && hmap[day]) { th.style.color = 'var(--rose)'; th.title = hmap[day]; th.insertAdjacentHTML('beforeend', `<div style="font-size:8px">${hmap[day]}</div>`); }
  });
  document.querySelectorAll('#page-area tbody tr').forEach((tr, idx) => {
    const t = d.rows[idx]?.timesheet;
    if (t && t.invoice_id) {
      tr.lastElementChild.innerHTML = `<span class="pc-chip">Invoiced</span>`;
    }
  });
});

// ════════════════════════════════════════
// INVOICES
// ════════════════════════════════════════
let _invTab = 'invoices';
registerPage('invoices', 'Invoices', renderInvoices);
async function renderInvoices() {
  const [d, clients] = await Promise.all([GET('/api/invoices'), GET('/api/clients')]);
  const area = document.getElementById('page-area');
  const w = can('invoices.write');
  const out = Object.entries(d.summary.outstanding).map(([c, v]) => `${c} ${fmtNum(v)}`).join(' · ') || '0';
  const unbilled = clients.filter(c => c.unbilled_hours > 0);
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">
    ${pageHead('Client Invoicing', 'Invoices are built from approved timesheets. Each timesheet can be billed only once.',
      w ? `<button class="btn btn-primary" onclick="openNewInvoice()">+ New Invoice</button>` : '')}
    <div class="v15-tiles">
      ${statTile('Outstanding', out, 'Issued and unpaid', 'var(--acid)')}
      ${statTile('Overdue', d.summary.overdue, 'Past the due date', d.summary.overdue ? 'var(--rose)' : 'var(--t3)')}
      ${statTile('Drafts', d.summary.drafts, 'Not yet issued', 'var(--amber)')}
      ${statTile('Ready to bill', unbilled.length, unbilled.length ? unbilled.map(c => `${c.name} (${fmtNum(c.unbilled_hours)} h)`).join(', ') : 'No approved hours waiting', 'var(--violet)')}
    </div>
    ${v16Tabs('inv-tabs', [['invoices', 'Invoices'], ['clients', 'Clients and billing details']], _invTab, "(k=>{_invTab=k;renderInvoices()})")}
    ${_invTab === 'clients' ? `<div class="card"><table class="tbl"><thead><tr><th>Client</th><th>Billing address</th><th>Billing email</th><th>Tax ID</th><th>Terms</th><th>Unbilled hours</th>${w ? '<th></th>' : ''}</tr></thead><tbody>
      ${clients.map((c, i) => `<tr style="cursor:default"><td><b>${c.name}</b></td><td style="font-size:12px;white-space:pre-line">${c.billing_address || '—'}</td><td style="font-size:12px">${c.email || '—'}</td>
        <td style="font-size:12px">${c.tax_id || '—'}</td><td style="font-size:12px">${c.payment_terms_days ? c.payment_terms_days + ' days' : 'Default'}</td><td>${fmtNum(c.unbilled_hours)}</td>
        ${w ? `<td><button class="btn btn-ghost btn-xs" onclick="openClientForm(${i})">Edit</button></td>` : ''}</tr>`).join('') || '<tr><td colspan="7">No clients yet</td></tr>'}</tbody></table></div>`
    : `<div class="card">${d.invoices.length ? `<table class="tbl"><thead><tr><th>Number</th><th>Client</th><th>Period</th><th>Issued</th><th>Due</th><th style="text-align:right">Total</th><th>Status</th></tr></thead><tbody>
      ${d.invoices.map(i => `<tr onclick="openInvoice(${i.id})"><td style="font-weight:700">${i.number}</td><td>${i.client_name}</td><td style="font-size:12px">${fmt(i.period_start)} – ${fmt(i.period_end)}</td>
        <td style="font-size:12px">${i.issue_date ? fmt(i.issue_date) : '—'}</td><td style="font-size:12px;${i.overdue ? 'color:var(--rose);font-weight:700' : ''}">${i.due_date ? fmt(i.due_date) : '—'}${i.overdue ? ' (overdue)' : ''}</td>
        <td style="text-align:right;font-weight:700">${money(i.total, i.currency)}</td><td>${badge(i.status)}</td></tr>`).join('')}</tbody></table>` : emptyBox('No invoices yet. Approve timesheets, then create an invoice for a client and period.')}</div>`}
  </div>`;
  window._clientsCache = clients;
}
function openClientForm(i) {
  const c = window._clientsCache[i];
  openModal(`<div class="modal-box modal-in" style="max-width:480px">${mhead('Client billing details', c.name)}
    <div class="modal-body"><div class="form-group"><label class="form-label">Billing address</label><textarea id="cl-addr" class="form-input">${c.billing_address || ''}</textarea></div>
    <div class="g2"><div class="form-group"><label class="form-label">Billing email</label><input id="cl-email" class="form-input" value="${c.email || ''}"/></div>
      <div class="form-group"><label class="form-label">Tax ID (GSTIN / VAT)</label><input id="cl-tax" class="form-input" value="${c.tax_id || ''}"/></div></div>
    <div class="form-group" style="max-width:200px"><label class="form-label">Payment terms (days)</label><input id="cl-terms" type="number" min="0" class="form-input" value="${c.payment_terms_days ?? ''}" placeholder="Default"/></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveClient(${i})">Save</button></div></div>`);
}
async function saveClient(i) {
  const c = window._clientsCache[i];
  await POST('/api/clients', { name: unesc(c.name), billing_address: document.getElementById('cl-addr').value, email: val('cl-email'), tax_id: val('cl-tax'), payment_terms_days: val('cl-terms') });
  closeModal(); toast('Client saved'); refreshCurrentPage();
}
async function openNewInvoice() {
  const clients = window._clientsCache || await GET('/api/clients');
  const now = new Date(); const first = new Date(now.getFullYear(), now.getMonth() - 1, 1); const last = new Date(now.getFullYear(), now.getMonth(), 0);
  openModal(`<div class="modal-box modal-in" style="max-width:760px">${mhead('New Invoice', 'Approved timesheets with a week starting in the period are included')}
    <div class="modal-body">
      <div style="display:grid;grid-template-columns:1.5fr 1fr 1fr auto;gap:8px;align-items:end">
        <div class="form-group"><label class="form-label">Client</label><select id="ni-client" class="form-input">${clients.map(c => opt(unesc(c.name), `${c.name}${c.unbilled_hours ? ' (' + fmtNum(c.unbilled_hours) + ' h ready)' : ''}`, (clients.find(x => x.unbilled_hours > 0) || {}).name ? unesc(clients.find(x => x.unbilled_hours > 0).name) : '')).join('')}</select></div>
        <div class="form-group"><label class="form-label">Period from</label><input id="ni-from" type="date" class="form-input" value="${isoDate(first)}"/></div>
        <div class="form-group"><label class="form-label">to</label><input id="ni-to" type="date" class="form-input" value="${isoDate(now)}"/></div>
        <button class="btn btn-ghost" onclick="previewInvoice()">Preview</button></div>
      <div id="ni-preview"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ni-btn" disabled onclick="createInvoice()">Create draft invoice</button></div></div>`);
  previewInvoice();
}
async function previewInvoice() {
  const box = document.getElementById('ni-preview');
  box.innerHTML = loader();
  try {
    const p = await apiFetch('POST', '/api/invoices/preview', { client: val('ni-client'), period_start: val('ni-from'), period_end: val('ni-to') }, false);
    const cur = p.currencies[0] || '';
    box.innerHTML = `${p.pending_timesheets ? `<div class="warn-box">${plural(p.pending_timesheets, 'timesheet')} in this period ${p.pending_timesheets === 1 ? 'is' : 'are'} not approved yet and will not be billed.</div>` : ''}
      ${p.missing_rate.length ? `<div class="warn-box">No bill rate on the placement for: ${p.missing_rate.join(', ')}. Add it under Placements.</div>` : ''}
      ${p.currencies.length > 1 ? `<div class="err-box">The timesheets use different currencies (${p.currencies.join(', ')}). Create one invoice per currency.</div>` : ''}
      ${p.lines.length ? `<table class="mini-tbl"><thead><tr><th>Description</th><th style="text-align:right">Qty</th><th style="text-align:right">Rate</th><th style="text-align:right">Amount</th></tr></thead><tbody>
        ${p.lines.map(l => `<tr><td>${l.description}</td><td style="text-align:right">${fmtNum(l.quantity)} ${l.unit}</td><td style="text-align:right">${fmtNum(l.rate)}</td><td style="text-align:right">${fmtNum(l.amount)}</td></tr>`).join('')}
        <tr><td colspan="3" style="text-align:right">Subtotal</td><td style="text-align:right">${money(p.subtotal, cur)}</td></tr>
        <tr><td colspan="3" style="text-align:right">${p.tax_label} (${p.tax_pct}%)</td><td style="text-align:right">${money(p.tax_amount, cur)}</td></tr>
        <tr><td colspan="3" style="text-align:right"><b>Total</b></td><td style="text-align:right"><b>${money(p.total, cur)}</b></td></tr></tbody></table>
      <div class="g2" style="margin-top:6px"><div class="form-group"><label class="form-label">Bill to (address)</label><textarea id="ni-billto" class="form-input">${p.client?.billing_address || ''}</textarea></div>
        <div><div class="form-group"><label class="form-label">Billing email</label><input id="ni-email" class="form-input" value="${p.client?.email || ''}"/></div>
        <div class="form-group" style="margin-top:8px"><label class="form-label">Client tax ID</label><input id="ni-tax" class="form-input" value="${p.client?.tax_id || ''}"/></div></div></div>
      <div class="form-group"><label class="form-label">Notes on the invoice</label><input id="ni-notes" class="form-input" placeholder="PO number, project code…"/></div>` : emptyBox('No approved, uninvoiced timesheets for this client in the period.')}`;
    document.getElementById('ni-btn').disabled = !(p.lines.length && p.currencies.length === 1);
  } catch (e) { box.innerHTML = `<div class="err-box">${esc(e.message)}</div>`; }
}
async function createInvoice() {
  document.getElementById('ni-btn').disabled = true;
  try {
    const inv = await POST('/api/invoices', { client: val('ni-client'), period_start: val('ni-from'), period_end: val('ni-to'),
      bill_to: document.getElementById('ni-billto').value, client_email: val('ni-email'), client_tax_id: val('ni-tax'), notes: val('ni-notes') });
    toast(`Draft ${inv.number} created`); refreshCurrentPage(); openInvoice(inv.id);
  } catch { document.getElementById('ni-btn').disabled = false; }
}
async function openInvoice(id) {
  const i = await GET(`/api/invoices/${id}`);
  const w = can('invoices.write');
  openModal(`<div class="modal-box modal-in" style="max-width:760px">${mhead(`Invoice ${i.number}`, `${i.client_name} · ${fmt(i.period_start)} to ${fmt(i.period_end)}`)}
    <div class="modal-body"><div>${badge(i.status)}${i.overdue ? ' <b style="color:var(--rose);font-size:12px">Overdue</b>' : ''} <span style="font-size:12px;color:var(--t3)">Created by ${i.created_by_name || '—'} on ${fmt(i.created_at)}${i.paid_at ? ' · paid ' + fmt(i.paid_at) + (i.paid_note ? ' (' + i.paid_note + ')' : '') : ''}</span></div>
      <div class="kv"><div>Bill to</div><div style="white-space:pre-line"><b>${i.client_name}</b>\n${i.bill_to || ''}</div><div>Billing email</div><div>${i.client_email || '—'}</div>
        <div>Issue date</div><div>${i.issue_date ? fmt(i.issue_date) : 'Not issued'}</div><div>Due date</div><div>${i.due_date ? fmt(i.due_date) : '—'}</div></div>
      <table class="mini-tbl"><thead><tr><th>Description</th><th style="text-align:right">Qty</th><th style="text-align:right">Rate</th><th style="text-align:right">Amount</th></tr></thead><tbody>
        ${i.lines.map(l => `<tr><td>${l.description}</td><td style="text-align:right">${fmtNum(l.quantity)} ${l.unit}</td><td style="text-align:right">${fmtNum(l.rate)}</td><td style="text-align:right">${fmtNum(l.amount)}</td></tr>`).join('')}
        <tr><td colspan="3" style="text-align:right">Subtotal</td><td style="text-align:right">${money(i.subtotal, i.currency)}</td></tr>
        <tr><td colspan="3" style="text-align:right">${i.tax_label || 'Tax'} (${i.tax_pct}%)</td><td style="text-align:right">${money(i.tax_amount, i.currency)}</td></tr>
        <tr><td colspan="3" style="text-align:right"><b>Total</b></td><td style="text-align:right"><b>${money(i.total, i.currency)}</b></td></tr></tbody></table>
      ${i.notes ? `<div style="font-size:12px"><b>Notes:</b> ${i.notes}</div>` : ''}</div>
    <div class="modal-foot">
      ${w && i.status === 'draft' ? `<button class="btn btn-danger btn-sm" style="margin-right:auto" onclick="invAction(${id},'delete')">Delete draft</button>` : ''}
      ${w && i.status === 'issued' ? `<button class="btn btn-danger btn-sm" style="margin-right:auto" onclick="invAction(${id},'cancel')">Cancel invoice</button>` : ''}
      <button class="btn btn-ghost" onclick="viewInvoiceHtml(${id})">View / print</button>
      ${w && i.status === 'draft' ? `<button class="btn btn-primary" onclick="invAction(${id},'issue')">Issue invoice</button>` : ''}
      ${w && ['issued', 'paid'].includes(i.status) ? `<button class="btn btn-ghost" onclick="invAction(${id},'email')">Email to client</button>` : ''}
      ${w && i.status === 'issued' ? `<button class="btn btn-primary" onclick="invAction(${id},'paid')">Mark paid</button>` : ''}</div></div>`);
}
async function viewInvoiceHtml(id) { const r = await GET(`/api/invoices/${id}/html`); v16OpenHtml(unesc(r.html)); }
async function invAction(id, act) {
  const after = msg => { closeModal(); toast(msg); refreshCurrentPage(); if (act !== 'delete') openInvoice(id); };
  if (act === 'delete') { if (!confirm('Delete this draft? Its timesheets become available for billing again.')) return; await DELETE(`/api/invoices/${id}`); return after('Draft deleted'); }
  if (act === 'cancel') return askNote({ title: 'Cancel invoice', sub: 'The invoice is kept as Cancelled and its timesheets can be billed again.', label: 'Reason', required: true, confirm: 'Cancel invoice', danger: true },
    async note => { await POST(`/api/invoices/${id}/cancel`, { note }); after('Invoice cancelled'); });
  if (act === 'paid') return askNote({ title: 'Mark invoice as paid', label: 'Payment reference (optional)', confirm: 'Mark paid' }, async note => { await POST(`/api/invoices/${id}/paid`, { note }); after('Invoice marked as paid'); });
  if (act === 'email') return askNote({ title: 'Email invoice', label: 'Send to (leave empty for the billing email)', confirm: 'Send' }, async to => { await POST(`/api/invoices/${id}/email`, to ? { to } : {}); after('Invoice emailed (see the outbox)'); });
  await POST(`/api/invoices/${id}/${act}`, {}); after('Invoice issued');
}

// ════════════════════════════════════════
// SELF-SERVICE: MY PROFILE, MY TIMESHEETS
// ════════════════════════════════════════
registerPage('myprofile', 'My Profile', renderMyProfile);
async function renderMyProfile() {
  const p = await GET('/api/my/profile');
  window._myProfile = p;
  const area = document.getElementById('page-area');
  const myTasks = p.onboarding.filter(t => t.owner === 'employee');
  const hrTasks = p.onboarding.filter(t => t.owner !== 'employee');
  const ob = p.offboarding;
  area.innerHTML = `<div style="max-width:1100px" class="fade-up">
    ${pageHead(p.name, `${p.designation || ''} · ${p.employment_type} · ${p.employee_code || ''}`, badge(p.status))}
    ${ob ? `<div class="card" style="margin-bottom:16px;border-color:var(--vb)"><div class="card-head"><div class="card-title">🚪 Your exit checklist · last working day ${fmt(ob.last_working_day)}</div></div><div class="card-body" style="display:grid;gap:6px">
      ${ob.tasks.map(t => `<div class="task-row${t.done ? ' done' : ''}"><input type="checkbox" ${t.done ? 'checked' : ''} ${t.owner === 'employee' ? '' : 'disabled'} style="width:16px;height:16px;accent-color:var(--violet)" onchange="myObTask(${t.id},this.checked)"/>
        <div style="flex:1"><div class="task-title" style="font-size:12px;font-weight:600">${t.title}</div><div style="font-size:10px;color:var(--t3)">${t.owner === 'employee' ? 'Your task' : 'Handled by HR'}${t.due_date ? ' · due ' + fmt(t.due_date) : ''}</div></div></div>`).join('')}</div></div>` : ''}
    ${myTasks.length ? `<div class="card" style="margin-bottom:16px"><div class="card-head"><div class="card-title">Your onboarding tasks</div><span style="font-size:12px;color:var(--t3)">HR progress: ${hrTasks.filter(t => t.done).length} of ${hrTasks.length} done</span></div><div class="card-body" style="display:grid;gap:6px">
      ${myTasks.map(t => { const doc = p.documents.find(d => d.id === t.document_id);
        return `<div class="task-row${t.done ? ' done' : ''}"><span style="font-size:15px">${t.done ? '✅' : (t.doc_required ? '📎' : '☐')}</span>
        <div style="flex:1"><div class="task-title" style="font-size:12px;font-weight:600">${t.title}</div>
          <div style="font-size:10px;color:var(--t3)">${t.due_date ? 'Due ' + fmt(t.due_date) : ''}${doc ? ` · ${doc.filename} (${doc.status})` : ''}${t.doc_required && !t.done ? ' · upload a document to complete' : ''}</div></div>
        ${!t.done && t.doc_required ? `<button class="btn btn-primary btn-xs" onclick="openMyUpload(${t.id})">Upload</button>` : ''}
        ${!t.doc_required ? `<button class="btn btn-ghost btn-xs" onclick="myTask(${t.id},${t.done ? 'false' : 'true'})">${t.done ? 'Undo' : 'Mark done'}</button>` : ''}</div>`; }).join('')}</div></div>` : ''}
    <div class="v15-grid2" style="margin-bottom:16px">
      <div class="card"><div class="card-head"><div class="card-title">Contact details</div></div><div class="card-body" style="display:grid;gap:10px">
        <div class="kv"><div>Email</div><div>${p.email || '—'}</div><div>Department</div><div>${p.department || '—'}</div><div>Manager</div><div>${p.manager_name || '—'}</div><div>Joined</div><div>${fmt(p.join_date)}</div></div>
        <div class="g2"><div class="form-group"><label class="form-label">Phone</label><input id="mp-phone" class="form-input" value="${p.phone || ''}"/></div>
          <div class="form-group"><label class="form-label">Location</label><input id="mp-loc" class="form-input" value="${p.location || ''}"/></div></div>
        <div class="form-group"><label class="form-label">Address</label><textarea id="mp-addr" class="form-input">${p.address || ''}</textarea></div>
        <div class="form-group"><label class="form-label">Emergency contact (name and phone)</label><input id="mp-emer" class="form-input" value="${p.emergency_contact || ''}"/></div>
        <div><button class="btn btn-primary btn-sm" onclick="saveMyProfile()">Save details</button></div></div></div>
      <div class="card"><div class="card-head"><div class="card-title">Leave balance ${new Date().getFullYear()}</div><button class="btn btn-ghost btn-xs" onclick="goTo('leave')">Apply ›</button></div><div class="card-body" style="display:grid;gap:8px">
        ${Object.values(p.leave_balance).map(b => `<div style="display:flex;justify-content:space-between;font-size:12px"><span><b>${b.label}</b><div style="font-size:10px;color:var(--t3)">${balanceSub(b)}</div></span>
          <span style="font-size:18px;font-weight:600;color:var(--acid)">${b.available === null ? '∞' : fmtNum(b.available)}</span></div>`).join('')}
        ${p.placements.length ? `<div class="section-label" style="margin-top:8px">Client assignments</div>${p.placements.map(pl => `<div style="font-size:12px"><b>${pl.client}</b> · ${pl.role || ''} ${badge(pl.status)}<div style="font-size:10px;color:var(--t3)">${fmt(pl.start_date)} to ${fmt(pl.end_date)}</div></div>`).join('')}` : ''}</div></div></div>
    <div class="card"><div class="card-head"><div class="card-title">My documents</div><button class="btn btn-primary btn-sm" onclick="openMyUpload()">+ Upload document</button></div><div class="card-body">${docTable(p.documents, false)}</div></div>
  </div>`;
}
async function saveMyProfile() {
  await PATCH('/api/my/profile', { phone: val('mp-phone'), location: val('mp-loc'), address: document.getElementById('mp-addr').value, emergency_contact: val('mp-emer') });
  toast('Details saved');
}
async function myTask(id, done) { const r = await POST(`/api/my/tasks/${id}/${done ? 'done' : 'undo'}`, {}); if (r.completed) toast('Onboarding complete. Welcome aboard!', '#237a46'); renderMyProfile(); updateBadges(); }
async function myObTask(id, done) { await POST(`/api/my/offboarding-tasks/${id}/${done ? 'done' : 'undo'}`, {}); renderMyProfile(); updateBadges(); }
function openMyUpload(taskId) {
  const p = window._myProfile; const t = taskId ? p.onboarding.find(x => x.id === taskId) : null;
  openModal(`<div class="modal-box modal-in" style="max-width:460px">${mhead('Upload document', t ? t.title : 'HR verifies every document you upload')}
    <div class="modal-body">${t ? '' : `<div class="form-group"><label class="form-label">Document type</label><select id="mu-type" class="form-input">${p.doc_types.map(x => opt(x, x)).join('')}</select></div>`}
      <div class="form-group"><label class="form-label">File (PDF, JPG, PNG or Word; up to 10 MB)</label><input id="mu-file" type="file" class="form-input" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx"/></div>
      <div class="form-group"><label class="form-label">Expiry date (passports, visas)</label><input id="mu-exp" type="date" class="form-input"/></div><div id="mu-err" class="form-err"></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="mu-btn" onclick="doMyUpload(${taskId || 'null'})">Upload</button></div></div>`);
}
async function doMyUpload(taskId) {
  const f = document.getElementById('mu-file').files[0], err = document.getElementById('mu-err');
  if (!f) { err.textContent = 'Choose a file.'; err.style.display = 'block'; return; }
  if (f.size > 10 * 1024 * 1024) { err.textContent = 'The file is larger than 10 MB.'; err.style.display = 'block'; return; }
  document.getElementById('mu-btn').disabled = true;
  try {
    await POST('/api/my/documents', { task_id: taskId, doc_type: taskId ? undefined : val('mu-type'), expiry_date: val('mu-exp'), filename: f.name, content: await readFileBase64(f) });
    closeModal(); toast('Uploaded. HR will verify it.'); renderMyProfile(); updateBadges();
  } catch (e) { err.textContent = e.message; err.style.display = 'block'; document.getElementById('mu-btn').disabled = false; }
}

let _myWeek = '';
registerPage('mytimesheets', 'My Timesheets', renderMyTimesheets);
async function renderMyTimesheets() {
  const d = await GET('/api/my/timesheets' + (_myWeek ? `?week=${_myWeek}` : ''));
  _myWeek = d.week_start; window._myTs = d;
  const area = document.getElementById('page-area');
  const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const shift = n => { const x = parseDate(_myWeek); x.setDate(x.getDate() + n); return isoDate(x); };
  area.innerHTML = `<div style="max-width:1100px" class="fade-up">
    ${pageHead('My Timesheets', `Week of ${fmt(d.week_start)}. Submit your hours every week; your manager or HR approves them.`,
      `<button class="btn btn-ghost btn-sm" onclick="_myWeek='${shift(-7)}';renderMyTimesheets()">‹ Previous</button><button class="btn btn-ghost btn-sm" onclick="_myWeek='';renderMyTimesheets()">This week</button><button class="btn btn-ghost btn-sm" onclick="_myWeek='${shift(7)}';renderMyTimesheets()">Next ›</button>`)}
    ${d.rows.length ? d.rows.map((r, idx) => { const t = r.timesheet; const ed = ['draft', 'rejected'].includes(t.status);
      return `<div class="card" style="margin-bottom:14px"><div class="card-head"><div class="card-title">${r.placement.client} · ${r.placement.role || ''}</div>${badge(t.status)}</div><div class="card-body">
        ${t.status === 'rejected' && t.note ? `<div class="err-box" style="margin-bottom:10px">Returned: ${t.note}</div>` : ''}
        <div style="display:grid;grid-template-columns:repeat(7,1fr) 90px;gap:8px;align-items:end">
          ${d.days.map((day, i) => `<div class="form-group"><label class="form-label" style="${d.holidays[day] ? 'color:var(--rose)' : ''}" title="${d.holidays[day] || ''}">${names[i]} ${parseDate(day).getDate()}${d.holidays[day] ? ' · holiday' : ''}</label>
            <input class="form-input mts-in" data-row="${idx}" type="number" min="0" max="24" step="0.5" value="${t.hours[i] || ''}" placeholder="0" ${ed ? '' : 'disabled'} oninput="myTsTotal(${idx})" style="text-align:center;${i > 4 || d.holidays[day] ? 'background:#f8f9fc' : ''}"/></div>`).join('')}
          <div style="text-align:center"><div class="form-label">Total</div><div id="mts-total-${idx}" style="font-size:20px;font-weight:600">${fmtNum(t.total)}</div></div></div>
        ${ed ? `<div style="display:flex;gap:8px;margin-top:12px"><input id="mts-note-${idx}" class="form-input" placeholder="Note for the approver (optional)" value="${t.note && t.status !== 'rejected' ? t.note : ''}"/>
          <button class="btn btn-ghost" onclick="saveMyTs(${idx},false)">Save draft</button><button class="btn btn-primary" onclick="saveMyTs(${idx},true)">Submit for approval</button></div>` : `<div style="font-size:12px;color:var(--t3);margin-top:10px">${t.status === 'approved' ? 'Approved' + (t.approved_by_name ? ' by ' + t.approved_by_name : '') : 'Submitted, waiting for approval'}.</div>`}
      </div></div>`; }).join('') : emptyBox('You have no active client assignment for this week.')}</div>`;
}
function myTsTotal(idx) { const t = [...document.querySelectorAll(`.mts-in[data-row="${idx}"]`)].reduce((a, e) => a + (parseFloat(e.value) || 0), 0); document.getElementById('mts-total-' + idx).textContent = fmtNum(t); }
async function saveMyTs(idx, submit) {
  const r = window._myTs.rows[idx];
  const hours = [...document.querySelectorAll(`.mts-in[data-row="${idx}"]`)].map(e => parseFloat(e.value) || 0);
  await POST('/api/my/timesheets', { placement_id: r.placement.id, week_start: window._myTs.week_start, hours, submit, note: val('mts-note-' + idx) });
  toast(submit ? 'Timesheet submitted for approval' : 'Draft saved', 'var(--violet)'); renderMyTimesheets();
}

// ════════════════════════════════════════
// ADMIN SETTINGS
// ════════════════════════════════════════
let _setTab = 'company';
let _settings = null;
registerPage('adminsettings', 'Admin Settings', renderAdminSettings);
async function renderAdminSettings() {
  _settings = await GET('/api/settings');
  const s = _settings;
  const area = document.getElementById('page-area');
  const tabs = [['company', 'Company'], ['email', 'Email delivery'], ['offer', 'Offer letter'], ['privacy', 'Data privacy'], ['leave', 'Leave policy'], ['invoice', 'Invoicing'], ['ats', 'Recruiting']];
  const inp = (id, label, v, type = 'text', ph = '') => `<div class="form-group"><label class="form-label">${label}</label><input id="${id}" type="${type}" class="form-input" value="${esc(unesc(v ?? ''))}" placeholder="${ph}"/></div>`;
  const chk = (id, label, v) => `<label style="display:flex;gap:8px;align-items:center;font-size:13px;color:var(--t2);cursor:pointer"><input type="checkbox" id="${id}" ${v ? 'checked' : ''} style="width:16px;height:16px;accent-color:var(--acid)"/> ${label}</label>`;
  const ta = (id, label, v, h = 120) => `<div class="form-group"><label class="form-label">${label}</label><textarea id="${id}" class="form-input" style="min-height:${h}px">${unesc(v ?? '')}</textarea></div>`;
  let body = '';
  if (_setTab === 'company') body = `<div class="set-grid">${inp('st-co-name', 'Company name', s.company.name)}${inp('st-co-web', 'Website', s.company.website)}
    ${inp('st-co-email', 'Contact email (shown on the careers privacy notice)', s.company.email)}${inp('st-co-phone', 'Phone', s.company.phone)}
    ${inp('st-co-sig', 'Offer letter signatory', s.company.signatory_name)}${inp('st-co-sigt', 'Signatory title', s.company.signatory_title)}
    ${inp('st-co-url', 'Public address of this app (used in email links)', s.company.public_base_url, 'text', 'https://hire.yourcompany.com')}${inp('st-co-tz', 'Time zone offset from UTC', s.company.utc_offset, 'text', '+05:30')}</div>
    ${ta('st-co-addr', 'Address (letters and invoices)', s.company.address, 70)}
    <div class="ok-box">Email links (offer signing, password reset, invitations) use the public address. Change it when the app is hosted on a server or a company domain.</div>`;
  if (_setTab === 'email') body = `${chk('st-sm-on', 'Deliver emails through SMTP (otherwise they are kept in the Email Outbox only)', s.smtp.enabled)}
    <div class="set-grid">${inp('st-sm-host', 'SMTP server', s.smtp.host, 'text', 'smtp.gmail.com / smtp.office365.com')}${inp('st-sm-port', 'Port', s.smtp.port, 'number')}
    <div class="form-group"><label class="form-label">Security</label><select id="st-sm-sec" class="form-input">${[['starttls', 'STARTTLS (port 587)'], ['ssl', 'SSL/TLS (port 465)'], ['none', 'None (internal relays only)']].map(([k, l]) => opt(k, l, s.smtp.security)).join('')}</select></div>
    ${inp('st-sm-user', 'Username', s.smtp.username)}
    <div class="form-group"><label class="form-label">Password ${s.smtp.password_set ? '(saved; leave empty to keep)' : ''}</label><input id="st-sm-pw" type="password" class="form-input" autocomplete="new-password"/></div>
    ${inp('st-sm-from', 'From email', s.smtp.from_email)}${inp('st-sm-name', 'From name', s.smtp.from_name)}</div>
    ${chk('st-nt-copy', 'Send email copies of in-app notifications (each user can switch them off in Settings)', s.notifications.email_copies)}
    <div style="display:flex;gap:8px;align-items:end"><div class="form-group" style="flex:1"><label class="form-label">Send a test email to</label><input id="st-test-to" class="form-input" value="${esc(USER.email)}"/></div>
      <button class="btn btn-ghost" onclick="testEmail()">Save and send test</button></div>
    <div class="warn-box">For Gmail or Microsoft 365, create an app password in the account security settings and use it here.</div>`;
  if (_setTab === 'offer') body = `<div style="font-size:12px;color:var(--t2)">The letter body. Blank lines start a new paragraph. Placeholders (click to copy):
      ${['candidate_name', 'job_title', 'company_name', 'client', 'client_clause', 'offer_type', 'compensation', 'joining_date', 'offer_notes', 'response_deadline', 'signatory_name'].map(p => `<span class="ph" onclick="navigator.clipboard.writeText('{{${p}}}');toast('Copied {{${p}}}')">{{${p}}}</span>`).join(' ')}</div>
    ${ta('st-ol', 'Offer letter template', s.offer_letter.template, 320)}
    <div class="set-grid">${inp('st-ol-days', 'Signing link valid for (days)', s.ats.offer_link_days, 'number')}</div>`;
  if (_setTab === 'privacy') body = `<div class="set-grid">${inp('st-pv-ret', 'Keep candidate data for (months after last activity)', s.privacy.retention_months, 'number')}${inp('st-pv-due', 'Respond to privacy requests within (days)', s.privacy.request_due_days, 'number')}</div>
    ${chk('st-pv-auto', 'Anonymise candidates automatically when the retention period ends (otherwise listed for review on the Data Privacy page)', s.privacy.auto_anonymise)}
    <div style="font-size:12px;color:var(--t3);margin-bottom:8px">Notice version ${s.privacy.notice_version || ''}. It changes automatically when the consent statement or notice below is saved, and each application records the version it was shown.</div>
    ${ta('st-pv-consent', 'Consent statement on the careers application form', s.privacy.careers_consent_text, 80)}
    ${ta('st-pv-notice', 'Privacy notice (shown on the careers page)', s.privacy.privacy_notice, 160)}`;
  if (_setTab === 'leave') body = `${chk('st-lv-pro', 'Pro-rate allocations for employees who join during the year', s.leave_policy.prorate_joiners)}
    <div class="set-grid">${inp('st-lv-from', 'Carry forward unused leave from year (blank: the year the platform was installed)', s.leave_policy.carry_from_year, 'number')}</div>
    <table class="mini-tbl"><thead><tr><th>Leave type</th><th>Days per year</th><th>Maximum carried to next year</th></tr></thead><tbody>
    ${Object.entries(s.leave_policy.types).map(([k, t]) => `<tr><td><b>${{ casual: 'Casual Leave', sick: 'Sick Leave', earned: 'Earned Leave', unpaid: 'Unpaid Leave' }[k] || k}</b></td>
      <td>${k === 'unpaid' ? 'No limit' : `<input id="st-lv-a-${k}" type="number" min="0" step="0.5" class="form-input" style="width:110px" value="${t.allocation ?? 0}"/>`}</td>
      <td>${k === 'unpaid' ? '—' : `<input id="st-lv-c-${k}" type="number" min="0" step="0.5" class="form-input" style="width:110px" value="${t.carry_forward ?? 0}"/>`}</td></tr>`).join('')}</tbody></table>
    <div class="ok-box">Unused days up to the maximum move to the next year automatically. Weekends and company holidays are never counted as leave days. Enter balances brought over from a previous system as adjustments on each employee's Leave tab.</div>`;
  if (_setTab === 'invoice') body = `<div class="set-grid">${inp('st-iv-prefix', 'Invoice number prefix', s.invoice.prefix)}${inp('st-iv-terms', 'Default payment terms (days)', s.invoice.payment_terms_days, 'number')}
    ${inp('st-iv-taxl', 'Tax label', s.invoice.tax_label, 'text', 'GST / VAT')}${inp('st-iv-tax', 'Tax rate %', s.invoice.tax_pct, 'number')}</div>
    ${ta('st-iv-bank', 'Payment details printed on invoices', s.invoice.bank_details, 80)}${ta('st-iv-foot', 'Invoice footer', s.invoice.footer, 50)}`;
  if (_setTab === 'ats') body = `${chk('st-ats-ack', 'Email an acknowledgement to candidates who apply on the careers page', s.ats.ack_email_on_apply)}
    ${chk('st-ats-req', 'New requirements must come from an approved requisition (only Admins can post directly)', s.ats.requisition_required)}`;
  area.innerHTML = `<div style="max-width:980px" class="fade-up">${pageHead('Admin Settings', 'Company details, email delivery, letters, privacy, leave and invoicing rules')}
    ${v16Tabs('set-tabs', tabs, _setTab, "(k=>{_setTab=k;renderAdminSettings()})")}
    <div class="card"><div class="card-body" style="display:grid;gap:14px">${body}
      <div><button class="btn btn-primary" onclick="saveAdminSettings()">Save changes</button></div></div></div></div>`;
}
function collectSettings() {
  const n = id => { const v = val(id); return v === '' ? null : Number(v); };
  if (_setTab === 'company') return { company: { name: val('st-co-name'), website: val('st-co-web'), email: val('st-co-email'), phone: val('st-co-phone'), signatory_name: val('st-co-sig'),
    signatory_title: val('st-co-sigt'), public_base_url: val('st-co-url'), utc_offset: val('st-co-tz'), address: document.getElementById('st-co-addr').value } };
  if (_setTab === 'email') return { smtp: { enabled: checked('st-sm-on'), host: val('st-sm-host'), port: n('st-sm-port') || 587, security: val('st-sm-sec'), username: val('st-sm-user'),
    password: val('st-sm-pw'), from_email: val('st-sm-from'), from_name: val('st-sm-name') }, notifications: { email_copies: checked('st-nt-copy') } };
  if (_setTab === 'offer') return { offer_letter: { template: document.getElementById('st-ol').value }, ats: { offer_link_days: n('st-ol-days') || 14 } };
  if (_setTab === 'privacy') return { privacy: { retention_months: n('st-pv-ret'), request_due_days: n('st-pv-due') || 30, auto_anonymise: checked('st-pv-auto'),
    careers_consent_text: document.getElementById('st-pv-consent').value, privacy_notice: document.getElementById('st-pv-notice').value } };
  if (_setTab === 'leave') {
    const types = {};
    ['casual', 'sick', 'earned'].forEach(k => { types[k] = { allocation: n('st-lv-a-' + k) || 0, carry_forward: n('st-lv-c-' + k) || 0 }; });
    types.unpaid = { allocation: null, carry_forward: 0 };
    return { leave_policy: { prorate_joiners: checked('st-lv-pro'), carry_from_year: val('st-lv-from') || null, types } };
  }
  if (_setTab === 'invoice') return { invoice: { prefix: val('st-iv-prefix'), payment_terms_days: n('st-iv-terms') || 30, tax_label: val('st-iv-taxl'), tax_pct: n('st-iv-tax') || 0,
    bank_details: document.getElementById('st-iv-bank').value, footer: document.getElementById('st-iv-foot').value } };
  if (_setTab === 'ats') return { ats: { ack_email_on_apply: checked('st-ats-ack'), requisition_required: checked('st-ats-req') } };
  return {};
}
async function saveAdminSettings() { await PATCH('/api/settings', collectSettings()); toast('Settings saved'); renderAdminSettings(); }
async function testEmail() {
  await PATCH('/api/settings', collectSettings());
  try { const r = await POST('/api/settings/test-email', { to: val('st-test-to') }); toast(r.message, '#237a46'); } catch {}
  renderAdminSettings();
}

// ════════════════════════════════════════
// EMAIL TEMPLATES
// ════════════════════════════════════════
registerPage('templates', 'Email Templates', renderTemplates);
async function renderTemplates() {
  const list = await GET('/api/email-templates');
  window._tplList = list;
  const area = document.getElementById('page-area');
  area.innerHTML = `<div style="max-width:1000px" class="fade-up">${pageHead('Email Templates', 'Messages used for candidate emails, interview invites and offers. Placeholders are filled in when sending.', `<button class="btn btn-primary" onclick="openTemplateForm()">+ New Template</button>`)}
    <div class="card"><table class="tbl"><thead><tr><th>Template</th><th>Subject</th><th>Type</th><th>Updated</th></tr></thead><tbody>
    ${list.map(t => `<tr onclick="openTemplateForm(${t.id})"><td><b>${t.name}</b></td><td style="font-size:12px">${t.subject}</td><td>${t.is_system ? '<span class="pc-chip">Built-in</span>' : '<span class="pc-chip">Custom</span>'}</td><td style="font-size:11px;color:var(--t3)">${fmt(t.updated_at)}</td></tr>`).join('')}
    </tbody></table></div></div>`;
}
function openTemplateForm(id = null) {
  const t = id ? window._tplList.find(x => x.id === id) : { name: '', subject: '', body: '' };
  const ph = ['candidate_name', 'candidate_first_name', 'job_title', 'client', 'company_name', 'sender_name', 'interview_date', 'interview_time', 'interview_type', 'interview_mode', 'meeting_link', 'reference'];
  openModal(`<div class="modal-box modal-in" style="max-width:640px">${mhead(id ? 'Edit Template' : 'New Template', t.is_system ? 'Built-in template: you can edit it but not delete it' : '')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Name</label><input id="tp-name" class="form-input" value="${esc(unesc(t.name))}"/></div>
    <div class="form-group"><label class="form-label">Subject</label><input id="tp-subject" class="form-input" value="${esc(unesc(t.subject))}"/></div>
    <div class="form-group"><label class="form-label">Message</label><textarea id="tp-body" class="form-input" style="min-height:240px">${t.body || ''}</textarea></div>
    <div style="font-size:11px;color:var(--t3)">Placeholders: ${ph.map(p => `<span class="ph" onclick="navigator.clipboard.writeText('{{${p}}}');toast('Copied')">{{${p}}}</span>`).join(' ')}${t.key === 'offer_letter' ? ' <span class="ph">{{offer_link}}</span> <span class="ph">{{response_deadline}}</span>' : ''}</div></div>
    <div class="modal-foot">${id && !t.is_system ? `<button class="btn btn-danger btn-sm" style="margin-right:auto" onclick="deleteTemplate(${id})">Delete</button>` : ''}
      <button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveTemplate(${id || 'null'})">Save</button></div></div>`);
}
async function saveTemplate(id) {
  const body = { name: val('tp-name'), subject: val('tp-subject'), body: document.getElementById('tp-body').value };
  if (id) await PATCH(`/api/email-templates/${id}`, body); else await POST('/api/email-templates', body);
  closeModal(); toast('Template saved'); refreshCurrentPage();
}
async function deleteTemplate(id) { if (!confirm('Delete this template?')) return; await DELETE(`/api/email-templates/${id}`); closeModal(); toast('Template deleted'); refreshCurrentPage(); }

// ════════════════════════════════════════
// AUDIT TRAIL
// ════════════════════════════════════════
let _auF = { entity: '', action: '', user_id: '', from: '', to: '', q: '', offset: 0 };
const AUDIT_ACTIONS = { create: 'Created', update: 'Updated', delete: 'Deleted', login: 'Signed in', login_failed: 'Failed sign-in', logout: 'Signed out',
  approve: 'Approved', reject: 'Rejected', submit: 'Submitted', send: 'Sent', accept: 'Accepted', decline: 'Declined', withdraw: 'Withdrawn', stage: 'Stage changed',
  notes: 'Note added', email: 'Email sent', anonymise: 'Anonymised', privacy_export: 'Data exported', download_cv: 'CV downloaded', download_document: 'Document downloaded',
  reset_password: 'Password reset by admin', password_reset: 'Password reset', password_reset_requested: 'Reset requested', apply: 'Applied (careers)',
  offer_accepted: 'Offer signed online', offer_declined: 'Offer declined online', invite: 'Portal invite', issue: 'Issued', paid: 'Marked paid', cancel: 'Cancelled', upload_cv: 'CV uploaded' };
function changeHtml(ch) {
  if (!ch) return '';
  return Object.entries(ch).slice(0, 12).map(([k, [a, b]]) => `<div class="chg"><b>${k.replace(/_/g, ' ')}</b>: ${a === null || a === '' ? '<i>empty</i>' : `<del>${esc(unesc(String(a)))}</del>`} → ${b === null || b === '' ? '<i>empty</i>' : `<ins>${esc(unesc(String(b)))}</ins>`}</div>`).join('')
    + (Object.keys(ch).length > 12 ? `<div class="chg">… ${Object.keys(ch).length - 12} more fields</div>` : '');
}
registerPage('audit', 'Audit Trail', renderAudit);
async function renderAudit() {
  const qs = new URLSearchParams(Object.entries({ ..._auF, limit: 100 }).filter(([, v]) => v !== '' && v !== null)).toString();
  const d = await GET('/api/audit?' + qs);
  window._auditData = d;
  const area = document.getElementById('page-area');
  const ents = ['candidates', 'offers', 'interviews', 'requirements', 'requisitions', 'vendors', 'employees', 'placements', 'leaves', 'timesheets', 'invoices', 'users', 'documents', 'offboarding', 'settings', 'auth'];
  area.innerHTML = `<div style="max-width:1400px" class="fade-up">${pageHead('Audit Trail', 'Who changed what and when, field by field. Sign-ins, downloads, exports and privacy actions are included.', `<button class="btn btn-ghost" onclick="exportAudit()">⬇ CSV</button>`)}
    <div class="card" style="margin-bottom:14px"><div class="card-body" style="display:grid;grid-template-columns:1.2fr 1fr 1fr 1fr 1fr 1.5fr auto;gap:8px;align-items:end">
      <div class="form-group"><label class="form-label">Record type</label><select id="au-ent" class="form-input"><option value="">All</option>${ents.map(e => opt(e, e[0].toUpperCase() + e.slice(1), _auF.entity)).join('')}</select></div>
      <div class="form-group"><label class="form-label">Action</label><select id="au-act" class="form-input"><option value="">All</option>${Object.entries(AUDIT_ACTIONS).map(([k, l]) => opt(k, l, _auF.action)).join('')}</select></div>
      <div class="form-group"><label class="form-label">User</label><select id="au-user" class="form-input"><option value="">Anyone</option>${d.users.map(u => opt(u.user_id, u.user_name, _auF.user_id)).join('')}</select></div>
      <div class="form-group"><label class="form-label">From</label><input id="au-from" type="date" class="form-input" value="${_auF.from}"/></div>
      <div class="form-group"><label class="form-label">To</label><input id="au-to" type="date" class="form-input" value="${_auF.to}"/></div>
      <div class="form-group"><label class="form-label">Search</label><input id="au-q" class="form-input" value="${esc(_auF.q)}" placeholder="Name, value…"/></div>
      <button class="btn btn-primary" onclick="_auF={entity:val('au-ent'),action:val('au-act'),user_id:val('au-user'),from:val('au-from'),to:val('au-to'),q:val('au-q'),offset:0};renderAudit()">Filter</button></div></div>
    <div class="card"><table class="tbl"><thead><tr><th>When</th><th>User</th><th>Action</th><th>Record</th><th>Details</th><th>IP</th></tr></thead><tbody>
      ${d.entries.map(e => `<tr style="cursor:default"><td style="font-size:11px;white-space:nowrap">${fmt(e.at)}<div style="color:var(--t3)">${String(e.at).slice(11, 16)} UTC</div></td>
        <td style="font-size:12px">${e.user_name || 'System'}<div style="font-size:10px;color:var(--t3)">${e.role || ''}</div></td>
        <td><span class="pc-chip" style="${/fail|delete|reject|anonymise/.test(e.action) ? 'background:var(--rdim);color:var(--rose)' : ''}">${AUDIT_ACTIONS[e.action] || e.action}</span></td>
        <td style="font-size:12px">${e.entity || ''}${e.entity_id ? ' #' + e.entity_id : ''}<div style="font-size:11px;color:var(--t2)">${e.entity_label || ''}</div></td>
        <td style="max-width:420px">${changeHtml(e.changes)}${!e.changes && e.detail ? `<div class="chg">${e.detail}</div>` : ''}</td>
        <td style="font-size:11px;color:var(--t3)">${e.ip || ''}</td></tr>`).join('') || '<tr><td colspan="6">No entries</td></tr>'}</tbody></table></div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12px;color:var(--t3)">
      <span>${d.total ? `${_auF.offset + 1} to ${Math.min(_auF.offset + 100, d.total)} of ${d.total}` : ''}</span>
      <span>${_auF.offset > 0 ? `<button class="btn btn-ghost btn-sm" onclick="_auF.offset-=100;renderAudit()">‹ Newer</button>` : ''} ${_auF.offset + 100 < d.total ? `<button class="btn btn-ghost btn-sm" onclick="_auF.offset+=100;renderAudit()">Older ›</button>` : ''}</span></div></div>`;
}
function exportAudit() {
  const d = window._auditData; if (!d) return;
  const rows = [['When (UTC)', 'User', 'Role', 'Action', 'Record', 'ID', 'Label', 'Changes', 'Details', 'IP'],
    ...d.entries.map(e => [e.at, unesc(e.user_name || 'System'), e.role || '', AUDIT_ACTIONS[e.action] || e.action, e.entity || '', e.entity_id || '', unesc(e.entity_label || ''),
      e.changes ? Object.entries(e.changes).map(([k, [a, b]]) => `${k}: ${unesc(String(a ?? ''))} -> ${unesc(String(b ?? ''))}`).join('; ') : '', unesc(e.detail || ''), e.ip || ''])];
  v16Download(`audit-trail-${todayISO()}.csv`, '﻿' + v16Csv(rows), 'text/csv');
}
async function openHistory(entity, id, label) {
  const d = await GET(`/api/audit?entity=${entity}&entity_id=${id}&limit=200`);
  openModal(`<div class="modal-box modal-in" style="max-width:760px">${mhead('Change history', esc(label))}
    <div class="modal-body">${d.entries.length ? `<table class="mini-tbl"><thead><tr><th>When</th><th>User</th><th>Action</th><th>Changes</th></tr></thead><tbody>
      ${d.entries.map(e => `<tr><td style="white-space:nowrap">${fmt(e.at)} ${String(e.at).slice(11, 16)}</td><td>${e.user_name || 'System'}</td><td>${AUDIT_ACTIONS[e.action] || e.action}</td>
        <td>${changeHtml(e.changes)}${!e.changes && e.detail ? `<div class="chg">${e.detail}</div>` : ''}</td></tr>`).join('')}</tbody></table>` : emptyBox('No recorded changes yet. History starts from version 1.6.0.')}</div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Close</button></div></div>`);
}

// ════════════════════════════════════════
// DATA PRIVACY
// ════════════════════════════════════════
registerPage('privacy', 'Data Privacy', renderPrivacy);
async function renderPrivacy() {
  const [o, reqs] = await Promise.all([GET('/api/privacy/overview'), GET('/api/privacy/requests')]);
  const area = document.getElementById('page-area');
  const cons = { careers: 'Careers page (explicit)', vendor: 'Vendor confirmed', recruiter: 'Recruiter confirmed' };
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">${pageHead('Data Privacy', `Consent records, retention (${o.retention_months} months) and data subject requests. Every action here is written to the audit trail.`,
      `<button class="btn btn-primary" onclick="openPrivacyRequestForm()">+ Log a request</button>`)}
    <div class="v15-tiles">
      ${statTile('Open requests', o.open_requests, 'Access, correction or erasure', o.open_requests ? 'var(--amber)' : 'var(--t3)')}
      ${statTile('Past retention', o.retention_due.length, o.auto_anonymise ? 'Anonymised automatically each day' : 'Waiting for your review', o.retention_due.length ? 'var(--rose)' : 'var(--t3)')}
      ${statTile('Anonymised', o.anonymised, 'Records with personal data removed', 'var(--violet)')}
      ${statTile('Consent on file', Object.values(o.consent).reduce((a, b) => a + b, 0), Object.entries(o.consent).map(([k, v]) => `${cons[k] || k}: ${v}`).join(' · '), '#237a46')}
    </div>
    <div class="card" style="margin-bottom:16px"><div class="card-head"><div class="card-title">Data subject requests</div></div>
      ${reqs.length ? `<table class="tbl"><thead><tr><th>Reference</th><th>Type</th><th>Requester</th><th>Matched candidate</th><th>Due</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead><tbody>
      ${reqs.map(r => { const open = ['open', 'in_progress'].includes(r.status); const late = open && r.due_date && r.due_date < todayISO();
        return `<tr style="cursor:default"><td style="font-weight:700">PR-${String(r.id).padStart(5, '0')}<div style="font-size:10px;color:var(--t3)">${r.source === 'careers' ? 'Careers page' : 'Logged by staff'} · ${fmt(r.created_at)}</div></td>
        <td>${{ access: 'Copy of data', erasure: 'Erasure', correction: 'Correction' }[r.request_type]}</td><td style="font-size:12px">${r.name || ''}<div style="color:var(--t3)">${r.email || ''}</div>${r.details ? `<div style="font-size:11px;color:var(--t2);max-width:220px">${r.details}</div>` : ''}</td>
        <td style="font-size:12px">${r.candidate_id ? `<a href="#" onclick="event.preventDefault();openCandidateDetail(${r.candidate_id})">${r.candidate_name}</a>${r.anonymised_at ? ' <span class="pc-chip">anonymised</span>' : ''}` : '<span style="color:var(--t3)">No match</span>'}</td>
        <td style="font-size:12px;${late ? 'color:var(--rose);font-weight:700' : ''}">${fmt(r.due_date)}${late ? ' (late)' : ''}</td>
        <td>${badge(r.status)}${r.handled_by_name ? `<div style="font-size:10px;color:var(--t3)">by ${r.handled_by_name}</div>` : ''}${r.resolution_note ? `<div style="font-size:10px;color:var(--t2);max-width:180px">${r.resolution_note}</div>` : ''}</td>
        <td style="text-align:right;white-space:nowrap">${open ? `${r.candidate_id ? `<button class="btn btn-ghost btn-xs" onclick="exportCandidateData(${r.candidate_id})">Export</button>` : ''}
          ${r.candidate_id && r.request_type === 'erasure' && !r.anonymised_at ? `<button class="btn btn-danger btn-xs" onclick="anonymiseCandidate(${r.candidate_id},'${jsq(unesc(r.candidate_name || ''))}',${r.id})">Anonymise</button>` : ''}
          ${r.status === 'open' ? `<button class="btn btn-ghost btn-xs" onclick="updatePrivacyRequest(${r.id},'in_progress')">Start</button>` : ''}
          <button class="btn btn-primary btn-xs" onclick="updatePrivacyRequest(${r.id},'completed')">Complete</button><button class="btn btn-ghost btn-xs" onclick="updatePrivacyRequest(${r.id},'rejected')">Reject</button>` : ''}</td></tr>`; }).join('')}</tbody></table>`
      : emptyBox('No requests yet. Candidates can ask for a copy or deletion of their data from the careers page.')}</div>
    <div class="card"><div class="card-head"><div class="card-title">Past the retention period</div>${o.retention_due.length ? `<button class="btn btn-danger btn-sm" onclick="runRetention()">Anonymise selected</button>` : ''}</div>
      ${o.retention_due.length ? `<table class="tbl"><thead><tr><th style="width:30px"><input type="checkbox" checked onchange="document.querySelectorAll('.rt-sel').forEach(c=>c.checked=this.checked)"/></th><th>Candidate</th><th>Stage</th><th>Last requirement</th><th>Last activity</th></tr></thead><tbody>
        ${o.retention_due.map(c => `<tr style="cursor:default"><td><input type="checkbox" class="rt-sel" value="${c.id}" checked/></td><td><a href="#" onclick="event.preventDefault();openCandidateDetail(${c.id})">${c.name}</a></td><td>${stageBadge(c.stage)}</td><td style="font-size:12px">${c.req_title || '—'}</td><td style="font-size:12px">${fmt(c.updated_at)}</td></tr>`).join('')}</tbody></table>`
      : emptyBox('No candidate records are past the retention period.')}</div></div>`;
}
async function exportCandidateData(cid) {
  const d = await GET(`/api/privacy/candidates/${cid}/export`);
  const raw = JSON.parse(JSON.stringify(d), (k, v) => typeof v === 'string' ? unesc(v) : v);
  v16Download(`candidate-${cid}-data-export.json`, JSON.stringify(raw, null, 2));
  toast('Data export downloaded (logged in the audit trail)');
}
function anonymiseCandidate(cid, name, requestId) {
  askNote({ title: 'Anonymise candidate', sub: `Personal data for ${esc(name)} (name, contact details, CV, notes, emails) is removed permanently. Hiring statistics are kept.`,
    label: 'Reason', required: true, confirm: 'Anonymise permanently', danger: true, placeholder: requestId ? `Erasure request PR-${String(requestId).padStart(5, '0')}` : 'Erasure request / retention' },
    async reason => { await POST(`/api/privacy/candidates/${cid}/anonymise`, { reason, request_id: requestId || null }); closeModal(); toast('Candidate anonymised', 'var(--violet)'); refreshCurrentPage(); });
}
function updatePrivacyRequest(id, status) {
  if (status === 'in_progress') return PATCH(`/api/privacy/requests/${id}`, { status }).then(() => refreshCurrentPage());
  askNote({ title: status === 'completed' ? 'Complete request' : 'Reject request', sub: 'The requester is emailed with this note.', label: 'Resolution note', required: true,
    confirm: status === 'completed' ? 'Complete' : 'Reject', danger: status === 'rejected' },
    async note => { await PATCH(`/api/privacy/requests/${id}`, { status, resolution_note: note }); closeModal(); toast('Request updated'); refreshCurrentPage(); });
}
async function runRetention() {
  const ids = [...document.querySelectorAll('.rt-sel:checked')].map(c => parseInt(c.value));
  if (!ids.length) return;
  if (!confirm(`Anonymise ${plural(ids.length, 'candidate')} permanently?`)) return;
  const r = await POST('/api/privacy/retention/run', { ids });
  toast(`${plural(r.anonymised, 'record')} anonymised`, 'var(--violet)'); refreshCurrentPage();
}
async function openPrivacyRequestForm() {
  const cands = await GET('/api/candidates');
  openModal(`<div class="modal-box modal-in" style="max-width:480px">${mhead('Log a privacy request', 'For requests received by email or phone')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Type</label><select id="pr-type" class="form-input"><option value="access">Copy of their data</option><option value="erasure">Erasure</option><option value="correction">Correction</option></select></div>
    <div class="form-group"><label class="form-label">Candidate</label><select id="pr-cand" class="form-input"><option value="">Not in the system</option>${cands.filter(c => !String(c.name).startsWith('Anonymised')).map(c => opt(c.id, `${c.name}${c.email ? ' · ' + c.email : ''}`)).join('')}</select></div>
    <div class="g2"><div class="form-group"><label class="form-label">Name</label><input id="pr-name" class="form-input"/></div><div class="form-group"><label class="form-label">Email</label><input id="pr-email" class="form-input"/></div></div>
    <div class="form-group"><label class="form-label">Details</label><textarea id="pr-details" class="form-input"></textarea></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="savePrivacyRequest()">Log request</button></div></div>`);
}
async function savePrivacyRequest() {
  await POST('/api/privacy/requests', { request_type: val('pr-type'), candidate_id: parseInt(val('pr-cand')) || null, name: val('pr-name'), email: val('pr-email'), details: val('pr-details') });
  closeModal(); toast('Request logged'); refreshCurrentPage();
}

// ════════════════════════════════════════
// EMAIL OUTBOX
// ════════════════════════════════════════
let _obStatus = '';
registerPage('outbox', 'Email Outbox', renderOutbox);
async function renderOutbox() {
  const d = await GET('/api/outbox' + (_obStatus ? `?status=${_obStatus}` : ''));
  window._outboxCache = d.emails;
  const area = document.getElementById('page-area');
  const c = d.counts;
  area.innerHTML = `<div style="max-width:1300px" class="fade-up">${pageHead('Email Outbox', 'Every email the platform creates: notifications, invites, offers, invoices and candidate messages.')}
    ${d.smtp_enabled ? '<div class="ok-box" style="margin-bottom:14px">SMTP delivery is on. Queued emails are sent within a few seconds; failed ones are retried three times.</div>'
      : `<div class="warn-box" style="margin-bottom:14px">Email delivery is not set up, so emails are kept here and not sent. ${can('settings.manage') ? '<a href="#" onclick="event.preventDefault();_setTab=\'email\';goTo(\'adminsettings\')">Set up SMTP in Admin Settings</a>.' : ''}</div>`}
    <div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap">${[['', 'All'], ['sent', 'Sent'], ['queued', 'Queued'], ['failed', 'Failed'], ['logged', 'Not sent (no SMTP)']].map(([k, l]) =>
      `<button class="chip${_obStatus === k ? ' sel' : ''}" onclick="_obStatus='${k}';renderOutbox()">${l} <span style="font-size:10px;opacity:.7">${k ? (c[k] || 0) : Object.values(c).reduce((a, b) => a + b, 0)}</span></button>`).join('')}</div>
    <div class="card">${d.emails.length ? `<table class="tbl"><thead><tr><th>To</th><th>Subject</th><th>Type</th><th>Status</th><th>Created</th><th></th></tr></thead><tbody>
      ${d.emails.map(m => `<tr onclick="viewEmail(${m.id},'outbox')"><td style="font-size:12px">${m.to_name ? `<b>${m.to_name}</b><div style="color:var(--t3)">${m.to_email}</div>` : m.to_email}</td><td style="font-size:12px">${m.subject}</td>
        <td><span class="pc-chip">${(m.category || 'message').replace(/_/g, ' ')}</span></td><td>${badge(m.status === 'sent' ? 'sent_mail' : m.status)}${m.error ? `<div style="font-size:10px;color:var(--rose);max-width:200px">${m.error}</div>` : ''}</td>
        <td style="font-size:11px;color:var(--t3)">${relTime(m.created_at)}${m.created_by_name ? '<br>by ' + m.created_by_name : ''}</td>
        <td onclick="event.stopPropagation()">${d.smtp_enabled && ['failed', 'logged'].includes(m.status) ? `<button class="btn btn-ghost btn-xs" onclick="retryEmail(${m.id})">${m.status === 'logged' ? 'Send now' : 'Retry'}</button>` : ''}</td></tr>`).join('')}</tbody></table>` : emptyBox('No emails in this view.')}</div></div>`;
}
async function retryEmail(id) { await POST(`/api/outbox/${id}/retry`, {}); toast('Queued for delivery'); setTimeout(refreshCurrentPage, 1500); }

// ════════════════════════════════════════
// 1.6.1 FIXES
// ════════════════════════════════════════
// Vendor partners must confirm the candidate's consent before a CV or candidate is submitted
// (the server rejects vendor submissions without it, and the 1.6.0 forms had no consent box).
function v161ConsentBox(id) {
  return `<label id="${id}-row" style="display:flex;gap:8px;align-items:flex-start;font-size:12px;color:var(--t2);line-height:1.5;margin:4px 0 12px">
    <input type="checkbox" id="${id}" style="accent-color:var(--acid);margin-top:2px;flex-shrink:0"/>
    <span>The candidate has agreed that we may share their CV and personal details with you for this and similar roles (data privacy consent). <b style="color:var(--rose)">*</b></span></label>
    <div id="${id}-err" class="form-err">Please confirm the candidate's consent before submitting.</div>`;
}
const _v161OpenUpload = window.openUploadCvModal;
window.openUploadCvModal = async function (opts = {}) {
  await _v161OpenUpload(opts);
  if (isRole('vendor') && !document.getElementById('cv-consent')) document.getElementById('cv-drop')?.insertAdjacentHTML('beforebegin', v161ConsentBox('cv-consent'));
};
const _v161HandleCv = window.handleCvFiles;
window.handleCvFiles = async function (fileList) {
  const box = document.getElementById('cv-consent');
  if (box && !box.checked) {
    document.getElementById('cv-consent-err').style.display = 'block';
    return toast('Please confirm the candidate\'s consent first', 'var(--rose)');
  }
  if (box) document.getElementById('cv-consent-err').style.display = 'none';
  return _v161HandleCv(fileList);
};
const _v161OpenAddCand = window.openAddCandModal;
window.openAddCandModal = async function () {
  await _v161OpenAddCand();
  if (isRole('vendor') && !document.getElementById('ac-consent')) document.querySelector('#modal-root .modal-body')?.insertAdjacentHTML('beforeend', v161ConsentBox('ac-consent'));
};
const _v161SaveCand = window.saveCandidate;
window.saveCandidate = async function () {
  const box = document.getElementById('ac-consent');
  if (box && !box.checked) { document.getElementById('ac-consent-err').style.display = 'block'; return; }
  return _v161SaveCand();
};
const _v161ApiFetch = window.apiFetch;
window.apiFetch = function (method, path, body, showErr = true) {
  if (method === 'POST' && body && (path === '/api/candidates' || path === '/api/candidates/upload-cv')) {
    const box = document.getElementById(path === '/api/candidates' ? 'ac-consent' : 'cv-consent');
    if (box && box.checked) body = { ...body, consent_confirmed: true };
  }
  return _v161ApiFetch(method, path, body, showErr);
};

// Status "placed" is the Hired stage (it creates the employee record), so only HR and Admin may set it.
// Vendors never see AI scores, so the empty score column and ring are hidden for them.
function v161Guards(root) {
  if (!USER || !root || !root.querySelectorAll) return;
  if (!can('hr.write')) {
    root.querySelectorAll('button[onclick*="updateCandStatus("]').forEach(b => {
      if (/'placed'/.test(b.getAttribute('onclick') || '') && !b.classList.contains('btn-primary')) b.style.display = 'none';
    });
    root.querySelectorAll('#ec-status option, #bulk-status option').forEach(o => {
      if ((o.value || o.textContent).trim() === 'placed' && !o.selected) { o.disabled = true; o.hidden = true; }
    });
  }
  if (isRole('vendor')) {
    root.querySelectorAll('table').forEach(t => {
      const ths = [...t.querySelectorAll('thead th')];
      const i = ths.findIndex(th => th.textContent.trim().toLowerCase() === 'ai score');
      if (i < 0) return;
      ths[i].style.display = 'none';
      t.querySelectorAll('tbody tr').forEach(tr => { if (tr.children[i]) tr.children[i].style.display = 'none'; });
    });
    root.querySelectorAll('div').forEach(d => {
      if (d.children.length === 0 && d.textContent.trim() === 'AI SCORE' && d.parentElement) d.parentElement.style.display = 'none';
    });
  }
}
(function v161StartGuards() {
  let pending = false;
  const run = () => { pending = false; ['page-area', 'modal-root'].forEach(id => v161Guards(document.getElementById(id))); };
  const obs = new MutationObserver(() => { if (!pending) { pending = true; requestAnimationFrame(run); } });
  ['page-area', 'modal-root'].forEach(id => { const el = document.getElementById(id); if (el) obs.observe(el, { childList: true, subtree: true }); });
})();

// New invoice: clicking Preview again (for example after changing the period) keeps the billing details already typed
const _v161PreviewInvoice = window.previewInvoice;
window.previewInvoice = async function () {
  const client = val('ni-client'), keep = {};
  if (window._v161NiClient === client) ['ni-billto', 'ni-email', 'ni-tax', 'ni-notes'].forEach(id => { const el = document.getElementById(id); if (el) keep[id] = el.value; });
  await _v161PreviewInvoice();
  window._v161NiClient = client;
  Object.entries(keep).forEach(([id, v]) => { const el = document.getElementById(id); if (el) el.value = v; });
};

// ── Start-up for 1.6.0 additions ──
setInterval(() => { if (TOKEN && USER) window.updateNotifBadge(); }, 60000);
if (USER && document.getElementById('root')?.style.display !== 'none') { applyRoleNav(); updateNotifBadge(); }
console.log('Vendora AI 1.6.1 modules loaded (notifications, audit, privacy, ATS and HR extensions)');
