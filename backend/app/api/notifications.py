"""
Notification endpoints for the dashboard.
"""
from datetime import datetime
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query

from app.core.doctor_scope import DoctorIdDep
from app.db.mongodb import get_notifications_collection

router = APIRouter()


@router.get("/")
async def list_notifications(
    doctor_id: DoctorIdDep,
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, le=100),
):
    """Notifications for a doctor."""
    collection = get_notifications_collection()
    query = {"doctor_id": doctor_id}
    if unread_only:
        query["read"] = False

    cursor = collection.find(query).sort("created_at", -1).limit(limit)
    notifications = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        notifications.append(doc)
    return notifications


@router.post("/mark-all-read")
async def mark_all_read(doctor_id: DoctorIdDep):
    """Mark all notifications read."""
    collection = get_notifications_collection()
    result = await collection.update_many(
        {"doctor_id": doctor_id, "read": False},
        {"$set": {"read": True}},
    )
    return {"marked_read": result.modified_count}


@router.patch("/{notification_id}")
async def update_notification(
    notification_id: str,
    read: Optional[bool] = None,
    resolved: Optional[bool] = None,
):
    """Mark read or resolved."""
    collection = get_notifications_collection()
    update_fields = {}
    if read is not None:
        update_fields["read"] = read
    if resolved is not None:
        update_fields["resolved"] = resolved
        if resolved:
            update_fields["resolved_at"] = datetime.utcnow()

    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields to update")

    try:
        result = await collection.find_one_and_update(
            {"_id": ObjectId(notification_id)},
            {"$set": update_fields},
            return_document=True,
        )
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid notification ID")

    if not result:
        raise HTTPException(status_code=404, detail="Notification not found")

    result["_id"] = str(result["_id"])
    return result
