"""Call repository — paths used by the workflow orchestrator."""
from datetime import datetime
from typing import Optional

from bson import ObjectId

from app.db.mongodb import get_calls_collection
from app.models.call import Call


class CallRepository:
    @staticmethod
    async def create(patient_id: str, doctor_id: str, workflow_id: str) -> str:
        collection = get_calls_collection()
        doc = {
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "workflow_id": workflow_id,
            "status": "scheduled",
            "direction": "outbound",
            "escalated": False,
            "created_at": datetime.utcnow(),
        }
        result = await collection.insert_one(doc)
        return str(result.inserted_id)

    @staticmethod
    async def get_by_id(call_id: str) -> Optional[Call]:
        collection = get_calls_collection()
        doc = await collection.find_one({"_id": ObjectId(call_id)})
        if doc:
            doc["_id"] = str(doc["_id"])
            return Call(**doc)
        return None
