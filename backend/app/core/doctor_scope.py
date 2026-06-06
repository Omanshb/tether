"""
Resolve the active doctor for this deployment (no hardcoded demo ID in callers).

Priority:
1. DEFAULT_DOCTOR_ID from settings (.env)
2. Earliest `doctors` document
3. `doctor_id` on any patient
4. Legacy fallback ObjectId (empty DB / tests)
"""
from typing import Annotated, Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, Query

from app.config import settings
from app.db.mongodb import get_doctors_collection, get_patients_collection

# Last resort when Mongo has no doctors or patients (tests / fresh install)
FALLBACK_DOCTOR_OBJECT_ID = "6962e7572864002b64c746df"


async def resolve_default_doctor_id() -> str:
    env_id = (getattr(settings, "DEFAULT_DOCTOR_ID", None) or "").strip()
    if env_id:
        return env_id

    doctors = get_doctors_collection()
    doc = await doctors.find_one({}, sort=[("created_at", 1)])
    if doc:
        return str(doc["_id"])

    patients = get_patients_collection()
    p = await patients.find_one({})
    if p and p.get("doctor_id"):
        return str(p["doctor_id"])

    return FALLBACK_DOCTOR_OBJECT_ID


async def get_doctor_voice_name(doctor_id: str) -> str:
    """
    Name passed into Vapi / voice prompts (templates add 'Dr.' prefix themselves).
    """
    coll = get_doctors_collection()
    doc = None
    try:
        doc = await coll.find_one({"_id": ObjectId(doctor_id)})
    except (InvalidId, TypeError, ValueError):
        pass
    if not doc:
        doc = await coll.find_one({})
    if not doc:
        return "your doctor"

    fn = (doc.get("first_name") or "").strip()
    ln = (doc.get("last_name") or "").strip()
    if fn or ln:
        return f"{fn} {ln}".strip()

    name = str(doc.get("name") or "").strip()
    lower = name.lower()
    if lower.startswith("dr."):
        name = name[3:].strip()
    return name or "your doctor"


async def get_doctor_id(
    doctor_id: Optional[str] = Query(
        None,
        description="Optional; when omitted, uses DEFAULT_DOCTOR_ID or the first doctor/patient in MongoDB.",
    ),
) -> str:
    if doctor_id and str(doctor_id).strip():
        return str(doctor_id).strip()
    return await resolve_default_doctor_id()


DoctorIdDep = Annotated[str, Depends(get_doctor_id)]


async def get_doctor_max_retry_attempts(doctor_id: str) -> int:
    """Max outbound call retries from doctor settings (clamped 1–10)."""
    default = 3
    try:
        coll = get_doctors_collection()
        doc = await coll.find_one({"_id": ObjectId(doctor_id)})
        if not doc:
            doc = await coll.find_one({})
        if doc and isinstance(doc.get("settings"), dict):
            raw = doc["settings"].get("max_retry_attempts")
            if raw is not None:
                return max(1, min(10, int(raw)))
    except (InvalidId, TypeError, ValueError):
        pass
    return default
