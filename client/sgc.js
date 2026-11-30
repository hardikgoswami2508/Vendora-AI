// ════════════════════════════════════════════════════════════════════════════
// Vendora AI 1.7.0: Singapore MOM employment compliance (UI)
// Loaded after modules2.js. The server (sgc.py) enforces every permission and rule;
// this file only adapts the interface to what the signed-in role may see and do.
// Every figure shown here (Part IV caps, OT multiplier, leave tables, etc.) is read
// live from /api/sg/rules - nothing below hardcodes a MOM number.
// ════════════════════════════════════════════════════════════════════════════

(function sgStyles() {
  const st = document.createElement('style');
  st.textContent = `
  .sg-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:18px}
  .sg-flag{border:1px solid var(--b);border-radius:10px;padding:10px 12px;margin-bottom:8px;background:#fff}
  .sg-flag-head{display:flex;align-items:center;justify-content:space-between;cursor:pointer}
  .sg-flag-title{font-size:12px;font-weight:700;color:var(--t)}
  .sg-flag-count{font-size:11px;font-weight:600;color:#fff;background:var(--amber);border-radius:99px;padding:1px 8px}
  .sg-flag-count.ok{background:#237a46}
  .sg-flag-body{margin-top:8px;display:none}
  .sg-flag.open .sg-flag-body{display:block}
  .sg-flag-row{display:flex;justify-content:space-between;font-size:12px;padding:5px 0;border-bottom:1px solid var(--b2)}
  .sg-flag-row:last-child{border-bottom:none}
  .b-pending_approval2,.b-draft2{background:var(--adm);color:var(--amber);border-color:var(--amb)}
  .b-confirmed,.b-approved2{background:rgba(5,150,105,.08);color:#237a46;border-color:rgba(5,150,105,.25)}
  .b-disputed{background:var(--rdim);color:var(--rose);border-color:var(--rb)}
  .b-exempted{background:var(--s3);color:var(--t2);border-color:var(--b)}
  .b-unpaid{background:var(--rdim);color:var(--rose);border-color:var(--rb)}
  .b-generated{background:var(--vdim);color:var(--violet);border-color:var(--vb)}
  .b-issued{background:var(--cdim);color:var(--cyan);border-color:var(--cb)}
  .sg-chip{display:inline-block;font-size:10px;font-weight:700;padding:2px 7px;border-radius:99px;border:1px solid var(--b)}
  .sg-chip.yes{color:#237a46;border-color:rgba(5,150,105,.3);background:rgba(5,150,105,.06)}
  .sg-chip.no{color:var(--t3);border-color:var(--b);background:var(--s3)}
  .sg-rule-card{border:1px solid var(--b);border-radius:10px;padding:12px 14px;margin-bottom:10px}
  .sg-rule-key{font-family:monospace;font-size:11px;background:var(--s3);padding:1px 6px;border-radius:4px}
  .sg-kv-sm{font-size:11px;color:var(--t3)}
  `;
  document.head.appendChild(st);
})();

// ── Money / small formatters ──
function sgMoney(n) { return n === null || n === undefined || n === '' ? 'S$ 0.00' : `S$ ${Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`; }
function sgChip(yes, labelYes, labelNo) { return `<span class="sg-chip ${yes ? 'yes' : 'no'}">${yes ? labelYes : labelNo}</span>`; }
function sgDash(v) { return (v === null || v === undefined || v === '') ? '—' : v; }

// Extra badge statuses used by the SG module (attendance / overtime / rest-day / payslip status fields)
const _sgBadge = window.badge;
window.badge = function (status = '') {
  const extra = {
    pending: '◌ Pending', confirmed: '✓ Confirmed', disputed: '⚠ Disputed', exempted: '○ Exempted',
    unpaid: '○ Unpaid', paid: '✓ Paid', draft: '✎ Draft', generated: '✎ Generated', issued: '➤ Issued',
    pending_approval: '◌ Pending approval',
  };
  if (extra[status]) return `<span class="badge b-${status}">${extra[status]}</span>`;
  return _sgBadge(status);
};

// ════════════════════════════════════════
// NAVIGATION
// ════════════════════════════════════════
(function addNavSg() {
  const icon = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">${p}</svg>`;
  const item = (id, label, svg, badgeCls = '') => `<div class="nav-item" id="nav-${id}" onclick="goTo('${id}')">${icon(svg)}<span class="nav-label" id="nl-${id}">${label}</span>${badgeCls !== null ? `<span class="nav-badge ${badgeCls}" id="nb-${id}" style="display:none">0</span>` : ''}</div>`;
  const sec = `<div class="nav-sec" id="nav-sec-sg" style="margin-top:10px">Singapore Compliance</div>`
    + item('sgdashboard', 'SG Dashboard', '<path d="M3 3v18h18"/><rect x="7" y="12" width="3" height="5"/><rect x="12" y="8" width="3" height="9"/><rect x="17" y="5" width="3" height="12"/>', 'amber')
    + item('sgemployees', 'SG Profiles', '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a8 8 0 0 1 16 0v1"/>', null)
    + item('sgattendance', 'Attendance & Devices', '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/>', 'rose')
    + item('sgovertime', 'Overtime & Rest Days', '<path d="M12 2v4M12 18v4M4.9 4.9l2.8 2.8M16.3 16.3l2.8 2.8M2 12h4M18 12h4M4.9 19.1l2.8-2.8M16.3 7.7l2.8-2.8"/>', 'amber')
    + item('sgholidays', 'SG Public Holidays', '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>', null)
    + item('sgpayslips', 'Payslips', '<path d="M6 2h9l5 5v15H6z"/><path d="M14 2v6h6M9 13h6M9 17h6"/>', null)
    + item('sgrules', 'Compliance Rules', '<path d="M12 2l8 4v6c0 5-3.5 9-8 10-4.5-1-8-5-8-10V6z"/><path d="M9 12l2 2 4-4"/>', null);
  const outbox = document.getElementById('nav-outbox');
  if (outbox) outbox.insertAdjacentHTML('afterend', sec);
  else document.getElementById('nav-sec-admin')?.insertAdjacentHTML('beforebegin', sec);

  // Compact employee self-service entry point
  const mine = item('mysgc', 'My SG Compliance', '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M8 2v4M16 2v4M3 10h18"/><path d="M8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01"/>', null);
  document.getElementById('nav-mytimesheets')?.insertAdjacentHTML('afterend', mine);
})();

Object.assign(PAGE_ACCESS, {
  sgdashboard: () => can('sg.read'),
  sgemployees: () => can('sg.read'),
  sgattendance: () => can('sg.read'),
  sgovertime: () => can('sg.read'),
  sgholidays: () => can('sg.read'),
  sgpayslips: () => can('sg.read'),
  sgrules: () => can('sg.rules.manage'),
  mysgc: () => can('self.service') && !!USER?.employee_id,
});

const _sgApplyRoleNav = window.applyRoleNav;
window.applyRoleNav = function () {
  _sgApplyRoleNav();
  const anyVisible = ids => ids.some(p => PAGE_ACCESS[p] && PAGE_ACCESS[p]());
  const sec = (id, ids) => { const el = document.getElementById(id); if (el) el.style.display = anyVisible(ids) ? '' : 'none'; };
  sec('nav-sec-sg', ['sgdashboard', 'sgemployees', 'sgattendance', 'sgovertime', 'sgholidays', 'sgpayslips', 'sgrules']);
  const mv = document.getElementById('nav-mysgc');
  if (mv) mv.style.display = PAGE_ACCESS.mysgc() ? '' : 'none';
};
if (USER && document.getElementById('root')?.style.display !== 'none') applyRoleNav();

const _sgUpdateBadges = window.updateBadges;
window.updateBadges = async function () {
  await _sgUpdateBadges();
  if (!TOKEN || !USER) return;
  const setB = (id, n) => { const el = document.getElementById('nb-' + id); if (el) { el.textContent = n; el.style.display = n ? '' : 'none'; } };
  try {
    if (can('sg.read')) {
      const d = await apiFetch('GET', '/api/sg/dashboard', null, false);
      setB('sgdashboard', (d.expiring_work_passes.length || 0) + (d.overtime_approaching_limit.length || 0) + (d.retention_alerts.length || 0));
      setB('sgattendance', d.missing_attendance.length || 0);
      setB('sgovertime', (d.missing_overtime_approvals.length || 0) + (d.missing_restday_approvals.length || 0));
    }
  } catch {}
};

// ════════════════════════════════════════
// Shared: collapsible flag block used on the dashboard
// ════════════════════════════════════════
function sgFlagBlock(id, title, items, rowFn, emptyMsg = 'None - looks good.') {
  const n = items.length;
  return `<div class="sg-flag" id="${id}"><div class="sg-flag-head" onclick="document.getElementById('${id}').classList.toggle('open')">
    <span class="sg-flag-title">${title}</span><span class="sg-flag-count${n ? '' : ' ok'}">${n}</span></div>
    <div class="sg-flag-body">${n ? items.map(rowFn).join('') : `<div class="sg-kv-sm" style="padding:6px 0">${emptyMsg}</div>`}</div></div>`;
}

// ════════════════════════════════════════════════════════════════════════════
// MODULE J - COMPLIANCE DASHBOARD
// ════════════════════════════════════════════════════════════════════════════
registerPage('sgdashboard', 'SG Dashboard', renderSgDashboard);
async function renderSgDashboard() {
  const d = await GET('/api/sg/dashboard');
  const area = document.getElementById('page-area');
  area.innerHTML = `<div style="max-width:1200px" class="fade-up">
    ${pageHead('Singapore Compliance Dashboard', `Employment Act Part IV, overtime, rest-day, leave and payslip gaps across ${plural(d.employee_count, 'active employee')}. Period: ${fmt(d.period.start)} &ndash; ${fmt(d.period.end)}.`,
      `<button class="btn btn-ghost" onclick="goTo('sgemployees')">SG Profiles →</button><button class="btn btn-primary" onclick="goTo('sgrules')">Compliance Rules →</button>`)}
    <div class="warn-box" style="margin-bottom:16px">${esc(d.informational_vs_confirmed)}</div>
    <div class="v15-grid2">
      <div>
        ${sgFlagBlock('sgf-incomplete', 'Incomplete employment records', d.incomplete_records,
          r => `<div class="sg-flag-row"><span><b>${esc(r.name)}</b></span><span class="sg-kv-sm" style="text-align:right">${r.missing.map(esc).join(', ')}</span></div>`,
          'Every active employee has a complete Singapore record.')}
        ${sgFlagBlock('sgf-passes', 'Work passes expiring within 60 days', d.expiring_work_passes,
          r => `<div class="sg-flag-row"><span>${esc(r.name)}</span><span class="sg-kv-sm">${fmt(r.expiry)}</span></div>`,
          'No work passes expiring soon.')}
        ${sgFlagBlock('sgf-attend', 'No attendance recorded this period', d.missing_attendance,
          r => `<div class="sg-flag-row"><span>${esc(r.name)}</span><span class="sg-kv-sm">—</span></div>`,
          'All employees have attendance on file for this period.')}
        ${sgFlagBlock('sgf-retention', 'Past the records-retention window', d.retention_alerts,
          r => `<div class="sg-flag-row"><span>${esc(r.name)}</span><span class="sg-kv-sm">${esc(r.note)}</span></div>`,
          'No exited employees are past their retention window.')}
      </div>
      <div>
        ${sgFlagBlock('sgf-ot', 'Overtime approaching/over the monthly cap', d.overtime_approaching_limit,
          r => `<div class="sg-flag-row"><span>${esc(r.name)}</span><span class="sg-kv-sm">${r.total_ot_hours}h / ${r.monthly_cap_hours}h${r.exceeds_limit ? ' (over cap)' : ''}</span></div>`,
          'Nobody is close to the statutory monthly overtime cap.')}
        ${sgFlagBlock('sgf-otapp', 'Overtime records awaiting approval', d.missing_overtime_approvals,
          r => `<div class="sg-flag-row"><span>${esc(r.name)}</span><span class="sg-kv-sm"><a href="#" onclick="goTo('sgovertime');return false">Review →</a></span></div>`,
          'No overtime records are waiting on approval.')}
        ${sgFlagBlock('sgf-rdapp', 'Rest-day requests awaiting approval', d.missing_restday_approvals,
          r => `<div class="sg-flag-row"><span>${esc(r.name)}</span><span class="sg-kv-sm"><a href="#" onclick="goTo('sgovertime');return false">Review →</a></span></div>`,
          'No rest-day requests are waiting on approval.')}
        ${sgFlagBlock('sgf-payslip', 'No payslip for last month', d.missing_payslips,
          r => `<div class="sg-flag-row"><span>${esc(r.name)}</span><span class="sg-kv-sm"><a href="#" onclick="goTo('sgpayslips');return false">Generate →</a></span></div>`,
          'Everyone has a payslip for last month.')}
      </div>
    </div>
    <div class="card" style="margin-top:4px"><div class="card-head"><span class="card-title">Upcoming public holidays</span><button class="btn btn-ghost btn-xs" onclick="goTo('sgholidays')">Calendar →</button></div>
      <div class="card-body">${d.upcoming_public_holidays.length ? d.upcoming_public_holidays.map(h =>
        `<div class="sg-flag-row"><span>${esc(h.name)}</span><span class="sg-kv-sm">${fmt(h.holiday_date)}</span></div>`).join('') : emptyBox('No upcoming holidays on the calendar yet.')}</div></div>
    ${d.rules_needing_review.length ? `<div class="card" style="margin-top:14px"><div class="card-head"><span class="card-title">Compliance rules due for review</span><button class="btn btn-ghost btn-xs" onclick="goTo('sgrules')">Open →</button></div>
      <div class="card-body">${d.rules_needing_review.map(r => `<div class="sg-flag-row"><span class="sg-rule-key">${esc(r.rule_key)}</span><span class="sg-kv-sm">v${r.version} · last reviewed ${fmt(r.last_reviewed)}</span></div>`).join('')}</div></div>` : ''}
  </div>`;
}

// ════════════════════════════════════════════════════════════════════════════
// MODULE A/B/C/D/E/F/G/H - EMPLOYEE SG PROFILES (list + tabbed detail)
// ════════════════════════════════════════════════════════════════════════════
let _sgEmpList = [];
registerPage('sgemployees', 'SG Profiles', renderSgEmployees);
async function renderSgEmployees() {
  const area = document.getElementById('page-area');
  _sgEmpList = (await GET('/api/employees')).filter(e => e.status !== 'exited');
  area.innerHTML = `<div style="max-width:1100px" class="fade-up">
    ${pageHead('Singapore Compliance Profiles', 'Employment Act Part IV coverage, work pass, salary basis and working-hours details used by every calculation below.')}
    <div class="card"><div class="card-head"><input id="sge-q" class="form-input" style="max-width:280px" placeholder="Search employees…" oninput="renderSgEmpTable(this.value)"/></div>
    <div id="sge-tbl"></div></div></div>`;
  renderSgEmpTable('');
}
function renderSgEmpTable(q) {
  const rows = _sgEmpList.filter(e => !q || (e.name + ' ' + (e.employee_code || '') + ' ' + (e.department || '')).toLowerCase().includes(q.toLowerCase()));
  document.getElementById('sge-tbl').innerHTML = rows.length ? `<table class="tbl"><thead><tr><th>Employee</th><th>Code</th><th>Department</th><th>Join date</th><th></th></tr></thead><tbody>
    ${rows.map(e => `<tr style="cursor:pointer" onclick="openSgProfile(${e.id})"><td style="display:flex;align-items:center;gap:8px">${ava(unesc(e.name) || '?', 28)}<b>${esc(e.name)}</b></td>
      <td>${esc(e.employee_code || '—')}</td><td>${esc(e.department || '—')}</td><td>${fmt(e.join_date)}</td>
      <td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="event.stopPropagation();openSgProfile(${e.id})">Open ›</button></td></tr>`).join('')}
    </tbody></table>` : emptyBox('No employees match.');
}

let _sgProfEid = null, _sgProfTab = 'profile';
async function openSgProfile(eid) {
  _sgProfEid = eid; _sgProfTab = 'profile';
  const emp = _sgEmpList.find(e => e.id === eid) || { name: '' };
  openModal(`<div class="modal-box modal-in" style="max-width:760px">${mhead('Singapore profile: ' + emp.name)}
    <div class="modal-body" style="padding-top:0">
      ${v16Tabs('sgp-tabs', [['profile', 'Profile & Part IV'], ['attendance', 'Attendance'], ['overtime', 'Overtime'], ['restday', 'Rest Days'], ['leave', 'Leave'], ['records', 'Records & Retention']], 'profile', 'sgProfTab')}
      <div id="sgp-body">${loader()}</div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Close</button></div></div>`);
  await sgProfTab('profile');
}
async function sgProfTab(tab) {
  _sgProfTab = tab;
  document.querySelectorAll('#sgp-tabs .v15-tab').forEach(t => {});
  const tabsEl = document.getElementById('sgp-tabs');
  if (tabsEl) tabsEl.outerHTML = v16Tabs('sgp-tabs', [['profile', 'Profile & Part IV'], ['attendance', 'Attendance'], ['overtime', 'Overtime'], ['restday', 'Rest Days'], ['leave', 'Leave'], ['records', 'Records & Retention']], tab, 'sgProfTab');
  const body = document.getElementById('sgp-body');
  body.innerHTML = loader();
  try {
    if (tab === 'profile') body.innerHTML = await sgTabProfile();
    else if (tab === 'attendance') body.innerHTML = await sgTabAttendance();
    else if (tab === 'overtime') body.innerHTML = await sgTabOvertime();
    else if (tab === 'restday') body.innerHTML = await sgTabRestday();
    else if (tab === 'leave') body.innerHTML = await sgTabLeave();
    else if (tab === 'records') body.innerHTML = await sgTabRecords();
  } catch (e) { if (!e.handled) console.error(e); body.innerHTML = emptyBox('Could not load this tab.'); }
}

async function sgTabProfile() {
  const eid = _sgProfEid;
  const p = await apiFetch('GET', `/api/sg/employees/${eid}/profile`, null, false).catch(() => null);
  const w = can('sg.write');
  if (!p || !p.id) {
    return `<div class="warn-box" style="margin-bottom:12px">No Singapore compliance profile yet for this employee.</div>
      ${w ? `<button class="btn btn-primary" onclick="openSgProfileForm(${eid})">+ Add Singapore Profile</button>` : ''}`;
  }
  const eligible = p.effective_part4_eligible;
  return `<div class="kv" style="margin-bottom:10px">
      <div>Part IV eligibility</div><div>${sgChip(eligible, 'Covered', 'Not covered')} ${p.part4_overridden ? '<span class="sg-chip no">manually overridden</span>' : ''}</div>
      <div>Basis</div><div class="sg-kv-sm">${esc(p.part4_basis || '—')}</div>
      <div>Work pass</div><div>${esc((p.work_pass_type || '—').replace(/_/g, ' '))}${p.work_pass_expiry ? ' · expires ' + fmt(p.work_pass_expiry) : ''}</div>
      <div>NRIC</div><div>${p.nric_last4 ? '••• ' + esc(p.nric_last4) + (w ? ` <button class="btn btn-ghost btn-xs" onclick="sgRevealId(${eid})">Reveal</button>` : '') : '—'}</div>
      <div>Classification</div><div>${p.is_workman ? 'Workman' : p.is_manager_or_exec ? 'Manager/Executive' : 'Non-workman, non-manager'}</div>
      <div>Salary basis</div><div>${esc(p.salary_basis || '—')}${p.monthly_basic_salary ? ' · ' + sgMoney(p.monthly_basic_salary) + '/mo' : ''}</div>
      <div>Contractual hours</div><div>${sgDash(p.contractual_hours_per_week)} h/week over ${sgDash(p.working_days_per_week)} day(s)${p.is_shift_worker ? ' · shift worker' : ''}</div>
      <div>Rest day</div><div>${['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][p.rest_day_of_week ?? 0]}</div>
      <div>Date of birth</div><div>${fmt(p.date_of_birth)}</div>
      <div>Gender</div><div>${esc(p.gender || '—')}</div>
      <div>EA coverage</div><div>${sgChip(p.ea_covered, 'Covered by EA', 'Excluded from EA')}${p.ea_coverage_note ? ' · ' + esc(p.ea_coverage_note) : ''}</div>
    </div>
    ${w ? `<button class="btn btn-ghost btn-sm" onclick="openSgProfileForm(${eid})">Edit profile</button>
      <button class="btn btn-ghost btn-sm" onclick="openSgOverrideForm(${eid}, ${eligible ? 1 : 0}, ${p.part4_overridden ? 1 : 0})">Override Part IV</button>` : ''}`;
}
async function sgRevealId(eid) {
  const r = await GET(`/api/sg/employees/${eid}/profile/reveal`);
  toast(`NRIC: ${r.nric || '—'} · Work pass #: ${r.work_pass_number || '—'}`, 'var(--acid)');
}
function openSgProfileForm(eid) {
  const p = {};
  apiFetch('GET', `/api/sg/employees/${eid}/profile`, null, false).then(cur => {
    Object.assign(p, cur || {});
    openModal(`<div class="modal-box modal-in" style="max-width:560px">${mhead('Singapore Compliance Profile')}
      <div class="modal-body">
        <div class="g2">
          <div class="form-group"><label class="form-label">Work pass type</label><select id="spf-wpt" class="form-input">
            ${[['citizen_pr','Citizen / PR'],['employment_pass','Employment Pass'],['s_pass','S Pass'],['work_permit','Work Permit'],['dependant_pass','Dependant Pass'],['other','Other']].map(([k,l])=>opt(k,l,p.work_pass_type||'citizen_pr')).join('')}</select></div>
          <div class="form-group"><label class="form-label">Work pass expiry</label><input id="spf-wpe" type="date" class="form-input" value="${p.work_pass_expiry||''}"/></div>
        </div>
        <div class="g2">
          <div class="form-group"><label class="form-label">NRIC (if citizen/PR)</label><input id="spf-nric" class="form-input" placeholder="S1234567A"/></div>
          <div class="form-group"><label class="form-label">Work pass number</label><input id="spf-wpn" class="form-input"/></div>
        </div>
        <label style="display:flex;gap:8px;align-items:center;font-size:12px;margin-bottom:8px"><input type="checkbox" id="spf-workman" ${p.is_workman?'checked':''}/> Workman</label>
        <label style="display:flex;gap:8px;align-items:center;font-size:12px;margin-bottom:8px"><input type="checkbox" id="spf-mgr" ${p.is_manager_or_exec?'checked':''}/> Manager or executive</label>
        <div class="g2">
          <div class="form-group"><label class="form-label">Salary basis</label><select id="spf-basis" class="form-input">${['monthly','daily','hourly','piece'].map(k=>opt(k,k,p.salary_basis||'monthly')).join('')}</select></div>
          <div class="form-group"><label class="form-label">Monthly basic salary (S$)</label><input id="spf-salary" type="number" step="0.01" class="form-input" value="${p.monthly_basic_salary||''}"/></div>
        </div>
        <div class="g2">
          <div class="form-group"><label class="form-label">Contractual hours/week</label><input id="spf-hrs" type="number" step="0.1" class="form-input" value="${p.contractual_hours_per_week||''}"/></div>
          <div class="form-group"><label class="form-label">Working days/week</label><input id="spf-days" type="number" class="form-input" value="${p.working_days_per_week||5}"/></div>
        </div>
        <div class="g2">
          <div class="form-group"><label class="form-label">Rest day of week</label><select id="spf-rdow" class="form-input">${['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'].map((l,i)=>opt(i,l,p.rest_day_of_week??0)).join('')}</select></div>
          <div class="form-group"><label class="form-label">Date of birth</label><input id="spf-dob" type="date" class="form-input" value="${p.date_of_birth||''}"/></div>
        </div>
        <label style="display:flex;gap:8px;align-items:center;font-size:12px;margin-bottom:8px"><input type="checkbox" id="spf-shift" ${p.is_shift_worker?'checked':''}/> Shift worker</label>
        <div class="g2">
          <div class="form-group"><label class="form-label">Gender</label><input id="spf-gender" class="form-input" value="${esc(p.gender||'')}"/></div>
          <div class="form-group"><label class="form-label">Covered by Employment Act?</label><select id="spf-ea" class="form-input">${opt(1,'Yes',p.ea_covered??1)}${opt(0,'No',p.ea_covered??1)}</select></div>
        </div>
        <div class="form-group"><label class="form-label">EA coverage note (if excluded)</label><input id="spf-eanote" class="form-input" value="${esc(p.ea_coverage_note||'')}"/></div>
      </div>
      <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveSgProfile(${eid})">Save</button></div></div>`);
  });
}
async function saveSgProfile(eid) {
  const body = {
    work_pass_type: val('spf-wpt'), work_pass_expiry: val('spf-wpe') || null,
    is_workman: checked('spf-workman'), is_manager_or_exec: checked('spf-mgr'),
    salary_basis: val('spf-basis'), monthly_basic_salary: parseFloat(val('spf-salary')) || 0,
    contractual_hours_per_week: parseFloat(val('spf-hrs')) || 0, working_days_per_week: parseInt(val('spf-days')) || 5,
    rest_day_of_week: parseInt(val('spf-rdow')) || 0, is_shift_worker: checked('spf-shift'),
    date_of_birth: val('spf-dob') || null, gender: val('spf-gender'),
    ea_covered: val('spf-ea') === '1', ea_coverage_note: val('spf-eanote'),
  };
  if (val('spf-nric')) body.nric = val('spf-nric');
  if (val('spf-wpn')) body.work_pass_number = val('spf-wpn');
  await POST(`/api/sg/employees/${eid}/profile`, body);
  toast('Singapore profile saved'); closeModal(); openSgProfile(eid);
}
function openSgOverrideForm(eid, computedEligible, isOverridden) {
  openModal(`<div class="modal-box modal-in" style="max-width:440px">${mhead('Override Part IV eligibility', 'Use only when the computed classification is wrong for a documented reason. Fully reversible and logged.')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Override to</label><select id="sgo-val" class="form-input">
      <option value="">No override (use computed: ${computedEligible ? 'Covered' : 'Not covered'})</option>
      <option value="1">Covered</option><option value="0">Not covered</option></select></div>
      <div class="form-group"><label class="form-label">Note (required if overriding)</label><textarea id="sgo-note" class="form-input"></textarea></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveSgOverride(${eid})">Save</button></div></div>`);
}
async function saveSgOverride(eid) {
  const v = val('sgo-val');
  await POST(`/api/sg/employees/${eid}/profile`, { part4_override: v === '' ? null : v === '1', part4_override_note: val('sgo-note') });
  toast('Override saved'); closeModal(); openSgProfile(eid);
}

async function sgTabAttendance() {
  const eid = _sgProfEid;
  const end = todayISO(), start = new Date(Date.now() - 29 * 864e5).toISOString().slice(0, 10);
  const d = await GET(`/api/sg/employees/${eid}/attendance?start=${start}&end=${end}`);
  const w = can('sg.write');
  return `<div class="kv" style="margin-bottom:10px"><div>Last 30 days</div><div>${d.total_hours}h total${d.missing_clock_out.length ? ` · ${plural(d.missing_clock_out.length,'day')} missing clock-out` : ''}${d.disputed_days.length ? ` · ${plural(d.disputed_days.length,'day')} disputed` : ''}</div></div>
    ${w ? `<div style="display:flex;gap:8px;margin-bottom:10px"><button class="btn btn-ghost btn-sm" onclick="sgManualPunch(${eid},'clock_in')">+ Clock in</button><button class="btn btn-ghost btn-sm" onclick="sgManualPunch(${eid},'clock_out')">+ Clock out</button></div>` : ''}
    ${d.days.length ? d.days.slice().reverse().map(day => `<div class="sg-flag-row"><span><b>${fmt(day.work_date)}</b> · ${day.worked_hours}h</span><span class="sg-kv-sm">${day.events.map(e => `${e.event_type.replace(/_/g,' ')} ${new Date(e.event_time).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}${e.status==='disputed'?' (disputed)':e.status==='pending_approval'?' (pending)':''}`).join(', ')}</span></div>`).join('') : emptyBox('No attendance events in the last 30 days.')}`;
}
async function sgManualPunch(eid, type) {
  await POST(`/api/sg/employees/${eid}/attendance`, { event_type: type, event_time: new Date().toISOString() });
  toast('Recorded'); sgProfTab('attendance');
}

async function sgTabOvertime() {
  const eid = _sgProfEid;
  const ym = todayISO().slice(0, 7);
  const mo = await GET(`/api/sg/employees/${eid}/overtime/monthly?month=${ym}`);
  const recs = await GET(`/api/sg/overtime?employee_id=${eid}`);
  const w = can('sg.write');
  return `<div class="kv" style="margin-bottom:10px"><div>This month (${ym})</div><div>${mo.total_ot_hours}h of ${mo.monthly_cap_hours}h cap ${mo.exceeds_limit ? '<span class="sg-chip no">over cap</span>' : mo.approaching_limit ? '<span class="sg-chip no">approaching cap</span>' : '<span class="sg-chip yes">within cap</span>'}</div></div>
    ${w ? `<div class="g2" style="margin-bottom:10px"><input id="sgot-date" type="date" class="form-input" value="${todayISO()}"/><button class="btn btn-ghost btn-sm" onclick="sgCalcOvertime(${eid})">Calculate overtime for date</button></div>` : ''}
    ${recs.length ? `<table class="mini-tbl"><thead><tr><th>Date</th><th>Normal/OT hrs</th><th>OT pay</th><th>Status</th>${w?'<th></th>':''}</tr></thead><tbody>
      ${recs.map(r => `<tr><td>${fmt(r.work_date)}</td><td>${r.normal_hours}/${r.ot_hours}</td><td>${sgMoney(r.ot_pay)}</td><td>${badge(r.status)}</td>
      ${w && r.status==='pending' ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="sgOtAction(${r.id},'approve')">Approve</button><button class="btn btn-ghost btn-xs" onclick="sgOtAction(${r.id},'reject')">Reject</button></td>` : w?'<td></td>':''}</tr>`).join('')}
      </tbody></table>` : emptyBox('No overtime records yet for this employee.')}`;
}
async function sgCalcOvertime(eid) { await POST('/api/sg/overtime', { employee_id: eid, work_date: val('sgot-date') }); toast('Overtime calculated'); sgProfTab('overtime'); }
async function sgOtAction(id, act) { await POST(`/api/sg/overtime/${id}/${act}`, {}); toast(act === 'approve' ? 'Approved' : 'Rejected'); sgProfTab('overtime'); }

async function sgTabRestday() {
  const eid = _sgProfEid;
  const recs = await GET(`/api/sg/restday?employee_id=${eid}`);
  const alerts = await GET(`/api/sg/employees/${eid}/restday/alerts`);
  const w = can('sg.write');
  return `${alerts.length ? `<div class="warn-box" style="margin-bottom:10px">${plural(alerts.length,'interval')} exceeded the maximum permitted gap between rest days.</div>` : ''}
    ${w ? `<div class="g2" style="margin-bottom:10px"><input id="sgrd-date" type="date" class="form-input" value="${todayISO()}"/><select id="sgrd-init" class="form-input"><option value="employer">Employer-initiated</option><option value="employee">Employee-initiated</option></select></div>
      <button class="btn btn-ghost btn-sm" style="margin-bottom:10px" onclick="sgCalcRestday(${eid})">Calculate rest-day pay for date</button>` : ''}
    ${recs.length ? `<table class="mini-tbl"><thead><tr><th>Date</th><th>Band</th><th>Pay</th><th>Status</th>${w?'<th></th>':''}</tr></thead><tbody>
      ${recs.map(r => `<tr><td>${fmt(r.work_date)}</td><td>${(r.band||'').replace(/_/g,' ')}</td><td>${sgMoney(r.pay_amount)}</td><td>${badge(r.status)}</td>
      ${w && r.status==='pending' ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="sgRdAction(${r.id},'approve')">Approve</button><button class="btn btn-ghost btn-xs" onclick="sgRdAction(${r.id},'reject')">Reject</button></td>` : w?'<td></td>':''}</tr>`).join('')}
      </tbody></table>` : emptyBox('No rest-day requests yet for this employee.')}`;
}
async function sgCalcRestday(eid) { await POST('/api/sg/restday', { employee_id: eid, work_date: val('sgrd-date'), initiated_by: val('sgrd-init') }); toast('Rest-day pay calculated'); sgProfTab('restday'); }
async function sgRdAction(id, act) { await POST(`/api/sg/restday/${id}/${act}`, {}); toast(act === 'approve' ? 'Approved' : 'Rejected'); sgProfTab('restday'); }

async function sgTabLeave() {
  const eid = _sgProfEid;
  const r = await GET(`/api/sg/employees/${eid}/leave-entitlement`);
  const al = r.annual_leave, sl = r.sick_leave;
  return `<div class="section-label">Statutory annual leave</div>
    ${al.eligible ? `<div class="kv" style="margin-bottom:12px"><div>Entitlement</div><div><b>${al.statutory_entitlement_days} days</b> <span class="sg-kv-sm">(${esc(al.note)})</span></div>
      <div>Service</div><div>${al.months_of_service} month(s)</div></div>` : `<div class="sg-kv-sm" style="margin-bottom:12px">${esc(al.reason || 'Not eligible')}</div>`}
    <div class="section-label">Statutory sick/hospitalisation leave</div>
    ${sl.eligible ? `<div class="kv"><div>Outpatient</div><div><b>${sl.statutory_outpatient_days} days/year</b></div>
      <div>Hospitalisation</div><div><b>${sl.statutory_hospitalisation_days} days/year</b> (inclusive of outpatient)</div></div>`
      : `<div class="sg-kv-sm">${esc(sl.reason || 'Not eligible')}</div>`}
    <div class="sg-kv-sm" style="margin-top:10px">This is the statutory minimum layered over (not replacing) the company's own leave policy — see the Leave page for actual balances.</div>`;
}

async function sgTabRecords() {
  const eid = _sgProfEid;
  const rc = await GET(`/api/sg/employees/${eid}/record-completeness`);
  const ret = await GET(`/api/sg/employees/${eid}/retention`);
  return `<div class="${rc.complete ? 'ok-box' : 'warn-box'}" style="margin-bottom:12px">${rc.complete ? 'Employment record is complete for MOM purposes.' : 'Missing: ' + rc.missing.map(esc).join(', ')}</div>
    <div class="kv" style="margin-bottom:12px"><div>Retention basis</div><div>${ret.basis === 'current' ? 'Current employee' : 'Former employee'}</div>
      ${ret.basis === 'current' ? `<div>Keep records from</div><div>${fmt(ret.keep_from)} onward</div>` : `<div>Retain until</div><div>${fmt(ret.retain_records_until)} ${ret.delete_eligible ? '<span class="sg-chip no">window elapsed</span>' : '<span class="sg-chip yes">within window</span>'}</div>`}</div>
    <button class="btn btn-ghost btn-sm" onclick="sgExportRecord(${eid})">Export employment record</button>`;
}
async function sgExportRecord(eid) {
  const rec = await GET(`/api/sg/employees/${eid}/records-export`);
  v16Download(`employment_record_${eid}.json`, JSON.stringify(rec, null, 2));
  toast('Record exported');
}

// ════════════════════════════════════════════════════════════════════════════
// MODULE B - ATTENDANCE & DEVICES (admin/HR view of devices, logs, corrections queue)
// ════════════════════════════════════════════════════════════════════════════
registerPage('sgattendance', 'Attendance & Devices', renderSgAttendance);
async function renderSgAttendance() {
  const area = document.getElementById('page-area');
  const devices = await GET('/api/sg/devices');
  const logs = await GET('/api/sg/device-logs');
  const wd = can('sg.devices.manage');
  area.innerHTML = `<div style="max-width:1100px" class="fade-up">
    ${pageHead('Attendance & Devices', 'Clock-in devices (biometric, RFID, PIN, kiosk, mobile) feed attendance events through a single authenticated webhook. Edit attendance for a specific employee from their SG Profile page.',
      wd ? `<button class="btn btn-primary" onclick="openDeviceForm()">+ Register device</button>` : '')}
    <div class="card" style="margin-bottom:16px"><div class="card-head"><span class="card-title">Devices</span></div>
      ${devices.length ? `<table class="tbl"><thead><tr><th>Code</th><th>Type</th><th>Name</th><th>Location</th><th>Status</th><th>Last seen</th>${wd?'<th></th>':''}</tr></thead><tbody>
      ${devices.map(d => `<tr><td class="sg-rule-key">${esc(d.device_code)}</td><td>${esc(d.device_type)}</td><td>${esc(d.name||'—')}</td><td>${esc(d.location||'—')}</td>
        <td>${sgChip(d.active, 'Active', 'Disabled')}</td><td>${d.last_seen_at ? relTime(d.last_seen_at) : 'Never'}</td>
        ${wd ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="toggleDevice(${d.id},${d.active?0:1})">${d.active?'Disable':'Enable'}</button></td>` : ''}</tr>`).join('')}
      </tbody></table>` : emptyBox('No devices registered yet.')}</div>
    <div class="card"><div class="card-head"><span class="card-title">Recent device events</span></div>
      ${logs.length ? `<table class="mini-tbl"><thead><tr><th>Time</th><th>Device</th><th>Result</th></tr></thead><tbody>
      ${logs.slice(0,50).map(l => `<tr><td>${fmt(l.created_at)}</td><td class="sg-rule-key">${esc(l.device_code)}</td><td>${l.processed ? '<span class="sg-chip yes">processed</span>' : `<span class="sg-chip no">failed</span> <span class="sg-kv-sm">${esc(l.error||'')}</span>`}</td></tr>`).join('')}
      </tbody></table>` : emptyBox('No device events logged yet.')}</div></div>`;
}
function openDeviceForm() {
  openModal(`<div class="modal-box modal-in" style="max-width:420px">${mhead('Register device')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Device code</label><input id="dvf-code" class="form-input" placeholder="MAIN-ENTRANCE-01"/></div>
    <div class="form-group"><label class="form-label">Type</label><select id="dvf-type" class="form-input">${['biometric','rfid','pin','kiosk','mobile'].map(k=>opt(k,k,'biometric')).join('')}</select></div>
    <div class="form-group"><label class="form-label">Name</label><input id="dvf-name" class="form-input"/></div>
    <div class="form-group"><label class="form-label">Location</label><input id="dvf-loc" class="form-input"/></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveDevice()">Register</button></div></div>`);
}
async function saveDevice() {
  const r = await POST('/api/sg/devices', { device_code: val('dvf-code'), device_type: val('dvf-type'), name: val('dvf-name'), location: val('dvf-loc') });
  closeModal();
  openModal(`<div class="modal-box modal-in" style="max-width:440px">${mhead('Device registered', 'Store this API key now - it is shown only once.')}
    <div class="modal-body"><div class="form-group"><label class="form-label">X-Device-Key header value</label><input class="form-input" readonly value="${esc(r.api_key)}" onclick="this.select()"/></div>
    <div class="sg-kv-sm">${esc(r.note)}</div></div>
    <div class="modal-foot"><button class="btn btn-primary" onclick="closeModal();refreshCurrentPage()">Done</button></div></div>`);
}
async function toggleDevice(id, active) { await PATCH(`/api/sg/devices/${id}`, { active: !!active }); toast(active ? 'Device enabled' : 'Device disabled'); refreshCurrentPage(); }

// ════════════════════════════════════════════════════════════════════════════
// MODULE C/D/E - OVERTIME & REST-DAY APPROVAL QUEUES (cross-employee)
// ════════════════════════════════════════════════════════════════════════════
let _sgOtTab = 'overtime';
registerPage('sgovertime', 'Overtime & Rest Days', renderSgOvertime);
async function renderSgOvertime() {
  const area = document.getElementById('page-area');
  area.innerHTML = `<div style="max-width:1100px" class="fade-up">
    ${pageHead('Overtime & Rest-Day Approvals', 'Every record keeps the rule version used to calculate it, so a later change to the overtime multiplier or rest-day pay table never silently rewrites history.')}
    ${v16Tabs('sgot-tabs', [['overtime','Overtime'],['restday','Rest Days']], _sgOtTab, 'sgOtMainTab')}
    <div id="sgot-area">${loader()}</div></div>`;
  await sgOtMainTab(_sgOtTab);
}
async function sgOtMainTab(tab) {
  _sgOtTab = tab;
  const tabsEl = document.getElementById('sgot-tabs');
  if (tabsEl) tabsEl.outerHTML = v16Tabs('sgot-tabs', [['overtime','Overtime'],['restday','Rest Days']], tab, 'sgOtMainTab');
  const area = document.getElementById('sgot-area');
  const w = can('sg.write');
  if (tab === 'overtime') {
    const recs = await GET('/api/sg/overtime?status=pending');
    const all = await GET('/api/sg/overtime');
    area.innerHTML = `<div class="card"><div class="card-head"><span class="card-title">Pending approval (${recs.length})</span></div>
      ${recs.length ? `<table class="tbl"><thead><tr><th>Employee</th><th>Date</th><th>Normal/OT hrs</th><th>OT pay</th>${w?'<th></th>':''}</tr></thead><tbody>
      ${recs.map(r => `<tr><td>${esc(r.employee_name)}</td><td>${fmt(r.work_date)}</td><td>${r.normal_hours}/${r.ot_hours}</td><td>${sgMoney(r.ot_pay)}</td>
      ${w ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="sgOtAction(${r.id},'approve')">Approve</button><button class="btn btn-ghost btn-xs" onclick="sgOtAction(${r.id},'reject')">Reject</button><button class="btn btn-ghost btn-xs" onclick="sgOtExempt(${r.id})">Exempt</button></td>` : ''}</tr>`).join('')}
      </tbody></table>` : emptyBox('Nothing is waiting on approval.')}</div>
      <div class="card" style="margin-top:14px"><div class="card-head"><span class="card-title">All overtime records</span></div>
      ${all.length ? `<table class="mini-tbl"><thead><tr><th>Employee</th><th>Date</th><th>OT pay</th><th>Status</th><th>Payment</th>${w?'<th></th>':''}</tr></thead><tbody>
      ${all.map(r => `<tr><td>${esc(r.employee_name)}</td><td>${fmt(r.work_date)}</td><td>${sgMoney(r.ot_pay)}</td><td>${badge(r.status)}</td><td>${badge(r.payment_status||'unpaid')}</td>
      ${w && r.status==='approved' && r.payment_status!=='paid' ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="sgOtAction(${r.id},'mark-paid')">Mark paid</button></td>` : w?'<td></td>':''}</tr>`).join('')}
      </tbody></table>` : emptyBox('No overtime records yet.')}</div>`;
  } else {
    const recs = await GET('/api/sg/restday?status=pending');
    const all = await GET('/api/sg/restday');
    area.innerHTML = `<div class="card"><div class="card-head"><span class="card-title">Pending approval (${recs.length})</span></div>
      ${recs.length ? `<table class="tbl"><thead><tr><th>Employee</th><th>Date</th><th>Band</th><th>Pay</th>${w?'<th></th>':''}</tr></thead><tbody>
      ${recs.map(r => `<tr><td>${esc(r.employee_name)}</td><td>${fmt(r.work_date)}</td><td>${(r.band||'').replace(/_/g,' ')}</td><td>${sgMoney(r.pay_amount)}</td>
      ${w ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="sgRdAction(${r.id},'approve')">Approve</button><button class="btn btn-ghost btn-xs" onclick="sgRdAction(${r.id},'reject')">Reject</button></td>` : ''}</tr>`).join('')}
      </tbody></table>` : emptyBox('Nothing is waiting on approval.')}</div>
      <div class="card" style="margin-top:14px"><div class="card-head"><span class="card-title">All rest-day requests</span></div>
      ${all.length ? `<table class="mini-tbl"><thead><tr><th>Employee</th><th>Date</th><th>Band</th><th>Pay</th><th>Status</th></tr></thead><tbody>
      ${all.map(r => `<tr><td>${esc(r.employee_name)}</td><td>${fmt(r.work_date)}</td><td>${(r.band||'').replace(/_/g,' ')}</td><td>${sgMoney(r.pay_amount)}</td><td>${badge(r.status)}</td></tr>`).join('')}
      </tbody></table>` : emptyBox('No rest-day requests yet.')}</div>`;
  }
}
function sgOtExempt(id) {
  askNote({ title: 'Exempt from overtime pay', sub: 'Use only where an MOM exemption genuinely applies. Logged with your note.', label: 'Exemption reason', required: true, confirm: 'Exempt' }, async (note) => {
    await POST(`/api/sg/overtime/${id}/exempt`, { reason: note }); closeModal(); toast('Marked exempt'); sgOtMainTab('overtime');
  });
}

// ════════════════════════════════════════════════════════════════════════════
// MODULE F - SG PUBLIC HOLIDAYS (separate calendar from the generic company Holidays page)
// ════════════════════════════════════════════════════════════════════════════
let _sgHolYear = new Date().getFullYear();
registerPage('sgholidays', 'SG Public Holidays', renderSgHolidays);
async function renderSgHolidays() {
  const area = document.getElementById('page-area');
  const list = await GET(`/api/sg/holidays?year=${_sgHolYear}`);
  const w = can('sg.write');
  area.innerHTML = `<div style="max-width:900px" class="fade-up">
    ${pageHead('Singapore Public Holiday Calendar', 'MOM gazettes 11 public holidays a year. Four are fixed-date and seeded automatically; the rest follow the lunar/Islamic calendars and an admin must confirm or correct the exact date each year before it is relied on for holiday-pay calculations.',
      `<button class="btn btn-ghost btn-sm" onclick="_sgHolYear--;renderSgHolidays()">‹ ${_sgHolYear-1}</button><button class="btn btn-ghost btn-sm" onclick="_sgHolYear++;renderSgHolidays()">${_sgHolYear+1} ›</button>${w?`<button class="btn btn-primary" onclick="openSgHolidayForm()">+ Add holiday</button>`:''}`)}
    <div class="card"><div class="card-head"><span class="card-title">${_sgHolYear}: ${plural(list.length,'holiday')} on file (of 11 gazetted)</span></div>
    ${list.length ? `<table class="tbl"><thead><tr><th>Date</th><th>Name</th><th>Gazetted</th><th>Locked</th>${w?'<th></th>':''}</tr></thead><tbody>
      ${list.map(h => `<tr><td style="font-weight:700">${fmt(h.holiday_date)}</td><td>${esc(h.name)}</td><td>${sgChip(h.gazetted,'Gazetted','Draft')}</td><td>${h.locked?'🔒':'—'}</td>
      ${w ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="openSgHolidayForm(${h.id},'${h.holiday_date}','${jsq(unesc(h.name))}',${h.locked})">Edit</button>${!h.locked?`<button class="btn btn-ghost btn-xs" onclick="deleteSgHoliday(${h.id})">✕</button>`:''}</td>` : ''}</tr>`).join('')}
      </tbody></table>` : emptyBox('No holidays on file for this year yet.')}</div></div>`;
}
function openSgHolidayForm(id = null, d = '', name = '', locked = 0) {
  openModal(`<div class="modal-box modal-in" style="max-width:420px">${mhead(id ? 'Edit holiday' : 'Add holiday')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Date</label><input id="sgh-date" type="date" class="form-input" value="${d}"/></div>
    <div class="form-group"><label class="form-label">Name</label><input id="sgh-name" class="form-input" value="${esc(name)}" placeholder="Chinese New Year (Day 1)"/></div>
    ${id ? `<label style="display:flex;gap:8px;align-items:center;font-size:12px"><input type="checkbox" id="sgh-lock" ${locked?'checked':''}/> Lock this calendar (prevents further edits/deletes)</label>` : ''}</div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveSgHoliday(${id||'null'})">Save</button></div></div>`);
}
async function saveSgHoliday(id) {
  const body = { holiday_date: val('sgh-date'), name: val('sgh-name') };
  if (id) { body.force = true; if (document.getElementById('sgh-lock')) body.locked = checked('sgh-lock'); await PATCH(`/api/sg/holidays/${id}`, body); }
  else await POST('/api/sg/holidays', body);
  closeModal(); toast('Holiday saved'); _sgHolYear = parseInt(body.holiday_date.slice(0,4)) || _sgHolYear; refreshCurrentPage();
}
async function deleteSgHoliday(id) { if (!confirm('Delete this holiday?')) return; await DELETE(`/api/sg/holidays/${id}`); toast('Deleted'); refreshCurrentPage(); }

// ════════════════════════════════════════════════════════════════════════════
// MODULE I - PAYSLIPS
// ════════════════════════════════════════════════════════════════════════════
registerPage('sgpayslips', 'Payslips', renderSgPayslips);
async function renderSgPayslips() {
  const area = document.getElementById('page-area');
  const list = await GET('/api/sg/payslips');
  const w = can('sg.write');
  area.innerHTML = `<div style="max-width:1100px" class="fade-up">
    ${pageHead('Itemised Payslips', 'Pulls already-approved overtime, rest-day and public-holiday pay into one itemised, printable payslip - this is not a full payroll/CPF engine.', w ? `<button class="btn btn-primary" onclick="openPayslipForm()">+ Generate payslip</button>` : '')}
    <div class="card">${list.length ? `<table class="tbl"><thead><tr><th>Employee</th><th>Period</th><th>Net pay</th><th>Status</th><th></th></tr></thead><tbody>
      ${list.map(p => `<tr><td>${esc(p.employee_name)}</td><td>${fmt(p.period_start)} – ${fmt(p.period_end)}</td><td>${sgMoney(p.net_pay)}</td><td>${badge(p.status)}</td>
      <td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="viewSgPayslip(${p.id})">View</button>${w && p.status!=='issued' ? `<button class="btn btn-ghost btn-xs" onclick="sendSgPayslip(${p.id})">Send</button>` : ''}</td></tr>`).join('')}
      </tbody></table>` : emptyBox('No payslips generated yet.')}</div></div>`;
}
function openPayslipForm() {
  openModal(`<div class="modal-box modal-in" style="max-width:480px">${mhead('Generate payslip')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Employee</label><select id="pf-emp" class="form-input">${_sgEmpList.length?_sgEmpList.map(e=>opt(e.id,esc(e.name))).join(''):''}</select></div>
    <div class="g2"><div class="form-group"><label class="form-label">Period start</label><input id="pf-start" type="date" class="form-input"/></div><div class="form-group"><label class="form-label">Period end</label><input id="pf-end" type="date" class="form-input"/></div></div>
    <div class="form-group"><label class="form-label">Payment date</label><input id="pf-pd" type="date" class="form-input"/></div>
    <div class="g2"><div class="form-group"><label class="form-label">Allowances (S$)</label><input id="pf-allow" type="number" step="0.01" class="form-input" value="0"/></div><div class="form-group"><label class="form-label">Deductions (S$)</label><input id="pf-ded" type="number" step="0.01" class="form-input" value="0"/></div></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="savePayslip()">Generate</button></div></div>`);
  if (!_sgEmpList.length) GET('/api/employees').then(l => { _sgEmpList = l; const s = document.getElementById('pf-emp'); if (s) s.innerHTML = l.map(e => opt(e.id, esc(e.name))).join(''); });
}
async function savePayslip() {
  await POST('/api/sg/payslips', { employee_id: parseInt(val('pf-emp')), period_start: val('pf-start'), period_end: val('pf-end'),
    payment_date: val('pf-pd') || null, allowances: parseFloat(val('pf-allow')) || 0, deductions: parseFloat(val('pf-ded')) || 0 });
  closeModal(); toast('Payslip generated'); refreshCurrentPage();
}
async function viewSgPayslip(id) { const r = await GET(`/api/sg/payslips/${id}/html`); v16OpenHtml(unesc(r.html)); }
async function sendSgPayslip(id) { const r = await POST(`/api/sg/payslips/${id}/send`, {}); toast(r.delivered_to ? `Sent to ${r.delivered_to}` : 'Marked issued (no email on file)'); refreshCurrentPage(); }

// ════════════════════════════════════════════════════════════════════════════
// MODULE K - COMPLIANCE RULES ENGINE (admin only)
// ════════════════════════════════════════════════════════════════════════════
registerPage('sgrules', 'Compliance Rules', renderSgRules);
async function renderSgRules() {
  const area = document.getElementById('page-area');
  const rules = await GET('/api/sg/rules');
  area.innerHTML = `<div style="max-width:1000px" class="fade-up">
    ${pageHead('Singapore Compliance Rules', 'Every MOM figure used anywhere in this module lives here, versioned with an effective-date range and a source link. Editing a rule creates a new version from the effective date forward - it never rewrites a calculation already made under an earlier version.')}
    ${rules.map(r => `<div class="sg-rule-card"><div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
      <div><span class="sg-rule-key">${esc(r.rule_key)}</span> <span class="sg-kv-sm">v${r.version} · effective ${fmt(r.effective_from)}${r.effective_to?' to '+fmt(r.effective_to):''}</span>
      <div style="font-size:12px;margin-top:4px">${esc(r.description||'')}</div>
      <div class="sg-kv-sm" style="margin-top:4px">${r.source ? `<a href="${esc(r.source)}" target="_blank" rel="noopener">Source ↗</a> · ` : ''}category: ${esc(r.employee_category||'all')} · method: ${esc(r.calc_method||'—')}</div>
      <pre style="font-size:11px;background:var(--s3);padding:8px;border-radius:6px;margin-top:6px;white-space:pre-wrap">${esc(JSON.stringify(r.params, null, 2))}</pre></div>
      <div style="display:flex;flex-direction:column;gap:6px"><button class="btn btn-ghost btn-xs" onclick="openSgRuleForm('${r.rule_key}', ${esc(JSON.stringify(JSON.stringify(r.params)))})">New version</button>
      <button class="btn btn-ghost btn-xs" onclick="viewSgRuleHistory('${r.rule_key}')">History</button></div></div></div>`).join('')}
  </div>`;
}
function openSgRuleForm(ruleKey, paramsJson) {
  openModal(`<div class="modal-box modal-in" style="max-width:520px">${mhead('New rule version: ' + ruleKey, 'Creates a new, separately versioned rule effective from the date below. Earlier calculations keep their original version.')}
    <div class="modal-body"><div class="form-group"><label class="form-label">Params (JSON)</label><textarea id="srf-params" class="form-input" style="font-family:monospace;min-height:120px">${esc(paramsJson)}</textarea></div>
    <div class="form-group"><label class="form-label">Effective from</label><input id="srf-eff" type="date" class="form-input" value="${todayISO()}"/></div>
    <div class="form-group"><label class="form-label">Change note</label><textarea id="srf-note" class="form-input" placeholder="Why this value changed, and per what source"></textarea></div></div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="saveSgRule('${ruleKey}')">Save new version</button></div></div>`);
}
async function saveSgRule(ruleKey) {
  let params;
  try { params = JSON.parse(val('srf-params')); } catch { return toast('Params must be valid JSON', 'var(--rose)'); }
  await POST('/api/sg/rules', { rule_key: ruleKey, params, effective_from: val('srf-eff'), note: val('srf-note') });
  closeModal(); toast('New rule version created'); refreshCurrentPage();
}
async function viewSgRuleHistory(ruleKey) {
  const h = await GET(`/api/sg/rules/${ruleKey}/history`);
  openModal(`<div class="modal-box modal-in" style="max-width:560px">${mhead('History: ' + ruleKey)}
    <div class="modal-body">${h.length ? h.map(r => `<div class="sg-flag-row"><span>v${r.version} · ${fmt(r.effective_from)}${r.effective_to?' – '+fmt(r.effective_to):' – current'}</span><span class="sg-kv-sm">${esc(r.changed_by_name||'')} · ${esc(r.change_note||'')}</span></div>`).join('') : emptyBox('No history yet.')}</div>
    <div class="modal-foot"><button class="btn btn-ghost" onclick="closeModal()">Close</button></div></div>`);
}

// ════════════════════════════════════════════════════════════════════════════
// EMPLOYEE SELF-SERVICE: "My SG Compliance"
// ════════════════════════════════════════════════════════════════════════════
registerPage('mysgc', 'My SG Compliance', renderMySgc);
async function renderMySgc() {
  const area = document.getElementById('page-area');
  const [att, lv, slips] = await Promise.all([
    GET(`/api/my/sg/attendance?start=${new Date(Date.now()-13*864e5).toISOString().slice(0,10)}&end=${todayISO()}`),
    GET('/api/my/sg/leave-entitlement'),
    GET('/api/my/sg/payslips'),
  ]);
  area.innerHTML = `<div style="max-width:900px" class="fade-up">
    ${pageHead('My Singapore Compliance', 'Clock in/out, see your statutory leave entitlement and download your payslips.',
      `<button class="btn btn-ghost" onclick="mySgPunch('clock_in')">Clock in</button><button class="btn btn-primary" onclick="mySgPunch('clock_out')">Clock out</button>`)}
    <div class="v15-grid2">
      <div class="card"><div class="card-head"><span class="card-title">Last 14 days (${att.total_hours}h)</span></div>
        <div class="card-body">${att.days.length ? att.days.slice().reverse().map(d => `<div class="sg-flag-row"><span>${fmt(d.work_date)}</span><span class="sg-kv-sm">${d.worked_hours}h</span></div>`).join('') : emptyBox('No attendance yet.')}</div></div>
      <div class="card"><div class="card-head"><span class="card-title">Statutory leave entitlement</span></div>
        <div class="card-body">
          ${lv.annual_leave.eligible ? `<div class="sg-flag-row"><span>Annual leave</span><span class="sg-kv-sm">${lv.annual_leave.statutory_entitlement_days} days</span></div>` : `<div class="sg-kv-sm">Annual leave: ${esc(lv.annual_leave.reason||'')}</div>`}
          ${lv.sick_leave.eligible ? `<div class="sg-flag-row"><span>Sick leave</span><span class="sg-kv-sm">${lv.sick_leave.statutory_outpatient_days}d outpatient</span></div><div class="sg-flag-row"><span>Hospitalisation leave</span><span class="sg-kv-sm">${lv.sick_leave.statutory_hospitalisation_days}d</span></div>` : `<div class="sg-kv-sm">Sick leave: ${esc(lv.sick_leave.reason||'')}</div>`}
        </div></div>
    </div>
    <div class="card" style="margin-top:14px"><div class="card-head"><span class="card-title">My payslips</span></div>
      ${slips.length ? `<table class="mini-tbl"><thead><tr><th>Period</th><th>Net pay</th><th>Status</th><th></th></tr></thead><tbody>
      ${slips.map(p => `<tr><td>${fmt(p.period_start)} – ${fmt(p.period_end)}</td><td>${sgMoney(p.net_pay)}</td><td>${badge(p.status)}</td><td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="viewMySgPayslip(${p.id})">View</button></td></tr>`).join('')}
      </tbody></table>` : emptyBox('No payslips yet.')}</div></div>`;
}
async function mySgPunch(type) {
  try { await POST('/api/my/sg/attendance', { event_type: type, event_time: new Date().toISOString() }); toast(type === 'clock_in' ? 'Clocked in' : 'Clocked out'); refreshCurrentPage(); }
  catch (e) { if (!e.handled) console.error(e); }
}
async function viewMySgPayslip(id) { const r = await GET(`/api/my/sg/payslips/${id}/html`); v16OpenHtml(unesc(r.html)); }
