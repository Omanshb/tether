"""
Workflow and Schedule Pydantic models for prolonged coordination
"""
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Any
from datetime import datetime


class Checkpoint(BaseModel):
    """Checkpoint for workflow recovery"""
    step: str
    completed_at: datetime
    data: Optional[Any] = None


class ReasoningLog(BaseModel):
    """Reasoning trace for debugging and audit"""
    step: str
    reasoning: str
    decision: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class WorkflowBase(BaseModel):
    patient_id: str
    doctor_id: str


class Workflow(WorkflowBase):
    """
    Workflow state machine for prolonged coordination.
    
    States:
    - SCHEDULED: Waiting for scheduled time
    - CALLING: Initiating Vapi call
    - IN_PROGRESS: Call is active
    - TRANSCRIBING: Processing transcript
    - ANALYZING: Triage agent running
    - COMPLETE: Successfully finished
    - ESCALATED: Completed with escalation
    - FAILED_CALL: Call failed
    - RETRY_SCHEDULED: Waiting for retry
    """
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str = Field(alias="_id")
    
    # State machine
    status: str  # See states above
    current_step: str
    
    # Scheduling
    scheduled_for: datetime
    attempt_number: int = 1
    max_attempts: int = 3
    reason: Optional[str] = None
    # "calendar" = patient-scheduled check-in; "on_demand" = Call Now from dashboard
    planning_type: str = "on_demand"
    
    # Execution context
    vapi_call_id: Optional[str] = None
    call_id: Optional[str] = None
    
    # Checkpointing (for recovery)
    checkpoints: List[Checkpoint] = []
    
    # Error handling
    last_error: Optional[str] = None
    failed_at: Optional[datetime] = None
    next_retry_at: Optional[datetime] = None
    
    # Reasoning traces (for debugging/audit)
    reasoning_log: List[ReasoningLog] = []
    
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class ScheduleCreate(BaseModel):
    """Request to create a scheduled call"""
    patient_id: str
    scheduled_for: datetime
    reason: Optional[str] = None


class Schedule(BaseModel):
    """Scheduled call (essentially a workflow in SCHEDULED state)"""
    id: str = Field(alias="_id")
    patient_id: str
    patient_name: str  # Denormalized for display
    scheduled_for: datetime
    reason: Optional[str] = None
    status: str
    
    class Config:
        populate_by_name = True

