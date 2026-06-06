"""
Webhook handlers for external services (Vapi)

Receives call events and triggers the triage pipeline.
Integrates with:
- Orchestrator for workflow state management
- Triage Service (Fireworks.ai) for analysis
- Embedding Service (Voyage AI) for semantic search
- WebSocket Manager for real-time notifications
"""
import logging
import time
from fastapi import APIRouter, Request, BackgroundTasks
from bson import ObjectId
from datetime import datetime

from app.db.mongodb import (
    get_calls_collection, 
    get_workflows_collection, 
    get_patients_collection,
    get_notifications_collection
)
from app.services.triage_service import triage_service
from app.services.vapi_service import vapi_service
from app.services.embedding_service import embedding_service
from app.services.orchestrator import orchestrator
from app.agents.triage_agent import triage_agent
from app.core.websocket_manager import ws_manager
from app.db.repositories.workflow_repo import WorkflowRepository

router = APIRouter()
logger = logging.getLogger(__name__)

# Roles Vapi/OpenAI include in `artifact.messages` that must never appear in a patient-facing transcript.
_SKIP_TRANSCRIPT_ROLES = frozenset({"system", "tool", "developer", "function"})


def _filter_conversation_messages(messages: list | None) -> list:
    """Drop system/tool messages so we never persist the LLM system prompt as dialogue."""
    if not messages:
        return []
    out: list = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = (msg.get("role") or "").lower()
        if role in _SKIP_TRANSCRIPT_ROLES:
            continue
        text = (msg.get("content") or msg.get("message") or "").strip()
        if not text:
            continue
        out.append(msg)
    return out


def _messages_to_display_transcript(messages: list) -> str:
    """Turn filtered messages into a readable script (assistant vs patient)."""
    lines: list[str] = []
    for msg in _filter_conversation_messages(messages):
        role = (msg.get("role") or "").lower()
        text = (msg.get("content") or msg.get("message") or "").strip()
        if role == "assistant":
            prefix = "Assistant"
        else:
            # user, customer, etc.
            prefix = "Patient"
        lines.append(f"{prefix}: {text}")
    return "\n".join(lines)


def _transcript_looks_like_system_prompt_dump(text: str) -> bool:
    """Detect when Vapi echoed the whole system block into `transcript` instead of speech only."""
    if not text or len(text) < 400:
        return False
    markers = (
        "CRITICAL SAFETY RULES - YOU MUST FOLLOW",
        "INFORMATION COLLECTOR ONLY. You do NOT provide medical advice",
        "MEDICATIONS ON CHART",
    )
    return sum(1 for m in markers if m in text) >= 2


# Throttle duplicate reconcile background tasks from status polling
_reconcile_last_scheduled: dict[str, float] = {}


def schedule_reconcile_from_vapi_poll(vapi_call_id: str, background_tasks: BackgroundTasks) -> None:
    """At most one reconcile every 6s per call (status endpoint may be polled often)."""
    now = time.time()
    last = _reconcile_last_scheduled.get(vapi_call_id, 0)
    if now - last < 6.0:
        return
    _reconcile_last_scheduled[vapi_call_id] = now
    background_tasks.add_task(reconcile_call_from_vapi, vapi_call_id)


async def reconcile_call_from_vapi(vapi_call_id: str) -> None:
    """
    If Vapi webhooks never hit this server (common: PUBLIC_BASE_URL not set / localhost),
    pull the finished call JSON from Vapi and run the same finalize pipeline as end-of-call-report.
    """
    calls_collection = get_calls_collection()
    call_record = await calls_collection.find_one({"vapi_call_id": vapi_call_id})
    if not call_record:
        logger.warning("reconcile: no Mongo call for vapi_call_id=%s", vapi_call_id)
        return
    if call_record.get("summary") is not None:
        return
    try:
        vapi_data = await vapi_service.get_call(vapi_call_id)
    except Exception as e:
        logger.warning("reconcile: Vapi get_call failed for %s: %s", vapi_call_id, e)
        return
    if vapi_data.get("status") != "ended":
        return
    logger.info(
        "reconcile: finalizing call from Vapi GET (webhook likely missed) vapi_call_id=%s",
        vapi_call_id,
    )
    # Same shape as webhook `message.call`
    await process_call_ended({"call": vapi_data})


def _normalize_vapi_end_of_call_report(message: dict) -> dict:
    """
    Vapi `end-of-call-report` nests transcript and messages under `call.artifact`
    (and sometimes duplicates fields on `call` or the message root).
    """
    call = message.get("call") or {}
    artifact = message.get("artifact") or call.get("artifact") or {}

    raw_messages = (
        message.get("messages")
        or call.get("messages")
        or artifact.get("messages")
        or []
    )
    conv_messages = _filter_conversation_messages(raw_messages)

    transcript = (
        message.get("transcript")
        or call.get("transcript")
        or artifact.get("transcript")
        or ""
    )
    if not isinstance(transcript, str):
        transcript = str(transcript)
    transcript = transcript.strip()

    if _transcript_looks_like_system_prompt_dump(transcript):
        transcript = ""

    if not transcript and conv_messages:
        transcript = _messages_to_display_transcript(conv_messages)

    vapi_call_id = call.get("id") or message.get("id")
    duration = (
        message.get("durationSeconds")
        or call.get("duration")
        or message.get("duration")
        or artifact.get("durationSeconds")
        or 0
    )
    ended_reason = (
        message.get("endedReason")
        or call.get("endedReason")
        or message.get("ended_reason")
        or "unknown"
    )

    return {
        "vapi_call_id": vapi_call_id,
        "transcript": transcript,
        "messages": conv_messages,
        "duration": duration,
        "ended_reason": ended_reason,
    }


async def process_call_ended(call_data: dict):
    """
    Process a completed call:
    1. Store transcript
    2. Run triage analysis (Fireworks.ai)
    3. Calculate urgency score
    4. Update patient profile
    5. Create notifications
    6. Store embeddings for semantic search (Voyage AI)
    7. Send real-time WebSocket notifications
    8. Update workflow via orchestrator
    """
    calls_collection = get_calls_collection()
    workflows_collection = get_workflows_collection()
    patients_collection = get_patients_collection()
    notifications_collection = get_notifications_collection()
    
    # ========================================================================
    # 1. EXTRACT DATA FROM WEBHOOK
    # ========================================================================
    norm = _normalize_vapi_end_of_call_report(call_data)
    vapi_call_id = norm["vapi_call_id"]
    transcript = norm["transcript"]
    messages = norm["messages"]
    duration = norm["duration"]
    ended_reason = norm["ended_reason"]
    
    logger.info(f"📝 Processing call {vapi_call_id}: transcript={len(transcript)} chars, duration={duration}s")
    
    # ========================================================================
    # 2. FIND CALL RECORD
    # ========================================================================
    
    call_record = await calls_collection.find_one({"vapi_call_id": vapi_call_id})
    if not call_record:
        logger.warning(f"⚠️ No call record found for Vapi call {vapi_call_id}")
        return
    
    call_id = str(call_record["_id"])
    patient_id = call_record.get("patient_id")
    doctor_id = call_record.get("doctor_id")
    workflow_id = call_record.get("workflow_id")

    # Webhook + poll reconcile can both arrive; skip duplicate triage/notifications.
    if call_record.get("summary") is not None:
        logger.info(
            "⏭️ Call %s already analyzed (duplicate webhook/reconcile), skipping",
            call_id,
        )
        return
    
    # Build transcript segments (conversation turns only — no system prompt)
    transcript_segments = []
    for msg in messages:
        role = (msg.get("role") or "").lower()
        text = (msg.get("content") or msg.get("message", "")).strip()
        if not text:
            continue
        transcript_segments.append(
            {
                "speaker": "assistant" if role == "assistant" else "patient",
                "text": text,
                "timestamp": msg.get("time", 0),
            }
        )
    
    # Update call with transcript
    call_status = "completed" if ended_reason != "error" else "failed"
    await calls_collection.update_one(
        {"_id": ObjectId(call_id)},
        {"$set": {
            "status": call_status,
            "transcript": transcript,
            "transcript_segments": transcript_segments,
            "duration": duration,
            "end_time": datetime.utcnow()
        }}
    )
    
    # Update workflow status to TRANSCRIBING
    if workflow_id:
        await WorkflowRepository.update_status(
            workflow_id,
            status="TRANSCRIBING",
            current_step="transcript_received"
        )
        await WorkflowRepository.add_checkpoint(
            workflow_id,
            "transcript_stored",
            {"transcript_length": len(transcript), "duration": duration}
        )

    # Notify dashboards immediately — triage/embedding can take tens of seconds.
    if doctor_id:
        await ws_manager.send_call_update(
            doctor_id=doctor_id,
            call_id=call_id,
            status="transcript_ready",
            patient_name="",
            details={
                "patient_id": patient_id,
                "transcript_available": bool(transcript and transcript.strip()),
                "transcript_chars": len(transcript or ""),
            },
        )
    
    # ========================================================================
    # 3. GET PATIENT CONTEXT
    # ========================================================================
    
    patient = await patients_collection.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        logger.error(f"⚠️ Patient not found: {patient_id}")
        return
    
    patient_name = f"{patient.get('first_name', '')} {patient.get('last_name', '')}"
    patient_context = {
        "name": patient_name,
        "conditions": patient.get("conditions", []),
        "medications": [m.get("name") for m in patient.get("medications", [])]
    }
    
    # Update workflow status to ANALYZING
    if workflow_id:
        await WorkflowRepository.update_status(
            workflow_id,
            status="ANALYZING",
            current_step="triage_analysis"
        )
    
    # ========================================================================
    # 4. RUN TRIAGE ANALYSIS (FIREWORKS.AI)
    # ========================================================================
    
    extracted_data = {}
    summary = ""
    urgency_score = 25
    urgency_level = "low"
    should_escalate = False
    escalation_reason = None
    
    try:
        logger.info(f"🔬 Running triage analysis for call {call_id}...")
        
        triage_result = await triage_service.analyze_transcript(
            transcript=transcript,
            patient_context=patient_context
        )
        
        extracted_data = triage_result.get("extracted_data", {})
        summary = triage_result.get("summary", "")
        
        logger.info(f"✅ Extraction complete: pain={extracted_data.get('pain_level')}, sentiment={extracted_data.get('sentiment')}")
        
        # ====================================================================
        # 5. CALCULATE URGENCY SCORE
        # ====================================================================
        
        from app.models.call import ExtractedCallData
        
        # Build ExtractedCallData from dict, handling missing fields
        extracted = ExtractedCallData(
            pain_level=extracted_data.get("pain_level"),
            sentiment=extracted_data.get("sentiment"),
            medication_adherence=extracted_data.get("medication_adherence"),
            side_effects=extracted_data.get("side_effects", []),
            new_symptoms=extracted_data.get("new_symptoms", []),
            patient_questions=extracted_data.get("patient_questions", []),
            appointment_requested=extracted_data.get("appointment_requested", False),
            key_quotes=extracted_data.get("key_quotes", [])
        )
        
        urgency_score, urgency_level, should_escalate, escalation_reason = triage_agent.calculate_urgency_score(
            extracted,
            transcript,
            patient.get("risk_score"),
            patient.get("conditions", [])
        )
        
        logger.info(f"📊 Urgency: score={urgency_score}, level={urgency_level}, escalate={should_escalate}")
        
        # ====================================================================
        # 6. UPDATE CALL WITH TRIAGE RESULTS
        # ====================================================================
        
        await calls_collection.update_one(
            {"_id": ObjectId(call_id)},
            {"$set": {
                "extracted_data": extracted_data,
                "summary": summary,
                "urgency_score": urgency_score,
                "urgency_level": urgency_level,
                "escalated": should_escalate,
                "escalation_reason": escalation_reason
            }}
        )
        
        # Add checkpoint for triage completion
        if workflow_id:
            await WorkflowRepository.add_checkpoint(
                workflow_id,
                "triage_complete",
                {
                    "urgency_score": urgency_score,
                    "urgency_level": urgency_level,
                    "escalated": should_escalate
                }
            )
        
        # ====================================================================
        # 7. UPDATE PATIENT PROFILE
        # ====================================================================
        
        update_fields = {
            "updated_at": datetime.utcnow(),
            "last_call_date": datetime.utcnow(),
            "risk_score": urgency_score
        }
        
        if extracted_data.get("pain_level"):
            update_fields["latest_pain_level"] = extracted_data["pain_level"]
        if extracted_data.get("sentiment"):
            update_fields["latest_sentiment"] = extracted_data["sentiment"]
        
        await patients_collection.update_one(
            {"_id": ObjectId(patient_id)},
            {"$set": update_fields}
        )
        
        # ====================================================================
        # 8. CREATE NOTIFICATIONS & SEND VIA WEBSOCKET
        # ====================================================================
        
        # Escalation notification
        if should_escalate:
            notification = {
                "doctor_id": doctor_id,
                "patient_id": patient_id,
                "call_id": call_id,
                "type": "escalation",
                "urgency_level": urgency_level,
                "title": f"⚠️ Alert: {patient_name}",
                "message": escalation_reason or f"Urgency score: {urgency_score}/100. Review required.",
                "read": False,
                "resolved": False,
                "created_at": datetime.utcnow()
            }
            await notifications_collection.insert_one(notification)
            
            # Send WebSocket notification
            await ws_manager.send_notification(
                doctor_id=doctor_id,
                notification_type="escalation",
                title=f"⚠️ Alert: {patient_name}",
                message=escalation_reason or f"Urgency score: {urgency_score}/100",
                urgency_level=urgency_level,
                data={
                    "patient_id": patient_id,
                    "call_id": call_id,
                    "urgency_score": urgency_score,
                    "pain_level": extracted_data.get("pain_level")
                }
            )
        
        # Call completed notification
        notification_message = summary if summary else "Check-in completed. Review call details."
        notification = {
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "call_id": call_id,
            "type": "call_completed",
            "urgency_level": urgency_level,
            "title": f"Check-in Complete: {patient_name}",
            "message": notification_message[:200] + "..." if len(notification_message) > 200 else notification_message,
            "read": False,
            "resolved": False,
            "created_at": datetime.utcnow()
        }
        await notifications_collection.insert_one(notification)
        
        # Send WebSocket call update
        await ws_manager.send_call_update(
            doctor_id=doctor_id,
            call_id=call_id,
            status="completed",
            patient_name=patient_name,
            details={
                "patient_id": patient_id,
                "urgency_score": urgency_score,
                "urgency_level": urgency_level,
                "pain_level": extracted_data.get("pain_level"),
                "sentiment": extracted_data.get("sentiment"),
                "summary": summary[:200] if summary else None,
                "transcript_available": True,
            },
        )
        
        # ====================================================================
        # 9. STORE EMBEDDING FOR SEMANTIC SEARCH (VOYAGE AI)
        # ====================================================================
        
        try:
            # Generate embedding content
            embedding_content = await triage_service.analyze_for_embedding(
                transcript=transcript,
                patient_context=patient_context,
                extracted_data=extracted_data
            )
            
            # Store the embedding
            await embedding_service.store_embedding(
                patient_id=patient_id,
                source_type="call_summary",
                source_id=call_id,
                content=embedding_content,
                metadata={
                    "call_date": datetime.utcnow().isoformat(),
                    "urgency_score": urgency_score,
                    "pain_level": extracted_data.get("pain_level"),
                    "sentiment": extracted_data.get("sentiment")
                }
            )
            logger.info(f"📦 Stored embedding for call {call_id}")
            
        except Exception as embed_error:
            logger.warning(f"⚠️ Failed to store embedding: {embed_error}")
        
        # ====================================================================
        # 10. UPDATE WORKFLOW VIA ORCHESTRATOR
        # ====================================================================
        
        if workflow_id:
            await orchestrator.on_call_ended(
                workflow_id=workflow_id,
                call_id=call_id,
                transcript=transcript,
                call_status=call_status,
                extracted_data=extracted_data,
                summary=summary,
                urgency_score=urgency_score,
                urgency_level=urgency_level,
                should_escalate=should_escalate
            )
        
        logger.info(f"✅ Processed call {call_id}: urgency={urgency_level}, escalated={should_escalate}")
        
    except Exception as e:
        logger.error(f"❌ Error in triage processing: {str(e)}")
        import traceback
        traceback.print_exc()
        
        # Still mark workflow as complete even if triage fails
        if workflow_id:
            await WorkflowRepository.update_status(
                workflow_id,
                status="COMPLETE",
                current_step="finished_with_errors",
                last_error=str(e),
                completed_at=datetime.utcnow()
            )
            await WorkflowRepository.add_reasoning_log(
                workflow_id,
                "triage_error",
                f"Triage processing failed: {str(e)}",
                "completed_with_errors"
            )
        
        # Send basic notification even on failure
        await ws_manager.send_call_update(
            doctor_id=doctor_id,
            call_id=call_id,
            status="completed_with_errors",
            patient_name=patient_name,
            details={
                "patient_id": patient_id,
                "error": str(e)[:100],
                "transcript_available": bool(transcript and str(transcript).strip()),
            },
        )


async def handle_call_failed(vapi_call_id: str, error_reason: str):
    """Handle a failed call by updating workflow via orchestrator"""
    calls_collection = get_calls_collection()
    
    call_record = await calls_collection.find_one({"vapi_call_id": vapi_call_id})
    if not call_record:
        logger.warning(f"No call record found for failed call {vapi_call_id}")
        return
    
    workflow_id = call_record.get("workflow_id")
    
    # Update call status
    await calls_collection.update_one(
        {"vapi_call_id": vapi_call_id},
        {"$set": {
            "status": "failed",
            "end_time": datetime.utcnow(),
            "escalation_reason": error_reason
        }}
    )
    
    # Let orchestrator handle retry logic
    if workflow_id:
        await orchestrator.on_call_failed(workflow_id, error_reason)


@router.post("/vapi")
async def vapi_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Handle Vapi webhook events:
    - status-update: Track call progress
    - end-of-call-report: Process transcript and run triage
    - function-call: Handle appointment scheduling, urgent flags
    """
    body = await request.json()
    
    event_type = body.get("message", {}).get("type")
    call_data = body.get("message", {}).get("call", {})
    
    logger.info(
        "📞 Vapi webhook: event_type=%s top_keys=%s message_keys=%s",
        event_type,
        list(body.keys()),
        list(body.get("message", {}).keys()) if isinstance(body.get("message"), dict) else [],
    )
    if event_type is None:
        logger.warning(
            "📞 Vapi webhook: unrecognized payload (no message.type). "
            "Confirm URL is POST /api/webhooks/vapi and body matches Vapi server events."
        )
    
    if event_type == "status-update":
        msg = body.get("message") or {}
        # Vapi usually sends message.status; some payloads mirror status on call.
        status = msg.get("status") or (call_data.get("status") if isinstance(call_data, dict) else None)
        vapi_call_id = call_data.get("id") if isinstance(call_data, dict) else None
        
        if status == "in-progress":
            # Call started - update via orchestrator
            calls_collection = get_calls_collection()
            call_record = await calls_collection.find_one({"vapi_call_id": vapi_call_id})
            
            if call_record:
                workflow_id = call_record.get("workflow_id")
                
                # Update call status
                await calls_collection.update_one(
                    {"vapi_call_id": vapi_call_id},
                    {"$set": {"status": "in_progress", "start_time": datetime.utcnow()}}
                )
                
                # Notify orchestrator
                if workflow_id:
                    await orchestrator.on_call_started(workflow_id, vapi_call_id)
                
                logger.info(f"📞 Call {vapi_call_id} started")
            
        elif status == "ended":
            # Mark as processing, wait for end-of-call-report for transcript
            calls_collection = get_calls_collection()
            await calls_collection.update_one(
                {"vapi_call_id": vapi_call_id},
                {"$set": {"status": "processing", "end_time": datetime.utcnow()}}
            )
            logger.info(f"📞 Call {vapi_call_id} ended - awaiting report")
        
        elif status in ["failed", "no-answer", "busy"]:
            # Call failed - handle via orchestrator
            background_tasks.add_task(handle_call_failed, vapi_call_id, f"Call status: {status}")
    
    elif event_type == "end-of-call-report":
        # Full call report with transcript - process everything
        report_data = body.get("message", {})
        background_tasks.add_task(process_call_ended, report_data)
    
    elif event_type == "function-call":
        # Handle function calls from the voice agent
        function_call = body.get("message", {}).get("functionCall", {})
        function_name = function_call.get("name")
        parameters = function_call.get("parameters", {})
        
        logger.info(f"🔧 Function: {function_name} params={parameters}")
        
        if function_name == "flag_urgent":
            # Immediately flag the call as urgent
            vapi_call_id = call_data.get("id")
            calls_collection = get_calls_collection()
            
            call_record = await calls_collection.find_one({"vapi_call_id": vapi_call_id})
            if call_record:
                await calls_collection.update_one(
                    {"vapi_call_id": vapi_call_id},
                    {"$set": {
                        "escalated": True,
                        "escalation_reason": f"Urgent during call: {parameters.get('symptom', 'unknown')}"
                    }}
                )
                
                # Update workflow with urgent flag
                workflow_id = call_record.get("workflow_id")
                if workflow_id:
                    await WorkflowRepository.add_reasoning_log(
                        workflow_id,
                        "urgent_flag",
                        f"Patient reported urgent symptom: {parameters.get('symptom', 'unknown')}",
                        "escalating"
                    )
                
                # Send immediate WebSocket alert
                doctor_id = call_record.get("doctor_id")
                patient_id = call_record.get("patient_id")
                
                patient = await get_patients_collection().find_one({"_id": ObjectId(patient_id)})
                patient_name = f"{patient.get('first_name', '')} {patient.get('last_name', '')}" if patient else "Patient"
                
                await ws_manager.send_notification(
                    doctor_id=doctor_id,
                    notification_type="urgent_during_call",
                    title=f"🚨 URGENT: {patient_name}",
                    message=f"Patient reported: {parameters.get('symptom', 'emergency symptoms')}",
                    urgency_level="critical",
                    data={
                        "patient_id": patient_id,
                        "call_id": str(call_record["_id"]),
                        "symptom": parameters.get("symptom")
                    }
                )
        
        elif function_name == "schedule_appointment":
            # Legacy Vapi tool: we do not implement scheduling on this product path.
            logger.warning(
                "schedule_appointment tool invoked but scheduling is disabled; "
                "ignoring parameters=%s call_id=%s",
                parameters,
                call_data.get("id"),
            )
    
    elif event_type == "transcript":
        # Real-time transcript - could be used for live updates
        pass
    
    return {"status": "ok"}
