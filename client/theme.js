// ════════════════════════════════════════════════════════════════════════
// Vendora AI, design round 3: theme layer
// Loaded after modules.js, modules2.js and sgc.js, so its stylesheet is the last one in the cascade.
//   1. Outline icon set (VIcon) and new navigation icons
//   2. Styles for the expanding icon rail, top bar, pastel tiles, pills and module components
//   3. Sidebar behaviour: hover or keyboard focus expands the rail, the pin button keeps it open
//   4. Top bar: account chip with name and role
//   5. Status pills without glyph prefixes, filled stage pills, icons instead of emoji in buttons
// ════════════════════════════════════════════════════════════════════════

// ── 1. Icons: 24px grid, 1.7 stroke, round caps and joins (drawn in the Lucide outline style, ISC licence) ──
const VICONS = {
  grid: '<rect x="3" y="3" width="7.5" height="7.5" rx="2.2"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="2.2"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="2.2"/><circle cx="17.25" cy="17.25" r="3.75"/>',
  building: '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4M10 10h4M10 14h4M10 18h4"/>',
  briefcase: '<rect x="2" y="7" width="20" height="14" rx="2.5"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/><path d="M2 13h20"/><path d="M11 13v1.5h2V13"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  chat: '<path d="M14 9a2 2 0 0 1-2 2H6l-4 4V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2z"/><path d="M18 9h2a2 2 0 0 1 2 2v11l-4-4h-6a2 2 0 0 1-2-2v-1"/>',
  kanban: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 7v7M12 7v4M16 7v9"/>',
  fileCheck: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="m9 15 2 2 4-4"/>',
  clipboardCheck: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="m9 14 2 2 4-4"/>',
  userSearch: '<circle cx="10" cy="7" r="4"/><path d="M10.3 15H7a4 4 0 0 0-4 4v2"/><circle cx="17" cy="17" r="3"/><path d="m21 21-1.9-1.9"/>',
  idCard: '<rect x="2" y="5" width="20" height="14" rx="2.5"/><circle cx="9" cy="11" r="2"/><path d="M6.17 15a3 3 0 0 1 5.66 0"/><path d="M15 10h3M15 14h3"/>',
  userPlus: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M19 8v6M22 11h-6"/>',
  userMinus: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 11h-6"/>',
  plane: '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>',
  calendar: '<rect x="3" y="4" width="18" height="18" rx="3"/><path d="M8 2v4M16 2v4M3 10h18"/>',
  calendarDays: '<rect x="3" y="4" width="18" height="18" rx="3"/><path d="M8 2v4M16 2v4M3 10h18"/><path d="M8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01M16 18h.01"/>',
  calendarCheck: '<rect x="3" y="4" width="18" height="18" rx="3"/><path d="M8 2v4M16 2v4M3 10h18"/><path d="m9 16 2 2 4-4"/>',
  mapPin: '<path d="M20 10c0 5-5.5 10.2-7.4 11.8a1 1 0 0 1-1.2 0C9.5 20.2 4 15 4 10a8 8 0 0 1 16 0"/><circle cx="12" cy="10" r="3"/>',
  clock: '<circle cx="12" cy="12" r="9.5"/><path d="M12 7v5l3.5 2"/>',
  timer: '<path d="M10 2h4M12 14l3-3"/><circle cx="12" cy="14" r="8"/>',
  receipt: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M16 8h-6a2 2 0 1 0 0 4h4a2 2 0 1 1 0 4H8"/><path d="M12 17.5v-11"/>',
  chartLine: '<path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/>',
  chartBar: '<path d="M3 3v18h18"/><path d="M18 17V9M13 17V5M8 17v-3"/>',
  settings: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  sliders: '<path d="M21 4h-7M10 4H3M21 12h-9M8 12H3M21 20h-5M12 20H3M14 2v4M8 10v4M16 18v4"/>',
  userCog: '<circle cx="9" cy="7" r="4"/><path d="M3 21v-2a4 4 0 0 1 4-4h4.5"/><circle cx="18" cy="17" r="2.5"/><path d="M18 13v1.5M18 19.5V21M14 17h1.5M20.5 17H22"/>',
  mail: '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
  history: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  send: '<path d="M14.54 21.69a.5.5 0 0 0 .94-.03l6.5-19a.5.5 0 0 0-.64-.64l-19 6.5a.5.5 0 0 0-.02.94l7.93 3.18a2 2 0 0 1 1.11 1.11z"/><path d="m21.85 2.15-10.94 10.94"/>',
  userCircle: '<circle cx="12" cy="12" r="9.5"/><circle cx="12" cy="10" r="3"/><path d="M7 19.66V19a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v.66"/>',
  gauge: '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
  userCheck: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m16 11 2 2 4-4"/>',
  alarmCheck: '<circle cx="12" cy="13" r="8"/><path d="M5 3 2 6M22 6l-3-3M6.38 18.7 4 21M17.64 18.67 20 21"/><path d="m9 13 2 2 4-4"/>',
  hourglass: '<path d="M5 22h14M5 2h14"/><path d="M17 22v-4.17a2 2 0 0 0-.59-1.42L12 12l-4.41 4.41A2 2 0 0 0 7 17.83V22"/><path d="M7 2v4.17a2 2 0 0 0 .59 1.42L12 12l4.41-4.41A2 2 0 0 0 17 6.17V2"/>',
  flag: '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><path d="M4 22v-7"/>',
  wallet: '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
  scale: '<path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10M12 3v18M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/>',
  bell: '<path d="M10.27 21a2 2 0 0 0 3.46 0"/><path d="M3.26 15.33A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.67C19.41 13.96 18 12.5 18 8A6 6 0 0 0 6 8c0 4.5-1.41 5.96-2.74 7.33"/>',
  search: '<circle cx="11" cy="11" r="7.5"/><path d="m21 21-4.3-4.3"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h10"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  panelLeft: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v18"/><path d="m14 9 3 3-3 3"/>',
  panelLeftClose: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v18"/><path d="m16 15-3-3 3-3"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5"/><path d="M12 3v12"/>',
  eye: '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
  clipboard: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>',
  video: '<path d="m16 13 5.22 3.48a.5.5 0 0 0 .78-.42V7.89a.5.5 0 0 0-.76-.43L16 10.5"/><rect x="2" y="6" width="14" height="12" rx="2.5"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
  arrowRight: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  arrowUpRight: '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
  arrowDownRight: '<path d="m7 7 10 10"/><path d="M17 7v10H7"/>',
  bolt: '<path d="M13 10V3L4 14h7v7l9-11h-7z"/>',
  sparkle: '<path d="M9.94 15.5A2 2 0 0 0 8.5 14.06l-6.13-1.58a.5.5 0 0 1 0-.96L8.5 9.94A2 2 0 0 0 9.94 8.5l1.58-6.13a.5.5 0 0 1 .96 0L14.06 8.5A2 2 0 0 0 15.5 9.94l6.13 1.58a.5.5 0 0 1 0 .96L15.5 14.06a2 2 0 0 0-1.44 1.44l-1.58 6.13a.5.5 0 0 1-.96 0z"/>',
  target: '<circle cx="12" cy="12" r="9.5"/><circle cx="12" cy="12" r="5.5"/><circle cx="12" cy="12" r="1.5"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
};
function VIcon(name, size = 20, attrs = '') {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${attrs}>${VICONS[name] || ''}</svg>`;
}
window.VIcon = VIcon;

const NAV_ICONS = {
  dashboard: 'grid', vendors: 'building', requirements: 'briefcase', candidates: 'users', interviews: 'chat',
  pipeline: 'kanban', offers: 'fileCheck', requisitions: 'clipboardCheck', talent: 'userSearch',
  employees: 'idCard', onboarding: 'userPlus', offboarding: 'userMinus', leave: 'plane', holidays: 'calendarDays',
  placements: 'mapPin', timesheets: 'clock', invoices: 'receipt', analytics: 'chartLine', reports: 'chartBar',
  settings: 'settings', users: 'userCog', adminsettings: 'sliders', templates: 'mail', audit: 'history',
  privacy: 'shield', outbox: 'send', myprofile: 'userCircle', mytimesheets: 'timer', mysgc: 'calendarCheck',
  sgdashboard: 'gauge', sgemployees: 'userCheck', sgattendance: 'alarmCheck', sgovertime: 'hourglass',
  sgholidays: 'flag', sgpayslips: 'wallet', sgrules: 'scale',
};

// ── 2. Styles ──
(function themeStyles() {
  const st = document.createElement('style');
  st.id = 'theme-round3';
  st.textContent = `
  /* Expanding icon rail (tablet and desktop). The phone drawer below 600 px keeps its own rules. */
  .sidebar .brand-text,.sidebar .nav-label,.sidebar .rail-label,.sidebar .side-user-text,.sidebar .nav-sec-btn > *{transition:opacity .16s ease}
  #app-sidebar > *{flex-shrink:0}
  .nav-sec-btn{position:relative;height:28px;margin:10px 0 2px !important;padding:0 12px !important;font-size:10px !important;font-weight:600 !important;letter-spacing:.08em !important;color:var(--t4) !important;white-space:nowrap}
  .nav-sec-btn:hover{color:var(--t2) !important;background:none}
  .side-foot{margin-top:auto;padding-top:10px;border-top:1px solid var(--b2);display:grid;gap:2px}
  .rail-btn{display:flex;align-items:center;gap:12px;width:100%;height:44px;padding:0 12px;border:0;border-radius:13px;background:none;cursor:pointer;color:var(--t3);font-size:13px;font-weight:500;text-align:left;white-space:nowrap;transition:background .15s,color .15s}
  .rail-btn:hover{background:var(--s3);color:var(--t)}
  .rail-btn svg{width:20px;height:20px;flex-shrink:0}
  .rail-btn.rail-logout{color:var(--rose)}
  .rail-btn.rail-logout:hover{background:var(--rdim);color:var(--rose)}
  .side-user{display:flex;align-items:center;gap:10px;padding:5px !important;border-radius:13px;cursor:pointer;white-space:nowrap}
  .side-user:hover{background:var(--s3) !important}
  .side-user .ava-sm{width:38px !important;height:38px !important;font-size:14px !important}
  .side-user-text{min-width:0;overflow:hidden}
  .side-user-text > div{overflow:hidden;text-overflow:ellipsis}
  @media (min-width: 601px) {
    #app-sidebar{position:fixed;top:14px;bottom:14px;left:14px;width:76px;border-radius:24px;padding:16px 14px 12px;box-shadow:var(--shadow);z-index:300;overflow-x:hidden;overflow-y:auto;scrollbar-width:none;transition:width .24s cubic-bezier(.2,.8,.2,1),box-shadow .24s}
    #app-sidebar::-webkit-scrollbar{display:none}
    #app-sidebar.expanded{width:252px;box-shadow:var(--shadow-lg)}
    #root.nav-pinned #app-sidebar{box-shadow:var(--shadow)}
    #root > .main{margin-left:104px;transition:margin-left .24s cubic-bezier(.2,.8,.2,1)}
    #root.nav-pinned > .main{margin-left:280px}
    #app-sidebar:not(.expanded) .brand-text,#app-sidebar:not(.expanded) .nav-label,#app-sidebar:not(.expanded) .rail-label,
    #app-sidebar:not(.expanded) .side-user-text,#app-sidebar:not(.expanded) .nav-sec-btn > *{opacity:0;pointer-events:none}
    #app-sidebar:not(.expanded) .nav-sec-btn::after{content:'';position:absolute;left:10px;right:10px;top:50%;height:1px;background:var(--b)}
    #app-sidebar:not(.expanded) .nav-badge{position:absolute;top:8px;left:30px;width:9px;height:9px;min-width:0;padding:0 !important;font-size:0;line-height:0;border-radius:50%;background:currentColor !important;box-shadow:0 0 0 2px #fff}
    #app-sidebar:not(.expanded) .nav-item.active .nav-badge{box-shadow:0 0 0 2px var(--lime)}
  }
  @media (max-width: 600px) {
    #app-sidebar{border-radius:0 24px 24px 0}
    .topbar .uc-text{display:none}
  }
  .brand{border-bottom:0 !important}
  .brand-text > div:last-child{font-size:9px !important;letter-spacing:.08em !important;color:var(--t4) !important}

  /* Top bar */
  .tb-div{display:none !important}
  #breadcrumb{font-family:var(--font) !important;font-size:13px !important;font-weight:500 !important;color:var(--t3) !important;white-space:nowrap}
  .nav-toggle{box-shadow:none}
  #notif-dot{background:var(--rose) !important;top:9px !important;right:10px !important;width:8px !important;height:8px !important;border:2px solid #fff !important;box-sizing:content-box}
  .user-chip{display:flex;align-items:center;gap:10px;height:46px;padding:4px 12px 4px 4px;border:0;border-radius:99px;background:#fff;box-shadow:var(--shadow);cursor:pointer;color:var(--t);font-family:var(--font)}
  .user-chip:hover{background:#f7f7fc}
  .user-chip .ava-sm{cursor:pointer}
  .uc-text{display:grid;text-align:left;line-height:1.25;max-width:170px}
  .uc-name{font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .uc-role{font-size:11px;color:var(--t3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .user-chip > svg{color:var(--t3)}

  /* Page titles */
  #page-area h1{font-family:var(--font) !important;font-size:24px !important;font-weight:600 !important;letter-spacing:-.015em !important;color:var(--t)}
  #page-area h1 + p{color:var(--t3) !important}
  .modal-head h3{font-family:var(--font) !important;font-weight:600 !important;letter-spacing:-.01em}

  /* Pastel stat tiles (statTile) */
  .v15-tiles,.sg-tiles{gap:16px}
  .v15-tile{border:0 !important;border-radius:var(--r-lg) !important;padding:18px 20px !important;box-shadow:none !important;background:var(--p-lav);transition:transform .18s,box-shadow .18s}
  .v15-tile[onclick]:hover{transform:translateY(-2px);box-shadow:0 10px 24px rgba(28,30,60,.08) !important}
  .v15-tiles > .v15-tile:nth-child(5n+1),.sg-tiles > .v15-tile:nth-child(5n+1){background:var(--p-lav)}
  .v15-tiles > .v15-tile:nth-child(5n+2),.sg-tiles > .v15-tile:nth-child(5n+2){background:var(--p-blue)}
  .v15-tiles > .v15-tile:nth-child(5n+3),.sg-tiles > .v15-tile:nth-child(5n+3){background:var(--p-mint)}
  .v15-tiles > .v15-tile:nth-child(5n+4),.sg-tiles > .v15-tile:nth-child(5n+4){background:var(--p-sky)}
  .v15-tiles > .v15-tile:nth-child(5n+5),.sg-tiles > .v15-tile:nth-child(5n+5){background:var(--p-peach)}
  .v15-tile .kpi-label{color:var(--ink) !important;font-weight:500 !important}
  .v15-tile .kpi-val{color:var(--ink) !important;font-size:26px !important;font-weight:600 !important}
  .v15-tile .kpi-val[style*="--rose"]{color:#b0203f !important}
  .v15-tile .kpi-sub{color:#3d4050 !important}

  /* Module components */
  .v15-tab,.np-tab{font-weight:500}
  .v15-tab.on,.np-tab.on{color:var(--ink) !important;border-bottom-color:var(--ink) !important;font-weight:600}
  .pipe-col{background:#f6f7fb !important;border:0 !important;border-radius:18px !important}
  .pipe-col-head{border-bottom:1px solid var(--b2) !important;font-weight:600 !important}
  .pipe-card,.task-row,.sg-flag,.sg-rule-card,.up-row{border-color:var(--b2) !important;border-radius:13px !important}
  .pipe-card:hover{border-color:var(--ab) !important;box-shadow:0 6px 16px rgba(91,79,214,.1)}
  .pc-chip{background:var(--s3) !important;font-weight:500 !important}
  .stage-pill{font-weight:500 !important;border-color:var(--b) !important}
  .rate-btn.on{background:var(--lime) !important;color:var(--ink) !important;border-color:var(--lime-b) !important}
  .role-chip{background:var(--adim) !important;border-color:transparent !important;color:var(--acid) !important;font-weight:600 !important}
  .alert-row,.warn-box,.err-box,.ok-box{border-radius:12px !important}
  .ok-box{border-color:var(--gb) !important;background:var(--gdim) !important;color:var(--green) !important}
  .warn-box{color:#7a3f06 !important}
  .mini-tbl th{text-transform:none !important;letter-spacing:0 !important;font-size:11px !important;font-weight:500 !important}
  .v16-bar{height:8px;background:#eceef6 !important}
  .v16-bar > div{background:var(--acid)}
  .np-item.unread{background:#f7f6fe !important}
  .np-item.unread .np-dot{background:var(--acid)}
  #notif-count{background:var(--rose) !important;border-color:#fff !important}
  .sg-chip.yes{color:var(--green) !important;border-color:var(--gb) !important;background:var(--gdim) !important}
  .sg-flag-count{background:var(--amber) !important}
  .sg-flag-count.ok{background:var(--green) !important}
  .kv > div:nth-child(odd){color:var(--t3)}
  .btn .bi{display:inline-flex;margin-right:-1px}
  .btn .bi svg{width:15px;height:15px}
  .btn-xs .bi svg{width:13px;height:13px}
  kbd{font-family:var(--font)}
  /* Compact filter controls (inline height:32px) keep their text vertically centred with Poppins */
  .form-input[style*="height:32px"]{height:38px !important;padding-top:0 !important;padding-bottom:0 !important;border-radius:11px}
  .form-input[style*="height:"]{padding-top:0;padding-bottom:0}
  .tag.tag-skill{border-color:transparent !important;background:var(--s3) !important;color:var(--t2) !important}
  `;
  document.head.appendChild(st);
})();

// ── 3. Sidebar: icons, rail behaviour, footer ──
(function initRail() {
  const side = document.getElementById('app-sidebar');
  const root = document.getElementById('root');
  if (!side || !root) return;

  Object.entries(NAV_ICONS).forEach(([id, name]) => {
    const svg = document.querySelector(`#nav-${id} > svg`);
    if (svg) svg.outerHTML = VIcon(name, 20);
  });

  const brand = side.querySelector('.brand');
  if (brand && brand.children[1]) brand.children[1].classList.add('brand-text');

  const foot = side.lastElementChild && !side.lastElementChild.classList.contains('nav-item') ? side.lastElementChild : null;
  if (foot) {
    foot.removeAttribute('style');
    foot.classList.add('side-foot');
    const user = foot.querySelector('[onclick="toggleProfile()"]');
    if (user) {
      user.classList.add('side-user');
      user.removeAttribute('onmouseover');
      user.removeAttribute('onmouseout');
      if (user.children[1]) user.children[1].classList.add('side-user-text');
    }
    foot.insertAdjacentHTML('afterbegin',
      `<button type="button" class="rail-btn" id="nav-pin" aria-pressed="false">${VIcon('panelLeft', 20)}<span class="rail-label">Keep menu open</span></button>` +
      `<button type="button" class="rail-btn rail-logout" onclick="doLogout()">${VIcon('logout', 20)}<span class="rail-label">Sign out</span></button>`);
  }

  const KEY = 'vendora.nav.pinned';
  const pinBtn = document.getElementById('nav-pin');
  let pinned = false;
  try { pinned = localStorage.getItem(KEY) === '1'; } catch (e) { pinned = false; }
  let timer = null;
  const setExpanded = on => side.classList.toggle('expanded', !!on || pinned);
  const applyPin = () => {
    root.classList.toggle('nav-pinned', pinned);
    setExpanded(pinned);
    if (pinBtn) {
      pinBtn.setAttribute('aria-pressed', pinned ? 'true' : 'false');
      pinBtn.innerHTML = `${VIcon(pinned ? 'panelLeftClose' : 'panelLeft', 20)}<span class="rail-label">${pinned ? 'Collapse menu' : 'Keep menu open'}</span>`;
      pinBtn.title = pinned ? 'Collapse the menu to icons' : 'Keep the menu open';
    }
  };
  pinBtn?.addEventListener('click', () => {
    pinned = !pinned;
    try { localStorage.setItem(KEY, pinned ? '1' : '0'); } catch (e) { /* storage blocked: applies to this page only */ }
    applyPin();
  });
  side.addEventListener('mouseenter', () => { clearTimeout(timer); timer = setTimeout(() => setExpanded(true), 120); });
  side.addEventListener('mouseleave', () => { clearTimeout(timer); setExpanded(false); });
  side.addEventListener('focusin', () => setExpanded(true));
  side.addEventListener('focusout', e => { if (!side.contains(e.relatedTarget)) setExpanded(false); });
  applyPin();
})();

// ── 4. Top bar: icons and the account chip ──
(function initTopbar() {
  const bell = document.querySelector('#notif-btn > svg');
  if (bell) bell.outerHTML = VIcon('bell', 19);
  const search = document.querySelector('.search-box .search-icon');
  if (search) search.outerHTML = VIcon('search', 16, 'class="search-icon"');
  const tog = document.querySelector('#nav-toggle > svg');
  if (tog) tog.outerHTML = VIcon('menu', 18);
  const gs = document.getElementById('global-search');
  if (gs) gs.placeholder = 'Search vendors, candidates, roles… (⌘K)';

  const ava = document.getElementById('topbar-ava');
  if (ava) {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'user-chip';
    chip.id = 'user-chip';
    chip.setAttribute('aria-label', 'Account menu');
    chip.setAttribute('onclick', 'toggleProfile()');
    ava.parentNode.insertBefore(chip, ava);
    ['onclick', 'role', 'tabindex', 'aria-label'].forEach(a => ava.removeAttribute(a));
    chip.appendChild(ava);
    chip.insertAdjacentHTML('beforeend', `<span class="uc-text"><span class="uc-name" id="uc-name"></span><span class="uc-role" id="uc-role"></span></span>${VIcon('chevronDown', 16)}`);
  }
})();

function syncUserChip() {
  if (typeof USER === 'undefined' || !USER) return;
  const n = document.getElementById('uc-name');
  const r = document.getElementById('uc-role');
  if (n) n.textContent = USER.name || USER.email || '';
  if (r) r.textContent = USER.role_label || '';
  const initial = (USER.name || USER.email || '?').trim().charAt(0).toUpperCase();
  ['topbar-ava', 'sidebar-ava'].forEach(id => { const el = document.getElementById(id); if (el) el.textContent = initial; });
}
(function hookStart() {
  const prev = window.startApp;
  if (typeof prev !== 'function') return;
  window.startApp = function () {
    const out = prev.apply(this, arguments);
    syncUserChip();
    Promise.resolve(out).then(syncUserChip, () => {});
    return out;
  };
})();

// ── 5. Pills and button icons ──
(function restylePills() {
  const prev = window.badge;
  if (typeof prev === 'function') {
    // Plain words in the pills, as in the design reference; the pill colour carries the state
    window.badge = function (status) {
      return String(prev.apply(this, arguments)).replace(/^(<span[^>]*>)\s*[●○◉◎✓✕◷◌➤✎⚠]️?\s*/u, '$1');
    };
  }
  const STAGE_PILL = {
    sourced: ['var(--s3)', 'var(--t3)'], screening: ['var(--cdim)', 'var(--cyan)'], shortlisted: ['var(--vdim)', 'var(--violet)'],
    interview: ['var(--adm)', 'var(--amber)'], offer: ['#e6edfe', '#3d63c9'], hired: ['var(--gdim)', 'var(--green)'],
    rejected: ['var(--rdim)', 'var(--rose)'],
  };
  if (typeof window.stageBadge === 'function' && typeof V15 !== 'undefined') {
    window.stageBadge = function (stage) {
      const s = stage || 'sourced';
      const [bg, fg] = STAGE_PILL[s] || STAGE_PILL.sourced;
      return `<span class="badge" style="background:${bg};color:${fg}">${V15.stageLabel[s] || s}</span>`;
    };
  }
})();

(function iconizeButtons() {
  // Leading emoji or symbols in button labels become outline icons (the label text is unchanged)
  const MAP = { '+': 'plus', '＋': 'plus', '⬇': 'download', '⬆': 'upload', '📅': 'calendar', '👁': 'eye', '📋': 'clipboard',
    '🎥': 'video', '🌴': 'plane', '✉': 'mail', '⏱': 'timer', '↻': 'refresh' };
  const RE = /^\s*(\+|＋|⬇|⬆|📅|👁|📋|🎥|🌴|✉|⏱|↻)️?\s+/u;
  const run = scope => {
    scope.querySelectorAll('.btn:not([data-ico])').forEach(b => {
      b.dataset.ico = '1';
      const t = b.firstChild;
      if (!t || t.nodeType !== 3) return;
      const m = RE.exec(t.nodeValue);
      if (!m) return;
      t.nodeValue = t.nodeValue.slice(m[0].length);
      const span = document.createElement('span');
      span.className = 'bi';
      span.innerHTML = VIcon(MAP[m[1]], 15);
      b.insertBefore(span, t);
    });
  };
  let pending = null;
  const schedule = () => { if (!pending) pending = requestAnimationFrame(() => { pending = null; run(document); }); };
  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  run(document);
})();
