"""
Patient CRUD used by the dashboard.
"""
import re
from datetime import datetime
from typing import Any, Dict, Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query

from app.core.doctor_scope import DoctorIdDep
from app.models.patient import PatientCreate, PatientNoteCreate
from app.db.mongodb import get_patients_collection
from app.services.embedding_service import embedding_service

router = APIRouter()


@router.get("/")
async def list_patients(
    doctor_id: DoctorIdDep,
    search: Optional[str] = Query(None),
):
    """All patients for a doctor, optional case-insensitive search."""
    collection = get_patients_collection()
    query: Dict[str, Any] = {"doctor_id": doctor_id}

    if search and search.strip():
        raw = re.escape(search.strip())
        pat = {"$regex": raw, "$options": "i"}
        query["$or"] = [
            {"first_name": pat},
            {"last_name": pat},
            {"phone": pat},
            {"conditions": {"$elemMatch": {"$regex": raw, "$options": "i"}}},
        ]

    cursor = collection.find(query).sort("last_name", 1)
    patients = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        patients.append(doc)
    return patients


@router.get("/{patient_id}")
async def get_patient(patient_id: str):
    """Single patient."""
    collection = get_patients_collection()
    try:
        doc = await collection.find_one({"_id": ObjectId(patient_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid patient ID")

    if not doc:
        raise HTTPException(status_code=404, detail="Patient not found")

    doc["_id"] = str(doc["_id"])
    return doc


@router.post("/")
async def create_patient(patient: PatientCreate, doctor_id: DoctorIdDep):
    """Create a patient."""
    collection = get_patients_collection()
    doc = patient.model_dump()
    doc["doctor_id"] = doctor_id
    doc["created_at"] = datetime.utcnow()
    doc["updated_at"] = datetime.utcnow()
    doc["notes"] = []
    doc["latest_pain_level"] = None
    doc["latest_sentiment"] = None
    doc["risk_score"] = None
    doc["last_call_date"] = None
    doc["next_scheduled_call"] = None

    result = await collection.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    return doc


@router.delete("/{patient_id}")
async def delete_patient(patient_id: str):
    """Delete a patient."""
    collection = get_patients_collection()
    try:
        result = await collection.delete_one({"_id": ObjectId(patient_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid patient ID")

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Patient not found")

    return {"status": "deleted", "patient_id": patient_id}


@router.post("/{patient_id}/notes")
async def add_patient_note(
    patient_id: str,
    body: PatientNoteCreate,
    doctor_id: DoctorIdDep,
):
    """Add a doctor note (JSON body: {\"content\": \"...\"})."""
    collection = get_patients_collection()
    content = (body.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="Note content is required")

    try:
        oid = ObjectId(patient_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid patient ID")

    patient = await collection.find_one({"_id": oid})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    if patient.get("doctor_id") != doctor_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    note = {
        "content": content,
        "created_at": datetime.utcnow(),
        "call_id": None,
    }

    result = await collection.find_one_and_update(
        {"_id": oid},
        {"$push": {"notes": note}, "$set": {"updated_at": datetime.utcnow()}},
        return_document=True,
    )

    if not result:
        raise HTTPException(status_code=404, detail="Patient not found")

    try:
        await embedding_service.store_embedding(
            patient_id=patient_id,
            source_type="note",
            source_id=str(datetime.utcnow().timestamp()),
            content=f"Doctor's note: {content}",
            metadata={"note_date": datetime.utcnow().isoformat()},
        )
    except Exception as e:
        print(f"⚠️ Failed to embed note: {e}")

    return {"status": "note_added", "note": note}
