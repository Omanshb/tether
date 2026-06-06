"""Patient repository — paths used by the workflow orchestrator."""
from typing import Optional

from bson import ObjectId

from app.db.mongodb import get_patients_collection
from app.models.patient import Patient


class PatientRepository:
    @staticmethod
    async def get_by_id(patient_id: str) -> Optional[Patient]:
        collection = get_patients_collection()
        doc = await collection.find_one({"_id": ObjectId(patient_id)})
        if doc:
            doc["_id"] = str(doc["_id"])
            return Patient(**doc)
        return None
