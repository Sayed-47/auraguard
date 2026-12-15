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
  const TONE = { ROUTINE: "green", WARNING: "amber", CRITICAL: "red" };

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
    const out = $("care-output");
    out.replaceChildren();
    const card = data.card;
    const head = el("div", "care-head");
    const tier = el("span", "chip", `${card.severity_tier} · ${data.risk.risk_score}/100`);
    tier.dataset.tone = TONE[card.severity_tier];
    head.append(tier, el("span", "chip", `written by ${data.model_id}`), el("span", "chip", "synthetic telemetry"));
    out.appendChild(head);
    out.appendChild(el("h3", null, card.headline));
    out.appendChild(el("p", "care-analysis", card.pattern_analysis));

    const bars = el("div", "care-bars");
    const peak = Math.max(1, ...data.hourly.map((hour) => hour.cry_minutes));
    for (const hour of data.hourly) {
      const bar = el("span", "care-bar");
      bar.style.height = `${Math.max(3, (hour.cry_minutes / peak) * 100)}%`;
      if (hour.anomalous) bar.dataset.anomalous = "true";
      bar.title = `${hour.hour.slice(11, 16)} UTC · ${hour.cry_minutes} cry min · ${hour.agitation_spikes} agitation spikes${hour.anomalous ? " · outside baseline" : ""}`;
      bars.appendChild(bar);
    }
    out.appendChild(el("p", "section-note", "Cry minutes per hour over the 24-hour window; highlighted bars are hours the anomaly detector flagged against the 7-day baseline."));
    out.appendChild(bars);

    const columns = el("div", "live-columns");
    const left = el("article", "card");
    left.append(list("Caregiver next steps", card.caregiver_next_steps), list("Seek medical care if", card.pediatrician_red_flags));
    const right = el("article", "card");
    right.appendChild(list("Why this tier (rule-based)", data.risk.reasons.map((reason) => `${reason.code} (${reason.score}): ${reason.detail}`)));
    right.appendChild(list("Guidance retrieved", data.sources.map((source) => `${source.title} — knowledge_base/${source.source}`)));
    const cites = (data.citations || []).filter((item) => item.bullet_id);
    if (cites.length) {
      right.appendChild(list("Statement sources", cites.map((item) => `${item.bullet_id} · ${item.source}${item.basis ? ` · ${item.basis}` : ""}`)));
    }
    const guard = data.guardrails;
    const guardLines = [
      `Tier set by: ${guard.tier_source}; disclaimer: ${guard.disclaimer_source}`,
      `Statements traced to guidance: ${guard.grounding.grounded}/${guard.grounding.total}`,
    ];
    if (guard.note_dropped) guardLines.push(`Caregiver note dropped as a likely prompt injection (${guard.note_injection.join(", ")})`);
    const redacted = Object.keys(guard.note_pii_redacted || {});
    if (redacted.length) guardLines.push(`Personal data redacted from the note: ${redacted.join(", ")}`);
    if (guard.fallback_reason) guardLines.push(`Deterministic generator used: ${guard.fallback_reason}`);
    if (data.usage.prompt_tokens) guardLines.push(`Provider tokens: ${data.usage.prompt_tokens} prompt + ${data.usage.completion_tokens} completion`);
    right.appendChild(list("Guardrails", guardLines));
    columns.append(left, right);
    out.appendChild(columns);
    if (data.trace && Array.isArray(data.trace.steps) && data.trace.steps.length) {
      out.appendChild(el("h3", "subhead", "Pipeline trace"));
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
    out.replaceChildren(el("p", "section-note", "Running the pipeline on the server…"));
    try {
      const response = await fetch("/api/v1/demo/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario, mode: $("care-mode").value, caregiver_note: $("care-note").value || null }),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      renderDemo(await response.json());
    } catch (error) {
      out.replaceChildren(el("p", "section-note", `The scenario could not be run: ${error.message}`));
    }
  }

  function renderModels(models) {
    const rows = models.models.map((model) => ({ cells: [model.role, model.id, String(model.calls), String(model.failures), model.latency_ms_p50 === null ? "—" : `${model.latency_ms_p50} ms`, `${model.prompt_tokens} / ${model.completion_tokens}`] }));
    rows.push({ cells: ["fallback", models.fallback, "always available", "—", "—", "0"] });
    const wrap = $("models-live");
    wrap.replaceChildren(
      el("p", "section-note", models.configured
        ? `A model endpoint is configured on this server. Calls in the last hour: ${models.calls_last_hour} of ${models.budget_per_hour}. Today: ${models.calls_today} of ${models.budget_per_day}.`
        : "No language-model endpoint is configured on this server, so every card here is written by the deterministic generator. Nothing on this page is model output unless the card says so."),
      table(["Role", "Model", "Calls", "Failures", "p50 latency", "Tokens in / out"], rows),
      el("p", "section-note", `Runtime choices: retrieval = ${models.retrieval_strategy}, anomaly detector = ${models.anomaly_method}. Response cache: ${models.cache.hits} hits, ${models.cache.misses} misses. Telemetry events stored: ${models.telemetry_events_stored}.`),
    );
  }

  function renderEvals(report) {
    const wrap = $("eval-output");
    const suites = report.suites;
    const llm = report.language_models;
    wrap.replaceChildren();
    wrap.appendChild(el("p", "section-note", `Report generated ${report.generated_at} at commit ${report.commit} in ${report.runtime_seconds}s. Language models: ${llm.status === "ran" ? `ran (${llm.models_answering.join(", ")})` : `not run — ${llm.reason}`}.`));

    wrap.appendChild(el("h3", "subhead", "What the evals selected"));
    wrap.appendChild(table(["Decision", "Selected"], Object.entries(report.selected).map(([name, value]) => ({ cells: [name.replaceAll("_", " "), typeof value === "object" ? JSON.stringify(value) : value] }))));

    for (const [task, data] of Object.entries(suites.edge_models.tasks)) {
      wrap.appendChild(el("h3", "subhead", `On-device ${task} classifier (${data.test_windows} held-out simulator windows)`));
      wrap.appendChild(table(["Model", "Accuracy", "Macro-F1", "Stored values", "Host µs / inference"], Object.entries(data.candidates).map(([name, row]) => ({ selected: name === data.selected, cells: [name + (name === data.shipped ? " — shipped" : ""), percent(row.accuracy), row.macro_f1.toFixed(4), String(row.stored_values), String(row.host_microseconds_per_inference)] }))));
    }

    const real = suites.real_imu;
    if (real) {
      wrap.appendChild(el("h3", "subhead", "Shipped motion model on real recorded sensor data"));
      wrap.appendChild(el("p", "section-note", `${real.data} ${real.limitation}`));
      wrap.appendChild(table(["Recording", "Seconds", "Peak g", "Windows normal / active / fall", "Fall candidates", "Fall alerts", "Vetoed by model"], Object.entries(real.activities).map(([name, row]) => ({ cells: [name, String(row.seconds), String(row.peak_accel_g), `${row.window_classes.normal} / ${row.window_classes.active} / ${row.window_classes.fall}`, String(row.fall_candidates), String(row.fall_alerts), String(row.vetoed_by_model)] }))));
      wrap.appendChild(el("p", "section-note", `Everyday activities (${real.everyday_activities.seconds} s): ${real.everyday_activities.fall_alerts} fall alerts. ${real.finding}`));
      wrap.appendChild(table(["Model (trained on simulator only)", "Stationary windows called normal", "Moving windows called active", "Everyday windows called fall"], Object.entries(real.model_comparison_on_everyday_windows).map(([name, row]) => ({ selected: name === real.selected, cells: [name, percent(row.stationary_windows_called_normal), percent(row.moving_windows_called_active), `${row.everyday_windows_called_fall} of ${row.everyday_windows}`] }))));
    }

    wrap.appendChild(el("h3", "subhead", "Anomaly detectors (held-out seeds)"));
    wrap.appendChild(table(["Configuration", "Precision", "Recall", "F1", "False-alarm hours / normal day"], Object.entries(suites.anomaly.test).map(([name, row]) => ({ selected: name === suites.anomaly.selected, cells: [name, percent(row.precision), percent(row.recall), row.f1.toFixed(4), String(row.false_alarm_hours_per_normal_day)] }))));

    const risk = suites.risk_fusion;
    wrap.appendChild(el("h3", "subhead", "Risk fusion"));
    const failed = [...risk.golden_cases, ...risk.simulated_scenarios].filter((item) => !item.passed);
    wrap.appendChild(el("p", "section-note", `Tier accuracy ${percent(risk.tier_accuracy)} over ${risk.total} cases · critical recall ${percent(risk.critical_recall)} · false criticals ${risk.false_critical}.${failed.length ? ` Not passing: ${failed.map((item) => `${item.id} (expected ${item.expected}, got ${item.got})`).join("; ")}.` : ""}`));

    wrap.appendChild(el("h3", "subhead", "Retrieval strategies (which RAG method)"));
    wrap.appendChild(table(["Strategy", "hit@1", "hit@3", "MRR", "Mean tokens, top 3"], Object.entries(suites.retrieval.strategies).map(([name, row]) => ({ selected: name === suites.retrieval.selected, cells: [name, percent(row.hit_at_1), percent(row.hit_at_3), row.mrr.toFixed(4), String(row.mean_context_tokens_top3 ?? "n/a")] }))));
    if (suites.retrieval.dense_embeddings.status !== "ran") wrap.appendChild(el("p", "section-note", `Dense embeddings: not run — ${suites.retrieval.dense_embeddings.reason}.`));

    wrap.appendChild(el("h3", "subhead", "Token optimisation"));
    wrap.appendChild(table(["Prompt level", "What is sent", "Mean prompt tokens (estimated)", "Reduction", "Served-bullet retention"], Object.entries(suites.token_optimization.levels).map(([name, row]) => ({ selected: name === suites.token_optimization.selected, cells: [name, row.what_is_sent, String(row.mean_prompt_tokens_estimated), percent(row.reduction_vs_baseline), percent(row.served_bullet_retention)] }))));
    const measured = suites.token_optimization.provider_measured;
    wrap.appendChild(measured.status === "ran"
      ? table(["Model : level", "Prompt tokens (provider)", "Completion tokens", "Served by model", "Mean latency"], Object.entries(measured.rows).map(([name, row]) => ({ cells: [name, String(row.mean_prompt_tokens_provider), String(row.mean_completion_tokens), percent(row.cards_served_by_model), `${row.mean_latency_ms} ms`] })))
      : el("p", "section-note", `Provider-measured token counts: not run — ${measured.reason}. The numbers above are estimates from the gateway's own counter.`));

    const cards = suites.action_cards;
    wrap.appendChild(el("h3", "subhead", `Action cards on ${Object.values(cards.generators)[0].summary.cases} golden cases`));
    wrap.appendChild(table(["Generator", "All checks", "Tier", "Schema", "Grounded", "Safety", "p95 latency", "Composite"], Object.entries(cards.generators).map(([name, data]) => ({ selected: name === cards.selected, cells: [name, percent(data.summary.all_checks_passed), percent(data.summary.tier_accuracy), percent(data.summary.schema_valid), percent(data.summary.grounded), percent(data.summary.safety), `${data.summary.latency_ms_p95} ms`, data.summary.composite.score.toFixed(4)] }))));
    const raw = Object.entries(cards.generators).filter(([, data]) => data.summary.raw_model_output);
    if (raw.length) wrap.appendChild(table(["Model output before guardrails", "Answered", "Schema valid", "Tier matched engine", "Disclaimer exact", "Mean grounding share", "Card served by the model"], raw.map(([name, data]) => { const r = data.summary.raw_model_output; return { cells: [name, `${r.answered}/${data.summary.cases}`, percent(r.schema_valid), percent(r.tier_matched_engine), percent(r.disclaimer_exact), String(r.mean_grounding_share), percent(data.summary.served_by_model)] }; })));
    wrap.appendChild(el("p", "section-note", cards.note));

    wrap.appendChild(el("h3", "subhead", `Resilience and fallback (${percent(suites.resilience.pass_rate)} passing)`));
    wrap.appendChild(table(["Check", "Result", "Detail"], suites.resilience.checks.map((item) => ({ cells: [item.check, item.passed ? "pass" : "FAIL", String(item.detail).slice(0, 120)] }))));

    wrap.appendChild(el("h3", "subhead", "Limitations of this evaluation"));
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
      $(target).replaceChildren(el("p", "section-note", `Unavailable: ${error.message}`));
    }
  }

  function renderAnswer(data) {
    const out = $("ask-output");
    out.replaceChildren();
    const head = el("div", "care-head");
    head.appendChild(el("span", "chip", data.model === "extractive" ? "quoted from sources" : data.model === "guardrail" ? "blocked" : `model ${data.model}`));
    out.appendChild(head);
    out.appendChild(el("p", "care-analysis", data.answer || ""));
    const cites = data.citations || [];
    if (cites.length) out.appendChild(list("Citations", cites.slice(0, 6).map((item) => `${item.source} — ${item.heading}`)));
  }

  function renderSession(data) {
    const out = $("ask-output");
    const card = data.card;
    out.replaceChildren();
    const head = el("div", "care-head");
    const tier = el("span", "chip", `${card.severity_tier} · ${data.risk.risk_score}/100`);
    tier.dataset.tone = TONE[card.severity_tier];
    head.append(tier, el("span", "chip", `written by ${data.model_id}`), el("span", "chip", "this gateway’s events"));
    out.appendChild(head);
    out.appendChild(el("h3", null, card.headline));
    out.appendChild(el("p", "care-analysis", card.pattern_analysis));
    out.appendChild(list("Caregiver next steps", card.caregiver_next_steps));
    out.appendChild(list("Seek medical care if", card.pediatrician_red_flags));
    out.appendChild(el("p", "section-note", "The tier comes from the risk rules. This card is the deterministic generator, quoting the knowledge base. It is not a diagnosis."));
    out.appendChild(el("p", "care-disclaimer", card.disclaimer));
  }

  async function askGateway(event) {
    event.preventDefault();
    const out = $("ask-output");
    const question = $("ask-question").value.trim();
    if (!question) return;
    out.replaceChildren(el("p", "section-note", "Searching the docs and recent events…"));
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
      out.replaceChildren(el("p", "section-note", `The assistant could not answer: ${error.message}`));
    }
  }

  async function sessionCard() {
    const out = $("ask-output");
    out.replaceChildren(el("p", "section-note", "Scoring the events stored on this gateway…"));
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
      out.replaceChildren(el("p", "section-note", `The session card could not be built: ${error.message}`));
    }
  }

  document.querySelectorAll("[data-scenario]").forEach((button) => button.addEventListener("click", () => runDemo(button.dataset.scenario)));
  const askForm = $("ask-form");
  if (askForm) askForm.addEventListener("submit", askGateway);
  const sessionButton = $("session-card");
  if (sessionButton) sessionButton.addEventListener("click", sessionCard);
  load("/api/v1/models", renderModels, "models-live");
  load("/api/v1/evals/latest", renderEvals, "eval-output");
  setInterval(() => load("/api/v1/models", renderModels, "models-live"), 15000);
})();
