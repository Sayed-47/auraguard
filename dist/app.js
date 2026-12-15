/* AuraGuard · live receiver dashboard. */
'use strict';

/* Icons: Lucide (https://lucide.dev), ISC License (c) Lucide Contributors.
   Semantic key names are kept stable; paths are the upstream Lucide set:
   baby (baby unit), radio-receiver (room receiver), audio-waveform (sound),
   triangle-alert (fall), bluetooth-off (link down), bell-off (muted), etc. */
const paths = {
  book: '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
  globe: '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
  wifi: '<path d="M12 20h.01"/><path d="M2 8.82a15 15 0 0 1 20 0"/><path d="M5 12.859a10 10 0 0 1 14 0"/><path d="M8.5 16.429a5 5 0 0 1 7 0"/>',
  mic: '<path d="M12 19v3"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><rect x="9" y="2" width="6" height="13" rx="3"/>',
  bell: '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/>',
  chevron: '<path d="m9 18 6-6-6-6"/>',
  home: '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  signal: '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
  history: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
  settings: '<path d="M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915"/><circle cx="12" cy="12" r="3"/>',
  moon: '<path d="M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401"/>',
  bluetooth: '<path d="m7 7 10 10-5 5V2l5 5L7 17"/>',
  cpu: '<path d="M10 16c.5.3 1.2.5 2 .5s1.5-.2 2-.5"/><path d="M15 12h.01"/><path d="M19.38 6.813A9 9 0 0 1 20.8 10.2a2 2 0 0 1 0 3.6 9 9 0 0 1-17.6 0 2 2 0 0 1 0-3.6A9 9 0 0 1 12 3c2 0 3.5 1.1 3.5 2.5s-.9 2.5-2 2.5c-.8 0-1.5-.4-1.5-1"/><path d="M9 12h.01"/>',
  base: '<path d="M5 16v2"/><path d="M19 16v2"/><rect width="20" height="8" x="2" y="8" rx="2"/><path d="M18 12h.01"/>',
  sound: '<path d="M2 13a2 2 0 0 0 2-2V7a2 2 0 0 1 4 0v13a2 2 0 0 0 4 0V4a2 2 0 0 1 4 0v13a2 2 0 0 0 4 0v-4a2 2 0 0 1 2-2"/>',
  warning: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  calendar: '<path d="M8 2v3"/><path d="M16 2v3"/><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  mute: '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M17 17H4a1 1 0 0 1-.74-1.673C4.59 13.956 6 12.499 6 8a6 6 0 0 1 .258-1.742"/><path d="m2 2 20 20"/><path d="M8.668 3.01A6 6 0 0 1 18 8c0 2.687.77 4.653 1.707 6.05"/>',
  pause: '<rect x="14" y="3" width="5" height="18" rx="1"/><rect x="5" y="3" width="5" height="18" rx="1"/>',
  off: '<path d="m17 17-5 5V12l-5 5"/><path d="m2 2 20 20"/><path d="M14.5 9.5 17 7l-5-5v4.5"/>',
  link: '<path d="M9 17H7A5 5 0 0 1 7 7h2"/><path d="M15 7h2a5 5 0 1 1 0 10h-2"/><line x1="8" x2="16" y1="12" y2="12"/>',
  arrow: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  download: '<path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/>',
  search: '<path d="m21 21-4.34-4.34"/><circle cx="11" cy="11" r="8"/>',
  close: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>'
};
const icon = (name, size = 18) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.signal}</svg>`;
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
const setText = (id, value) => {const element = $(id); if (element && element.textContent !== String(value)) element.textContent = String(value);};
function readStore(key) {try {return JSON.parse(localStorage.getItem(key));} catch {return null;}}
function savePreferences() {try {localStorage.setItem('auraguard.preferences', JSON.stringify(preferences));} catch {}}
const saved = readStore('auraguard.preferences');
const preferences = {room: typeof saved?.room === 'string' ? saved.room.slice(0, 40) : 'Baby’s room', theme: saved?.theme === 'dark' ? 'dark' : 'light', hour12: saved?.hour12 !== false, lang: saved?.lang === 'bn' ? 'bn' : 'en'};
const validViews = ['home', 'telemetry', 'history', 'settings'];
const state = {
  view: validViews.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'home',
  snapshot: ReceiverProfile.empty(), connected: false, receivedAt: 0, backendUrl: '',
  ws: null, reconnectTimer: null, generation: 0, connecting: false, lastError: '',
  events: [], eventsFingerprint: '', filter: 'all', search: '', browserSound: false, audio: null, toastTimer: null, simulation: null
};
const live = () => ReceiverProfile.view(state.snapshot, state.connected, state.receivedAt);
const pill = (label, color = 'gray') => `<span class="pill ${color}"><span class="dot"></span>${esc(label)}</span>`;
function setPill(id, label, color) {const element = $(id), markup = pill(label, color); if (element && element.innerHTML !== markup) element.innerHTML = markup;}
function timeString(value, seconds = false) {
  if (!value || !Number.isFinite(Date.parse(value))) return '—';
  return new Date(value).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit', ...(seconds ? {second:'2-digit'} : {}), hour12:preferences.hour12});
}
function shortAge(milliseconds) {
  if (milliseconds === null) return '—';
  const seconds = Math.max(0, Math.floor(milliseconds / 1000));
  return seconds < 60 ? `${seconds}s` : seconds < 3600 ? `${Math.floor(seconds / 60)}m` : `${Math.floor(seconds / 3600)}h`;
}
function eventIcon(type) {return icon(({fall:'warning', cry:'sound', connection:'bluetooth', system:'shield'})[type], 17);}
function brand() {
  return `<span class="brand-mark"><svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" opacity=".3"/><g transform="translate(4.8 4.8) scale(0.6)" stroke-width="3.33"><path d="M10 16c.5.3 1.2.5 2 .5s1.5-.2 2-.5"/><path d="M15 12h.01"/><path d="M19.38 6.813A9 9 0 0 1 20.8 10.2a2 2 0 0 1 0 3.6 9 9 0 0 1-17.6 0 2 2 0 0 1 0-3.6A9 9 0 0 1 12 3c2 0 3.5 1.1 3.5 2.5s-.9 2.5-2 2.5c-.8 0-1.5-.4-1.5-1"/><path d="M9 12h.01"/></g></svg></span><span class="brand-name">auraguard<span>.</span></span>`;
}
function donut(segments, centerText, size = 78) {
  const total = Math.max(1, segments.reduce((sum, s) => sum + s.value, 0));
  const radius = 26, circumference = 2 * Math.PI * radius;
  let offset = 0;
  const arcs = segments.filter(s => s.value > 0).map(s => {
    const length = (s.value / total) * circumference;
    const arc = `<circle cx="39" cy="39" r="${radius}" fill="none" stroke="${s.color}" stroke-width="13" stroke-dasharray="${length} ${circumference - length}" stroke-dashoffset="${-offset}" transform="rotate(-90 39 39)"/>`;
    offset += length;
    return arc;
  }).join('');
  return `<svg width="${size}" height="${size}" viewBox="0 0 78 78" aria-hidden="true"><circle cx="39" cy="39" r="${radius}" fill="none" stroke="var(--surface-2)" stroke-width="13"/>${arcs}<text x="39" y="44" text-anchor="middle" font-size="15" font-weight="700" fill="currentColor">${centerText}</text></svg>`;
}



function assistantCard() {
  return `<section class="card assistant-card" aria-labelledby="assistant-title"><div class="card-head"><h2 id="assistant-title">Care assistant</h2><span class="mono subtle" id="assistant-model">Grounded</span></div><p class="small-note" id="assistant-models">Ask from the docs and recent events, or build a caregiver card from this session.</p><form id="ask-form" class="ask-row"><input id="ask-question" type="text" maxlength="500" placeholder="Was there a fall? How does the cry classifier reject fan noise?" aria-label="Question for the assistant"><button class="btn btn-primary" type="submit">Ask</button></form><p class="assistant-answer" id="ask-answer"></p><ul class="assistant-cites" id="ask-citations"></ul><div class="card-actions"><button class="btn" type="button" data-action="care-card">Caregiver card for this session</button></div><div id="care-live"></div></section>`;
}
function home() {
  return `<div class="dash"><div class="dash-main">${hero()}${metricCards()}${chartCard()}${assistantCard()}<section class="card activity-card"><div class="card-head"><h2>Recent activity</h2><a class="text-link" href="#history" data-view="history">View all ${icon('arrow', 14)}</a></div><div id="recent-events"></div></section></div><aside class="dash-side">${devices()}${sessionCard()}${insights()}${quickActions()}</aside></div>`;
}

function navLinks() {
  return [['home','home'], ['telemetry','signal'], ['history','history'], ['settings','settings']].map(([view, symbol]) => `<a class="nav-link ${state.view === view ? 'active' : ''}" href="#${view}" data-view="${view}" ${state.view === view ? 'aria-current="page"' : ''}>${icon(symbol, 18)}<span>${AG_I18N[preferences.lang].nav[view]}</span></a>`).join('') + `<a class="nav-link" href="./docs" target="_blank" rel="noopener">${icon('book', 18)}<span>Docs</span></a>`;
}
function renderShell() {
  $('app').innerHTML = `<div class="shell"><aside class="sidebar"><a class="brand" href="#home" data-view="home" aria-label="AuraGuard home">${brand()}</a><nav class="side-nav" aria-label="Main navigation">${navLinks()}</nav><div class="side-tools"><span class="header-pill" id="header-source"><span class="dot"></span><span id="header-label">Waiting</span></span><button class="icon-button" data-action="theme" aria-label="Toggle night view" title="Toggle night view">${icon('moon', 17)}</button><button class="icon-button" data-action="lang" aria-label="Switch language" title="Switch language">${icon('globe', 17)}</button></div><div class="side-receiver"><strong>Room receiver</strong><span id="side-receiver-status">Not connected</span><span class="side-receiver-line" id="side-receiver-line">—</span><button class="btn btn-light" id="side-connect" data-action="setup">${icon('link', 14)}Connect</button></div></aside><div class="main-wrap"><main class="content" id="main" tabindex="-1"><div id="view"></div><footer class="footer"><span>AuraGuard <span class="footer-dot">·</span> Baby monitoring</span><span id="footer-status">Waiting for a local connection</span></footer></main></div></div><nav class="mobile-nav" aria-label="Mobile navigation">${navLinks()}</nav>`;
  renderView();
}
function heading(title, label, action = '') {
  return `<div class="page-heading"><div><div class="eyebrow">${esc(label)}</div><h1>${title}</h1></div><div class="heading-actions">${action || `<span class="date-label">${icon('calendar', 16)}${new Date().toLocaleDateString([], {day:'numeric', month:'long'})}</span><button class="btn" data-action="setup" aria-label="Connection">${icon('link', 16)}<span>Connection</span></button>`}</div></div>`;
}
function hero() {
  const words = AG_I18N[preferences.lang].actions;
  return `<section class="card status-card" aria-labelledby="status-heading"><div class="card-head"><h2 id="status-heading">Monitor status</h2><span class="hero-update" id="hero-stamp">Live monitor</span></div><div class="status-panel alert-waiting" id="hero-card"><span class="status-bell" aria-hidden="true">${icon('bell', 20)}</span><div class="status-who"><div class="status-symbol" id="hero-symbol" aria-hidden="true">${icon('link', 30)}</div><div class="status-copy"><span class="status-state"><span class="dot"></span><span id="hero-status">Ready to connect</span></span><h3 id="hero-title" role="status" aria-live="polite">Waiting for receiver.</h3><p id="hero-detail">Connect the room receiver to begin monitoring.</p></div></div><div class="status-side"><div class="status-facts"><span>${icon('shield', 14)}<b id="fact-armed">—</b></span><span>${icon('clock', 14)}<b id="fact-age">—</b></span><span class="wide">${icon('base', 14)}<b id="hero-annotation">No device connected</b></span></div><div class="status-actions"><button class="btn btn-ghost" id="hero-connect" data-action="setup">${icon('link', 15)}${words.connect}</button><button class="btn btn-ghost hidden" id="hero-history" data-view="settings">${icon('settings', 15)}Connection</button><button class="btn btn-coral" data-view="history">${icon('history', 15)}${words.activity}</button></div></div></div></section>`;
}
function devices() {
  return `<section class="card devices-card"><div class="card-head"><div class="tracker-title"><span class="tracker-icon">${icon('cpu', 22)}</span><div><h2>Baby system</h2><small>Two units linked by Bluetooth</small></div></div><button class="icon-button" data-view="settings" aria-label="Connection settings">${icon('settings', 17)}</button></div><div class="device-row"><span class="device-icon">${icon('cpu', 22)}</span><div class="device-info"><strong>Baby unit</strong><small>ESP32 · Motion & sound</small></div><span id="baby-pill">${pill('Waiting')}</span></div><div class="device-bridge"><span></span>${icon('bluetooth', 13)}Bluetooth</div><div class="device-row"><span class="device-icon receiver">${icon('base', 22)}</span><div class="device-info"><strong>Room receiver</strong><small id="receiver-kind">Arduino Uno · USB</small></div><span id="receiver-pill">${pill('Waiting')}</span></div><div class="link-box"><div><span>Link heartbeat</span><strong><i class="beat-dot" id="beat-dot"></i><b id="beat-text">—</b></strong></div><div><span>Signal</span><strong id="bridge-signal">—</strong></div><div><span>Gateway</span><strong id="gateway-label">Not connected</strong></div></div></section>`;
}

const htmlCache = new WeakMap();
function setHtml(id, markup) {const element = $(id); if (element && htmlCache.get(element) !== markup) {element.innerHTML = markup; htmlCache.set(element, markup);}}
function setChip(id, label, tone) {const element = $(id); if (!element) return; setText(id, label); const name = `chip tone-${tone}`; if (element.className !== name) element.className = name;}
/* Numbers glide to each new reading instead of jumping. */
const tweens = new Map();
function tweenText(id, value, digits = 0) {
  const element = $(id); if (!element) return;
  if (value === null || value === undefined) {tweens.delete(id); setText(id, '—'); return;}
  const from = tweens.has(id) ? tweens.get(id).shown : value, item = {shown: from}; let began = null;
  tweens.set(id, item);
  if (from === value || matchMedia('(prefers-reduced-motion: reduce)').matches) {item.shown = value; setText(id, value.toFixed(digits)); return;}
  const step = now => {
    if (tweens.get(id) !== item || !element.isConnected) return;
    began ??= now;
    const progress = Math.min(1, Math.max(0, (now - began) / 450)); item.shown = from + (value - from) * (1 - Math.pow(1 - progress, 3));
    setText(id, item.shown.toFixed(digits)); if (progress < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function metric(key, symbol, title, label) {
  return `<section class="card metric metric-${key}"><div class="metric-head"><span class="metric-icon">${icon(symbol, 26)}</span><h3>${title}</h3></div><div class="metric-value"><strong id="m-${key}">—</strong><span id="m-${key}-unit"></span></div><div class="metric-tags"><span class="chip tone-gray" id="m-${key}-chip">No reading</span><span class="metric-sub" id="m-${key}-sub"></span></div><canvas class="spark" data-spark="${key}" role="img" aria-label="${label} over the last 20 seconds; the current value is shown above"></canvas></section>`;
}
function metricCards() {
  return `<div class="metric-grid">${metric('rssi','wifi','Signal<br>strength','Bluetooth signal strength')}${metric('sound','mic','Sound<br>level','Sound level')}${metric('motion','signal','Motion<br>level','Motion')}</div>`;
}
function chartCard() {
  return `<section class="card chart-card" aria-labelledby="chart-title"><div class="chart-head"><h2 id="chart-title">Live activity</h2><div class="legend"><span class="legend-motion">Motion</span><span class="legend-sound">Sound</span></div><span id="signal-source">${pill('Waiting')}</span></div><p class="chart-sub">Each line is a share of the level at which the baby unit raises an alert · last 60 seconds</p><div class="chart-wrap"><canvas data-chart="activity" role="img" aria-label="Motion and sound over the last minute, as a share of their alert levels"></canvas><div class="chart-empty" id="chart-empty"></div></div><p class="small-note" id="signal-note"></p></section>`;
}
function sessionCard() {
  return `<section class="card session-card"><div class="card-head"><h2>This session</h2><span class="mono subtle" id="session-since">—</span></div><div class="donut-row"><div class="donut-item"><div class="donut" id="donut-alerts"></div><div class="donut-legend" id="legend-alerts"></div></div><div class="donut-item"><div class="donut" id="donut-events"></div><div class="donut-legend" id="legend-events"></div></div></div></section>`;
}
function quick(attribute, symbol, title, hint) {
  return `<button class="quick" ${attribute}><span class="quick-icon">${icon(symbol, 18)}</span><span class="quick-copy"><strong>${title}</strong><small>${hint}</small></span>${icon('chevron', 16)}</button>`;
}
function quickActions() {
  return `<section class="card quick-card"><h2>Quick actions</h2>${quick('data-action="setup"','link','Connection setup','Start or change the local gateway')}${quick('data-view="history"','history','Activity history','Search and filter recorded events')}${quick('data-action="export"','download','Export events','Download this session as CSV')}${quick('data-action="theme"','moon','Night view','Switch between light and dark')}${quick('data-action="lang"','globe','Language','English / বাংলা')}</section>`;
}
function insights() {
  return `<section class="card insights-card" aria-labelledby="insights-title"><div class="card-head"><h2 id="insights-title">Session insights</h2><span class="mono subtle" id="insight-scope">—</span></div><div class="insight-stats"><div><strong id="stat-drops">—</strong><span>Link drops</span></div><div><strong id="stat-ack">—</strong><span>Avg time to ACK</span></div><div><strong id="stat-cry">—</strong><span>Avg sound alert</span></div><div><strong id="stat-beat">—</strong><span>Missed heartbeats · 1 min</span></div></div><ul class="insight-list" id="insight-list"></ul></section>`;
}
function span(milliseconds) {
  const seconds = Math.round(milliseconds / 1000);
  return seconds < 60 ? `${seconds} s` : seconds < 3600 ? `${Math.floor(seconds / 60)} m ${seconds % 60} s` : `${Math.floor(seconds / 3600)} h ${Math.floor(seconds % 3600 / 60)} m`;
}
/* Pairs each alert with what ended it. Works on the stored event log only. */
function analyse(events) {
  const result = {falls: 0, cries: 0, drops: 0, disarmedFalls: 0, ackTimes: [], cryTimes: []};
  let fallAt = null, cryAt = null;
  for (const e of [...events].sort((a, b) => Date.parse(a.timestamp) - Date.parse(b.timestamp))) {
    const at = Date.parse(e.timestamp);
    if (e.type === 'fall' && e.severity === 'critical') {result.falls++; fallAt = at;}
    else if (e.type === 'fall') result.disarmedFalls++;
    else if (/acknowledg/i.test(e.title)) {if (fallAt !== null) result.ackTimes.push(at - fallAt); fallAt = null;}
    else if (/disarmed/i.test(e.title)) fallAt = null;
    else if (e.type === 'cry' && e.severity === 'warning') {result.cries++; cryAt = at;}
    else if (e.type === 'cry') {if (cryAt !== null) result.cryTimes.push(at - cryAt); cryAt = null;}
    else if (e.type === 'connection' && e.severity === 'warning' && /lost/i.test(e.title)) result.drops++;
  }
  return result;
}
const average = values => values.reduce((sum, value) => sum + value, 0) / values.length;
function paintInsights(v) {
  const log = analyse(state.events), s = state.snapshot.signals, notes = [];
  const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`;
  if (v.fall === true) notes.push(['red', 'warning', 'A fall alarm is latched. Press ACK on the room unit to clear it.']);
  if (v.armed === false) notes.push(['amber', 'pause', 'Monitoring is disarmed, so a fall report will not sound the alarm.']);
  if (log.disarmedFalls) notes.push(['amber', 'warning', `${plural(log.disarmedFalls, 'fall report')} arrived while disarmed and raised no alarm.`]);
  if (s && s.rssi_dbm !== null && ['weak', 'fair'].includes(s.rssi_quality)) notes.push(['amber', 'wifi', `Bluetooth signal is ${s.rssi_quality} (${s.rssi_dbm} dBm). Moving the two units closer should steady the link.`]);
  if (log.drops >= 3) notes.push(['amber', 'off', `The link dropped ${log.drops} times in this log.`]);
  if (s && s.heartbeat && s.heartbeat.missed > 0) notes.push(['amber', 'signal', `${plural(s.heartbeat.missed, 'heartbeat')} missed in the last minute.`]);
  if (log.ackTimes.length) notes.push(['gray', 'clock', `${plural(log.ackTimes.length, 'fall alarm')} acknowledged, after ${span(average(log.ackTimes))} on average (slowest ${span(Math.max(...log.ackTimes))}).`]);
  if (log.cryTimes.length) notes.push(['gray', 'mic', `${plural(log.cries, 'sound alert')}; they lasted ${span(average(log.cryTimes))} on average (longest ${span(Math.max(...log.cryTimes))}).`]);
  if (!notes.length) notes.push(state.events.length ? ['green', 'shield', 'Nothing in this log needs attention.'] : ['gray', 'history', 'Insights appear once the receiver has logged some activity.']);
  setText('insight-scope', state.events.length ? `${state.events.length} events` : 'No events yet');
  setText('stat-drops', state.events.length ? log.drops : '—');
  setText('stat-ack', log.ackTimes.length ? span(average(log.ackTimes)) : '—');
  setText('stat-cry', log.cryTimes.length ? span(average(log.cryTimes)) : '—');
  setText('stat-beat', s && s.heartbeat ? s.heartbeat.missed : '—');
  setHtml('insight-list', notes.map(([tone, symbol, text]) => `<li class="tone-${tone}">${icon(symbol, 15)}<span>${esc(text)}</span></li>`).join(''));
}
const title = word => word ? word[0].toUpperCase() + word.slice(1) : '';
function paintSignals(v) {
  const d = state.snapshot, s = d.signals, on = !!(s && s.available && v.baby), limits = s ? s.thresholds : {};
  if ($('insight-list')) paintInsights(v);
  setText('fact-armed', v.armed === true ? 'Alarms armed' : v.armed === false ? 'Alarms paused' : 'Alarm state unknown');
  setText('fact-age', v.age === null ? 'No signal yet' : `Signal ${shortAge(v.age)} ago`);
  setText('session-since', d.receiver.session_started_at ? `since ${timeString(d.receiver.session_started_at)}` : '—');
  const beat = v.baby && s && s.heartbeat && s.heartbeat.mean_ms > 0 ? s.heartbeat : null;
  setText('beat-text', beat ? `every ${(beat.mean_ms / 1000).toFixed(2)} s · ±${beat.jitter_ms} ms` : v.baby ? 'measuring…' : '—');
  const dot = $('beat-dot'), lastBeat = v.baby ? LiveSignals.store.lastBeat : null;
  if (dot && lastBeat !== state.lastBeat) {state.lastBeat = lastBeat; dot.classList.remove('beat'); if (lastBeat !== null) {void dot.offsetWidth; dot.classList.add('beat');}}
  setHtml('bridge-signal', on && s.rssi_dbm !== null ? `${LiveSignals.bars(s.rssi_quality)}<span>${s.rssi_dbm} dBm</span>` : '—');

  const rssi = on ? s.rssi_dbm : null, sound = on ? s.sound.p2p : null, motion = on ? s.motion.g : null;
  tweenText('m-rssi', rssi); setText('m-rssi-unit', 'dBm');
  setChip('m-rssi-chip', rssi === null ? 'No reading' : title(s.rssi_quality), rssi === null ? 'gray' : ({excellent: 'green', good: 'green', fair: 'amber', weak: 'red'})[s.rssi_quality]);
  setText('m-rssi-sub', rssi !== null && s.rssi_avg_dbm !== null ? `avg ${s.rssi_avg_dbm} dBm` : '');
  tweenText('m-sound', sound); setText('m-sound-unit', limits.cry_p2p ? `/ ${limits.cry_p2p} alert` : '');
  const loud = sound !== null && limits.cry_p2p ? sound / limits.cry_p2p : null;
  setChip('m-sound-chip', sound === null ? 'No reading' : loud === null ? 'Measured' : loud >= 1 ? 'Loud' : loud >= 0.4 ? 'Raised' : 'Quiet', sound === null ? 'gray' : loud >= 1 ? 'red' : loud >= 0.4 ? 'amber' : 'green');
  setText('m-sound-sub', sound !== null && s.sound.peak_p2p !== null ? `peak ${s.sound.peak_p2p}` : '');
  tweenText('m-motion', motion, 2); setText('m-motion-unit', limits.impact_g ? `/ ${limits.impact_g} g alert` : 'g');
  const impact = motion !== null && limits.impact_g && motion >= limits.impact_g;
  setChip('m-motion-chip', motion === null ? 'No reading' : impact ? 'Impact' : title(s.motion.level) || 'Measured', motion === null ? 'gray' : impact ? 'red' : s.motion.level === 'active' ? 'amber' : 'green');
  setText('m-motion-sub', motion !== null && s.motion.peak_g !== null ? `peak ${s.motion.peak_g.toFixed(2)} g` : '');

  if ($('chart-empty')) {
    setPill('signal-source', state.simulated ? 'Replayed recording' : on ? 'Live' : v.baby ? 'No readings' : 'No signal', state.simulated ? 'amber' : on ? 'green' : 'gray');
    const waiting = on ? '' : d.protocol !== 'esp32-room-v2' ? 'Live graphs need the ESP32 room unit (gateway protocol esp32-room-v2).'
      : v.baby ? 'The baby unit is linked but sends no readings. Flash firmware/esp32_baby_unit_v2 to see them.' : 'Waiting for readings from the baby unit.';
    setText('chart-empty', LiveSignals.store.samples.length ? '' : waiting);
    setText('signal-note', state.simulated ? 'Simulation: motion is recorded sensor data; sound level is synthetic audio and signal strength is a scripted model.' : LiveSignals.store.samples.length ? waiting : '');
  }
  LiveSignals.start();
}

function specRow(label, id, initial = '—') {return `<div class="spec-row"><span>${label}</span><strong id="${id}">${initial}</strong></div>`;}
function telemetry() {
  return heading('Live feed', 'RECEIVER STATUS') + `<div class="feed-top">${metricCards()}${chartCard()}</div><div class="section-grid feed-grid"><section class="card section-card"><div class="card-head"><h2>Receiver state</h2><span id="feed-pill">${pill('Waiting')}</span></div><div class="spec-list">${specRow('Monitoring','feed-armed')}${specRow('Fall alert','feed-fall')}${specRow('Sound alert','feed-cry')}${specRow('Alarm sound','feed-mute')}${specRow('Baby link','feed-baby')}${specRow('Last signal','feed-age')}</div><div class="card-note">ACK and ARM are controlled on the receiver.</div></section><section class="card section-card"><h2>This session</h2><div class="session-counters"><div><strong id="count-fall">—</strong><span>Fall reports</span></div><div><strong id="count-cry">—</strong><span>Sound alerts</span></div><div><strong id="count-ack">—</strong><span>Acknowledgments</span></div></div><div class="spec-list">${specRow('Session started','session-start')}${specRow('Latest status','last-status')}${specRow('Serial port','feed-port')}</div></section></div>${insights()}<section class="card section-card raw-card"><div class="card-head"><h2>Latest receiver message</h2><span class="mono subtle" id="feed-baud">9600 baud</span></div><pre class="receiver-line" id="receiver-line">Waiting for receiver…</pre><p class="small-note" id="feed-error"></p></section>`;
}
function historyView() {
  return heading('Activity history','RECORDED EVENTS',`<button class="btn" data-action="export">${icon('download',15)}Export CSV</button>`) + `<div class="log-toolbar"><div class="filter-pills" aria-label="Filter events">${[['all','All events'],['fall','Falls'],['cry','Sound'],['connection','Connection'],['system','Receiver']].map(([key,label]) => `<button class="filter-pill ${state.filter === key ? 'active' : ''}" data-filter="${key}" aria-pressed="${state.filter === key}">${label}</button>`).join('')}</div><label class="search-field">${icon('search',16)}<input type="search" id="event-search" value="${esc(state.search)}" placeholder="Search events" aria-label="Search events"></label></div><div id="history-list"></div><div class="history-count" id="history-count"></div>`;
}
function settings() {
  return heading('Settings','YOUR MONITOR') + `<div class="section-grid"><section class="card section-card"><h2>Connection</h2><div class="spec-list">${specRow('Local gateway','settings-gateway')}${specRow('Room receiver','settings-receiver')}${specRow('Baby unit','settings-baby')}${specRow('Serial port','settings-port')}${specRow('Baud rate','settings-baud','9600')}</div><div class="card-actions"><button class="btn btn-primary" data-action="setup">${icon('link',15)}Connection setup</button><button class="btn" data-action="reconnect">${icon('refresh',15)}Reconnect</button></div><p class="small-note" id="settings-error"></p></section><section class="card section-card"><h2>Preferences</h2><form id="preferences-form"><div class="field"><label for="room-name">Room name</label><input id="room-name" name="room" maxlength="40" value="${esc(preferences.room)}" required></div><div class="setting-row"><span class="setting-label"><strong>Night view</strong></span><button class="switch" type="button" role="switch" aria-label="Night view" aria-checked="${preferences.theme === 'dark'}" data-action="theme" id="theme-switch"><span></span></button></div><div class="setting-row"><span class="setting-label"><strong>Browser alert sound</strong><small>This open tab only</small></span><button class="switch" type="button" role="switch" aria-label="Browser alert sound" aria-checked="${state.browserSound}" data-action="sound"><span></span></button></div><div class="field"><label for="time-format">Time format</label><select id="time-format"><option value="true" ${preferences.hour12 ? 'selected' : ''}>12-hour clock</option><option value="false" ${!preferences.hour12 ? 'selected' : ''}>24-hour clock</option></select></div><div class="form-footer"><span class="small-note">Saved in this browser</span><button class="btn btn-primary" type="submit">Save preferences</button></div></form></section></div><div class="download-strip"><span>${icon('download',16)}Dashboard, gateway & firmware</span><a class="text-link" href="./downloads/auraguard-project.zip" download>Download project ${icon('arrow',14)}</a></div>`;
}
function renderView() {
  $('view').innerHTML = ({home,telemetry,history:historyView,settings})[state.view](); state.eventsFingerprint = ''; paint();
  document.querySelectorAll('.side-nav, .mobile-nav').forEach(nav => {nav.innerHTML = navLinks();});
}
function navigate(view) {
  if (!validViews.includes(view)) view = 'home'; state.view = view;
  if (location.hash !== `#${view}`) window.history.replaceState(null,'',`#${view}`);
  renderView(); window.scrollTo({top:0,behavior:'instant'}); $('main').focus({preventScroll:true});
}

const heroIcons = {waiting: 'link', disconnected: 'off', stale: 'off', pairing: 'bluetooth', delayed: 'bluetooth', offline: 'off', paused: 'pause', fall: 'warning', cry: 'sound', muted: 'mute', normal: 'shield', observing: 'signal'};
const heroCopy = status => [...AG_I18N[preferences.lang].hero[status], heroIcons[status]];
function paintHero(v) {
  if (!$('hero-card')) return;
  const copy = heroCopy(v.status), tone = v.status === 'normal' ? 'normal' : v.status === 'fall' ? 'fall' : ['cry','muted','delayed'].includes(v.status) ? 'cry' : 'waiting';
  $('hero-card').className = `status-panel alert-${tone}`;
  setText('hero-status',copy[0]); setText('hero-title',copy[1]); setText('hero-detail',copy[2]); setText('hero-stamp',v.fresh ? 'Live receiver' : 'Live monitor');
  const symbol = $('hero-symbol'); if (symbol.dataset.symbol !== copy[3]) {symbol.dataset.symbol = copy[3]; symbol.innerHTML = icon(copy[3],30);}
  setText('hero-annotation',v.muted > 0 ? `Room alarm muted · ${v.muted}s` : v.fresh ? (state.snapshot.receiver.last_status_at ? `Last status ${timeString(state.snapshot.receiver.last_status_at,true)}` : `Receiver on ${state.snapshot.connection.port || 'USB'}`) : v.gateway ? 'Local gateway connected' : state.lastError || 'No device connected');
  $('hero-connect').classList.toggle('hidden',v.fresh); $('hero-history').classList.toggle('hidden',!v.fresh);
}
function recentEvents() {
  const events = state.events.slice(0,4);
  return events.length ? `<div class="recent-list">${events.map(e => `<div class="event-mini"><span class="event-icon ${e.type}">${eventIcon(e.type)}</span><div class="event-mini-body"><strong>${esc(e.title)}</strong><small>${({fall:'Fall report',cry:'Sound alert',connection:'Connection',system:'Receiver'})[e.type]}</small></div><time datetime="${esc(e.timestamp)}">${timeString(e.timestamp)}</time></div>`).join('')}</div>` : `<div class="empty"><span class="empty-symbol">${icon('history',26)}</span><strong>No activity yet</strong><p>Events will appear when your receiver is connected.</p></div>`;
}
function paintHistory() {
  if (!$('history-list')) return;
  const query = state.search.trim().toLowerCase(), events = state.events.filter(e => (state.filter === 'all' || e.type === state.filter) && `${e.title} ${e.detail}`.toLowerCase().includes(query));
  const severity = e => e.severity === 'critical' ? ['sev-crit','Critical'] : e.severity === 'warning' ? ['sev-warn','Warning'] : ['sev-info','Low'];
  const typeLabel = {fall: 'Fall alert', cry: 'Sound alert', connection: 'Connection', system: 'Receiver'};
  const source = e => (e.type === 'fall' || e.type === 'cry') ? 'Baby unit' : e.title.includes('range limit') || e.title.includes('Wander') ? 'BLE link' : 'Room receiver';
  const rows = events.map(e => {const [cls, label] = severity(e); return `<tr><td><div class="alert-cell"><span class="event-icon ${e.type}">${eventIcon(e.type)}</span><div class="alert-cell-body"><strong>${esc(e.title)}</strong><small>${esc(e.detail)}</small></div></div></td><td>${typeLabel[e.type] || 'Receiver'}</td><td>${source(e)}</td><td><time datetime="${esc(e.timestamp)}">${timeString(e.timestamp,true)}</time></td><td><span class="sev ${cls}">${label}</span></td><td>${e.acknowledged && ['cry','fall'].includes(e.type) ? '<span class="ack-label" title="Acknowledged on receiver">✓</span>' : '—'}</td></tr>`;}).join('');
  $('history-list').innerHTML = events.length ? `<div class="alert-table-wrap card"><table class="alert-table"><thead><tr><th>Alert</th><th>Type</th><th>Source</th><th>Timestamp</th><th>Severity</th><th>Ack</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<section class="card empty"><span class="empty-symbol">${icon('history',26)}</span><strong>${query || state.filter !== 'all' ? 'No matching events' : 'No events recorded'}</strong><p>${query || state.filter !== 'all' ? 'Try another search or filter.' : 'Your receiver activity will appear here.'}</p></section>`;
  setText('history-count',`${events.length} ${events.length === 1 ? 'event' : 'events'}${state.events.length !== events.length ? ` · ${state.events.length} total` : ''}`);
}
function paint() {
  const d = state.snapshot, r = d.receiver, v = live();
  const receiverLabel = v.fresh ? 'Online' : v.gateway && d.connection.serial ? 'Waiting' : state.receivedAt && !v.gateway ? 'Unknown' : 'Not connected';
  const babyLabel = v.baby ? 'Connected' : !v.fresh ? 'Waiting' : d.connection.status === 'waiting' ? 'Waiting' : 'No signal';
  const armedLabel = v.armed === true ? 'Armed' : v.armed === false ? 'Disarmed' : '—';
  const fallLabel = v.fall === true ? 'Active' : v.fall === false ? 'Clear' : v.fresh ? 'Unconfirmed' : '—';
  const cryLabel = v.cry === true ? 'Active' : v.cry === false ? 'Clear' : '—';
  const muteLabel = v.muted === null ? 'Unconfirmed' : v.muted > 0 ? `Muted · ${v.muted}s` : 'Not muted';
  setText('header-label',v.fresh ? 'Live' : v.gateway ? 'Gateway online' : state.receivedAt ? 'Disconnected' : 'Waiting');
  $('header-source').dataset.tone = v.fresh ? 'green' : state.receivedAt && !v.gateway ? 'red' : 'gray';
  setText('footer-status',v.gateway ? 'Connected to local gateway' : 'Waiting for a local connection'); paintHero(v);
  setPill('baby-pill',babyLabel,v.baby ? 'green' : v.fresh && babyLabel === 'No signal' ? 'amber' : 'gray');
  setPill('receiver-pill',receiverLabel,v.fresh ? 'green' : 'gray'); setPill('feed-pill',receiverLabel,v.fresh ? 'green' : 'gray'); setText('gateway-label',v.gateway ? 'Connected' : 'Not connected');
  const hasSession = state.receivedAt > 0;
  setText('metric-armed',armedLabel); setText('metric-armed-caption',v.armed === false ? 'Alarms paused' : 'Room receiver'); if ($('metric-armed')) $('metric-armed').dataset.tone = v.armed === true ? 'green' : '';
  setText('metric-age',shortAge(v.age)); setText('metric-age-caption',v.baby && d.signals && d.signals.rssi_dbm !== null ? `${d.signals.rssi_dbm} dBm · ${d.signals.rssi_quality} signal` : 'Reported signal age');
  setText('side-receiver-status',receiverLabel); $('side-connect')?.classList.toggle('hidden',v.fresh); setText('side-receiver-line',r.last_line || '—');
  if ($('donut-alerts')) {
    const counters = r.counters || {}, wander = counters.wander_reports || 0, alertTotal = (counters.fall_reports || 0) + (counters.cry_episodes || 0) + wander;
    $('donut-alerts').innerHTML = donut([{value: counters.fall_reports || 0, color: '#d11400'}, {value: counters.cry_episodes || 0, color: '#f2994a'}, {value: wander, color: '#2f9e63'}], hasSession ? alertTotal : '—');
    $('legend-alerts').innerHTML = `<span><i style="background:#d11400"></i>Fall ${hasSession ? counters.fall_reports : '—'}</span><span><i style="background:#f2994a"></i>Cry ${hasSession ? counters.cry_episodes : '—'}</span><span><i style="background:#2f9e63"></i>Wander ${hasSession ? wander : '—'}</span>`;
  }
  if ($('donut-events')) {
    const sev = {critical: 0, warning: 0, info: 0};
    state.events.forEach(e => {sev[e.severity] = (sev[e.severity] || 0) + 1;});
    $('donut-events').innerHTML = donut([{value: sev.critical, color: '#d11400'}, {value: sev.warning, color: '#f2994a'}, {value: sev.info, color: '#2f9e63'}], state.events.length || '—');
    $('legend-events').innerHTML = `<span><i style="background:#d11400"></i>Critical ${sev.critical}</span><span><i style="background:#f2994a"></i>Warning ${sev.warning}</span><span><i style="background:#2f9e63"></i>Info ${sev.info}</span>`;
  }
  for (const [key,value] of Object.entries({armed:armedLabel,fall:fallLabel,cry:cryLabel,mute:v.fresh ? muteLabel : '—',baby:babyLabel,age:v.age === null ? '—' : `~${shortAge(v.age)} ago`,port:d.connection.port || 'Not connected'})) setText(`feed-${key}`,value);
  setText('count-fall',hasSession ? r.counters.fall_reports : '—'); setText('count-cry',hasSession ? r.counters.cry_episodes : '—'); setText('count-ack',hasSession ? r.counters.acknowledgments : '—');
  setText('session-start',timeString(r.session_started_at)); setText('last-status',timeString(r.last_status_at,true)); setText('receiver-line',r.last_line || 'Waiting for receiver…');
  const error = state.lastError || d.diagnostics.last_error || ''; setText('feed-error',error); setText('settings-error',error);
  setText('settings-gateway',v.gateway ? 'Connected' : 'Not connected'); setText('settings-receiver',receiverLabel); setText('settings-baby',babyLabel); setText('settings-port',d.connection.port || 'Not connected');
  const roomV2 = d.protocol === 'esp32-room-v2'; setText('receiver-kind',roomV2 ? 'ESP32 · USB' : 'Arduino Uno · USB'); setText('feed-baud',roomV2 ? '115200 baud' : '9600 baud'); setText('settings-baud',roomV2 ? '115200' : '9600'); paintSignals(v);
  document.querySelectorAll('[data-room]').forEach(element => {element.textContent = preferences.room;}); paintAssistant();
  const fingerprint = state.events.map(e => `${e.id}:${e.acknowledged}`).join('|') || 'empty';
  if (state.eventsFingerprint !== fingerprint || state.eventsFingerprint === '') {if ($('recent-events')) $('recent-events').innerHTML = recentEvents(); paintHistory(); state.eventsFingerprint = fingerprint || 'empty';}
}
function paintAssistant() {
  const sim = state.simulation;
  if (!$('assistant-models')) return;
  if (!sim || !sim.active) {setText('assistant-models', 'Ask from the project docs and recent events. The caregiver card uses this gateway’s stored events. Without a model key, answers are quoted and the card is written by the deterministic generator.'); return;}
  const ranked = sim.motion_probs ? Object.entries(sim.motion_probs).sort((a, b) => b[1] - a[1])[0] : null;
  const cry = typeof sim.cry_prob === 'number' ? ` Cry model ${Math.round(sim.cry_prob * 100)}%.` : '';
  const motion = ranked ? ` Motion model: ${ranked[0]} ${Math.round(ranked[1] * 100)}%.` : '';
  setText('assistant-models', `Simulation, no hardware. Replaying ${sim.activity}.${motion}${cry} In the graphs, motion is the recording; sound level is synthetic and signal strength is scripted.`);
}
async function askQuestion() {
  const input = $('ask-question'); if (!input || !state.backendUrl) return;
  const question = input.value.trim(); if (!question) return;
  setText('ask-answer', 'Searching the docs and recent events…'); setText('assistant-model', '…'); if ($('ask-citations')) $('ask-citations').replaceChildren();
  try {
    const response = await fetch(`${state.backendUrl}/api/ask`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({question}), signal: AbortSignal.timeout(20000)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'The assistant could not answer.');
    setText('ask-answer', data.answer || '');
    setText('assistant-model', data.model === 'extractive' ? 'Quoted, no generative model' : data.model === 'guardrail' ? 'Blocked' : `Model ${data.model}`);
    const list = $('ask-citations');
    if (list) list.innerHTML = (data.citations || []).slice(0, 4).map(item => `<li>${esc(item.source)} — ${esc(item.heading)}</li>`).join('');
  } catch (error) {setText('ask-answer', error.message); setText('assistant-model', 'Grounded');}
}
async function loadCareCard() {
  const box = $('care-live'); if (!box || !state.backendUrl) return;
  box.textContent = 'Scoring this session…';
  try {
    const response = await fetch(`${state.backendUrl}/api/v1/triage/summary`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({baby_profile_id: 'anon_infant_demo', window_hours: 24, mode: 'deterministic'}), signal: AbortSignal.timeout(20000)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'The care card could not be built.');
    const card = data.card || {};
    const steps = (card.caregiver_next_steps || []).map(item => `<li>${esc(item)}</li>`).join('');
    box.innerHTML = `<p class="assistant-answer"><strong>${esc(card.severity_tier)} · ${esc(data.risk && data.risk.risk_score)}/100</strong> — ${esc(card.headline)}</p><p class="small-note">${esc(card.pattern_analysis)}</p><ul class="assistant-cites">${steps}</ul><p class="small-note">${esc(data.model_id)}. The tier is from the rules, not a model. ${esc(card.disclaimer)}</p>`;
  } catch (error) {box.textContent = error.message;}
}
function toast(message) {setText('toast',message); $('toast').classList.add('show'); clearTimeout(state.toastTimer); state.toastTimer = setTimeout(() => $('toast').classList.remove('show'),4300);}
function beep() {
  if (!state.browserSound) return;
  try {
    state.audio ||= new (window.AudioContext || window.webkitAudioContext)(); state.audio.resume();
    const oscillator = state.audio.createOscillator(), gain = state.audio.createGain(); oscillator.connect(gain); gain.connect(state.audio.destination); oscillator.frequency.value = 660;
    gain.gain.setValueAtTime(.035,state.audio.currentTime); gain.gain.exponentialRampToValueAtTime(.001,state.audio.currentTime + .45); oscillator.start(); oscillator.stop(state.audio.currentTime + .45);
  } catch {toast('Alert audio is unavailable in this browser.');}
}
function switchTheme() {preferences.theme = preferences.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = preferences.theme; savePreferences(); $('theme-switch')?.setAttribute('aria-checked',preferences.theme === 'dark');}
function switchLang() {
  preferences.lang = preferences.lang === 'bn' ? 'en' : 'bn';
  document.documentElement.lang = preferences.lang;
  savePreferences();
  const toggle = $('lang-toggle'); if (toggle) toggle.textContent = AG_I18N[preferences.lang].actions.lang;
  renderView();
}
function setupDialog() {
  const element = $('dialog');
  element.innerHTML = `<div class="dialog-head"><div><div class="eyebrow">LOCAL CONNECTION</div><h2 id="dialog-title">Connect your receiver</h2></div><button class="icon-button" data-action="close-dialog" aria-label="Close dialog">${icon('close',18)}</button></div><div class="dialog-body"><ol class="setup-steps"><li><strong>Connect the room receiver by USB.</strong><p>Close Arduino Serial Monitor before starting the gateway.</p></li><li><strong>Start the gateway.</strong><p>Run these commands in the downloaded project folder. Replace COM4 with the receiver’s port. The first line is for the ESP32 room unit (v2.0), the second for the Arduino Uno receiver.</p><pre class="code-block">python -m pip install -r server/requirements.txt\npython server/app.py --list-ports\npython server/app.py --port COM4 --baud 115200 --protocol esp32-room-v2\npython server/app.py --port COM4 --baud 9600 --protocol uno-room-v1</pre></li><li><strong>Open the local dashboard.</strong><p><a href="http://127.0.0.1:8000" target="_blank" rel="noopener">http://127.0.0.1:8000 ${icon('arrow',12)}</a></p></li></ol><p class="small-note">The supplied firmware works unchanged. Use the local dashboard on the receiver’s computer for live data.</p><div class="dialog-actions"><a class="btn" href="./downloads/auraguard-project.zip" download>${icon('download',14)}Download project</a><button class="btn btn-primary" data-action="close-dialog">Done</button></div></div>`;
  if (!element.open) element.showModal();
}
function mergeEvents(previous,current) {const map = new Map(previous.map(e => [e.id,e])); for (const event of current) map.set(event.id,event); return [...map.values()].sort((a,b) => Date.parse(b.timestamp) - Date.parse(a.timestamp)).slice(0,2000);}
function paintSimulation(sim) {
  let bar = document.getElementById('simulation-bar');
  if (!sim || !sim.active) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = document.createElement('div'); bar.id = 'simulation-bar'; bar.setAttribute('role','status');
    bar.style.cssText = 'position:sticky;top:0;z-index:50;padding:8px 16px;background:#916322;color:#fffefa;font:600 13px/1.4 Manrope,system-ui,sans-serif;text-align:center';
    document.body.prepend(bar);
  }
  const probs = sim.motion_probs ? Object.entries(sim.motion_probs).sort((a,b) => b[1] - a[1])[0] : null;
  const detail = sim.phase === 'imu' ? `${sim.activity} recording · |a| ${sim.accel_g} g${probs ? ` · motion model: ${probs[0]} ${Math.round(probs[1] * 100)}%` : ''}`
    : sim.phase === 'cry' ? `synthetic cry audio · cry model: ${sim.cry_prob === null ? 'n/a' : Math.round(sim.cry_prob * 100) + '%'}`
    : sim.phase === 'link_loss' ? 'scripted link loss' : 'starting';
  bar.textContent = `SIMULATION MODE — no hardware attached. Replaying recorded sensor data: ${detail}.`;
  bar.title = sim.source;
}
function receive(raw,initial = false) {
  paintSimulation(raw && raw.simulation);
  state.simulation = raw && raw.simulation ? raw.simulation : null;
  const fresh = ReceiverProfile.normalize(raw); state.simulated = !!(state.simulation && state.simulation.active); LiveSignals.ingest(fresh.signals);
  const sessionChanged = state.snapshot.receiver.session_started_at && state.snapshot.receiver.session_started_at !== fresh.receiver.session_started_at;
  if (sessionChanged) state.events = [];
  const prior = new Set(state.events.map(e => e.id));
  state.snapshot = fresh; state.receivedAt = Date.now(); state.connected = true; state.lastError = ''; state.events = mergeEvents(state.events,fresh.events);
  if (!initial && !sessionChanged && fresh.events.some(e => !prior.has(e.id) && !e.acknowledged && ['fall','cry'].includes(e.type) && ['warning','critical'].includes(e.severity))) beep(); paint();
}
async function refreshEvents(generation) {
  try {const response = await fetch(`${state.backendUrl}/api/events?limit=2000`,{cache:'no-store',signal:AbortSignal.timeout(5000)}); if (!response.ok) return; const events = ReceiverProfile.cleanEvents(await response.json()); if (generation !== state.generation) return; state.events = mergeEvents(state.events,events); paint();} catch { /* Snapshots still include recent events. */ }
}
function closeTransport() {clearTimeout(state.reconnectTimer); state.reconnectTimer = null; if (state.ws) {state.ws.onclose = null; state.ws.onerror = null; state.ws.close(); state.ws = null;}}
function scheduleReconnect(generation) {clearTimeout(state.reconnectTimer); state.reconnectTimer = setTimeout(() => {if (generation === state.generation) connectGateway(true);},3000);}
function openSocket(generation) {
  const url = new URL('/ws',state.backendUrl); url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'; const socket = new WebSocket(url); state.ws = socket;
  socket.onmessage = event => {if (generation !== state.generation || state.ws !== socket) return; try {receive(JSON.parse(event.data));} catch (error) {state.lastError = error.message; state.connected = false; paint(); socket.close();}};
  socket.onclose = () => {if (generation !== state.generation || state.ws !== socket) return; state.ws = null; scheduleReconnect(generation);};
  socket.onerror = () => {if (state.ws === socket) socket.close();};
}
async function connectGateway(quiet = false) {
  if (!state.backendUrl) {setupDialog(); return;}
  const generation = ++state.generation; closeTransport(); state.connecting = true;
  try {
    const response = await fetch(`${state.backendUrl}/api/status`,{cache:'no-store',signal:AbortSignal.timeout(4500)}); if (!response.ok) throw new Error('Local gateway unavailable.'); const raw = await response.json(); if (generation !== state.generation) return;
    receive(raw,true); openSocket(generation); refreshEvents(generation); if (!quiet) toast('Connected to the local gateway.');
  } catch (error) {if (generation !== state.generation) return; state.connected = false; state.lastError = error.message; paint(); if (state.hosted && !state.receivedAt && (state.failures = (state.failures || 0) + 1) >= 5) {state.backendUrl = ''; return;} scheduleReconnect(generation); if (!quiet) toast(error.message);}
  finally {if (generation === state.generation) state.connecting = false;}
}
function exportEvents() {
  if (!state.events.length) {toast('No events to export yet.'); return;}
  const cell = value => {let text = String(value ?? ''); if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`; return `"${text.replaceAll('"','""')}"`;};
  const rows = [['timestamp','type','severity','title','detail','acknowledged'],...state.events.map(e => [e.timestamp,e.type,e.severity,e.title,e.detail,e.acknowledged])];
  const url = URL.createObjectURL(new Blob([rows.map(row => row.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'})); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'auraguard-events.csv'; document.body.append(anchor); anchor.click(); anchor.remove(); setTimeout(() => URL.revokeObjectURL(url),2000); toast('Event history exported.');
}
document.addEventListener('click',event => {
  const nav = event.target.closest('[data-view]'); if (nav) {event.preventDefault(); navigate(nav.dataset.view); return;}
  const filter = event.target.closest('[data-filter]'); if (filter) {state.filter = filter.dataset.filter; document.querySelectorAll('[data-filter]').forEach(button => {const active = button.dataset.filter === state.filter; button.classList.toggle('active',active); button.setAttribute('aria-pressed',active);}); paintHistory(); return;}
  const action = event.target.closest('[data-action]'); if (!action || action.disabled) return;
  switch (action.dataset.action) {case 'setup': setupDialog(); break; case 'close-dialog': $('dialog').close(); break; case 'theme': switchTheme(); break; case 'lang': switchLang(); break; case 'sound': state.browserSound = !state.browserSound; action.setAttribute('aria-checked',state.browserSound); if (state.browserSound) beep(); break; case 'export': exportEvents(); break; case 'reconnect': connectGateway(); break; case 'care-card': loadCareCard(); break;}
});
document.addEventListener('input',event => {if (event.target.id === 'event-search') {state.search = event.target.value; paintHistory();}});
document.addEventListener('submit',event => {if (event.target.id === 'ask-form') {event.preventDefault(); askQuestion(); return;} if (event.target.id !== 'preferences-form') return; event.preventDefault(); preferences.room = $('room-name').value.trim() || 'Baby’s room'; preferences.hour12 = $('time-format').value === 'true'; savePreferences(); state.eventsFingerprint = ''; paint(); toast('Preferences saved.');});
window.addEventListener('hashchange',() => {const view = location.hash.slice(1); if (view !== state.view) navigate(view);});
document.addEventListener('visibilitychange',() => {if (!document.hidden) {paint(); if (state.backendUrl && !state.connected && !state.connecting) connectGateway(true);}});
document.documentElement.dataset.theme = preferences.theme; renderShell();
setInterval(() => {if (state.connected && Date.now() - state.receivedAt >= 6000) {state.connected = false; if (state.ws) state.ws.close();} paint();},1000);
const localHost = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname) || /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(location.hostname) || location.hostname.endsWith('.local');
/* The page is served by its own gateway, locally or hosted, so try that origin. A host with no gateway behind it is given up on after a few tries. */
if (/^https?:$/.test(location.protocol) && location.hostname !== 'terminal.local') {state.backendUrl = location.origin; state.hosted = !localHost; connectGateway(true);}
