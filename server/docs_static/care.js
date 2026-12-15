/* ChronicCare demo + evaluation sections of the live /docs page.
   Everything shown is fetched from the running server; text is written with
   textContent so API content can never inject markup. */
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  };
  const percent = (value) => (typeof value === "number" ? `${(value * 100).toFixed(1)}%` : "n/a");
  const t = (key, vars) => (typeof window.docsT === "function" ? window.docsT(key, vars) : key);
  const TONE = { ROUTINE: "green", WARNING: "amber", CRITICAL: "red" };
  let lastDemo = null;
  let lastModels = null;
  let lastReport = null;

  function list(title, items) {
    const wrap = el("div", "care-list");
    wrap.appendChild(el("h4", null, title));
    const ul = el("ul");
    for (const item of items) ul.appendChild(el("li", null, item));
    wrap.appendChild(ul);
    return wrap;
  }

  function table(headers, rows) {
    const node = el("table", "table");
    const head = el("tr");
    for (const header of headers) head.appendChild(el("th", null, header));
    node.appendChild(el("thead")).appendChild(head);
    const body = node.appendChild(el("tbody"));
    for (const row of rows) {
      const tr = el("tr");
      row.cells.forEach((cell) => tr.appendChild(el("td", null, cell)));
      if (row.selected) tr.dataset.selected = "true";
      body.appendChild(tr);
    }
    return node;
  }

  function renderDemo(data) {
    lastDemo = data;
    const out = $("care-output");
    out.replaceChildren();
    const card = data.card;
    const head = el("div", "care-head");
    const tier = el("span", "chip", `${card.severity_tier} · ${data.risk.risk_score}/100`);
    tier.dataset.tone = TONE[card.severity_tier];
    head.append(tier, el("span", "chip", t("care.writtenBy", {model: data.model_id})), el("span", "chip", t("care.synthetic")));
    out.appendChild(head);
    out.appendChild(el("h3", null, card.headline));
    out.appendChild(el("p", "care-analysis", card.pattern_analysis));
    out.appendChild(el("p", "section-note", t("care.quotesNote")));

    const bars = el("div", "care-bars");
    const peak = Math.max(1, ...data.hourly.map((hour) => hour.cry_minutes));
    for (const hour of data.hourly) {
      const bar = el("span", "care-bar");
      bar.style.height = `${Math.max(3, (hour.cry_minutes / peak) * 100)}%`;
      if (hour.anomalous) bar.dataset.anomalous = "true";
      bar.title = `${hour.hour.slice(11, 16)} UTC · ${hour.cry_minutes} cry min · ${hour.agitation_spikes} agitation spikes${hour.anomalous ? " · outside baseline" : ""}`;
      bars.appendChild(bar);
    }
    out.appendChild(el("p", "section-note", t("care.cryNote")));
    out.appendChild(bars);

    const columns = el("div", "live-columns");
    const left = el("article", "card");
    left.append(list(t("care.nextSteps"), card.caregiver_next_steps), list(t("care.redFlags"), card.pediatrician_red_flags));
    const right = el("article", "card");
    right.appendChild(list(t("care.whyTier"), data.risk.reasons.map((reason) => `${reason.code} (${reason.score}): ${window.docsPhrase ? window.docsPhrase(reason.detail) : reason.detail}`)));
    right.appendChild(list(t("care.retrieved"), data.sources.map((source) => `${source.title} — knowledge_base/${source.source}`)));
    const cites = (data.citations || []).filter((item) => item.bullet_id);
    if (cites.length) {
      right.appendChild(list(t("care.sources"), cites.map((item) => `${item.bullet_id} · ${item.source}${item.basis ? ` · ${item.basis}` : ""}`)));
    }
    const guard = data.guardrails;
    const guardLines = [
      t("care.tierSet", {tier: guard.tier_source, disclaimer: guard.disclaimer_source}),
      t("care.grounded", {n: guard.grounding.grounded, total: guard.grounding.total}),
    ];
    if (guard.note_dropped) guardLines.push(t("care.noteDropped", {hits: guard.note_injection.join(", ")}));
    const redacted = Object.keys(guard.note_pii_redacted || {});
    if (redacted.length) guardLines.push(t("care.pii", {fields: redacted.join(", ")}));
    if (guard.fallback_reason) guardLines.push(t("care.fallback", {reason: guard.fallback_reason}));
    if (data.usage.prompt_tokens) guardLines.push(t("care.tokens", {prompt: data.usage.prompt_tokens, completion: data.usage.completion_tokens}));
    right.appendChild(list(t("care.guardrails"), guardLines));
    columns.append(left, right);
    out.appendChild(columns);
    if (data.trace && Array.isArray(data.trace.steps) && data.trace.steps.length) {
      out.appendChild(el("h3", "subhead", t("care.trace")));
      const flow = el("div", "flow care-trace");
      data.trace.steps.forEach((step, index) => {
        if (index) flow.appendChild(Object.assign(el("span", "flow-arrow"), { "aria-hidden": "true" }));
        const node = el("div", "flow-node");
        node.dataset.state = step.name === "fallback" ? "warn" : "up";
        node.append(el("span", "flow-title", step.name), el("span", "flow-detail", `${step.ms} ms · ${step.summary || ""}`));
        flow.appendChild(node);
      });
      out.appendChild(flow);
    }
    out.appendChild(el("p", "care-disclaimer", card.disclaimer));
  }

  async function runDemo(scenario) {
    const out = $("care-output");
    out.replaceChildren(el("p", "section-note", t("care.running")));
    try {
      const response = await fetch("/api/v1/demo/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario, mode: $("care-mode").value, caregiver_note: $("care-note").value || null }),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      renderDemo(await response.json());
    } catch (error) {
      out.replaceChildren(el("p", "section-note", t("care.failed", {message: error.message})));
    }
  }

  function renderModels(models) {
    lastModels = models;
    const rows = models.models.map((model) => ({ cells: [model.role, model.id, String(model.calls), String(model.failures), model.latency_ms_p50 === null ? "—" : `${model.latency_ms_p50} ms`, `${model.prompt_tokens} / ${model.completion_tokens}`] }));
    rows.push({ cells: [t("care.fallbackName"), models.fallback, t("care.always"), "—", "—", "0"] });
    const wrap = $("models-live");
    wrap.replaceChildren(
      el("p", "section-note", models.configured
        ? t("care.configured", {hour: models.calls_last_hour, budgetHour: models.budget_per_hour, today: models.calls_today, budgetDay: models.budget_per_day})
        : t("care.none")),
      table([t("care.role"), t("care.model"), t("care.calls"), t("care.failures"), t("care.latency"), t("care.tokenCol")], rows),
      el("p", "section-note", t("care.runtime", {retrieval: models.retrieval_strategy, anomaly: models.anomaly_method, hits: models.cache.hits, misses: models.cache.misses, stored: models.telemetry_events_stored})),
    );
  }

  function renderEvals(report) {
    lastReport = report;
    const wrap = $("eval-output");
    const suites = report.suites;
    const llm = report.language_models;
    wrap.replaceChildren();
    const models = llm.status === "ran" ? t("eval.ran", {models: llm.models_answering.join(", ")}) : t("eval.notRun", {reason: llm.reason});
    wrap.appendChild(el("p", "section-note", t("eval.report", {when: report.generated_at, commit: report.commit, seconds: report.runtime_seconds, models})));

    wrap.appendChild(el("h3", "subhead", t("eval.selectedTitle")));
    wrap.appendChild(table([t("eval.decision"), t("eval.selected")], Object.entries(report.selected).map(([name, value]) => ({ cells: [name.replaceAll("_", " "), typeof value === "object" ? JSON.stringify(value) : value] }))));

    for (const [task, data] of Object.entries(suites.edge_models.tasks)) {
      wrap.appendChild(el("h3", "subhead", t("eval.edge", {task, n: data.test_windows})));
      wrap.appendChild(table([t("eval.model"), t("eval.accuracy"), t("eval.macro"), t("eval.stored"), t("eval.host")], Object.entries(data.candidates).map(([name, row]) => ({ selected: name === data.selected, cells: [name + (name === data.shipped ? t("eval.shipped") : ""), percent(row.accuracy), row.macro_f1.toFixed(4), String(row.stored_values), String(row.host_microseconds_per_inference)] }))));
    }

    const real = suites.real_imu;
    if (real) {
      wrap.appendChild(el("h3", "subhead", t("eval.realTitle")));
      wrap.appendChild(el("p", "section-note", `${real.data} ${real.limitation}`));
      wrap.appendChild(table([t("eval.recording"), t("eval.seconds"), t("eval.peak"), t("eval.windows"), t("eval.candidates"), t("eval.alerts"), t("eval.vetoed")], Object.entries(real.activities).map(([name, row]) => ({ cells: [name, String(row.seconds), String(row.peak_accel_g), `${row.window_classes.normal} / ${row.window_classes.active} / ${row.window_classes.fall}`, String(row.fall_candidates), String(row.fall_alerts), String(row.vetoed_by_model)] }))));
      wrap.appendChild(el("p", "section-note", t("eval.everyday", {seconds: real.everyday_activities.seconds, alerts: real.everyday_activities.fall_alerts, finding: real.finding})));
      wrap.appendChild(table([t("eval.simModel"), t("eval.stationary"), t("eval.moving"), t("eval.everydayFall")], Object.entries(real.model_comparison_on_everyday_windows).map(([name, row]) => ({ selected: name === real.selected, cells: [name, percent(row.stationary_windows_called_normal), percent(row.moving_windows_called_active), `${row.everyday_windows_called_fall} of ${row.everyday_windows}`] }))));
    }

    wrap.appendChild(el("h3", "subhead", t("eval.anomalyTitle")));
    wrap.appendChild(table([t("eval.config"), t("eval.precision"), t("eval.recall"), t("eval.f1"), t("eval.falseHours")], Object.entries(suites.anomaly.test).map(([name, row]) => ({ selected: name === suites.anomaly.selected, cells: [name, percent(row.precision), percent(row.recall), row.f1.toFixed(4), String(row.false_alarm_hours_per_normal_day)] }))));

    const risk = suites.risk_fusion;
    wrap.appendChild(el("h3", "subhead", t("eval.riskTitle")));
    const failed = [...risk.golden_cases, ...risk.simulated_scenarios].filter((item) => !item.passed);
    const failedText = failed.length ? t("eval.failed", {items: failed.map((item) => `${item.id} (expected ${item.expected}, got ${item.got})`).join("; ")}) : "";
    wrap.appendChild(el("p", "section-note", t("eval.riskNote", {accuracy: percent(risk.tier_accuracy), total: risk.total, recall: percent(risk.critical_recall), falseCritical: risk.false_critical, failed: failedText})));

    wrap.appendChild(el("h3", "subhead", t("eval.retrievalTitle")));
    wrap.appendChild(table([t("eval.strategy"), t("eval.hit1"), t("eval.hit3"), t("eval.mrr"), t("eval.meanTokens")], Object.entries(suites.retrieval.strategies).map(([name, row]) => ({ selected: name === suites.retrieval.selected, cells: [name, percent(row.hit_at_1), percent(row.hit_at_3), row.mrr.toFixed(4), String(row.mean_context_tokens_top3 ?? "n/a")] }))));
    if (suites.retrieval.dense_embeddings.status !== "ran") wrap.appendChild(el("p", "section-note", t("eval.dense", {reason: suites.retrieval.dense_embeddings.reason})));

    wrap.appendChild(el("h3", "subhead", t("eval.tokenTitle")));
    wrap.appendChild(table([t("eval.promptLevel"), t("eval.sent"), t("eval.meanPrompt"), t("eval.reduction"), t("eval.retention")], Object.entries(suites.token_optimization.levels).map(([name, row]) => ({ selected: name === suites.token_optimization.selected, cells: [name, row.what_is_sent, String(row.mean_prompt_tokens_estimated), percent(row.reduction_vs_baseline), percent(row.served_bullet_retention)] }))));
    const measured = suites.token_optimization.provider_measured;
    wrap.appendChild(measured.status === "ran"
      ? table([t("eval.providerRan"), t("eval.providerPrompt"), t("eval.completion"), t("eval.servedBy"), t("eval.meanLatency")], Object.entries(measured.rows).map(([name, row]) => ({ cells: [name, String(row.mean_prompt_tokens_provider), String(row.mean_completion_tokens), percent(row.cards_served_by_model), `${row.mean_latency_ms} ms`] })))
      : el("p", "section-note", t("eval.providerNone", {reason: measured.reason})));

    const cards = suites.action_cards;
    wrap.appendChild(el("h3", "subhead", t("eval.cards", {n: Object.values(cards.generators)[0].summary.cases})));
    wrap.appendChild(table([t("eval.generator"), t("eval.allChecks"), t("eval.tier"), t("eval.schema"), t("eval.grounded"), t("eval.safety"), t("eval.p95"), t("eval.composite")], Object.entries(cards.generators).map(([name, data]) => ({ selected: name === cards.selected, cells: [name, percent(data.summary.all_checks_passed), percent(data.summary.tier_accuracy), percent(data.summary.schema_valid), percent(data.summary.grounded), percent(data.summary.safety), `${data.summary.latency_ms_p95} ms`, data.summary.composite.score.toFixed(4)] }))));
    const raw = Object.entries(cards.generators).filter(([, data]) => data.summary.raw_model_output);
    if (raw.length) wrap.appendChild(table([t("eval.rawTitle"), t("eval.answered"), t("eval.schemaValid"), t("eval.tierMatch"), t("eval.disclaimerExact"), t("eval.meanGround"), t("eval.served")], raw.map(([name, data]) => { const r = data.summary.raw_model_output; return { cells: [name, `${r.answered}/${data.summary.cases}`, percent(r.schema_valid), percent(r.tier_matched_engine), percent(r.disclaimer_exact), String(r.mean_grounding_share), percent(data.summary.served_by_model)] }; })));
    wrap.appendChild(el("p", "section-note", cards.note));

    wrap.appendChild(el("h3", "subhead", t("eval.resilience", {rate: percent(suites.resilience.pass_rate)})));
    wrap.appendChild(table([t("eval.check"), t("eval.result"), t("eval.detail")], suites.resilience.checks.map((item) => ({ cells: [item.check, item.passed ? t("eval.pass") : t("eval.fail"), String(item.detail).slice(0, 120)] }))));

    wrap.appendChild(el("h3", "subhead", t("eval.limits")));
    const limits = el("ul", "care-limits");
    for (const item of report.limitations) limits.appendChild(el("li", null, item));
    wrap.appendChild(limits);
  }

  async function load(url, render, target) {
    try {
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      render(await response.json());
    } catch (error) {
      $(target).replaceChildren(el("p", "section-note", t("care.unavailable", {message: error.message})));
    }
  }

  function renderAnswer(data) {
    const out = $("ask-output");
    out.replaceChildren();
    const head = el("div", "care-head");
    head.appendChild(el("span", "chip", data.model === "extractive" ? t("care.quoted") : data.model === "guardrail" ? t("care.blocked") : t("care.modelChip", {model: data.model})));
    out.appendChild(head);
    out.appendChild(el("p", "care-analysis", data.answer || ""));
    const cites = data.citations || [];
    if (cites.length) out.appendChild(list(t("care.citations"), cites.slice(0, 6).map((item) => `${item.source} — ${item.heading}`)));
  }

  function renderSession(data) {
    const out = $("ask-output");
    const card = data.card;
    out.replaceChildren();
    const head = el("div", "care-head");
    const tier = el("span", "chip", `${card.severity_tier} · ${data.risk.risk_score}/100`);
    tier.dataset.tone = TONE[card.severity_tier];
    head.append(tier, el("span", "chip", t("care.writtenBy", {model: data.model_id})), el("span", "chip", t("care.sessionEvents")));
    out.appendChild(head);
    out.appendChild(el("h3", null, card.headline));
    out.appendChild(el("p", "care-analysis", card.pattern_analysis));
    out.appendChild(el("p", "section-note", t("care.quotesNote")));
    out.appendChild(list(t("care.nextSteps"), card.caregiver_next_steps));
    out.appendChild(list(t("care.redFlags"), card.pediatrician_red_flags));
    out.appendChild(el("p", "section-note", t("care.notDiagnosis")));
    out.appendChild(el("p", "care-disclaimer", card.disclaimer));
  }

  async function askGateway(event) {
    event.preventDefault();
    const out = $("ask-output");
    const question = $("ask-question").value.trim();
    if (!question) return;
    out.replaceChildren(el("p", "section-note", t("care.searching")));
    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `HTTP ${response.status}`);
      renderAnswer(data);
    } catch (error) {
      out.replaceChildren(el("p", "section-note", t("care.askFail", {message: error.message})));
    }
  }

  async function sessionCard() {
    const out = $("ask-output");
    out.replaceChildren(el("p", "section-note", t("care.scoring")));
    try {
      const response = await fetch("/api/v1/triage/summary", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ baby_profile_id: "anon_infant_demo", window_hours: 24, mode: "deterministic" }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `HTTP ${response.status}`);
      renderSession(data);
    } catch (error) {
      out.replaceChildren(el("p", "section-note", t("care.sessionFail", {message: error.message})));
    }
  }

  document.querySelectorAll("[data-scenario]").forEach((button) => button.addEventListener("click", () => runDemo(button.dataset.scenario)));
  const askForm = $("ask-form");
  if (askForm) askForm.addEventListener("submit", askGateway);
  const sessionButton = $("session-card");
  if (sessionButton) sessionButton.addEventListener("click", sessionCard);
  document.addEventListener("docs-lang", () => {
    if (lastDemo) renderDemo(lastDemo);
    if (lastModels) renderModels(lastModels);
    if (lastReport) renderEvals(lastReport);
  });
  load("/api/v1/models", renderModels, "models-live");
  load("/api/v1/evals/latest", renderEvals, "eval-output");
  setInterval(() => load("/api/v1/models", renderModels, "models-live"), 15000);
})();
