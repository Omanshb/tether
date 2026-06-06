"""Doctor profile and preferences (MongoDB `doctors` collection)."""
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.doctor_scope import DoctorIdDep
from app.db.mongodb import get_doctors_collection

router = APIRouter()

# Shown when no `doctors` row exists yet (before first PATCH or seed).
DEFAULT_PLACEHOLDER_DOCTOR: Dict[str, str] = {
    "first_name": "Omansh",
    "last_name": "Bainsla",
    "email": "omansh.bainsla@tether.health",
    "specialty": "Internal Medicine",
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_check_in_frequency": "weekly",
    "default_call_time": "morning",
    "max_retry_attempts": 3,
    "weekly_call_target": 35,
    "notification_critical": True,
    "notification_call_completion": True,
    "notification_daily_summary": False,
}


class DoctorProfileUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    specialty: Optional[str] = None
    default_check_in_frequency: Optional[str] = None
    default_call_time: Optional[str] = None
    max_retry_attempts: Optional[int] = Field(default=None, ge=1, le=10)
    weekly_call_target: Optional[int] = Field(default=None, ge=1, le=500)
    notification_critical: Optional[bool] = None
    notification_call_completion: Optional[bool] = None
    notification_daily_summary: Optional[bool] = None


def _split_legacy_name(name: str) -> Tuple[str, str]:
    if not name or not str(name).strip():
        return "", ""
    n = str(name).strip()
    lower = n.lower()
    if lower.startswith("dr."):
        n = n[3:].strip()
    parts = n.split()
    if len(parts) == 0:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _merged_settings(doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    s = dict(DEFAULT_SETTINGS)
    if doc and isinstance(doc.get("settings"), dict):
        s.update(doc["settings"])
    return s


def _identity_from_doc(doc: Dict[str, Any]) -> Dict[str, str]:
    fn = doc.get("first_name")
    ln = doc.get("last_name")
    if (fn is None or fn == "") and (ln is None or ln == ""):
        fn, ln = _split_legacy_name(doc.get("name", ""))
    return {
        "_id": str(doc["_id"]),
        "first_name": fn or "",
        "last_name": ln or "",
        "email": doc.get("email") or "",
        "specialty": doc.get("specialty") or "",
    }


def _full_profile(doc: Optional[Dict[str, Any]], fallback_id: str) -> Dict[str, Any]:
    s = _merged_settings(doc)
    if not doc:
        return {
            "_id": fallback_id,
            **DEFAULT_PLACEHOLDER_DOCTOR,
            **s,
        }
    return {**_identity_from_doc(doc), **s}


async def _resolve_doctor_doc(collection, doctor_id: str) -> Optional[Dict[str, Any]]:
    try:
        doc = await collection.find_one({"_id": ObjectId(doctor_id)})
        if doc:
            return doc
    except (InvalidId, TypeError):
        pass
    return await collection.find_one({})


@router.get("/profile")
async def get_profile(doctor_id: DoctorIdDep):
    """Profile + dashboard preferences for Settings."""
    collection = get_doctors_collection()
    doc = await _resolve_doctor_doc(collection, doctor_id)
    rid = str(doc["_id"]) if doc else doctor_id
    return _full_profile(doc, rid)


@router.patch("/profile")
async def update_profile(body: DoctorProfileUpdate, doctor_id: DoctorIdDep):
    """Persist identity and nested `settings` on the doctor document."""
    collection = get_doctors_collection()
    patch = body.model_dump(exclude_unset=True)
    if not patch:
        raise HTTPException(status_code=400, detail="No fields to update")

    settings_keys = {
        "default_check_in_frequency",
        "default_call_time",
        "max_retry_attempts",
        "weekly_call_target",
        "notification_critical",
        "notification_call_completion",
        "notification_daily_summary",
    }
    identity_patch = {k: v for k, v in patch.items() if k not in settings_keys}
    settings_patch = {k: v for k, v in patch.items() if k in settings_keys}

    doc = await _resolve_doctor_doc(collection, doctor_id)
    now = datetime.utcnow()

    if doc:
        merged = {**doc, **identity_patch}
        fn = merged.get("first_name") or _split_legacy_name(merged.get("name", ""))[0]
        ln = merged.get("last_name") or _split_legacy_name(merged.get("name", ""))[1]
        display = f"{fn} {ln}".strip()
        set_fields: Dict[str, Any] = {
            **identity_patch,
            "first_name": fn,
            "last_name": ln,
            "name": display or merged.get("name", "Doctor"),
            "updated_at": now,
        }
        for k, v in settings_patch.items():
            set_fields[f"settings.{k}"] = v

        await collection.update_one({"_id": doc["_id"]}, {"$set": set_fields})
        updated = await collection.find_one({"_id": doc["_id"]})
    else:
        try:
            oid = ObjectId(doctor_id)
        except (InvalidId, TypeError):
            raise HTTPException(status_code=400, detail="Invalid doctor ID")
        fn = identity_patch.get("first_name") or DEFAULT_PLACEHOLDER_DOCTOR["first_name"]
        ln = identity_patch.get("last_name") or DEFAULT_PLACEHOLDER_DOCTOR["last_name"]
        settings_obj = _merged_settings(None)
        settings_obj.update(settings_patch)
        new_doc = {
            "_id": oid,
            "email": identity_patch.get("email") or DEFAULT_PLACEHOLDER_DOCTOR["email"],
            "specialty": identity_patch.get("specialty")
            or DEFAULT_PLACEHOLDER_DOCTOR["specialty"],
            "first_name": fn,
            "last_name": ln,
            "name": f"{fn} {ln}".strip() or "Omansh Bainsla",
            "settings": settings_obj,
            "created_at": now,
            "updated_at": now,
        }
        await collection.insert_one(new_doc)
        updated = await collection.find_one({"_id": oid})

    return _full_profile(updated, str(updated["_id"]))
