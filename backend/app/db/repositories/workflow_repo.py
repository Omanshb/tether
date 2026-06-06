"""
Workflow repository for MongoDB operations
"""
from typing import List, Optional
from bson import ObjectId
from datetime import datetime

from app.core.doctor_scope import get_doctor_max_retry_attempts
from app.db.mongodb import get_workflows_collection
from app.models.workflow import Workflow


class WorkflowRepository:
    """Data access layer for workflows"""
    
    @staticmethod
    async def create(
        patient_id: str,
        doctor_id: str,
        scheduled_for: datetime,
        max_attempts: Optional[int] = None,
        reason: Optional[str] = None,
        planning_type: str = "calendar",
    ) -> str:
        """Create a new workflow (scheduled check-in or on-demand via calls.initiate)."""
        collection = get_workflows_collection()
        ma = max_attempts if max_attempts is not None else await get_doctor_max_retry_attempts(
            doctor_id
        )

        doc = {
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "status": "SCHEDULED",
            "current_step": "waiting",
            "scheduled_for": scheduled_for,
            "attempt_number": 1,
            "max_attempts": ma,
            "checkpoints": [],
            "reasoning_log": [],
            "reason": reason or "Routine check-in",
            "planning_type": planning_type,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
        
        result = await collection.insert_one(doc)
        return str(result.inserted_id)
    
    @staticmethod
    async def get_by_id(workflow_id: str) -> Optional[Workflow]:
        """Get workflow by ID"""
        collection = get_workflows_collection()
        
        doc = await collection.find_one({"_id": ObjectId(workflow_id)})
        if doc:
            doc["_id"] = str(doc["_id"])
            return Workflow(**doc)
        return None
    
    @staticmethod
    async def get_due_workflows() -> List[Workflow]:
        """Get workflows that are due for execution"""
        collection = get_workflows_collection()
        
        cursor = collection.find({
            "status": "SCHEDULED",
            "scheduled_for": {"$lte": datetime.utcnow()}
        })
        
        workflows = []
        async for doc in cursor:
            doc["_id"] = str(doc["_id"])
            workflows.append(Workflow(**doc))
        
        return workflows
    
    @staticmethod
    async def get_incomplete_workflows() -> List[Workflow]:
        """Get incomplete workflows for recovery"""
        collection = get_workflows_collection()
        
        cursor = collection.find({
            "status": {"$in": ["CALLING", "IN_PROGRESS", "TRANSCRIBING", "ANALYZING"]}
        })
        
        workflows = []
        async for doc in cursor:
            doc["_id"] = str(doc["_id"])
            workflows.append(Workflow(**doc))
        
        return workflows
    
    @staticmethod
    async def update_status(
        workflow_id: str,
        status: str,
        current_step: str,
        **kwargs
    ):
        """Update workflow status"""
        collection = get_workflows_collection()
        
        update_fields = {
            "status": status,
            "current_step": current_step,
            "updated_at": datetime.utcnow()
        }
        update_fields.update(kwargs)
        
        await collection.update_one(
            {"_id": ObjectId(workflow_id)},
            {"$set": update_fields}
        )
    
    @staticmethod
    async def add_checkpoint(
        workflow_id: str,
        step: str,
        data: Optional[dict] = None
    ):
        """Add a checkpoint for recovery"""
        collection = get_workflows_collection()
        
        checkpoint = {
            "step": step,
            "completed_at": datetime.utcnow(),
            "data": data
        }
        
        await collection.update_one(
            {"_id": ObjectId(workflow_id)},
            {
                "$push": {"checkpoints": checkpoint},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
    
    @staticmethod
    async def add_reasoning_log(
        workflow_id: str,
        step: str,
        reasoning: str,
        decision: str
    ):
        """Add a reasoning trace"""
        collection = get_workflows_collection()
        
        log_entry = {
            "step": step,
            "reasoning": reasoning,
            "decision": decision,
            "timestamp": datetime.utcnow()
        }
        
        await collection.update_one(
            {"_id": ObjectId(workflow_id)},
            {
                "$push": {"reasoning_log": log_entry},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
    
    @staticmethod
    async def schedule_retry(
        workflow_id: str,
        next_retry_at: datetime,
        error: str
    ):
        """Schedule a retry after failure"""
        collection = get_workflows_collection()
        
        await collection.update_one(
            {"_id": ObjectId(workflow_id)},
            {
                "$set": {
                    "status": "RETRY_SCHEDULED",
                    "next_retry_at": next_retry_at,
                    "last_error": error,
                    "failed_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                },
                "$inc": {"attempt_number": 1}
            }
        )
    
    @staticmethod
    async def get_by_vapi_call_id(vapi_call_id: str) -> Optional[Workflow]:
        """Get workflow by Vapi call ID"""
        collection = get_workflows_collection()
        
        doc = await collection.find_one({"vapi_call_id": vapi_call_id})
        if doc:
            doc["_id"] = str(doc["_id"])
            return Workflow(**doc)
        return None
    
    @staticmethod
    async def get_by_patient(patient_id: str, limit: int = 10) -> list:
        """Get recent workflows for a patient"""
        collection = get_workflows_collection()
        
        cursor = collection.find(
            {"patient_id": patient_id}
        ).sort("created_at", -1).limit(limit)
        
        workflows = []
        async for doc in cursor:
            doc["_id"] = str(doc["_id"])
            workflows.append(Workflow(**doc))
        
        return workflows
    
    @staticmethod
    async def cancel_pending_workflows(patient_id: str) -> int:
        """Cancel all pending workflows for a patient"""
        collection = get_workflows_collection()
        
        result = await collection.update_many(
            {
                "patient_id": patient_id,
                "status": {"$in": ["SCHEDULED", "RETRY_SCHEDULED"]}
            },
            {
                "$set": {
                    "status": "CANCELLED",
                    "updated_at": datetime.utcnow()
                }
            }
        )
        
        return result.modified_count

