"""
Call management endpoints with semantic context retrieval
"""
from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from typing import List, Optional
from bson import ObjectId
from datetime import datetime

from app.config import settings
from app.core.doctor_scope import (
    DoctorIdDep,
    get_doctor_max_retry_attempts,
    get_doctor_voice_name,
)
from app.models.call import CallInitiate
from app.services.vapi_service import vapi_service
from app.services.embedding_service import embedding_service
from app.agents.voice_agent import VoiceAgentPromptBuilder
from app.db.mongodb import get_calls_collection, get_patients_collection, get_workflows_collection
from app.api.webhooks import schedule_reconcile_from_vapi_poll

router = APIRouter()


@router.get("/status/{vapi_call_id}")
async def get_call_status(
    vapi_call_id: str,
    background_tasks: BackgroundTasks,
):
    """
    Live status from Vapi. When the call has ended in Vapi but our DB never received
    webhooks (missing PUBLIC_BASE_URL), schedules a one-time reconcile from GET /call.
    """
    collection = get_calls_collection()
    try:
        vapi_data = await vapi_service.get_call(vapi_call_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    mongo = await collection.find_one({"vapi_call_id": vapi_call_id})
    if (
        mongo
        and mongo.get("summary") is None
        and vapi_data.get("status") == "ended"
        and mongo.get("status") in ("in_progress", "processing", "initiating")
    ):
        schedule_reconcile_from_vapi_poll(vapi_call_id, background_tasks)

    return {
        "vapi_call_id": vapi_call_id,
        "status": vapi_data.get("status"),
        "duration": vapi_data.get("duration"),
        "ended_reason": vapi_data.get("endedReason"),
        "mongo_status": mongo.get("status") if mongo else None,
        "webhooks_configured": bool((settings.PUBLIC_BASE_URL or "").strip()),
    }


@router.get("/")
async def list_calls(
    doctor_id: DoctorIdDep,
    patient_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, le=100)
):
    """Get call history"""
    collection = get_calls_collection()
    
    query = {"doctor_id": doctor_id}
    if patient_id:
        query["patient_id"] = patient_id
    
    cursor = collection.find(query).sort("created_at", -1).limit(limit)
    
    calls = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        calls.append(doc)
    
    return calls


@router.get("/{call_id}")
async def get_call(call_id: str):
    """Get a specific call with transcript and analysis"""
    collection = get_calls_collection()
    
    try:
        doc = await collection.find_one({"_id": ObjectId(call_id)})
    except:
        raise HTTPException(status_code=400, detail="Invalid call ID")
    
    if not doc:
        raise HTTPException(status_code=404, detail="Call not found")
    
    doc["_id"] = str(doc["_id"])
    return doc


@router.post("/initiate")
async def initiate_call(call_request: CallInitiate):
    """
    Trigger an immediate call to a patient.
    This creates a workflow and initiates the Vapi call.
    
    IMPORTANT: The voice agent ONLY collects information.
    It NEVER provides medical advice to patients.
    """
    patients_collection = get_patients_collection()
    calls_collection = get_calls_collection()
    workflows_collection = get_workflows_collection()
    
    # 1. Get patient details
    try:
        patient = await patients_collection.find_one({"_id": ObjectId(call_request.patient_id)})
    except:
        raise HTTPException(status_code=400, detail="Invalid patient ID")
    
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    max_attempts = await get_doctor_max_retry_attempts(patient["doctor_id"])

    # 2. Create workflow record
    workflow_doc = {
        "patient_id": call_request.patient_id,
        "doctor_id": patient["doctor_id"],
        "status": "CALLING",
        "current_step": "initiating_call",
        "scheduled_for": datetime.utcnow(),
        "attempt_number": 1,
        "max_attempts": max_attempts,
        "checkpoints": [],
        "reasoning_log": [],
        "reason": (call_request.reason or "").strip() or "On-demand check-in",
        "planning_type": "on_demand",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    workflow_result = await workflows_collection.insert_one(workflow_doc)
    workflow_id = str(workflow_result.inserted_id)
    
    # 3. Create call record
    call_doc = {
        "patient_id": call_request.patient_id,
        "doctor_id": patient["doctor_id"],
        "workflow_id": workflow_id,
        "status": "initiating",
        "direction": "outbound",
        "escalated": False,
        "created_at": datetime.utcnow()
    }
    
    call_result = await calls_collection.insert_one(call_doc)
    call_id = str(call_result.inserted_id)
    
    # 4. Build context for the call
    patient_name = f"{patient.get('first_name', '')} {patient.get('last_name', '')}".strip()
    
    # Build context string
    conditions = patient.get("conditions", [])
    recent_procedures = patient.get("recent_procedures", [])
    
    context_parts = []
    if recent_procedures:
        latest_procedure = recent_procedures[-1]
        context_parts.append(f"recently had {latest_procedure.get('name', 'a procedure')}")
    if conditions:
        context_parts.append(f"has {', '.join(conditions[:2])}")
    
    context = " and ".join(context_parts) if context_parts else "is a patient"
    
    if call_request.reason:
        context = call_request.reason
    
    med_block = VoiceAgentPromptBuilder.format_medication_profile_block(
        patient.get("medications") or []
    )
    
    # Get relevant history using semantic search (Voyage AI embeddings)
    relevant_history = ""
    try:
        # Use the call reason as query if provided, otherwise use conditions
        search_query = call_request.reason if call_request.reason else " ".join(conditions[:2])
        relevant_history = await embedding_service.get_patient_context(
            patient_id=call_request.patient_id,
            query=search_query if search_query else None,
            limit=3
        )
    except Exception as e:
        print(f"⚠️ Could not retrieve semantic context: {e}")
        # Fallback to notes
        notes = patient.get("notes", [])
        if notes:
            recent_notes = notes[-3:]
            relevant_history = "\n".join([f"- {n.get('content', '')}" for n in recent_notes])
    
    # 5. Initiate Vapi call
    try:
        doctor_name = await get_doctor_voice_name(patient["doctor_id"])
        vapi_response = await vapi_service.create_call(
            phone_number=patient.get("phone", ""),
            patient_name=patient_name,
            doctor_name=doctor_name,
            context=context,
            medication_profile_block=med_block,
            relevant_history=relevant_history,
            language=patient.get("language", "en"),
        )
        
        vapi_call_id = vapi_response.get("id")
        
        # Update call record with Vapi call ID
        await calls_collection.update_one(
            {"_id": ObjectId(call_id)},
            {"$set": {
                "vapi_call_id": vapi_call_id,
                "status": "in_progress",
                "start_time": datetime.utcnow()
            }}
        )
        
        # Update workflow
        await workflows_collection.update_one(
            {"_id": ObjectId(workflow_id)},
            {"$set": {
                "status": "IN_PROGRESS",
                "current_step": "call_active",
                "vapi_call_id": vapi_call_id,
                "call_id": call_id,
                "updated_at": datetime.utcnow()
            }}
        )
        
        return {
            "status": "call_initiated",
            "call_id": call_id,
            "workflow_id": workflow_id,
            "vapi_call_id": vapi_call_id,
            "patient_name": patient_name,
            "webhooks_configured": bool((settings.PUBLIC_BASE_URL or "").strip()),
        }
        
    except Exception as e:
        # Update records to show failure
        await calls_collection.update_one(
            {"_id": ObjectId(call_id)},
            {"$set": {"status": "failed", "error": str(e)}}
        )
        await workflows_collection.update_one(
            {"_id": ObjectId(workflow_id)},
            {"$set": {
                "status": "FAILED_CALL",
                "last_error": str(e),
                "failed_at": datetime.utcnow()
            }}
        )
        
        raise HTTPException(
            status_code=500,
            detail=f"Failed to initiate call: {str(e)}"
        )
