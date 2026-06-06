# Tether

**AI-powered clinical workflow automation for doctor-scoped patient outreach.**

Tether helps physicians maintain continuous check-ins with their patient panel through automated voice calls, structured triage, and a real-time dashboard. Doctors manage dozens or hundreds of patients but can only call a handful each day — Tether handles routine outreach, collects structured updates, and surfaces what needs attention first.

> **Tether is the doctor's ears, not their medical brain.**  
> The voice agent **collects information only**. It never diagnoses, recommends treatments, or gives medical advice. All clinical decisions stay with the physician.

---

## Table of Contents

- [What We Built](#what-we-built)
- [How It Works](#how-it-works)
- [Safety Model](#safety-model)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [Environment Variables](#environment-variables)
- [API Overview](#api-overview)
- [Project Structure](#project-structure)
- [Scripts](#scripts)
- [Development Notes](#development-notes)

---

## What We Built

Tether is a full-stack platform with three main layers:

### 1. Doctor Dashboard (Next.js)

A responsive web app for monitoring patients and acting on call results:

| Page | Purpose |
|------|---------|
| **Dashboard** (`/`) | Live overview — today's calls, pending workflows, urgent alerts, week stats, recent activity |
| **Patients** (`/patients`) | Searchable patient list with risk scores, pain levels, and quick actions |
| **Patient Detail** (`/patients/[id]`) | Full chart — conditions, medications, call history, transcripts, summaries, doctor notes |
| **Calls** (`/calls`) | Call log with status, urgency, and extracted data |
| **Settings** (`/settings`) | Doctor profile, notification preferences, retry limits, practice configuration |

**Dashboard features:**
- Real-time updates via WebSocket (`/ws/notifications`) for new alerts and call status changes
- Polling fallback for in-progress calls when webhooks aren't reachable
- One-click **Call Now** to trigger immediate outbound check-ins
- Add patients with full medical context (conditions, medications, allergies, check-in frequency)
- Urgency-coded badges (Low → Critical) to prioritize doctor review
- Animated UI built with Tailwind CSS, shadcn/ui, and Framer Motion

### 2. Backend API & Orchestration (FastAPI)

A Python async backend that owns all business logic, persistence, and external integrations:

- **Patient management** — CRUD, notes, doctor-scoped queries
- **Call initiation** — Outbound calls via Vapi with patient-specific dynamic prompts
- **Scheduling** — Create check-in workflows with calendar-aware timezone handling
- **Webhook processing** — Vapi call lifecycle events (started, ended, failed, function calls)
- **Workflow orchestration** — Multi-step state machine with checkpointing, retries, and crash recovery
- **Triage pipeline** — LLM + rule-based analysis of transcripts for structured extraction and urgency scoring
- **Notifications** — Escalations and call-complete alerts pushed to the dashboard in real time
- **Semantic context** — Voyage AI embeddings stored in MongoDB for relevant history retrieval before calls

### 3. Voice & Triage Agents

**Voice Agent (Vapi)**  
Conducts natural phone check-ins using dynamically built system prompts that include:
- Patient name, doctor name, conditions, and medications from the chart
- Specific check-in goals (pain level, side effects, questions for the doctor)
- **Hardcoded safety rules** at the top of every prompt — no medical advice, ever
- Emergency escalation language (direct to 911/ER for life-threatening symptoms)

**Triage Agent (Fireworks.ai + rules)**  
Runs after every completed call to produce doctor-facing outputs:
- Structured extraction: pain level, sentiment, medication adherence, side effects, new symptoms, patient questions
- Call summary for quick review
- Urgency score (0–100) with factor breakdown and keyword detection
- Automatic escalation notifications when urgency exceeds thresholds

---

## How It Works

### End-to-end call flow

```
Doctor schedules check-in (or clicks "Call Now")
        │
        ▼
Workflow created in MongoDB (status: SCHEDULED)
        │
        ▼
APScheduler picks up due workflow every minute
        │
        ▼
Orchestrator loads patient context + semantic history (Voyage embeddings)
        │
        ▼
Voice agent prompt built → Vapi outbound call initiated (status: CALLING → IN_PROGRESS)
        │
        ▼
Patient conversation (information collection only)
        │
        ▼
Vapi webhook: call ended → transcript stored (status: TRANSCRIBING → ANALYZING)
        │
        ▼
Triage agent extracts data, scores urgency, generates summary
        │
        ├── Urgency ≥ threshold → notification + ESCALATED
        │
        └── Normal → patient profile updated, embedding stored, next check-in scheduled (COMPLETE)
```

### Workflow state machine

```
SCHEDULED → CALLING → IN_PROGRESS → TRANSCRIBING → ANALYZING → COMPLETE
                ↓                                       ↓
            FAILED_CALL                          ESCALATED
                ↓
        RETRY_SCHEDULED (exponential backoff: 5 min → 15 min → 1 hr)
```

On server restart, the orchestrator queries incomplete workflows and resumes from the last checkpoint — calls in progress are reconciled with Vapi, partial transcripts are recovered, and triage re-runs if needed.

### Doctor scoping

Each patient belongs to a `doctor_id`. The active doctor for a deployment is resolved in this order:

1. `DEFAULT_DOCTOR_ID` in `.env`
2. Earliest document in the `doctors` collection
3. `doctor_id` on any existing patient
4. Fallback ID for empty databases / tests

Most API endpoints accept an optional `?doctor_id=` query parameter. The WebSocket endpoint uses the same resolution logic.

---

## Safety Model

This is a core design constraint, not an afterthought.

| The agent **does** | The agent **never** |
|--------------------|---------------------|
| Ask how the patient is feeling | Diagnose or interpret symptoms |
| Record pain levels and side effects | Recommend treatments or medication changes |
| Capture questions for the doctor | Provide medical guidance of any kind |
| Escalate emergencies to 911/ER | Substitute for clinical judgment |

When a patient asks a medical question, the agent redirects: *"I'll make sure Dr. {name} gets your question and follows up with you directly."*

Emergency escalation (e.g., chest pain, difficulty breathing) routes patients to emergency services — that is **safety routing**, not medical advice.

All triage output is **doctor-facing only**. Urgency scores help prioritize review; the physician makes every clinical decision.

See [`design_document.md`](design_document.md) for the full safety specification.

---

## Architecture

```
┌─────────────────────────┐         ┌─────────────────────────┐
│   Doctor Dashboard      │  HTTP   │    FastAPI Backend      │
│   Next.js 14 + React    │◄───────►│    Python + Uvicorn     │
│   localhost:3000        │   WS    │    localhost:8000       │
└─────────────────────────┘         └─────────────────────────┘
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    ▼                         ▼                         ▼
            ┌───────────────┐         ┌───────────────┐         ┌───────────────┐
            │   MongoDB     │         │     Vapi      │         │  Fireworks.ai │
            │   (Atlas or   │         │  Voice calls  │         │  + Voyage AI  │
            │    local)     │         │  + webhooks   │         │  Triage + RAG │
            └───────────────┘         └───────────────┘         └───────────────┘
```

### MongoDB collections

| Collection | Contents |
|------------|----------|
| `doctors` | Doctor profiles, settings, notification preferences |
| `patients` | Demographics, medical context, check-in config, aggregated health data |
| `calls` | Transcripts, summaries, extracted data, urgency scores |
| `workflows` | Orchestration state, checkpoints, retry metadata, reasoning logs |
| `notifications` | Escalations, call-complete alerts, appointment requests |
| `embeddings` | Voyage AI vectors for semantic patient history search |

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, shadcn/ui, Framer Motion |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, Motor (async MongoDB) |
| **Database** | MongoDB (Atlas recommended; local via Docker Compose) |
| **Voice AI** | [Vapi](https://vapi.ai) — outbound telephony, transcription, assistant config |
| **LLM** | [Fireworks.ai](https://fireworks.ai) — Llama 3.1 for triage extraction and summarization |
| **Embeddings** | [Voyage AI](https://voyageai.com) — `voyage-3` for semantic retrieval |
| **Scheduling** | APScheduler — background workflow execution and retry handling |
| **Real-time** | FastAPI WebSockets — live dashboard notifications |

---

## Getting Started

### Prerequisites

- **Node.js** 18+ and npm
- **Python** 3.11+
- **MongoDB** — Atlas cluster or local instance
- API keys: **Vapi**, **Fireworks.ai**, **Voyage AI** (optional but recommended for full functionality)

### 1. Clone and configure

```bash
git clone https://github.com/Omanshb/tether.git
cd tether
```

Create `backend/.env` (see [Environment Variables](#environment-variables)) and `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
```

### 2. Set up MongoDB

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/setup_mongodb.py
```

This creates collections, indexes, and seeds a demo doctor with sample patients.

For a larger demo cohort:

```bash
python scripts/seed_dr_bainsla_cohort.py
```

### 3. Run locally (without Docker)

**Backend:**

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Frontend:**

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). API docs at [http://localhost:8000/docs](http://localhost:8000/docs).

### 4. Run with Docker Compose

```bash
docker compose up --build
```

Services: frontend `:3000`, backend `:8000`, MongoDB `:27017`.

For the in-compose MongoDB service, set `MONGODB_URI=mongodb://mongodb:27017` in `backend/.env`.

### 5. Enable Vapi webhooks (required for live calls)

Vapi cannot reach `localhost`. Expose your backend with a public HTTPS URL:

```bash
# Example with ngrok
ngrok http 8000
```

Set in `backend/.env`:

```env
PUBLIC_BASE_URL=https://your-subdomain.ngrok-free.app
```

Vapi will POST call events to `{PUBLIC_BASE_URL}/api/webhooks/vapi`.

Without a public URL, the dashboard falls back to polling call status after initiation.

---

## Environment Variables

### Backend (`backend/.env`)

| Variable | Required | Description |
|----------|----------|-------------|
| `MONGODB_URI` | Yes | MongoDB connection string |
| `MONGODB_DB_NAME` | No | Database name (default: `tether`) |
| `VAPI_API_KEY` | Yes* | Vapi API key for outbound calls |
| `VAPI_PHONE_NUMBER_ID` | Yes* | Vapi phone number UUID for `phoneNumberId` |
| `VAPI_ASSISTANT_ID` | No | Dashboard assistant ID; if empty, sends a transient assistant |
| `VAPI_CALL_LANGUAGE` | No | STT language (`en`, `es`, or `auto` for per-patient) |
| `FIREWORKS_API_KEY` | Yes* | Fireworks.ai API key for triage |
| `FIREWORKS_MODEL` | No | Model ID (default: Llama 3.1 70B instruct) |
| `VOYAGE_API_KEY` | No | Voyage AI key for embeddings / semantic search |
| `PUBLIC_BASE_URL` | Yes* | Public HTTPS origin for Vapi webhooks |
| `WEBHOOK_SECRET` | No | Optional webhook verification secret |
| `DEFAULT_DOCTOR_ID` | No | Pin all API queries to a specific doctor |
| `APP_TIMEZONE` | No | IANA timezone for calendar boundaries (default: `America/New_York`) |
| `CORS_ORIGINS` | No | Comma-separated allowed origins (default: `http://localhost:3000`) |
| `MOCK_SCHEDULE_CREATE` | No | When `true`, schedule POST skips workflow creation (default: `true`) |

\*Required for live voice calls and LLM triage; optional for UI-only development with seeded data.

### Frontend (`frontend/.env.local`)

| Variable | Description |
|----------|-------------|
| `NEXT_PUBLIC_API_URL` | Backend base URL (default: `http://localhost:8000`) |
| `NEXT_PUBLIC_WS_URL` | WebSocket base URL (default: `ws://localhost:8000/ws`) |

---

## API Overview

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Liveness + MongoDB connectivity |
| `GET` | `/api/patients` | List patients for active doctor |
| `POST` | `/api/patients` | Create patient |
| `GET` | `/api/patients/{id}` | Patient detail |
| `DELETE` | `/api/patients/{id}` | Remove patient |
| `POST` | `/api/patients/{id}/notes` | Add doctor note |
| `GET` | `/api/calls` | Call history |
| `GET` | `/api/calls/{id}` | Call detail + transcript |
| `POST` | `/api/calls/initiate` | Trigger immediate outbound call |
| `GET` | `/api/calls/status/{vapi_call_id}` | Poll Vapi call status |
| `GET` | `/api/schedules` | List scheduled workflows |
| `GET` | `/api/schedules/today` | Today's scheduled check-ins |
| `GET` | `/api/schedules/week-stats` | Weekly call statistics |
| `POST` | `/api/schedules` | Schedule a check-in workflow |
| `GET` | `/api/notifications` | List notifications |
| `PATCH` | `/api/notifications/{id}` | Mark read / resolved |
| `POST` | `/api/notifications/mark-all-read` | Mark all as read |
| `GET` | `/api/doctors/profile` | Doctor profile + settings |
| `PATCH` | `/api/doctors/profile` | Update doctor profile |
| `POST` | `/api/webhooks/vapi` | Vapi call event webhook |
| `WS` | `/ws/notifications?doctor_id=` | Real-time notification stream |

Interactive OpenAPI docs: `http://localhost:8000/docs`

---

## Project Structure

```
tether/
├── frontend/                  # Next.js dashboard
│   ├── app/(dashboard)/       # Dashboard, patients, calls, settings
│   ├── components/            # UI, layout, patient dialogs
│   └── lib/                   # API client, WebSocket hooks, utilities
│
├── backend/
│   ├── app/
│   │   ├── api/               # REST route handlers
│   │   ├── agents/            # Voice prompt builder, triage agent
│   │   ├── core/              # Scheduler, WebSocket manager, doctor scope
│   │   ├── db/                # MongoDB connection + repositories
│   │   ├── models/            # Pydantic schemas
│   │   └── services/          # Vapi, triage, embeddings, orchestrator
│   ├── scripts/               # DB setup, seeding, utilities
│   └── tests/                 # Backend tests
│
├── docker-compose.yml
├── design_document.md         # Full architecture & safety specification
└── README.md
```

---

## Scripts

| Script | Purpose |
|--------|---------|
| `backend/scripts/setup_mongodb.py` | Create collections, indexes, seed demo doctor + patients |
| `backend/scripts/seed_dr_bainsla_cohort.py` | Load a larger patient cohort with scheduled workflows |
| `backend/scripts/clear_patient_related_data.py` | Clear patients and related calls/workflows for a doctor |
| `backend/scripts/list_vapi_phone_numbers.py` | List Vapi phone numbers and IDs for `.env` configuration |

Run from the `backend/` directory with your virtualenv active and `.env` loaded.

---

## Development Notes

### Urgency scoring

The triage agent combines LLM extraction with deterministic rules:

| Score | Level | Typical action |
|-------|-------|----------------|
| 0–25 | Low | Profile update; review at convenience |
| 26–50 | Medium | Flag for review within 24 hours |
| 51–75 | High | Same-day notification to doctor |
| 76–100 | Critical | Immediate alert; patient may have been directed to 911/ER |

Emergency keywords (chest pain, suicidal ideation, severe bleeding, etc.) can override the score to critical.

### Authentication

The current deployment model is **single-doctor scoped** via environment configuration — there is no login screen. Multi-doctor auth (JWT/OAuth) is described in the design document as a future production requirement.

### HIPAA

Tether implements security-minded patterns (encryption in transit, doctor-scoped data access, audit-friendly reasoning logs). Full HIPAA compliance requires Business Associate Agreements with all vendors (MongoDB Atlas, Vapi, Fireworks, Voyage) and a formal security review before production clinical use.

### Testing

```bash
cd backend
pytest tests/
```

---

## License

MIT License — see repository for details.

---

## Further Reading

- [`design_document.md`](design_document.md) — Detailed architecture, data models, agent prompts, demo script, and safety guardrails
