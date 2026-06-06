"""
Schedule endpoints: list, create, today, week stats (dashboard).
"""
import uuid
from datetime import datetime
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.core.doctor_scope import DoctorIdDep
from app.db.mongodb import get_workflows_collection, get_patients_collection, get_calls_collection
from app.db.repositories.workflow_repo import WorkflowRepository
from app.models.workflow import ScheduleCreate
from app.time_utils import et_calendar_day_bounds_utc, et_week_sunday_bounds_utc, naive_utc_now

router = APIRouter()


def _serialize_workflow(workflow: dict, patient_name: str) -> dict:
    return {
        "_id": str(workflow["_id"]),
        "workflow_id": str(workflow["_id"]),
        "patient_id": workflow["patient_id"],
        "patient_name": patient_name,
        "scheduled_for": workflow.get("scheduled_for"),
        "status": workflow.get("status"),
        "reason": workflow.get("reason", "Routine check-in"),
        "planning_type": workflow.get("planning_type", "on_demand"),
        "attempt_number": workflow.get("attempt_number", 1),
        "created_at": workflow.get("created_at"),
    }


@router.get("/week-stats")
async def week_stats(doctor_id: DoctorIdDep):
    """
    Dashboard weekly progress: calendar slots booked this week vs completed check-ins
    (any source — scheduled or Call Now).
    """
    week_start, week_end = et_week_sunday_bounds_utc()
    wf_coll = get_workflows_collection()
    calls_coll = get_calls_collection()

    calendar_booked = await wf_coll.count_documents(
        {
            "doctor_id": doctor_id,
            "planning_type": "calendar",
            "scheduled_for": {"$gte": week_start, "$lt": week_end},
            "status": {"$nin": ["CANCELLED", "FAILED_CALL"]},
        }
    )
    completed_calls = await calls_coll.count_documents(
        {
            "doctor_id": doctor_id,
            "status": "completed",
            "created_at": {"$gte": week_start, "$lt": week_end},
        }
    )

    return {
        "week_starts_at": week_start.isoformat() + "Z",
        "week_ends_at": week_end.isoformat() + "Z",
        "calendar_booked": calendar_booked,
        "completed_calls": completed_calls,
    }


@router.post("/")
async def create_schedule(body: ScheduleCreate, doctor_id: DoctorIdDep):
    """
    Book a future check-in from the patient profile.

    When MOCK_SCHEDULE_CREATE is True (default), returns success without writing
    a workflow — UI-only / demo behavior. Set MOCK_SCHEDULE_CREATE=false to persist.
    """
    patients_collection = get_patients_collection()
    try:
        oid = ObjectId(body.patient_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid patient_id")

    patient = await patients_collection.find_one({"_id": oid})
    if not patient or patient.get("doctor_id") != doctor_id:
        raise HTTPException(status_code=404, detail="Patient not found")

    when = body.scheduled_for
    if when.tzinfo is not None:
        when = datetime.utcfromtimestamp(when.timestamp())
    if when <= naive_utc_now():
        raise HTTPException(status_code=400, detail="scheduled_for must be in the future")

    if settings.MOCK_SCHEDULE_CREATE:
        return {
            "workflow_id": f"mock-{uuid.uuid4().hex}",
            "patient_id": body.patient_id,
            "scheduled_for": when.isoformat() + "Z",
            "status": "SCHEDULED",
            "mock": True,
        }

    workflow_id = await WorkflowRepository.create(
        patient_id=body.patient_id,
        doctor_id=doctor_id,
        scheduled_for=when,
        reason=(body.reason or "").strip() or "Scheduled check-in",
        planning_type="calendar",
    )

    return {
        "workflow_id": workflow_id,
        "patient_id": body.patient_id,
        "scheduled_for": when.isoformat() + "Z",
        "status": "SCHEDULED",
        "mock": False,
    }


@router.get("/")
async def list_schedules(
    doctor_id: DoctorIdDep,
    status: Optional[str] = Query(default=None),
    patient_id: Optional[str] = Query(default=None),
):
    """List scheduled workflows for a doctor, optionally filtered by patient."""
    workflows_collection = get_workflows_collection()
    patients_collection = get_patients_collection()

    query: dict = {"doctor_id": doctor_id}
    if status:
        query["status"] = status
    if patient_id:
        query["patient_id"] = patient_id

    cursor = workflows_collection.find(query).sort("scheduled_for", 1)

    schedules = []
    async for workflow in cursor:
        patient = await patients_collection.find_one(
            {"_id": ObjectId(workflow["patient_id"])}
        )
        patient_name = (
            f"{patient.get('first_name', '')} {patient.get('last_name', '')}"
            if patient
            else "Unknown"
        )
        schedules.append(_serialize_workflow(workflow, patient_name))

    return schedules


@router.get("/today")
async def get_todays_schedule(doctor_id: DoctorIdDep):
    """Today's scheduled / active workflows (calendar day in APP_TIMEZONE, e.g. US Eastern)."""
    workflows_collection = get_workflows_collection()
    patients_collection = get_patients_collection()

    today_start, today_next = et_calendar_day_bounds_utc()

    cursor = workflows_collection.find(
        {
            "doctor_id": doctor_id,
            "scheduled_for": {"$gte": today_start, "$lt": today_next},
        }
    ).sort("scheduled_for", 1)

    schedules = []
    async for workflow in cursor:
        patient = await patients_collection.find_one(
            {"_id": ObjectId(workflow["patient_id"])}
        )
        patient_name = (
            f"{patient.get('first_name', '')} {patient.get('last_name', '')}"
            if patient
            else "Unknown"
        )
        schedules.append(_serialize_workflow(workflow, patient_name))

    return schedules
