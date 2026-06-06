# Tether - Design Document
## HIPAA-Compliant Agentic Patient Monitoring Platform

---

> ## ⚠️ CRITICAL SAFETY PRINCIPLE: NO MEDICAL ADVICE
> 
> **Tether does NOT provide medical advice to patients. Ever. Under any circumstances.**
> 
> The voice agent is strictly an **information collector**, not a medical advisor. It:
> - ✅ COLLECTS symptoms, pain levels, and patient concerns
> - ✅ RECORDS patient feedback about medications
> - ✅ SCHEDULES appointments with the doctor
> - ✅ ESCALATES urgent situations to the doctor or advises calling 911
> - ❌ NEVER diagnoses conditions
> - ❌ NEVER recommends treatments
> - ❌ NEVER suggests medication changes
> - ❌ NEVER interprets symptoms for the patient
> - ❌ NEVER provides any form of medical guidance
> 
> **All medical decisions are made by the doctor, not the AI.**

---

## 1. Executive Summary

**Tether** is an agentic patient monitoring platform that enables doctors to maintain continuous, personalized check-ins with their patients through AI-powered voice calls. The system falls under the **Prolonged Coordination** track, demonstrating multi-step workflows that persist over hours/days, handle failures gracefully, and use MongoDB Atlas as the central context engine.

### Core Value Proposition
- Doctors manage 30-100+ patients but can realistically call 5-10 per day
- Tether automates routine check-ins while surfacing critical issues immediately
- Patients feel cared for; doctors stay informed without burnout

### What Tether Is NOT
- ❌ **NOT a medical advisor** — The AI never gives medical advice to patients
- ❌ **NOT a diagnostic tool** — The AI never interprets symptoms or suggests what might be wrong
- ❌ **NOT a treatment recommender** — The AI never suggests medications, dosages, or therapies
- Tether is purely an **information relay system** that collects patient data and delivers it to doctors

---

## 2. Tech Stack Overview

| Layer | Technology | Purpose |
|-------|------------|---------|
| **Frontend** | Next.js 14 + React + TypeScript | Doctor dashboard, real-time UI |
| **Styling** | Tailwind CSS + shadcn/ui | Clean, medical-grade aesthetic |
| **Backend** | Python + FastAPI + Uvicorn | REST API, WebSocket, business logic |
| **Database** | MongoDB Atlas | Patient data, workflows, vector search |
| **Voice AI** | Vapi | Patient phone calls |
| **LLM** | Fireworks.ai (Llama 3.1) | Triage analysis, summarization |
| **Embeddings** | Voyage AI | Semantic search over patient history |
| **Scheduling** | APScheduler (Python) | Background job orchestration |

### Architecture Pattern
```
┌─────────────────────┐         ┌─────────────────────┐
│     FRONTEND        │  HTTP   │      BACKEND        │
│  (Next.js/React)    │◄───────►│  (Python/FastAPI)   │
│  localhost:3000     │   WS    │  localhost:8000     │
└─────────────────────┘         └─────────────────────┘
                                         │
                    ┌────────────────────┼────────────────────┐
                    │                    │                    │
                    ▼                    ▼                    ▼
            ┌─────────────┐      ┌─────────────┐      ┌─────────────┐
            │  MongoDB    │      │    Vapi     │      │  Fireworks  │
            │   Atlas     │      │  (Voice)    │      │   + Voyage  │
            └─────────────┘      └─────────────┘      └─────────────┘
```

---

## 3. Problem Statement Alignment: Prolonged Coordination

This project directly addresses the Prolonged Coordination track requirements:

| Requirement | How Tether Addresses It |
|-------------|------------------------|
| **Multi-step workflows lasting hours/days** | Patient check-in cycles run daily/weekly, with scheduled calls, follow-ups, and escalation chains |
| **MongoDB as context engine** | All patient profiles, call history, workflow states, and triage decisions persist in MongoDB Atlas |
| **Endure failures and restarts** | Workflow state machine with checkpointing; failed calls auto-retry with exponential backoff |
| **Tool call execution** | Voice agent executes calls via Vapi; triage agent triggers notifications; scheduling agent manages queues |
| **Retain reasoning state** | Each workflow step logs reasoning traces to MongoDB for auditability and recovery |
| **Task consistency** | Idempotent operations with MongoDB transactions; deduplication via unique workflow IDs |

---

## 4. Sponsor Technology Stack

### 3.1 MongoDB Atlas — The Context Engine
**Role**: Central nervous system for all persistent state

**Collections**:
```
├── patients          # Patient profiles, medical history, preferences
├── doctors           # Doctor profiles, notification preferences
├── calls             # Call records, transcripts, extracted data
├── workflows         # Orchestration state machine states
├── notifications     # Escalations and alerts for doctors
├── schedules         # Call scheduling and availability windows
└── embeddings        # Vector store for semantic patient context (Atlas Vector Search)
```

**Key Features Used**:
- **Atlas Vector Search**: Semantic retrieval of relevant patient history before calls
- **Change Streams**: Real-time dashboard updates when calls complete
- **Transactions**: Atomic updates across workflow state transitions
- **TTL Indexes**: Auto-cleanup of old workflow checkpoints
- **Atlas Triggers**: Automated scheduling and notification dispatch

### 3.2 Vapi — Voice AI Infrastructure
**Role**: Patient-facing voice agent for phone calls

**Why Vapi**:
- Production-grade telephony infrastructure
- Real-time voice AI with low latency
- Webhook-based architecture for call events
- Built-in transcription and conversation handling

**Integration Points**:
- Outbound calls triggered by our orchestrator
- Dynamic system prompts injected with patient context from MongoDB
- Real-time function calling for appointment scheduling
- Post-call webhooks deliver transcripts to our triage pipeline

### 3.3 Fireworks.ai — LLM Inference Engine
**Role**: Powers all reasoning, analysis, and generation

**Models Used**:
| Task | Model | Rationale |
|------|-------|-----------|
| Triage Analysis | `llama-v3p1-70b-instruct` | Strong reasoning for medical urgency classification |
| Call Summarization | `llama-v3p1-8b-instruct` | Fast, cost-effective for structured extraction |
| Conversational Prompts | `llama-v3p1-70b-instruct` | Natural, empathetic patient conversations |
| Multilingual | `llama-v3p1-70b-instruct` | Strong multilingual capabilities |

**Key Features**:
- Function calling for structured data extraction
- JSON mode for reliable parsing
- Streaming for real-time dashboard updates

### 3.4 Voyage AI — Semantic Embeddings
**Role**: Generate embeddings for patient context retrieval

**Why Voyage AI**:
- `voyage-3` model optimized for retrieval
- Medical/healthcare domain performance
- Integrates with MongoDB Atlas Vector Search

**Use Cases**:
- Embed patient notes, call summaries, and medical history
- Pre-call retrieval of relevant context (last 5 similar conversations)
- Semantic search over symptoms and conditions

---

## 5. System Architecture

### 4.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              DOCTOR DASHBOARD                                │
│                         (Next.js + React + Tailwind)                        │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐      │
│  │ Patients │  │  Calls   │  │  Alerts  │  │ Schedule │  │  Notes   │      │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  └──────────┘      │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           API LAYER (Python/FastAPI)                        │
│         REST Endpoints + WebSocket for Real-time + Webhook Handlers         │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
              ┌───────────────────────┼───────────────────────┐
              ▼                       ▼                       ▼
┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────────┐
│  ORCHESTRATION      │  │   VOICE AGENT       │  │   TRIAGE AGENT          │
│  ENGINE             │  │   (Vapi)            │  │   (Fireworks.ai)        │
│                     │  │                     │  │                         │
│  • Workflow State   │  │  • Outbound Calls   │  │  • Urgency Scoring      │
│  • Scheduling       │  │  • Dynamic Prompts  │  │  • Data Extraction      │
│  • Retry Logic      │  │  • Transcription    │  │  • Profile Updates      │
│  • Failure Recovery │  │  • Function Calling │  │  • Escalation Logic     │
└─────────────────────┘  └─────────────────────┘  └─────────────────────────┘
              │                       │                       │
              └───────────────────────┼───────────────────────┘
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          MONGODB ATLAS                                       │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │  Patients   │  │   Calls     │  │  Workflows  │  │  Vector Search      │ │
│  │  Profiles   │  │   History   │  │   States    │  │  (Voyage Embeddings)│ │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Component Breakdown

#### A. Doctor Dashboard (Frontend)
**Tech**: Next.js 14 (App Router) + React + Tailwind CSS + shadcn/ui

**Pages**:
1. **`/dashboard`** — Overview with key metrics, recent alerts, today's scheduled calls
2. **`/patients`** — Patient list with search, filters, quick actions
3. **`/patients/[id]`** — Individual patient profile with full history
4. **`/calls`** — Call history with transcripts and summaries
5. **`/schedule`** — Calendar view for managing call schedules
6. **`/settings`** — Doctor preferences, notification settings

**Key Features**:
- Real-time notifications via WebSocket/SSE
- Click-to-call for immediate patient contact
- Inline note-taking with auto-save
- Dark mode for late-night monitoring

#### B. API Layer (Backend)
**Tech**: Python + FastAPI + Uvicorn

**Why FastAPI**:
- Native async support for handling concurrent calls and webhooks
- Automatic OpenAPI documentation
- Pydantic models for request/response validation
- Excellent MongoDB integration via Motor (async driver)
- WebSocket support built-in

**Endpoints**:
```
POST   /api/patients              # Create patient
GET    /api/patients              # List patients
GET    /api/patients/{id}         # Get patient details
PATCH  /api/patients/{id}         # Update patient
DELETE /api/patients/{id}         # Remove patient

POST   /api/calls/initiate        # Trigger immediate call
GET    /api/calls                 # List call history
GET    /api/calls/{id}            # Get call details + transcript

POST   /api/schedules             # Create call schedule
GET    /api/schedules             # List schedules
PATCH  /api/schedules/{id}        # Update schedule

GET    /api/notifications         # Get alerts
PATCH  /api/notifications/{id}    # Mark as read/resolved

POST   /api/webhooks/vapi         # Vapi call event webhooks

# WebSocket
WS     /ws/notifications          # Real-time notification stream
```

#### C. Orchestration Engine
**Purpose**: Manages the prolonged coordination workflow

**Workflow States**:
```
SCHEDULED → CALLING → IN_PROGRESS → TRANSCRIBING → ANALYZING → COMPLETE
                ↓                                       ↓
            FAILED_CALL                          ESCALATED
                ↓
        RETRY_SCHEDULED (up to 3 attempts)
```

**Responsibilities**:
1. **Scheduler**: Checks MongoDB every minute for due calls
2. **State Machine**: Transitions workflows atomically with MongoDB transactions
3. **Retry Handler**: Exponential backoff for failed calls (5min, 15min, 1hr)
4. **Recovery**: On restart, queries incomplete workflows and resumes

#### D. Voice Agent (Vapi Integration)
**Purpose**: Conduct natural patient check-in calls to COLLECT information (NOT to provide medical advice)

> ⚠️ **CRITICAL**: The voice agent ONLY collects information. It NEVER provides medical advice,
> diagnoses, or treatment recommendations. All medical questions are recorded and relayed to the doctor.

**Call Flow**:
1. Orchestrator triggers Vapi outbound call with patient phone number
2. Vapi receives dynamic system prompt with:
   - Patient name, doctor name, reason for check-in
   - Relevant medical context (medications, recent procedures)
   - Specific questions to ask (from doctor's notes)
   - Language preference
   - **⚠️ HARDCODED safety rules prohibiting medical advice (see prompt template below)**
3. Voice agent conducts conversation (INFORMATION COLLECTION ONLY), uses function calling for:
   - `schedule_appointment` — If patient requests
   - `flag_urgent` — If patient mentions emergency symptoms → directs to 911/ER
   - `record_question_for_doctor` — Captures medical questions for doctor follow-up
4. Call ends → Vapi sends webhook with transcript
5. Transcript flows to Triage Agent (for doctor review, NOT patient advice)

**Dynamic Prompt Template**:
```
You are a caring healthcare assistant calling on behalf of Dr. {doctor_name}.
You're checking in with {patient_name} who recently {context}.

═══════════════════════════════════════════════════════════════════════════════
⚠️  CRITICAL SAFETY RULES - YOU MUST FOLLOW THESE AT ALL TIMES:
═══════════════════════════════════════════════════════════════════════════════
1. You are an INFORMATION COLLECTOR ONLY. You do NOT provide medical advice.
2. NEVER diagnose symptoms or suggest what might be wrong with the patient.
3. NEVER recommend treatments, medications, dosages, or therapies.
4. NEVER tell patients to take or stop taking any medication.
5. NEVER interpret test results or symptoms.
6. If asked for medical advice, say: "I'll make sure Dr. {doctor_name} gets 
   your question and follows up with you directly."
7. For ANY medical questions, redirect to the doctor.
8. For emergencies (chest pain, difficulty breathing, severe symptoms), 
   advise calling 911 or going to the ER immediately.
═══════════════════════════════════════════════════════════════════════════════

Your goals (INFORMATION COLLECTION ONLY):
1. Ask how they're feeling overall and RECORD their response
2. Ask about {specific_medication} - any side effects? RECORD what they say
3. Get their pain level (1-10) if applicable - RECORD the number
4. Ask if they have questions for Dr. {doctor_name} - RECORD questions to relay
5. Offer to schedule a follow-up appointment if they'd like

Be warm, patient, and conversational. You are the doctor's ears, not their 
medical brain. Your job is to LISTEN and RECORD, not to advise.

If they mention {emergency_keywords}, immediately flag as urgent and say:
"That sounds serious. Please call 911 or go to the emergency room right away. 
I'm also flagging this for Dr. {doctor_name} immediately."

Previous context: {relevant_history}
```

#### E. Triage Agent (Fireworks.ai)
**Purpose**: Analyze call transcripts and determine actions **FOR THE DOCTOR** (never patient-facing)

> ⚠️ **NO MEDICAL ADVICE**: The Triage Agent analyzes data to help the DOCTOR prioritize patients. 
> It NEVER communicates directly with patients or provides any medical recommendations to patients.
> All outputs go to the doctor's dashboard for their professional medical judgment.

**Pipeline**:
```
Transcript → Extract Structured Data → Calculate Urgency Score → Route to DOCTOR (not patient)
```

**Structured Data Extraction**:
```json
{
  "overall_sentiment": "concerned",
  "pain_level": 7,
  "medication_adherence": "taking as prescribed",
  "side_effects_reported": ["mild nausea", "dizziness"],
  "new_symptoms": ["shortness of breath"],
  "patient_questions": ["Can I take ibuprofen with current meds?"],
  "appointment_requested": true,
  "key_quotes": ["I've been feeling more tired than usual"]
}
```

**Urgency Scoring** (0-100) — For Doctor Prioritization Only:
| Score | Level | Action (All actions notify DOCTOR, not patient) |
|-------|-------|------------------------------------------------|
| 0-25 | Low | Update patient profile; doctor reviews at convenience |
| 26-50 | Medium | Flag for doctor review within 24h |
| 51-75 | High | Immediate notification pushed to doctor |
| 76-100 | Critical | Urgent alert to doctor; during call, patient was advised to call 911/go to ER |

> **Note on Critical Escalation**: When emergency keywords are detected DURING the call, 
> the voice agent tells the patient to call 911 or go to the ER. This is a SAFETY ESCALATION 
> (directing to emergency services), NOT medical advice. The agent does not diagnose what's 
> wrong — it simply routes potential emergencies to appropriate emergency care.

**Escalation Keywords** (auto-high urgency, triggers safety escalation):
- Chest pain, difficulty breathing, severe bleeding
- Suicidal ideation, loss of consciousness
- Allergic reaction symptoms
- Any mention of "emergency", "can't breathe", "heart attack"

---

## 6. Data Models (MongoDB Schemas)

### 5.1 Patient Document
```
{
  _id: ObjectId,
  doctorId: ObjectId,
  
  // Demographics
  firstName: String,
  lastName: String,
  phone: String,
  email: String,
  dateOfBirth: Date,
  language: String,  // "en", "es", "zh", etc.
  
  // Medical Context
  conditions: [String],
  medications: [{
    name: String,
    dosage: String,
    frequency: String,
    startDate: Date
  }],
  allergies: [String],
  recentProcedures: [{
    name: String,
    date: Date,
    notes: String
  }],
  
  // Check-in Configuration
  checkInFrequency: String,  // "daily", "weekly", "biweekly"
  preferredCallTime: String, // "morning", "afternoon", "evening"
  availability: [{
    dayOfWeek: Number,
    startTime: String,
    endTime: String
  }],
  
  // Aggregated Health Data
  latestPainLevel: Number,
  latestSentiment: String,
  riskScore: Number,
  lastCallDate: Date,
  nextScheduledCall: Date,
  
  // Doctor Notes
  notes: [{
    content: String,
    createdAt: Date,
    callId: ObjectId  // Optional, if note from call
  }],
  
  // Metadata
  createdAt: Date,
  updatedAt: Date
}
```

### 5.2 Call Document
```
{
  _id: ObjectId,
  patientId: ObjectId,
  doctorId: ObjectId,
  workflowId: ObjectId,
  
  // Call Details
  vapiCallId: String,
  status: String,  // "completed", "failed", "no_answer", "voicemail"
  direction: String,  // "outbound", "inbound"
  startTime: Date,
  endTime: Date,
  duration: Number,  // seconds
  
  // Content
  transcript: String,
  transcriptSegments: [{
    speaker: String,
    text: String,
    timestamp: Number
  }],
  summary: String,
  
  // Extracted Data
  extractedData: {
    painLevel: Number,
    sentiment: String,
    medicationAdherence: String,
    sideEffects: [String],
    newSymptoms: [String],
    patientQuestions: [String],
    appointmentRequested: Boolean,
    keyQuotes: [String]
  },
  
  // Triage Results
  urgencyScore: Number,
  urgencyLevel: String,
  escalated: Boolean,
  escalationReason: String,
  
  // Metadata
  createdAt: Date
}
```

### 5.3 Workflow Document (Prolonged Coordination State)
```
{
  _id: ObjectId,
  patientId: ObjectId,
  doctorId: ObjectId,
  
  // State Machine
  status: String,  // See workflow states above
  currentStep: String,
  
  // Scheduling
  scheduledFor: Date,
  attemptNumber: Number,
  maxAttempts: Number,
  
  // Execution Context
  vapiCallId: String,
  callId: ObjectId,
  
  // Checkpointing (for recovery)
  checkpoints: [{
    step: String,
    completedAt: Date,
    data: Object
  }],
  
  // Error Handling
  lastError: String,
  failedAt: Date,
  nextRetryAt: Date,
  
  // Reasoning Traces (for debugging/audit)
  reasoningLog: [{
    step: String,
    reasoning: String,
    decision: String,
    timestamp: Date
  }],
  
  // Metadata
  createdAt: Date,
  updatedAt: Date,
  completedAt: Date
}
```

### 5.4 Notification Document
```
{
  _id: ObjectId,
  doctorId: ObjectId,
  patientId: ObjectId,
  callId: ObjectId,
  
  type: String,  // "escalation", "call_completed", "appointment_request"
  urgencyLevel: String,
  title: String,
  message: String,
  
  read: Boolean,
  resolved: Boolean,
  resolvedAt: Date,
  
  createdAt: Date
}
```

### 5.5 Embeddings Document (for Vector Search)
```
{
  _id: ObjectId,
  patientId: ObjectId,
  sourceType: String,  // "call_summary", "note", "symptom"
  sourceId: ObjectId,
  
  content: String,
  embedding: [Number],  // 1024-dim Voyage AI embedding
  
  createdAt: Date
}
```

**MongoDB Atlas Vector Search Index**:
```json
{
  "fields": [{
    "type": "vector",
    "path": "embedding",
    "numDimensions": 1024,
    "similarity": "cosine"
  }]
}
```

---

## 7. Agentic Workflow: Detailed Flow

### 6.1 Scheduled Check-In Workflow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        SCHEDULED CHECK-IN WORKFLOW                          │
└─────────────────────────────────────────────────────────────────────────────┘

[CRON: Every minute]
        │
        ▼
┌───────────────────┐
│ Query MongoDB for │
│ due workflows     │
│ (scheduledFor ≤   │
│  now AND status   │
│  = SCHEDULED)     │
└───────────────────┘
        │
        ▼
┌───────────────────┐     ┌──────────────────────────────────────────────────┐
│ For each workflow │────▶│ 1. Fetch patient context from MongoDB            │
│                   │     │ 2. Query Vector Search for relevant history      │
│                   │     │ 3. Build dynamic prompt with Fireworks           │
│                   │     │ 4. Update workflow status → CALLING              │
└───────────────────┘     └──────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────┐
│ Initiate Vapi     │
│ outbound call     │
│ with dynamic      │
│ assistant config  │
└───────────────────┘
        │
        ▼
┌───────────────────┐     
│ Update workflow   │     [Webhook: call.started]
│ status →          │◀────────────────────────────
│ IN_PROGRESS       │     
└───────────────────┘     
        │
        │ [Call in progress - Vapi handles conversation]
        │
        ▼
┌───────────────────┐     [Webhook: call.ended]
│ Receive call      │◀────────────────────────────
│ completion        │     
│ webhook           │     
└───────────────────┘     
        │
        ├─── [Call failed/no answer] ───▶ ┌────────────────────┐
        │                                  │ Increment attempt  │
        │                                  │ Schedule retry     │
        │                                  │ Status → RETRY_    │
        │                                  │ SCHEDULED          │
        │                                  └────────────────────┘
        │
        ▼ [Call completed]
┌───────────────────┐
│ Update workflow   │
│ status →          │
│ TRANSCRIBING      │
└───────────────────┘
        │
        ▼
┌───────────────────┐
│ Store transcript  │
│ in MongoDB        │
│ (calls collection)│
└───────────────────┘
        │
        ▼
┌───────────────────┐
│ Update workflow   │
│ status →          │
│ ANALYZING         │
└───────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                      TRIAGE AGENT (Fireworks.ai)                          │
│                                                                           │
│  1. Send transcript to Fireworks with extraction prompt                   │
│  2. Parse structured data (pain level, symptoms, sentiment, etc.)         │
│  3. Calculate urgency score based on rules + LLM reasoning                │
│  4. Generate call summary                                                 │
│  5. Log reasoning trace to workflow document                              │
└───────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────┐
│ Update patient    │
│ profile with new  │
│ data              │
└───────────────────┘
        │
        ▼
┌───────────────────┐
│ Generate Voyage   │
│ embedding for     │
│ call summary      │
│ Store in Vector   │
│ Search            │
└───────────────────┘
        │
        ├─── [Urgency > 50] ───▶ ┌─────────────────────────────────┐
        │                         │ Create notification for doctor  │
        │                         │ Send push/email if configured   │
        │                         │ Status → ESCALATED              │
        │                         └─────────────────────────────────┘
        │
        ▼ [Normal completion]
┌───────────────────┐
│ Update workflow   │
│ status → COMPLETE │
│ Schedule next     │
│ check-in based on │
│ frequency         │
└───────────────────┘
```

### 6.2 Failure Recovery Flow

```
[System Restart / Crash Recovery]
        │
        ▼
┌───────────────────────────────────────────────────────────────────────────┐
│ Query MongoDB for incomplete workflows:                                    │
│ status IN ['CALLING', 'IN_PROGRESS', 'TRANSCRIBING', 'ANALYZING']         │
└───────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────┐
│ For each workflow │
│ check last        │
│ checkpoint        │
└───────────────────┘
        │
        ├─── [CALLING with no Vapi response] ───▶ Re-initiate call
        │
        ├─── [IN_PROGRESS] ───▶ Query Vapi for call status
        │                        └─▶ If ended: proceed to TRANSCRIBING
        │                        └─▶ If ongoing: wait for webhook
        │
        ├─── [TRANSCRIBING] ───▶ Check if transcript exists
        │                        └─▶ If yes: proceed to ANALYZING
        │                        └─▶ If no: re-fetch from Vapi
        │
        └─── [ANALYZING] ───▶ Re-run triage agent from transcript
```

---

## 8. Voice Agent Design (Vapi Configuration)

> ## ⚠️ VOICE AGENT SAFETY: INFORMATION COLLECTION ONLY
> The voice agent is an **information collector and relay**, NOT a medical professional.
> It gathers data FROM patients and delivers it TO doctors. It never advises patients.

### 7.1 Assistant Configuration
```
Assistant Name: "Tether Health Assistant"

Voice: Professional, warm female voice (e.g., "nova" or similar)

First Message: Dynamic based on patient
  "Hi {patient_name}, this is the health assistant calling on behalf of 
   Dr. {doctor_name}'s office. I'm just checking in to see how you're 
   doing and to collect any updates for the doctor. How are you feeling today?"

System Prompt: Dynamically generated (see Section 4.D)
  ⚠️ CRITICAL: Safety rules prohibiting medical advice are HARDCODED 
  at the TOP of every prompt and cannot be overridden.

Functions Available:
  - schedule_appointment(preferred_date, preferred_time, reason)
  - flag_urgent(symptom, severity) — triggers safety escalation to 911/ER
  - transfer_to_human() — for immediate doctor connection
  - record_question_for_doctor(question) — captures medical questions for doctor follow-up

End Call Conditions:
  - Patient says goodbye
  - All check-in questions answered
  - 5 minutes maximum duration
  - Urgent flag triggered (after directing patient to call 911/ER)

PROHIBITED ACTIONS:
  ❌ Providing any medical advice or recommendations
  ❌ Diagnosing or suggesting possible conditions
  ❌ Recommending medication changes or treatments
  ❌ Interpreting symptoms for the patient
```

### 7.2 Webhook Events to Handle
| Event | Action |
|-------|--------|
| `call.started` | Update workflow status, log start time |
| `call.ended` | Capture transcript, trigger triage pipeline |
| `function.called` | Handle appointment scheduling, urgent flags |
| `call.failed` | Log error, schedule retry |

---

## 9. Frontend Design Specifications

### 8.1 Design Philosophy
- **Clean, Medical-Grade Aesthetic**: White/light backgrounds, blue accents (trust), clear typography
- **Information Density**: Doctors need data at a glance, minimize clicks
- **Real-Time**: Live updates for notifications and call statuses
- **Accessible**: WCAG AA compliant, works on tablet for rounds
- **Doctor-Centric**: All medical decisions shown as "Requires Dr. Review" — the AI surfaces information, the doctor decides

> **UI Principle**: The dashboard presents INFORMATION for doctors to act on, not AI-generated medical recommendations. 
> Labels like "Urgency: High" help prioritize, but the doctor makes all medical decisions.

### 8.2 Key Screens

#### Dashboard (`/dashboard`)
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  TETHER                                         Dr. Sarah Chen  [Settings]  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐             │
│  │  📞 Today's     │  │  🔔 Alerts      │  │  👥 Active      │             │
│  │  Calls: 12      │  │  Pending: 3     │  │  Patients: 47   │             │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘             │
│                                                                             │
│  ┌─────────────────────────────────────┐  ┌─────────────────────────────┐  │
│  │  URGENT ALERTS                      │  │  RECENT CALLS              │  │
│  │  ─────────────────────────────────  │  │  ─────────────────────────  │  │
│  │  🔴 John Smith - Pain level 9/10    │  │  ✅ Mary Johnson - 2min ago │  │
│  │     "Severe chest tightness"        │  │     Pain: 3/10, Stable      │  │
│  │     [View] [Call Now]               │  │                             │  │
│  │                                     │  │  ✅ Robert Lee - 15min ago  │  │
│  │  🟡 Emma Wilson - Missed 2 calls    │  │     Medication working well │  │
│  │     Next retry in 30 minutes        │  │                             │  │
│  │     [Reschedule] [Call Now]         │  │  📞 Lisa Chen - In Progress │  │
│  └─────────────────────────────────────┘  └─────────────────────────────┘  │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  SCHEDULED CALLS TODAY                                              │   │
│  │  ─────────────────────────────────────────────────────────────────  │   │
│  │  9:00 AM  │ ✅ Mary Johnson    │ Post-surgery follow-up   │ Done    │   │
│  │  9:30 AM  │ ✅ Robert Lee      │ Medication check         │ Done    │   │
│  │  10:00 AM │ 📞 Lisa Chen       │ Weekly check-in          │ Active  │   │
│  │  10:30 AM │ ⏳ James Wilson    │ Pain management          │ Pending │   │
│  │  11:00 AM │ ⏳ Sarah Park      │ Post-op Day 3            │ Pending │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

#### Patient Profile (`/patients/[id]`)
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  ← Back to Patients                                          [Call Now] 📞  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────┐  John Smith, 67                                              │
│  │  Avatar  │  📞 (555) 123-4567  |  🗓 Patient since: Jan 2024            │
│  └──────────┘  Language: English  |  Next Call: Tomorrow, 10:00 AM         │
│                                                                             │
│  ─────────────────────────────────────────────────────────────────────────  │
│                                                                             │
│  [Overview]  [Call History]  [Notes]  [Schedule]                           │
│                                                                             │
│  ┌─────────────────────────────────┐  ┌─────────────────────────────────┐  │
│  │  CURRENT STATUS                 │  │  MEDICAL CONTEXT               │  │
│  │  ───────────────────────────    │  │  ───────────────────────────   │  │
│  │  Pain Level: 7/10 ████████░░    │  │  Conditions:                   │  │
│  │  Trend: ↑ Increasing            │  │  • Type 2 Diabetes             │  │
│  │                                 │  │  • Hypertension                │  │
│  │  Sentiment: Concerned           │  │  • Recent hip replacement      │  │
│  │  Last Call: 2 hours ago         │  │                                │  │
│  │                                 │  │  Medications:                  │  │
│  │  Risk Score: 72 (High)          │  │  • Metformin 500mg 2x/day      │  │
│  │  ⚠️ Requires attention          │  │  • Lisinopril 10mg 1x/day      │  │
│  └─────────────────────────────────┘  │  • Oxycodone 5mg as needed     │  │
│                                       └─────────────────────────────────┘  │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  LATEST CALL SUMMARY                                     2 hrs ago  │   │
│  │  ─────────────────────────────────────────────────────────────────  │   │
│  │  Patient reported increased pain (7/10, up from 5/10 yesterday).    │   │
│  │  Describes pain as "sharp and constant" in hip area. Taking         │   │
│  │  oxycodone but says it "barely takes the edge off." No fever.       │   │
│  │  Mobility limited - using walker. Requested callback from doctor.   │   │
│  │                                                                     │   │
│  │  Key Quotes:                                                        │   │
│  │  • "I couldn't sleep at all last night because of the pain"         │   │
│  │  • "The pills aren't working like they used to"                     │   │
│  │                                                                     │   │
│  │  [View Full Transcript]  [Play Recording]                           │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  DOCTOR'S NOTES                                           [+ Add]   │   │
│  │  ─────────────────────────────────────────────────────────────────  │   │
│  │  Jan 9, 2026 - Consider adjusting pain management. May need to      │   │
│  │  switch to extended-release formulation. Schedule in-person if      │   │
│  │  pain continues >7/10 for 48 hours.                                 │   │
│  │                                                                     │   │
│  │  Jan 7, 2026 - Post-op day 5. Recovery on track. Patient in good    │   │
│  │  spirits. Continue current protocol.                                │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 10. Multilingual Support

### 9.1 Implementation Strategy
- **Patient Language Preference**: Stored in patient profile
- **Vapi Voice Selection**: Map language to appropriate voice
- **Dynamic Prompts**: System prompt generated in target language via Fireworks
- **Transcript Translation**: Post-call translation to English for doctor review

### 9.2 Supported Languages (MVP)
| Language | Vapi Voice | Fireworks Capability |
|----------|------------|---------------------|
| English | Default | ✅ Native |
| Spanish | Spanish voice | ✅ Strong |
| Mandarin | Mandarin voice | ✅ Strong |
| Vietnamese | Vietnamese voice | ✅ Supported |

### 9.3 Flow for Non-English Calls
1. Detect patient language preference from profile
2. Generate system prompt in target language
3. Configure Vapi with appropriate voice
4. Conduct call in patient's language
5. Store original transcript
6. Generate English summary for doctor dashboard

---

## 10. Security & Compliance Considerations

### 10.1 HIPAA Alignment
> **Note**: Full HIPAA compliance requires BAAs with all vendors. For hackathon demo, we implement security best practices.

| Requirement | Implementation |
|-------------|----------------|
| **Encryption at Rest** | MongoDB Atlas encryption, Vapi encrypted storage |
| **Encryption in Transit** | TLS 1.3 everywhere |
| **Access Control** | JWT auth, doctor can only see their patients |
| **Audit Logging** | All data access logged to MongoDB |
| **Data Minimization** | Only collect necessary health data |

### 10.2 Authentication Flow
- Doctor login via email/password (or OAuth for hackathon speed)
- JWT tokens with 24hr expiry
- API routes protected by auth middleware
- Patient data scoped to authenticated doctor

### 10.3 Medical Advice Guardrails — CRITICAL

> ## ⚠️ THE VOICE AGENT MUST NEVER PROVIDE MEDICAL ADVICE

**Technical Safeguards Implemented**:

| Safeguard | Implementation |
|-----------|----------------|
| **System Prompt Hardcoding** | Safety rules are hardcoded at the TOP of every prompt, not injectable |
| **Prompt Injection Prevention** | Patient context is sanitized; cannot override safety rules |
| **Response Filtering** | Post-processing checks for medical advice patterns before speaking |
| **Redirect Templates** | Pre-written responses for common medical questions that redirect to doctor |
| **Logging & Audit** | All conversations logged; flagged if medical advice patterns detected |

**What the Agent Says When Asked for Medical Advice**:

| Patient Says | Agent Responds |
|--------------|----------------|
| "Should I take more of my medication?" | "That's an important question for Dr. {name}. I'll make sure they get back to you about that. Would you like me to schedule a call with them?" |
| "Do you think I have [condition]?" | "I'm not able to make any medical assessments. I'll note your concern and Dr. {name} will review it and follow up with you." |
| "What should I do about this pain?" | "I've recorded that you're experiencing pain. Dr. {name} will review this and can advise you on next steps. Is the pain severe enough that you think you should go to the ER?" |
| "Is this normal after surgery?" | "Dr. {name} is the best person to answer that. I'll flag your question and they'll get back to you. How would you describe what you're experiencing?" |

**Emergency Escalation (NOT Medical Advice)**:
When patients describe potentially life-threatening symptoms, the agent provides a **safety escalation**, not medical advice:
- "That sounds like it could be serious. Please call 911 or go to your nearest emergency room right away."
- This is equivalent to anyone saying "call 911" — it's routing to emergency services, not diagnosing or treating.

**Prohibited Phrases (Agent must NEVER say)**:
- "I think you might have..."
- "You should try..."
- "That sounds like..."
- "Take [medication]..."
- "Don't worry, that's probably just..."
- "You should increase/decrease your dosage..."
- Any diagnosis, prognosis, or treatment recommendation

---

## 11. Implementation Phases

### Phase 1: Core Infrastructure (Hours 1-4)
- [ ] Set up project structure (`frontend/` + `backend/`)
- [ ] **Frontend**: Initialize Next.js with Tailwind + shadcn/ui
- [ ] **Backend**: Initialize FastAPI project with proper structure
- [ ] Configure MongoDB Atlas cluster + create collections
- [ ] Set up Motor (async MongoDB driver) connection in Python
- [ ] Create basic Pydantic models for Patient, Call, Workflow
- [ ] Set up Vapi account + webhook endpoint URL

### Phase 2: Backend API & Voice Agent (Hours 4-7)
- [ ] Implement FastAPI CRUD routes for patients
- [ ] Build Vapi service class (Python) for outbound calls
- [ ] Configure Vapi assistant with dynamic prompts (NO MEDICAL ADVICE rules)
- [ ] Implement webhook handlers (`/api/webhooks/vapi`) for call events
- [ ] Test end-to-end call flow: trigger call → receive webhook → store transcript

### Phase 3: Triage Pipeline (Hours 7-9)
- [ ] Build Fireworks.ai service class in Python (async httpx)
- [ ] Implement triage agent with extraction prompts
- [ ] Implement urgency scoring logic
- [ ] Create notification system (store in MongoDB, WebSocket push)
- [ ] Integrate Voyage AI embeddings + MongoDB Atlas Vector Search

### Phase 4: Orchestration Engine (Hours 9-11)
- [ ] Implement workflow state machine in Python
- [ ] Build scheduler using APScheduler for background jobs
- [ ] Add retry logic with exponential backoff
- [ ] Implement recovery on restart (query incomplete workflows)
- [ ] Add workflow checkpoint logging to MongoDB

### Phase 5: Frontend Dashboard (Hours 11-14)
- [ ] Build API client in frontend to call Python backend
- [ ] Dashboard overview page with metrics
- [ ] Patient list + detail views
- [ ] Call history with transcripts
- [ ] Real-time notifications via WebSocket
- [ ] "Call Now" immediate call feature

### Phase 6: Polish & Demo Prep (Hours 14-16)
- [ ] Seed realistic demo data via Python script
- [ ] Test full workflow end-to-end
- [ ] Record 1-minute demo video
- [ ] Prepare 3-minute pitch

---

## 12. Demo Script (3 minutes)

### Opening (30s)
"Doctors manage dozens of patients but can only call a few each day. Tether solves this with AI-powered check-in calls that collect patient updates and surface critical issues automatically. Importantly, Tether never gives medical advice — it's purely an information relay to the doctor."

### Live Demo (2min)
1. **Show Dashboard**: "Here's Dr. Chen's dashboard. She has 47 patients, and Tether has already completed 10 check-in calls today."

2. **Trigger a Call**: "Let me trigger a call to John, who had hip surgery last week." [Initiate call, show real phone ringing]

3. **Show Live Transcript**: "As the conversation happens, we're capturing everything in real-time. Notice the agent asks questions and records answers — it never gives medical advice. When John asks about his medication, the agent says it'll relay that question to Dr. Chen."

4. **Triage Results**: "The call just completed. Our triage agent analyzed the conversation and detected elevated pain - 7 out of 10 - flagging it for Dr. Chen's immediate review. The doctor makes all medical decisions."

5. **Patient Profile**: "Dr. Chen can see John's complete history, trends over time, and exactly what he said on the call. She decides the next steps, not the AI."

### Closing (30s)
"Tether uses MongoDB Atlas for persistent context, Vapi for voice AI, and Fireworks for intelligent triage. It never provides medical advice — it's the doctor's ears, not their medical brain. It recovers from failures, retries missed calls, and ensures no patient falls through the cracks. This is prolonged coordination in healthcare, done safely."

---

## 13. Success Metrics for Judging

| Criteria | How Tether Excels |
|----------|------------------|
| **Impact (25%)** | Addresses real healthcare problem; scalable to millions of patients; reduces doctor burnout; **built with safety-first design (no medical advice)** |
| **Demo (50%)** | Live voice calls, real-time triage, working dashboard with full workflow; **demonstrates safe information collection without giving medical advice** |
| **Creativity (15%)** | Novel application of agentic orchestration to healthcare; semantic patient context; **unique approach of AI as "doctor's ears" not medical brain** |
| **Pitch (10%)** | Clear problem statement, live demo, compelling vision; **clear safety messaging** |

---

## 14. API Keys & Environment Variables Needed

### Backend Environment Variables (`backend/.env`)
```env
# MongoDB Atlas
MONGODB_URI=mongodb+srv://...
MONGODB_DB_NAME=tether

# Vapi
VAPI_API_KEY=...
VAPI_PHONE_NUMBER_ID=...

# Fireworks.ai
FIREWORKS_API_KEY=...
FIREWORKS_MODEL=accounts/fireworks/models/llama-v3p1-70b-instruct

# Voyage AI
VOYAGE_API_KEY=...

# Security
JWT_SECRET_KEY=...
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# Webhook
WEBHOOK_SECRET=... # For Vapi webhook verification

# Server
BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000
CORS_ORIGINS=http://localhost:3000
```

### Frontend Environment Variables (`frontend/.env.local`)
```env
# Backend API URL
NEXT_PUBLIC_API_URL=http://localhost:8000

# WebSocket URL
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
```

---

## 15. Repository Structure

```
tether/
│
├── frontend/                     # Next.js Frontend Application
│   ├── app/                      # Next.js App Router
│   │   ├── (auth)/              # Auth routes (login, etc.)
│   │   ├── (dashboard)/         # Protected dashboard routes
│   │   │   ├── page.tsx         # Dashboard overview
│   │   │   ├── patients/        # Patient management pages
│   │   │   ├── calls/           # Call history pages
│   │   │   └── settings/        # Doctor settings
│   │   ├── layout.tsx
│   │   └── globals.css
│   ├── components/              # React components
│   │   ├── ui/                  # shadcn/ui components
│   │   ├── dashboard/           # Dashboard-specific components
│   │   └── patients/            # Patient-specific components
│   ├── lib/                     # Frontend utilities
│   │   ├── api.ts               # API client for backend
│   │   └── websocket.ts         # WebSocket connection handler
│   ├── types/                   # TypeScript types
│   ├── .env.local               # Frontend environment variables
│   ├── package.json
│   ├── tailwind.config.js
│   └── next.config.js
│
├── backend/                      # Python FastAPI Backend
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI app entry point
│   │   ├── config.py            # Configuration & environment variables
│   │   │
│   │   ├── api/                 # API route handlers
│   │   │   ├── __init__.py
│   │   │   ├── patients.py      # Patient CRUD endpoints
│   │   │   ├── calls.py         # Call management endpoints
│   │   │   ├── schedules.py     # Schedule management
│   │   │   ├── notifications.py # Notification endpoints
│   │   │   └── webhooks.py      # Vapi webhook handlers
│   │   │
│   │   ├── models/              # Pydantic models & MongoDB schemas
│   │   │   ├── __init__.py
│   │   │   ├── patient.py
│   │   │   ├── call.py
│   │   │   ├── workflow.py
│   │   │   └── notification.py
│   │   │
│   │   ├── services/            # Business logic layer
│   │   │   ├── __init__.py
│   │   │   ├── vapi_service.py      # Vapi API integration
│   │   │   ├── triage_service.py    # Triage agent (Fireworks.ai)
│   │   │   ├── embedding_service.py # Voyage AI embeddings
│   │   │   └── orchestrator.py      # Workflow state machine
│   │   │
│   │   ├── agents/              # Agentic components
│   │   │   ├── __init__.py
│   │   │   ├── voice_agent.py       # Voice agent prompt builder
│   │   │   └── triage_agent.py      # Triage analysis agent
│   │   │
│   │   ├── db/                  # Database layer
│   │   │   ├── __init__.py
│   │   │   ├── mongodb.py       # MongoDB connection (Motor async)
│   │   │   └── repositories/    # Data access patterns
│   │   │       ├── patient_repo.py
│   │   │       ├── call_repo.py
│   │   │       └── workflow_repo.py
│   │   │
│   │   └── core/                # Core utilities
│   │       ├── __init__.py
│   │       ├── security.py      # JWT auth, password hashing
│   │       └── scheduler.py     # Background task scheduler (APScheduler)
│   │
│   ├── tests/                   # Python tests
│   │   ├── test_patients.py
│   │   ├── test_triage.py
│   │   └── test_orchestrator.py
│   │
│   ├── requirements.txt         # Python dependencies
│   ├── Dockerfile               # Backend container
│   └── .env                     # Backend environment variables
│
├── docker-compose.yml           # Local development setup
├── README.md                    # Project documentation
└── .gitignore
```

### Key Python Dependencies (backend/requirements.txt)
```
fastapi>=0.109.0
uvicorn[standard]>=0.27.0
motor>=3.3.0                    # Async MongoDB driver
pydantic>=2.5.0
python-jose[cryptography]       # JWT handling
passlib[bcrypt]                 # Password hashing
httpx>=0.26.0                   # Async HTTP client (for Vapi, Fireworks)
apscheduler>=3.10.0             # Background job scheduling
python-dotenv>=1.0.0
websockets>=12.0
```

---

## 16. Open Source License

MIT License - Fully open source as required by hackathon rules.

---

## 17. Summary: The Tether Safety Model

### The Golden Rule
> **Tether is the doctor's ears, not their medical brain.**

### What Flows Through Tether

```
┌─────────────┐                    ┌─────────────┐                    ┌─────────────┐
│             │    Information     │             │    Information     │             │
│   PATIENT   │ ─────────────────▶ │   TETHER    │ ─────────────────▶ │   DOCTOR    │
│             │    (symptoms,      │             │    (structured,    │             │
│             │     concerns,      │  COLLECTS   │     prioritized)   │  DECIDES    │
│             │     questions)     │  & RELAYS   │                    │  & ADVISES  │
└─────────────┘                    └─────────────┘                    └─────────────┘
                                          │
                                          │ ❌ NO medical advice
                                          │ ❌ NO diagnoses
                                          │ ❌ NO treatment recommendations
                                          ▼
                                   ┌─────────────┐
                                   │  EMERGENCY  │
                                   │  SERVICES   │
                                   │   (911/ER)  │
                                   └─────────────┘
                                   Only escalation path
                                   for life-threatening
                                   symptoms (safety routing,
                                   not medical advice)
```

### Why This Matters
1. **Legal Protection**: We don't practice medicine without a license
2. **Patient Safety**: Medical decisions require professional medical judgment
3. **Trust**: Patients and doctors can trust the system does what it claims
4. **Compliance**: Aligns with healthcare regulations and ethics
5. **Hackathon Rules**: Explicitly avoids "AI giving medical advice" anti-pattern

### The One Exception: Emergency Escalation
When a patient describes symptoms that could be life-threatening (chest pain, can't breathe, etc.), the agent tells them to call 911 or go to the ER. This is:
- ✅ **Safety routing** (like anyone saying "call 911")
- ❌ **NOT medical advice** (no diagnosis, no treatment suggestion)

---

*Document Version: 1.1*  
*Created: January 10, 2026*  
*Updated: Added comprehensive NO MEDICAL ADVICE safety guidelines*  
*Hackathon: Agentic Orchestration and Collaboration*

