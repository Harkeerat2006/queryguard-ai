# QueryGuard AI

> **Autonomous Data Incident Triage & SQL-to-ActionOps Agent** — detect KPI anomalies, correlate recent deploys, execute strictly read-only diagnostic SQL, and ship human-approved incident tickets in seconds.

**AI Agent Hackathon 2026 — Cosmicraft Labs**

- **Live Demo URL:** [https://queryguard-ai.vercel.app](https://queryguard-ai.vercel.app)
- **3-Minute Demo Video:** [Watch Demo on Google Drive]([https://drive.google.com/drive/folders/1vYJSbaR2_A_sC0w36BZVp2ARnX2MztKY?usp=drive_link](https://drive.google.com/drive/folders/1vYJSbaR2_A_sC0w36BZVp2ARnX2MztKY?usp=drive_link))
- **Backend API (Render):** [https://queryguard-ai-doh4.onrender.com](https://queryguard-ai-doh4.onrender.com)

---

## Problem Statement

When revenue drops suddenly or payment volumes spike abnormally, data and on-call engineers spend 30–60+ minutes manually querying logs, checking deployment changelogs, and writing ad-hoc SQL under incident pressure — while risking accidental production mutations if AI agents are given raw database access.

**QueryGuard AI** closes that loop safely: an autonomous triage agent that runs **100% read-only SQLite diagnostics** over a real-time **SSE execution trace**, produces a confidence-scored root-cause summary with a copyable SQL fix diff, and enforces a **human-in-the-loop approval gate** before exporting a structured JSON/Markdown incident ticket.

---

## Core Features

- **4 Strictly Typed Read-Only Agent Tools** (`backend/agent/tools.py`):
  1. `get_kpi_anomaly(incident_id)` — retrieves metric baseline, observed value, `%` delta, and anomaly window.
  2. `inspect_schema_and_logs(since_ts)` — checks `schema_changelog` for deployments correlated with the incident timestamp.
  3. `run_diagnostic_sql(sql_query)` — runs read-only analytical `SELECT`/`WITH` SQLite queries (row-capped at 40 + timed in ms).
  4. `draft_remediation(...)` — emits a structured JSON report, confidence meter, SQL fix diff, rollback SQL, and verification SQL.
- **Strict Read-Only SQL Safety Guard**: Dual-layer defense combining SQLite URI `?mode=ro` + progress-handler timeout with an AST/token blocker rejecting `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `PRAGMA`, `ATTACH`, `DETACH`, comment-masked attacks, and multi-statement `;` queries. Testable live via the **SQL Probe** modal in the top bar.
- **Real-Time SSE Live Trace**: `POST /api/investigate/{incident_id}` streams `thinking` → `tool_call` → `tool_result` → `remediation_ready` → `done` into expandable terminal cards with syntax-highlighted SQL and independent scrollable result tables.
- **Human-in-the-Loop ActionOps Gate**: Approving a remediation marks the incident `RESOLVED` in SQLite, updates the rail counters (`open` / `inv` / `ok`), and generates a downloadable **JSON & Markdown** ticket.
- **Zero-Key Deterministic Replay Mode**: Works out of the box without an `LLM_API_KEY` (executes all 4 real read-only tools live against SQLite). Adding a Gemini or OpenAI-compatible key enables **Live LLM Mode** with native function calling.
- **Auto-Seeded SQLite Telemetry**: Automatically creates and seeds 30 days (`2026-11-27` → `2026-12-26`) of realistic e-commerce data on startup if `queryguard.db` is missing.

### Planted Demo Incidents

| ID | Severity | Anomaly | Delta | Root Cause |
| --- | --- | --- | --- | --- |
| `INC-001` | `CRITICAL` | Revenue Drop | **`-37.0%`** | Deploy `v2.14.3` made `orders.gateway_fee` nullable during UPI refactor → checkout validation failures |
| `INC-002` | `HIGH` | Revenue Spike | **`+63.7%`** | Deploy `v2.13.8` dropped `UNIQUE` check on `webhook_event_id` → duplicate payment ingestion |
| `INC-003` | `MEDIUM` | Regional Drop | **`-32.9%`** | Deploy `v2.12.4` lowered `us-west-2` Stripe TLS read timeout to 800ms → West timeouts |

---

## Architecture

```mermaid
flowchart LR
    UI["React + Vite + Tailwind\n3-Pane Command Center (Vercel)"] -->|"POST /api/investigate/{id}\n(SSE stream)"| API["FastAPI Backend\n(Render Free Tier)"]
    API --> RUN["Agent Orchestrator\nLive LLM / Deterministic Replay"]
    RUN --> T1["1. get_kpi_anomaly"]
    RUN --> T2["2. inspect_schema_and_logs"]
    RUN --> T3["3. run_diagnostic_sql"]
    RUN --> T4["4. draft_remediation"]
    T3 --> GUARD["Read-Only SQL Safety Guard\nmode=ro URI + AST/Token Filter"]
    T1 & T2 & GUARD --> DB[("SQLite\nqueryguard.db\n(auto-seeded)")]
    T4 -->|"remediation_ready"| UI
    UI -->|"Approve & Export"| RES["POST /api/incidents/{id}/resolve\nJSON + Markdown Ticket"]
```

```text
[Vercel: React + Vite UI]
          |  HTTPS / SSE: POST /api/investigate/INC-001
          v
[Render: FastAPI Backend] ---> [Agent Runner: Live LLM (Gemini/OpenAI) OR Deterministic Replay]
                                 |-- thinking          (hypothesis & step progress)
                                 |-- tool_call         (typed args + exact SQL)
                                 |-- tool_result       (real SQLite rows + latency ms)
                                 +-- remediation_ready (root cause + SQL diff + confidence)
                                         |
                                         v
                            [Strict Read-Only SQL Guard]
                            Blocks: DROP, DELETE, UPDATE, INSERT,
                                    ALTER, PRAGMA, ATTACH, multi-stmt ';'
                            Engine: sqlite3 URI (?mode=ro) + step timeout
```

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, HTTPX, python-dotenv, SQLite (read-only URI mode)
- **Frontend:** React 18, Vite 5, Tailwind CSS 3, Recharts, Lucide Icons
- **Design System:** Industrial Precision Observability (`#09090B` obsidian canvas, `#111113` surfaces, `#27272A` hairline borders, `Inter` + `JetBrains Mono`)
- **Free Hosting:** Render (FastAPI Blueprint via `render.yaml`) + Vercel (`frontend/vercel.json`)

---

## Local Quickstart (Windows)

### Option A — One-Click Launcher
```powershell
.\start.bat
```

### Option B — Manual Setup
**1. Backend (`.venv`)**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # Optional: set LLM_API_KEY for Live LLM Mode
python -m backend.seed
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

**2. Frontend (`Vite`)**
```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** (API docs: **http://127.0.0.1:8000/docs**).

---

## 100% Free Deployment (Render + Vercel)

> **Cold-Start Note:** Render's Free Python Web Service spins down after inactivity and may take **~30–60 seconds to wake** on the first request. Open `/health` or wait briefly on initial load during live demos.

### 1. Deploy Backend to Render (using `render.yaml`)
1. Push this repo to a public GitHub repository.
2. Go to [render.com](https://render.com) → **New +** → **Blueprint** → connect your `queryguard-ai` repo.
3. Render automatically reads [render.yaml](render.yaml) (`plan: free`, `startCommand: uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /health`).
4. Optional env vars in Render dashboard:
   - `LLM_API_KEY` — leave blank for zero-key Deterministic Replay Mode, or add a Gemini / OpenAI-compatible key.
   - `FRONTEND_URL` — your Vercel URL (e.g., `https://queryguard-ai.vercel.app`). Note: all `https://*.vercel.app` origins are already allowed via CORS regex.
5. Copy the deployed Render URL (e.g., `https://queryguard-ai-backend.onrender.com`).

### 2. Deploy Frontend to Vercel
1. Go to [vercel.com](https://vercel.com) → **Add New Project** → import `queryguard-ai`.
2. Set **Root Directory** to `frontend`.
3. Add **Environment Variable**:
   - Name: `VITE_API_URL`
   - Value: `https://YOUR-RENDER-SERVICE.onrender.com` _(no trailing slash)_
4. Click **Deploy**. [frontend/vercel.json](frontend/vercel.json) handles SPA routing cleanly.

---

## Key API Endpoints

| Method & Path | Purpose |
| --- | --- |
| `GET /health` | Lightweight liveness check (`{"status": "ok"}`) |
| `GET /api/health` | SQLite table counts, guard status, and LLM mode status |
| `GET /api/incidents` | List all incidents and status (`OPEN`/`INVESTIGATING`/`RESOLVED`) |
| `GET /api/incidents/{id}` | Incident metadata + 30-day Recharts time-series |
| `POST /api/investigate/{id}` | Real-time SSE stream (`thinking` → `tool_call` → `tool_result` → `remediation_ready`) |
| `POST /api/incidents/{id}/resolve` | Mark `RESOLVED` and export JSON + Markdown ticket |
| `POST /api/incidents/{id}/reset` | Reset incident back to `OPEN` for repeatable demos |
| `POST /api/sql/execute` | Interactive read-only SQL Guard probe endpoint |

---

## Project Structure

```text
QueryGuardAI/
├── backend/
│   ├── main.py              # FastAPI app, CORS, /health, SSE & ticket endpoints
│   ├── config.py            # .env loader & LLM provider auto-detection
│   ├── database.py          # Strict read-only SQLite URI helper
│   ├── seed.py              # Deterministic 30-day dataset + 3 planted incidents
│   ├── requirements.txt     # Pinned cross-platform backend dependencies
│   └── agent/
│       ├── safety.py        # Read-only SQL guard (blocks DDL/DML/PRAGMA/multi-stmt)
│       ├── tools.py         # 4 strictly typed Pydantic tools + LLM schemas
│       └── runner.py        # Live LLM + Deterministic Replay SSE orchestrator
├── frontend/
│   ├── vercel.json          # SPA rewrite rules for Vercel
│   ├── package.json
│   └── src/
│       ├── api.js           # Uses VITE_API_URL || http://127.0.0.1:8000
│       └── components/      # TopBar, IncidentRail, KpiChart, AgentTrace, ActionOpsDrawer, modals
├── requirements.txt         # Root pinned requirements for Render Blueprint
├── render.yaml              # Render Free Web Service Blueprint
├── .env.example
├── .gitignore
├── start.bat
└── README.md
```

---

## License
MIT
