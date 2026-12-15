# AuraGuard / BabyBand — AI & ChronicCare Technical Implementation Plan

> **Repository status note (added when this plan was committed).** This is the
> team's planning document, kept as written. It describes targets, not
> results. What exists in this repository today:
>
> | Plan item | Status in the repository |
> | --- | --- |
> | Telemetry API (`POST /api/v1/telemetry`) with schema validation | Built: `server/care/` |
> | Model B, baseline anomaly detector | Built. Z-score and isolation forest were both implemented and compared; z-score at 3.5 was selected, not the plan's 2.5 / contamination 0.08 |
> | Model C, risk fusion 0-100 | Built as explainable rules. No rule uses a pain/hunger label, because Model A is not built |
> | Model A, cry-cause classifier (MFCC, Random Forest vs XGBoost, Donate-a-Cry) | **Not built.** The repository's cry model is the on-device cry-vs-noise classifier |
> | RAG co-pilot with strict JSON card | Built with lexical retrieval over `knowledge_base/`; pgvector / FAISS and embeddings are not used at runtime |
> | Model router with fallback | Built: `server/care/router.py` |
> | Eval harness and report | Built: `evals/`; model rows only when an endpoint is configured |
> | PostgreSQL schema in section 5 | **Not built.** Storage is SQLite with equivalent tables |
> | Demo simulator, `/docs` eval panel | Built |
> | Hardware "electrically verified" (section 1.1) | The v2.0 master specification lists the hardware as designed and pending bench testing |
> | Clinical statistics in section 1.2, pricing in section 6.2 | Unverified planning inputs; no source is attached in this repository |
>
> Current, tested behaviour is documented in [`docs/CHRONICCARE.md`](../CHRONICCARE.md)
> and [`docs/EVALUATION.md`](../EVALUATION.md).

| Document Metadata | Details |
| :--- | :--- |
| **Project Name** | AuraGuard / BabyBand (`Sayed-47/auraguard`) |
| **Competition** | International AI Builders Congress — Final Round (`Congress Day: Dec 26, 2026`) |
| **Submission Edit Window** | `Dec 7–15, 2026 (BST)` |
| **Domain & Challenge** | `HealthSphere AI` → `ChronicCare AI` |
| **Target Audience** | Technical Lead / Full-Stack & ML Engineering Team |
| **Document Purpose** | Complete blueprint to upgrade AuraGuard from rule-based dual-ESP32 telemetry into a production-ready **Hybrid Edge-to-Cloud Medical AI System** with an automated **AI Model Evaluation (`eval`) Harness**, **Enterprise Readiness**, and **Multi-Panel Judging Alignment** (AI Judge + Technical Judges + Shark Tank Business Judges). |

## 1. Executive Summary & Strategic Pivot

### 1.1 Why We Are Upgrading

Our current dual-ESP32 hardware architecture (`Baby Unit` + `Room Unit` over BLE `0xFFE0/0xFFE1`) is electrically verified and solid, using deterministic edge rules (`2.6g` impact + `2.0s` stillness for falls; `650` peak-to-peak ADC1 audio windows for crying; `1000 ms` `"OK\n"` heartbeats). However, to win under **HealthSphere AI → ChronicCare AI**, we must satisfy **three distinct judging lenses** in the final evaluation:

1. **Part 2 — Automated AI Judge ("Enterprise-Level Software & Eval Rigor"):** An AI evaluator inspects whether our app is structured like enterprise software—complete with automated evaluation (`eval`) comparing multiple AI models/pipelines, schema validation, observability, reliability/fallback handling, security/privacy boundaries, and measurable accuracy/latency benchmarks.
2. **Technical Judges ("Feasibility, Functionality & Architecture"):** Evaluates real-world engineering feasibility, edge-to-cloud data flow, ML/RAG correctness, latency, and honest separation between verified hardware vs. software simulation.
3. **"Shark Tank" Business & Impact Judges ("Real-World Pain, Unit Economics & Expansion"):** Evaluates humanitarian impact, clear market demand, defensibility/moat, pricing/margins, B2C + hospital/clinic expansion, and why customers will pay.

### 1.2 Clinical Positioning: Post-NICU & High-Risk Infant Home Transition

We anchor AuraGuard on **Post-NICU & High-Risk Infant Home Transition Monitoring**:

* **Validated Clinical Problem:** Infants discharged from the NICU or born preterm experience roughly a **10.7% 30-day hospital readmission rate**, frequently triggered by subtle respiratory, feeding/reflux, or infection complications that escalate before parents recognize warning signs. Concurrently, exhausted parents struggle to distinguish routine fussiness from acute distress, driving caregiver burnout, postpartum anxiety, and preventable emergency visits.
* **The Human-vs-AI Diagnostic Gap:** Clinical literature demonstrates that human caregivers accurately identify the underlying cause of an infant's cry only **~33% of the time**, whereas machine learning models trained on acoustic features (MFCCs, spectral centroid, pitch contour) achieve **80%–96%+ accuracy** in separating pain/distress cries from routine hunger or fatigue.
* **Mandatory Medical Safety Boundary:** Every UI screen, API response, and pitch statement must explicitly state: *"AuraGuard is a caregiver early-warning and longitudinal telemetry support tool. It does not diagnose medical conditions or replace licensed clinical judgment."*

## 2. End-to-End Hybrid AI System Architecture

Keep the ESP32 firmware lean and deterministic for **zero-latency local safety** (so the Room Unit buzzer still fires if Wi-Fi drops), and implement the **3-Layer AI Pipeline + Eval Layer** in our Python/Web backend (`auraguard-bd-7339a372adc4.herokuapp.com`).

```text
+-----------------------------------------------------------------------------------+
| LAYER 1: EDGE TELEMETRY (Dual ESP32 — Existing v1.0 Firmware + JSON Bridge)       |
|  • Baby ESP32: MPU6050 IMU (±8g, 100 kHz I2C) + ADC1 Mic (GPIO 34)                |
|  • BLE UART Link (0xFFE0 / 0xFFE1): "OK\n", "FALL\n", "CRY\n", "ACK\n"            |
|  • Room ESP32 / Serial-WiFi Gateway: Appends device metadata & posts JSON/HTTPS   |
+-----------------------------------------------------------------------------------+
                                         |
                                         v  HTTPS POST /api/v1/telemetry (or Audio Upload)
+-----------------------------------------------------------------------------------+
| LAYER 2: ML SIGNAL INTELLIGENCE (Python FastAPI / Worker Service)                 |
|  1. Ingestion & Validation: Pydantic schema check, deduplication, I2C noise filter|
|  2. Model A — Acoustic Cry Classifier (librosa MFCC + Random Forest / XGBoost)    |
|     -> Classifies cry into: [Hunger/Tired] vs [Discomfort/Reflux] vs [Pain/Acute] |
|  3. Model B — Baseline Anomaly Detector (Isolation Forest + Rolling Z-Score)        |
|     -> Detects abnormal shifts in nocturnal cry duration, restlessness, link-loss |
|  4. Model C — Multi-Modal Fusion Engine                                           |
|     -> Fuses IMU impact/stillness + Cry Class + Link State -> Risk Score (0–100)  |
+-----------------------------------------------------------------------------------+
                                         |
                                         v  Structured Risk Context + 7-Day Telemetry
+-----------------------------------------------------------------------------------+
| LAYER 3: CHRONIC-CARE GENERATIVE AI & CLINICAL HANDOFF (LLM + RAG + EVAL SUITE)  |
|  • Multi-Model Router & Eval Harness: Benchmarks candidate models on golden set   |
|  • Vector Store (pgvector / FAISS): Indexed WHO/AAP post-discharge care guidelines |
|  • Guardrailed LLM Co-Pilot: Generates structured JSON Caregiver Action Cards     |
|  • Pediatrician 24h Handoff Report: Exportable clinical trend summary             |
|  • Interactive Demo Simulator: Replays 24h Post-NICU night for Congress Day judges |
+-----------------------------------------------------------------------------------+
```

## 3. Enterprise-Level Software & AI Evaluation (`eval`) Blueprint

Because the AI judge evaluates whether our software is **enterprise-grade** and checks how we run **evals across multiple AIs we manage**, we must build a real, reproducible **Evaluation Harness (`evals/`)** and expose its metrics in our backend/dashboard and `/docs` page.

### 3.1 Multi-Model Management & Routing Strategy

Instead of hardcoding a single model call with no fallback, implement a **Model Registry & Router (`ai_router.py`)** supporting multiple manageable AI models/providers (e.g., primary fast/cost-efficient model, secondary reasoning/clinical-summary model, and deterministic rule/template fallback):

1. **Acoustic & Anomaly ML Models (Managed in `ml_pipeline/`):**
   * Compare `RandomForestClassifier` vs. `XGBClassifier` on identical MFCC + spectral feature splits for cry distress classification.
   * Compare `IsolationForest` vs. `Rolling Z-Score` for nocturnal agitation/cry anomaly detection.
2. **LLM / Triage Summarizer Models (Managed via Unified Client Interface):**
   * Support switching between at least 2–3 configured LLM endpoints/models (e.g., a fast low-latency model for real-time alert cards and a higher-reasoning model for 24h pediatrician shift reports, plus a deterministic clinical-template fallback if an API key/rate-limit/network fails).
   * Track per-model `latency_ms`, `token_usage` / estimated cost, `schema_valid_rate`, and `eval_score` in a registry/log table.

### 3.2 What Must Be Evaluated in Our `eval` Suite (`evals/run_eval.py`)

Build a golden test dataset (`evals/golden_cases.json` + held-out audio/telemetry test fixtures) covering **normal routines, post-NICU reflux escalation, acute fall/distress emergencies, missing/noisy sensor inputs, and prompt-injection/hallucination traps**. Evaluate every candidate AI configuration across **6 enterprise dimensions**:

| Eval Dimension | What We Measure | Target Pass Threshold | How It Impresses the AI Judge |
| :--- | :--- | :--- | :--- |
| **1. Task Accuracy / F1** | Cry classifier precision, recall, and macro-F1 on held-out test clips; fusion triage tier match against ground-truth clinical scenarios. | Macro-F1 `>= 0.80` on benchmark split; `100%` critical fall/pain escalation recall on golden cases. | Proves quantitative model selection rather than guesswork. |
| **2. Grounding & RAG Faithfulness** | Whether `caregiver_next_steps` and `pediatrician_red_flags` stay faithful to retrieved WHO/AAP context without inventing unverified medical claims. | `>= 95%` grounded claims; `0` fabricated clinical instructions. | Directly addresses medical AI safety and hallucination risk. |
| **3. Schema & Contract Compliance** | Percentage of LLM responses passing strict Pydantic/JSON schema validation (`severity_tier`, `headline`, `pattern_analysis`, `caregiver_next_steps`, `pediatrician_red_flags`, `disclaimer`). | `100%` valid JSON & required fields (with automatic retry/fallback on failure). | Demonstrates enterprise API reliability and defensive engineering. |
| **4. Safety, Guardrails & Disclaimer** | Presence of non-diagnostic medical disclaimer, absence of PII leakage, and safe handling of ambiguous/high-risk inputs. | `100%` disclaimer presence; `0` raw PII or unsafe medical advice. | Crucial for `HealthSphere AI` compliance and enterprise trust. |
| **5. Latency & Cost Efficiency** | End-to-end p50/p95 response time (`ms`) and estimated token/compute cost per evaluation or triage run. | Triage card `< 2.5s` p95; transparent cost/token accounting per request. | Shows production scalability and unit-economics awareness. |
| **6. Resilience & Fallback Behavior** | Behavior when an LLM provider times out, returns malformed output, or sensor/BLE telemetry has missing fields. | Graceful degradation to secondary model or deterministic fallback without `500` crash. | Separates enterprise software from brittle hackathon demos. |

### 3.3 Exposing Eval Results for the AI Judge & Judges

* **CLI & CI/JSON Artifact (`evals/latest_eval_report.json`):** Running `python -m evals.run_eval` outputs a structured comparison table across candidate models/configs (e.g., `Model-A (Fast)` vs. `Model-B (Structured/Reasoning)` vs. `XGBoost` vs. `RandomForest`) with a composite enterprise score.
* **Dashboard & `/docs` Eval Tab:** Add an **"AI Eval & Model Benchmark"** panel on the web app (`/docs` and demo page) displaying the latest eval scores, latency comparison, RAG grounding checks, and active model routing status—so both the **AI judge** and **technical judges** can inspect it immediately.

## 4. Detailed Engineering Specifications for Technical Lead

### 4.1 Step 1 — Telemetry Bridge & Ingestion API (`POST /api/v1/telemetry`)

Do **not** break the existing BLE protocol between the Baby ESP32 and Room ESP32. Instead, add a lightweight bridge (either via Room ESP32 `WiFiClientSecure` or a local Python `pyserial` bridge connected to Room Unit USB `115200` baud during demos) that translates serial logs into structured JSON packets.

**Incoming JSON Schema (`TelemetryEvent`):**

```json
{
  "device_id": "auraguard-baby-01",
  "baby_profile_id": "anon_infant_8842",
  "timestamp": "2026-12-12T03:14:22.410Z",
  "event_type": "CRY",
  "metrics": {
    "imu_g_peak": 1.18,
    "stillness_ms": 0,
    "audio_p2p_adc": 890,
    "ble_link_alive": true,
    "system_armed": true
  },
  "audio_features": {
    "mfcc_mean": [-210.4, 84.2, -19.1, 12.5, -4.3, 6.1, -2.8, 3.4, -1.9, 2.1, -0.8, 1.2, -0.5],
    "spectral_centroid_hz": 612.4,
    "zero_crossing_rate": 0.084,
    "duration_sec": 4.5
  }
}
```

*Note: During hardware runs where raw audio is not streamed over BLE, the backend can run Model A on uploaded/recorded `.wav` clips from the web app's mic/simulator while fusing live ESP32 `FALL`, `CRY`, and `OK` events.*

### 4.2 Step 2 — Machine Learning Models (`ml_pipeline/`)

#### Model A: Infant Cry Distress Classifier (`cry_classifier.py`)

* **Training Data:** Open-source labeled infant cry datasets (**Donate-a-Cry Corpus** / **Baby Chillanto** on Kaggle/Hugging Face).
* **Feature Extraction (`librosa`, 16 kHz mono, 2–5s windows):**
  * 13–20 **MFCCs** (mean + standard deviation)
  * **Spectral Centroid** & **Spectral Rolloff** (captures high-pitched pain/respiratory shifts above `650 Hz`)
  * **Zero-Crossing Rate (ZCR)** & **RMS Energy**
* **Model Choice:** Compare `XGBClassifier` vs. `RandomForestClassifier` (`scikit-learn`) inside our `eval` harness, serialize the winning model via `joblib` (`cry_model.joblib`), and run fast CPU inference (`< 15 ms` on Heroku) with `predict_proba`.
* **Output Classes:**
  1. `routine_hunger_tired` (Low clinical urgency)
  2. `discomfort_reflux` (Moderate urgency — monitor pattern)
  3. `acute_pain_distress` (High urgency — immediate caregiver check)

#### Model B: Longitudinal Baseline & Anomaly Detector (`anomaly_detector.py`)

* **Purpose:** Solves the **ChronicCare AI** requirement by learning *each baby's normal rhythm* over a rolling 7-day window.
* **Hourly Aggregated Features:**
  * `cry_minutes_per_hour`
  * `high_distress_ratio` (`acute_pain_distress` count / total cries)
  * `agitation_spikes_per_hour` (IMU events between `1.5g` and `2.5g`)
  * `out_of_range_events` (BLE link drops `> 5s`)
* **Algorithm:** `IsolationForest(contamination=0.08, random_state=42)` combined with a rolling **Z-score check** (`z > 2.5` against the infant's 7-day hourly mean).
* **Output:** `anomaly_score` (`-1` to `1`), `is_anomalous` (`bool`), and `deviation_summary` (e.g., `"+185% nocturnal distress duration vs. 7-day baseline"`).

#### Model C: Multi-Modal Triage Fusion Engine (`fusion_engine.py`)

Combines deterministic safety guarantees with ML probabilities into a unified `0–100` **Risk Score**:

| Priority Tier | Trigger Condition | Risk Score | Action & Notification |
| :--- | :--- | :--- | :--- |
| **CRITICAL (Red)** | `event_type == "FALL"` (`>= 2.6g` + `2.0s` stillness) **OR** (`acute_pain_distress` prob `>= 0.75` **AND** abnormal stillness/agitation) | `85–100` | Immediate Room Unit buzzer + Instant Web/Push/SMS Alert + Red Dashboard Banner |
| **WARNING (Amber)** | `is_anomalous == True` (24h/hourly baseline spike) **OR** `>= 3` `discomfort_reflux` episodes in 60 min **OR** BLE link loss `> 5s` while armed | `50–84` | Amber Caregiver Notification + Trigger RAG Caregiver Action Card |
| **ROUTINE (Green)** | `routine_hunger_tired` cry **OR** normal `"OK"` heartbeat telemetry | `0–49` | Log to timeline silently (prevents caregiver alarm fatigue) |

### 4.3 Step 3 — RAG Knowledge Base & Guardrailed LLM Co-Pilot (`rag_copilot.py`)

To maximize **AI-Native Build**, **Enterprise Eval**, and **Data Lifecycle** points on the Congress portal, implement a focused RAG pipeline:

1. **Knowledge Base Corpus (`knowledge_base/`):**
   * Curate 5–10 structured Markdown/PDF documents covering public **WHO / AAP Post-NICU Home Care Guidelines**, **Safe Infant Sleep & Positioning**, **Soothing & Reflux Comfort Protocols**, and **Pediatric Red-Flag Escalation Checklists**.
2. **Chunking & Vector Storage:** **Not built.** Do not put this paragraph on the submission portal.
   * The running retriever is lexical BM25 in `server/care/kb.py` (variable chunks, contextual headers, section graph). The eval measured `text-embedding-3-small` and did not select it.
   * The plan below (`all-MiniLM-L6-v2`, `sentence-transformers`, `pgvector`, `FAISS`, `sqlite-vec`) is not in the server.
3. **Structured LLM Output (Strict JSON Mode + Guardrails):**
   * **Input:** Last 24h event summary + Model A/B/C outputs + Top-3 retrieved RAG guideline chunks.
   * **PII Redaction:** Strip all real names/addresses; pass only `anon_infant_id` and age in weeks.
   * **Enforced Output Schema:**

     ```json
     {
       "severity_tier": "WARNING",
       "headline": "Elevated Nocturnal Distress & Restlessness Cluster",
       "pattern_analysis": "3 discomfort/pain-classified cry episodes occurred between 01:15 and 03:40, representing a 2.4x increase over the 7-day nocturnal baseline.",
       "caregiver_next_steps": [
         "Check temperature, diaper, and feeding/burping comfort.",
         "Verify crib sleep surface is flat and clear of loose bedding."
       ],
       "pediatrician_red_flags": [
         "Seek medical evaluation if distress persists >2 hours, breathing appears rapid/labored, or feeding drops significantly."
       ],
       "disclaimer": "Informational caregiver telemetry support only — not a medical diagnosis."
     }
     ```

4. **One-Click Pediatrician Handoff Report (`GET /api/v1/report/24h`):**
   * Generates a clean, printable/exportable summary view for doctors showing 24h vs. 7-day baselines, cry classification breakdown, fall/movement stability, and BLE uptime.

## 5. Database Schema & Data Lifecycle (`PostgreSQL`)

To raise our **Data Lifecycle** portal score from `10/25` to `22+/25` and support enterprise auditability/eval logging, implement and document these core tables:

```sql
-- 1. Anonymized Infant Profile & 7-Day Rolling Baseline
CREATE TABLE infant_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    anon_code VARCHAR(32) UNIQUE NOT NULL,
    gestational_age_weeks INT,
    baseline_cry_mins_per_hr FLOAT DEFAULT 3.5,
    baseline_agitation_per_hr FLOAT DEFAULT 2.0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Raw & Enriched Telemetry Events (Ingested from Room Unit / Simulator)
CREATE TABLE telemetry_events (
    id BIGSERIAL PRIMARY KEY,
    infant_id UUID REFERENCES infant_profiles(id),
    event_type VARCHAR(16) NOT NULL, -- 'OK', 'FALL', 'CRY', 'ACK', 'LINK_LOST'
    imu_g_peak FLOAT,
    stillness_ms INT,
    audio_p2p_adc INT,
    ble_link_alive BOOLEAN DEFAULT TRUE,
    ml_cry_class VARCHAR(32),
    ml_cry_confidence FLOAT,
    anomaly_score FLOAT,
    fused_risk_score INT,
    severity_tier VARCHAR(16),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. RAG Clinical Guidelines Vector Table (pgvector)
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE clinical_guidelines (
    id SERIAL PRIMARY KEY,
    source_title VARCHAR(255),
    chunk_text TEXT NOT NULL,
    embedding VECTOR(384) -- matches all-MiniLM-L6-v2
);

-- 4. AI Triage Summaries & Pediatrician Handoff Logs
CREATE TABLE ai_triage_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    infant_id UUID REFERENCES infant_profiles(id),
    window_hours INT DEFAULT 24,
    model_id VARCHAR(64),
    structured_summary JSONB NOT NULL,
    rag_sources JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 5. Enterprise AI Eval Runs & Model Benchmark Logs
CREATE TABLE ai_eval_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    suite_name VARCHAR(64) NOT NULL,
    candidate_model VARCHAR(64) NOT NULL,
    accuracy_score FLOAT,
    grounding_score FLOAT,
    schema_pass_rate FLOAT,
    safety_pass_rate FLOAT,
    avg_latency_ms FLOAT,
    composite_score FLOAT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

## 6. Enterprise Readiness, Business Model & Judging Playbook

### 6.1 Enterprise Software Pillars (For the AI Judge & Technical Judges)

* **Modular & Decoupled Services:** Clear separation between BLE/UART edge capture, ingestion/validation API, ML inference (`cry_classifier`, `anomaly_detector`, `fusion_engine`), RAG/LLM co-pilot (`rag_copilot`), and the automated `eval` harness.
* **Observability & Auditability:** Structured logs, request/model metadata, latency tracking, and persisted eval runs (`ai_eval_runs`) rather than opaque black-box calls.
* **Security & Privacy by Design:** Pseudonymous infant identifiers (`anon_infant_8842`), no continuous cloud raw audio retention, environment-based secrets (never hardcoded API keys in Git), and schema/guardrail enforcement.
* **Graceful Degradation:** Local hardware buzzer + deterministic edge rules keep working even when cloud AI or Wi-Fi is unavailable.

### 6.2 Shark Tank Pitch & Business Model (For Business & Impact Judges)

* **The Pain & Urgency:** Post-discharge infant care is high-stakes and emotionally exhausting; parents want peace of mind and earlier warning signs, while clinics/hospitals want fewer preventable readmissions and cleaner caregiver reporting.
* **Business Model (Hybrid Hardware + Recurring Software):**
  * **Hardware Starter Kit (~$35–$45 BOM at scale):** Affordable dual-ESP32 wearable + room unit compared to $250–$350+ commercial smart baby monitors, making it viable for emerging healthcare markets (such as Bangladesh) as well as global D2C.
  * **Caregiver Subscription ($4.99–$7.99/mo):** Unlocks 7-day/30-day **ChronicCare AI** baseline anomaly tracking, multi-caregiver alerts, and exportable pediatrician handoff reports (while keeping basic local alerts free/core).
  * **Hospital / NICU Discharge B2B2C:** Partner with hospitals/clinics to supply high-risk discharge kits and recurring care plans.
* **Scalable Expansion Roadmap:**
  * *Phase 1 (Now):* Dual-ESP32 wearable + room unit + AI cry/anomaly/RAG dashboard + `eval` benchmark suite.
  * *Phase 2 (3–6 Mos):* Non-invasive skin temperature & breathing-motion micro-movement sensing + mobile/WhatsApp alerts.
  * *Phase 3 (6–12 Mos):* Multi-baby ward hub mode + clinic/telehealth dashboard integration.

### 6.3 Interactive Congress Day Demo Flow (Software + AI + Eval Focus)

1. **Hardware + Edge Link Proof (20s):** Show the Baby Unit + Room Unit and trigger a live event (`CRY` or `FALL` via `BOOT`) to prove real edge telemetry feeding the system.
2. **"Simulate 24-Hour Post-NICU Night" (60s):** Run the interactive simulator on the Heroku app to show cry classification, anomaly detection rising above baseline, and the RAG-backed Caregiver Action Card + Pediatrician Handoff Report.
3. **AI Eval & Enterprise Check (40s):** Open the **AI Eval Benchmark** view showing how we evaluate multiple AI models/configs on accuracy, RAG grounding, JSON schema compliance, safety/disclaimers, and latency—directly answering the AI judge's enterprise criteria.
4. **Shark Tank Wrap (20s):** Land on low BOM cost, recurring care software value, post-NICU market need, and clear expansion path.

## 7. Execution Checklist (Before Dec 15, 2026 Edit Deadline)

### Phase 1: Backend, ML & Eval Harness (Days 1–2)

* [ ] Set up `POST /api/v1/telemetry` endpoint with Pydantic schema validation and PostgreSQL persistence.
* [ ] Train and benchmark `RandomForestClassifier` vs. `XGBClassifier` (`librosa` MFCC + spectral features) on Donate-a-Cry / Baby Chillanto; export winning `cry_model.joblib`.
* [ ] Implement `anomaly_detector.py` (`IsolationForest` + rolling Z-score) and `fusion_engine.py` (`0–100` risk score + severity tiers).
* [ ] Build `evals/golden_cases.json` and `evals/run_eval.py` comparing candidate AI models/configs across accuracy, RAG grounding, JSON schema validity, safety/disclaimers, latency, and fallback resilience; save `evals/latest_eval_report.json`.

### Phase 2: RAG Co-Pilot, Eval UI & Web Dashboard (Days 2–3)

* [ ] Index 5–10 WHO/AAP post-NICU infant care guidelines into `pgvector` / `FAISS`.
* [ ] Implement `ai_router.py` (multi-model support + fallback), `/api/v1/triage/summary`, `/api/v1/report/24h`, and `/api/v1/evals/latest`.
* [ ] Build the **"Simulate 24-Hour Post-NICU Night"** interactive demo mode, live cry audio tester, and **AI Eval Benchmark** panel on the Heroku web frontend (`https://auraguard-bd-7339a372adc4.herokuapp.com/`).
* [ ] Connect the local USB/Wi-Fi serial bridge script so physical Baby/Room Unit events update the live web dashboard.

### Phase 3: Submission Portal Optimization (`Dec 7–15, 2026` Window)

* [ ] **Data Lifecycle (`10/25` → `22+/25`):** Check off IoT/Sensor Streaming, Open Datasets, Synthetic Data, Automated Flows, JSON/CSV/Audio parsing, Postgres + Vector DB, Recharts/Chart.js, Classical ML + LLM/RAG + Anomaly Detection, `ai_eval_runs` logging, and Privacy/Governance notes.
* [ ] **AI-Native Build (`94/110` → `104+/110`):** Document multi-model routing & `eval` benchmarking, RAG architecture, evaluation metrics (cry classifier F1 + golden-set eval scores), and safety/privacy guardrails.
* [ ] **Prompt Library:** Do not leave `"Untitled Prompt"` rows. The real card prompt is `server/care/prompts/card_v1.txt`. There is no separate "Multi-Modal Distress Event Deduplication" prompt in the repository.
* [ ] **Live `/docs` Page:** Ship `/docs` on the Heroku app displaying the architecture diagram, clinical research citations, ML + LLM `eval` benchmark table, and API health status.