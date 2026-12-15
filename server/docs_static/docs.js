/* AuraGuard live /docs page. All dynamic text is written with textContent so
   admin-editable content can never inject markup. */
"use strict";

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function relTime(iso) {
  if (!iso) return "—";
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return `${Math.floor(seconds)}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

function toneForStatus(status) {
  if (status === "connected") return "green";
  if (status === "stale" || status === "waiting") return "amber";
  return "red";
}

function stateForStatus(status) {
  if (status === "connected") return "up";
  if (status === "stale" || status === "waiting") return "warn";
  return "down";
}

function renderPitch(payload) {
  const pitch = payload.pitch || {};
  $("product-name").textContent = pitch.product_name || "AuraGuard";
  document.title = `${pitch.product_name || "AuraGuard"} — Live Docs`;
  $("tagline").textContent = pitch.tagline || "";
  $("pitch-problem").textContent = pitch.problem || "";
  $("pitch-users").textContent = pitch.users || "";
  $("pitch-approach").textContent = pitch.approach || "";
  for (const id of ["repo-link", "footer-repo"]) {
    const link = $(id);
    if (pitch.repo_url) { link.href = pitch.repo_url; link.classList.remove("hidden"); }
    else link.classList.add("hidden");
  }
  const wrap = $("video-wrap");
  if (pitch.video_url) {
    const video = $("pitch-video");
    const src = video.getAttribute("src");
    if (src !== pitch.video_url) video.src = pitch.video_url;
    wrap.classList.remove("hidden");
  } else wrap.classList.add("hidden");

  const grid = $("feature-grid");
  grid.replaceChildren();
  (pitch.features || []).forEach((feature, index) => {
    const card = el("div", "feature-card");
    card.appendChild(el("span", "feature-num", String(index + 1)));
    card.appendChild(el("p", null, feature));
    grid.appendChild(card);
  });

  const team = $("team-grid");
  team.replaceChildren();
  if (!payload.team || payload.team.length === 0) {
    team.appendChild(el("p", "team-empty", "Team members are added through the admin panel."));
  }
  for (const member of payload.team || []) {
    const card = el("div", "team-card");
    if (member.image_url) {
      const img = el("img", "team-photo");
      img.src = member.image_url;
      img.alt = `Photo of ${member.name}`;
      card.appendChild(img);
    } else {
      const initials = member.name.split(/\s+/).map((part) => part[0]).join("").slice(0, 2).toUpperCase();
      card.appendChild(el("div", "team-initials", initials));
    }
    card.appendChild(el("div", "team-name", member.name));
    if (member.role) card.appendChild(el("div", "team-role", member.role));
    if (member.email) {
      const mail = el("a", "team-email", member.email);
      mail.href = `mailto:${member.email}`;
      card.appendChild(mail);
    }
    team.appendChild(card);
  }
}

function renderLive(live) {
  lastLive = live;
  const pill = $("status-pill");
  const status = (live.connection && live.connection.status) || "offline";
  pill.dataset.tone = toneForStatus(status);
  $("status-text").textContent = statusLabel(status);

  const chips = $("hero-chips");
  chips.replaceChildren(
    el("span", "chip", `protocol ${live.protocol}`),
    Object.assign(el("span", "chip", `link ${status}`), { dataset: { tone: toneForStatus(status) } }),
    el("span", "chip", `${live.event_total} events stored`),
  );
  if (live.simulation) {
    const sim = live.simulation;
    chips.prepend(Object.assign(el("span", "chip", `SIMULATION: replaying ${sim.activity} (${sim.accel_g} g)`), { dataset: { tone: "amber" }, title: sim.source }));
  }
  if (live.receiver && live.receiver.armed !== null && live.receiver.armed !== undefined) {
    chips.appendChild(el("span", "chip", live.receiver.armed ? "armed" : "disarmed"));
  }

  // Flow diagram node states.
  const nodeState = stateForStatus(status);
  const serialState = live.connection && live.connection.serial ? "up" : "down";
  const states = { sensors: nodeState, esp32: nodeState, ble: nodeState, uno: serialState, gateway: "up", dashboard: "up" };
  document.querySelectorAll("#flow .flow-node").forEach((node) => {
    node.dataset.state = states[node.dataset.node] || "warn";
  });

  // Counters.
  const counters = $("counter-grid");
  counters.replaceChildren();
  const addCounter = (value, label, tone) => {
    const card = el("div", "counter");
    if (tone) card.dataset.tone = tone;
    card.appendChild(el("div", "counter-value", String(value)));
    card.appendChild(el("div", "counter-label", label));
    counters.appendChild(card);
  };
  if (live.receiver) {
    const c = live.receiver.counters || {};
    addCounter(c.fall_reports ?? 0, "fall reports", "critical");
    addCounter(c.cry_episodes ?? 0, "cry episodes", "warning");
    addCounter(c.wander_reports ?? 0, "wander warnings", "warning");
    addCounter(c.acknowledgments ?? 0, "acknowledgments");
  }
  addCounter(live.event_total, "events this session");
  addCounter((live.diagnostics && live.diagnostics.invalid_packets) ?? 0, "invalid packets rejected");

  // Events.
  const list = $("event-list");
  list.replaceChildren();
  const events = live.recent_events || [];
  if (events.length === 0) {
    list.appendChild(el("li", "event-empty", "No events yet — the gateway records receiver events here as they happen."));
  }
  for (const event of events) {
    const item = el("li");
    const dot = el("span", "event-sev");
    dot.dataset.sev = event.severity;
    item.appendChild(dot);
    const body = el("span");
    body.appendChild(el("span", "event-title", event.title));
    body.appendChild(document.createTextNode(` — ${event.detail}`));
    item.appendChild(body);
    item.appendChild(el("span", "event-time", relTime(event.timestamp)));
    list.appendChild(item);
  }

  // Session facts.
  const info = $("session-info");
  info.replaceChildren();
  const rows = [
    ["protocol", live.protocol],
    ["link status", status],
    ["serial port", (live.connection && live.connection.port) || "not configured"],
    ["session started", live.session_started_at ? new Date(live.session_started_at).toLocaleString() : "—"],
    ["uptime", live.session_started_at ? relTime(live.session_started_at).replace(" ago", "") : "—"],
    ["server", live.server ? `${live.server.title} ${live.server.version}` : "—"],
    ["data generated", live.generated_at ? new Date(live.generated_at).toLocaleTimeString() : "—"],
  ];
  if (live.diagnostics && live.diagnostics.last_error) rows.push(["last diagnostic", live.diagnostics.last_error]);
  for (const [key, value] of rows) {
    info.appendChild(el("dt", null, key));
    info.appendChild(el("dd", null, value));
  }

  // Models.
  const models = $("model-grid");
  models.replaceChildren();
  for (const model of live.ai_models || []) {
    const card = el("div", "model-card");
    const head = el("h3", null, `${model.id} classifier`);
    head.appendChild(el("span", "model-kind", model.kind || "model"));
    card.appendChild(head);
    const classes = el("div", "model-classes");
    for (const name of model.classes || []) classes.appendChild(el("span", "model-class", name));
    card.appendChild(classes);
    card.appendChild(el("p", "model-meta", `${model.n_classes} classes · ${model.n_features} physics features · weights v${model.version} · runs on the ESP32`));
    if (model.feature_names && model.feature_names.length) {
      card.appendChild(el("p", "model-features", model.feature_names.join(" · ")));
    }
    models.appendChild(card);
  }
  if ((live.ai_models || []).length === 0) {
    models.appendChild(el("p", "team-empty", "No AI weight files found in server/ai/weights."));
  }

  // API table.
  const apiBody = $("api-table").querySelector("tbody");
  apiBody.replaceChildren();
  for (const route of live.api_routes || []) {
    const tr = el("tr");
    const method = el("td", "method", route.path === "/ws" ? "WS" : route.methods.join(" "));
    method.dataset.m = route.path === "/ws" ? "WS" : route.methods[0];
    tr.appendChild(method);
    tr.appendChild(el("td", "path", route.path));
    tr.appendChild(el("td", null, route.summary || ""));
    apiBody.appendChild(tr);
  }

  // Stack table.
  const stackBody = $("stack-table").querySelector("tbody");
  stackBody.replaceChildren();
  for (const row of live.tech_stack || []) {
    const tr = el("tr");
    tr.appendChild(el("td", null, row.layer));
    tr.appendChild(el("td", null, row.detail));
    stackBody.appendChild(tr);
  }

  // Guides open inside this site. GitHub stays available from the guide page.
  const library = live.docs_library || [];
  window.__docsLibrary = library;
  const docs = $("doc-list");
  docs.replaceChildren();
  for (const doc of library) {
    const item = el("li");
    const link = el("a", null, doc.path);
    link.href = `#guide/${doc.path}`;
    item.appendChild(link);
    item.appendChild(el("span", null, doc.title));
    docs.appendChild(item);
  }
  renderGuideNav(library);
}

function renderGuideNav(library) {
  const nav = $("guide-nav");
  if (!nav) return;
  const sig = library.map((doc) => doc.path).join("|");
  if (nav.dataset.sig === sig) {
    markActive();
    return;
  }
  nav.replaceChildren();
  for (const doc of library) {
    const link = el("a", null, doc.path.split("/").pop());
    link.href = `#guide/${doc.path}`;
    link.title = doc.title;
    nav.appendChild(link);
  }
  nav.dataset.sig = sig;
  markActive();
}

async function refreshFull() {
  try {
    const response = await fetch("/api/docs", { cache: "no-store" });
    if (!response.ok) return;
    const payload = await response.json();
    renderPitch(payload);
    renderLive(payload.live);
  } catch { /* keep the last good render */ }
}

async function refreshLive() {
  try {
    const response = await fetch("/api/docs/live", { cache: "no-store" });
    if (!response.ok) return;
    renderLive(await response.json());
  } catch { /* keep the last good render */ }
}

refreshFull();
setInterval(refreshLive, 4000);
setInterval(refreshFull, 20000);

/* Sidebar docs shell: theme, search, guide pages, on-this-page. */

function librarySet() {
  return new Set((window.__docsLibrary || []).map((doc) => doc.path));
}

function guidePathFromHash() {
  const hash = decodeURIComponent(location.hash);
  if (!hash.startsWith("#guide/")) return "";
  return hash.slice("#guide/".length);
}

function activeHref() {
  const guide = guidePathFromHash();
  if (guide) return `#guide/${guide}`;
  return location.hash || "#hero";
}

function markActive() {
  const href = activeHref();
  document.querySelectorAll("#docs-nav a").forEach((link) => {
    link.classList.toggle("active", link.getAttribute("href") === href);
  });
}

const CHROME = {
  en: {start: "Start", overview: "Overview", pitch: "Pitch", features: "Features", product: "Product", architecture: "Architecture", ai: "On-device AI", care: "ChronicCare", evals: "Evaluation", gateway: "This gateway", live: "Live data", api: "API reference", team: "Team", guidesLabel: "Guides", search: "Search docs", dashboard: "Open dashboard", menu: "Menu", night: "Night view", day: "Day view"},
  bn: {start: "শুরু", overview: "সারসংক্ষেপ", pitch: "ধারণা", features: "বৈশিষ্ট্য", product: "পণ্য", architecture: "কাঠামো", ai: "ডিভাইসের এআই", care: "কেয়ার", evals: "মূল্যায়ন", gateway: "এই গেটওয়ে", live: "লাইভ ডেটা", api: "এপিআই", team: "দল", guidesLabel: "গাইড", search: "ডক খুঁজুন", dashboard: "ড্যাশবোর্ড খুলুন", menu: "মেনু", night: "নাইট ভিউ", day: "ডে ভিউ"},
};
let docsLang = "en";
let lastLive = null;

function readPrefs() {
  try { return JSON.parse(localStorage.getItem("auraguard.preferences") || "{}") || {}; }
  catch { return {}; }
}

function statusLabel(status) {
  if (docsLang !== "bn") return status === "connected" ? "receiver live" : status;
  return {connected: "রিসিভার লাইভ", waiting: "অপেক্ষা", stale: "পুরনো", offline: "অফলাইন"}[status] || status;
}

function applyChrome() {
  const words = CHROME[docsLang] || CHROME.en;
  document.documentElement.lang = docsLang;
  document.querySelectorAll("[data-chrome]").forEach((node) => {
    const value = words[node.dataset.chrome];
    if (value) node.textContent = value;
  });
  const search = $("docs-search");
  if (search) search.placeholder = words.search;
  const note = $("docs-lang-note");
  if (note) {
    note.hidden = docsLang !== "bn";
    note.textContent = "গাইডের মূল লেখা ইংরেজিতেই আছে। ক্লিনিক্যাল অনুবাদ এখনো যোগ করা হয়নি।";
  }
  const langBtn = $("lang-toggle");
  if (langBtn) {
    langBtn.textContent = docsLang === "bn" ? "EN" : "বাং";
    langBtn.title = docsLang === "bn" ? "English" : "বাংলা";
    langBtn.setAttribute("aria-label", langBtn.title);
  }
  applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
}

function toggleLang() {
  docsLang = docsLang === "bn" ? "en" : "bn";
  try {
    const prefs = readPrefs();
    prefs.lang = docsLang;
    localStorage.setItem("auraguard.preferences", JSON.stringify(prefs));
  } catch { /* private mode */ }
  applyChrome();
  if (lastLive) renderLive(lastLive);
}

function applyTheme(theme) {
  const dark = theme === "dark";
  if (dark) document.documentElement.dataset.theme = "dark";
  else delete document.documentElement.dataset.theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = dark ? "#171b28" : "#f7f6f3";
  const button = $("theme-toggle");
  const words = CHROME[docsLang] || CHROME.en;
  if (button) {
    button.title = dark ? words.day : words.night;
    button.setAttribute("aria-label", button.title);
  }
}

function toggleTheme() {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  try {
    const prefs = JSON.parse(localStorage.getItem("auraguard.preferences") || "{}") || {};
    prefs.theme = next;
    localStorage.setItem("auraguard.preferences", JSON.stringify(prefs));
  } catch { /* private mode */ }
}

function setSidebar(open) {
  $("docs-sidebar").classList.toggle("open", open);
  $("docs-backdrop").hidden = !open;
  $("docs-menu").setAttribute("aria-expanded", open ? "true" : "false");
}

function escapeHtml(value) {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function slugify(value) {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "section";
}

function resolveDocPath(fromPath, href) {
  const base = fromPath.split("/").slice(0, -1);
  const stack = base.slice();
  for (const part of href.split("/")) {
    if (part === "..") stack.pop();
    else if (part && part !== ".") stack.push(part);
  }
  return stack.join("/");
}

function resolveHref(href, fromPath) {
  if (/^\s*javascript:/i.test(href)) return { href: "#", external: false };
  if (/^(https?:|mailto:)/i.test(href)) return { href, external: true };
  if (href.startsWith("#")) return { href: `#g-${slugify(href.slice(1))}`, external: false };
  const clean = href.split("#")[0].split("?")[0];
  const resolved = resolveDocPath(fromPath, clean);
  if (/\.(png|jpe?g|gif|webp|svg)$/i.test(resolved)) {
    return { href: `/api/docs/asset?path=${encodeURIComponent(resolved)}`, external: false };
  }
  const knownGuide = librarySet().has(resolved)
    || resolved === "README.md"
    || resolved.startsWith("docs/")
    || resolved.startsWith("evals/")
    || resolved.startsWith("knowledge_base/")
    || resolved.startsWith("data/recordings/");
  if (resolved.endsWith(".md") && knownGuide) {
    return { href: `#guide/${resolved}`, external: false };
  }
  return { href: `https://github.com/Sayed-47/auraguard/blob/main/${resolved}`, external: true };
}

function inlineFormat(escaped, fromPath) {
  let text = escaped.replace(/`([^`]+)`/g, "<code>$1</code>");
  text = text.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, href) => {
    const link = resolveHref(href, fromPath);
    return `<img src="${escapeHtml(link.href)}" alt="${alt}">`;
  });
  text = text.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, href) => {
    const link = resolveHref(href, fromPath);
    const extra = link.external ? ' target="_blank" rel="noopener"' : "";
    return `<a href="${escapeHtml(link.href)}"${extra}>${label}</a>`;
  });
  text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  return text;
}

function splitRow(line) {
  let text = line.trim();
  if (text.startsWith("|")) text = text.slice(1);
  if (text.endsWith("|")) text = text.slice(0, -1);
  return text.split("|").map((cell) => cell.trim());
}

function renderMarkdown(source, fromPath) {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const html = [];
  const used = new Map();
  let i = 0;
  const headingId = (text) => {
    const base = slugify(text);
    const n = (used.get(base) || 0) + 1;
    used.set(base, n);
    return `g-${n === 1 ? base : `${base}-${n}`}`;
  };
  const isFence = (line) => line.startsWith("```");
  const isHeading = (line) => /^#{1,4}\s/.test(line);
  const isQuote = (line) => line.startsWith(">");
  const isUl = (line) => /^\s*[-*] /.test(line);
  const isOl = (line) => /^\s*\d+\. /.test(line);
  const isRule = (line) => /^(-{3,}|\*{3,})$/.test(line.trim());
  const isTable = (index) => index + 1 < lines.length && lines[index].includes("|") && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1]);
  while (i < lines.length) {
    const line = lines[i];
    if (isFence(line)) {
      const buf = [];
      i += 1;
      while (i < lines.length && !isFence(lines[i])) { buf.push(lines[i]); i += 1; }
      if (i < lines.length) i += 1;
      html.push(`<pre class="md-code"><code>${escapeHtml(buf.join("\n"))}</code></pre>`);
      continue;
    }
    if (isHeading(line)) {
      const level = line.match(/^#+/)[0].length;
      const text = line.replace(/^#+\s+/, "");
      html.push(`<h${level} id="${headingId(text)}">${inlineFormat(escapeHtml(text), fromPath)}</h${level}>`);
      i += 1;
      continue;
    }
    if (isRule(line)) { html.push("<hr>"); i += 1; continue; }
    if (isQuote(line)) {
      const buf = [];
      while (i < lines.length && isQuote(lines[i])) { buf.push(lines[i].replace(/^>\s?/, "")); i += 1; }
      html.push(`<blockquote><p>${inlineFormat(escapeHtml(buf.join(" ")), fromPath)}</p></blockquote>`);
      continue;
    }
    if (isTable(i)) {
      const head = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim() !== "") { rows.push(splitRow(lines[i])); i += 1; }
      const cells = (row, tag) => row.map((cell) => `<${tag}>${inlineFormat(escapeHtml(cell), fromPath)}</${tag}>`).join("");
      html.push(`<table><thead><tr>${cells(head, "th")}</tr></thead><tbody>${rows.map((row) => `<tr>${cells(row, "td")}</tr>`).join("")}</tbody></table>`);
      continue;
    }
    if (isUl(line) || isOl(line)) {
      const ordered = isOl(line);
      const items = [];
      const test = ordered ? isOl : isUl;
      while (i < lines.length && test(lines[i])) {
        items.push(lines[i].replace(ordered ? /^\s*\d+\. / : /^\s*[-*] /, ""));
        i += 1;
      }
      const tag = ordered ? "ol" : "ul";
      html.push(`<${tag}>${items.map((item) => `<li>${inlineFormat(escapeHtml(item), fromPath)}</li>`).join("")}</${tag}>`);
      continue;
    }
    if (line.trim() === "") { i += 1; continue; }
    const buf = [line];
    i += 1;
    while (i < lines.length && lines[i].trim() !== "" && !isFence(lines[i]) && !isHeading(lines[i]) && !isQuote(lines[i]) && !isUl(lines[i]) && !isOl(lines[i]) && !isRule(lines[i]) && !isTable(i)) {
      buf.push(lines[i]);
      i += 1;
    }
    html.push(`<p>${inlineFormat(escapeHtml(buf.join(" ")), fromPath)}</p>`);
  }
  return html.join("\n");
}

function buildToc(mode) {
  const toc = $("docs-toc");
  if (!toc) return;
  toc.replaceChildren();
  toc.appendChild(el("p", "toc-label", "On this page"));
  const nodes = mode === "guide"
    ? [...$("guide-body").querySelectorAll("h2, h3")]
    : [...document.querySelectorAll("#live-sections > .hero, #live-sections > section")];
  for (const node of nodes) {
    const label = node.querySelector("h1, h2") ? node.querySelector("h1, h2").textContent : node.textContent;
    const link = el("a", node.tagName === "H3" ? "toc-h3" : "", label);
    link.href = `#${node.id}`;
    if (node.id.startsWith("g-")) {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        node.scrollIntoView();
      });
    }
    toc.appendChild(link);
  }
}

const guideCache = new Map();
let openPath = "";

async function openGuide(path) {
  $("live-sections").classList.add("hidden");
  $("guide-view").classList.remove("hidden");
  $("guide-path").textContent = path;
  const github = $("guide-github");
  github.href = `https://github.com/Sayed-47/auraguard/blob/main/${path}`;
  markActive();
  setSidebar(false);
  if (openPath !== path) {
    openPath = path;
    $("guide-body").replaceChildren(el("p", "section-note", "Loading…"));
    let doc = guideCache.get(path);
    if (!doc) {
      const response = await fetch(`/api/docs/source?path=${encodeURIComponent(path)}`, { cache: "no-store" });
      if (!response.ok) {
        $("guide-body").replaceChildren(el("p", "section-note", "That guide is not in the library."));
        buildToc("guide");
        return;
      }
      doc = await response.json();
      guideCache.set(path, doc);
    }
    if (openPath !== path) return;
    $("guide-body").innerHTML = renderMarkdown(doc.markdown, path);
    const title = $("guide-body").querySelector("h1");
    if (title) document.title = `${title.textContent} — AuraGuard Docs`;
  }
  buildToc("guide");
  window.scrollTo(0, 0);
}

function showLive(id) {
  $("live-sections").classList.remove("hidden");
  $("guide-view").classList.add("hidden");
  openPath = "";
  markActive();
  buildToc("live");
  setSidebar(false);
  if (id && id !== "hero") {
    const target = document.getElementById(id);
    if (target) target.scrollIntoView();
  }
}

function route() {
  const guide = guidePathFromHash();
  if (guide) openGuide(guide);
  else showLive(location.hash.replace("#", ""));
}

$("theme-toggle").addEventListener("click", toggleTheme);
$("lang-toggle").addEventListener("click", toggleLang);
docsLang = readPrefs().lang === "bn" ? "bn" : "en";
applyChrome();
$("docs-menu").addEventListener("click", () => setSidebar(!$("docs-sidebar").classList.contains("open")));
$("docs-backdrop").addEventListener("click", () => setSidebar(false));
$("docs-nav").addEventListener("click", (event) => {
  if (event.target.closest("a")) setSidebar(false);
});
$("docs-search").addEventListener("input", (event) => {
  const query = event.target.value.trim().toLowerCase();
  document.querySelectorAll("#docs-nav a").forEach((link) => {
    link.hidden = Boolean(query) && !`${link.textContent} ${link.title || ""}`.toLowerCase().includes(query);
  });
});
$("docs-search").addEventListener("keydown", (event) => {
  if (event.key !== "Enter") return;
  const first = [...document.querySelectorAll("#docs-nav a")].find((link) => !link.hidden);
  if (first) location.hash = first.getAttribute("href");
});
document.addEventListener("keydown", (event) => {
  if (event.key === "/" && document.activeElement !== $("docs-search") && document.activeElement.tagName !== "INPUT" && document.activeElement.tagName !== "TEXTAREA") {
    event.preventDefault();
    $("docs-search").focus();
  }
});
window.addEventListener("hashchange", route);
applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
buildToc("live");
route();
