"""
Call Pydantic models
"""
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class TranscriptSegment(BaseModel):
    speaker: str  # "assistant" or "patient"
    text: str
    timestamp: float  # seconds from start


class ExtractedCallData(BaseModel):
    """Data extracted by triage agent - NO MEDICAL ADVICE, just information collection"""
    pain_level: Optional[int] = None
    sentiment: Optional[str] = None
    medication_adherence: Optional[str] = None
    side_effects: List[str] = []
    new_symptoms: List[str] = []
    patient_questions: List[str] = []  # Questions to relay to doctor
    appointment_requested: bool = False
    key_quotes: List[str] = []


class CallBase(BaseModel):
    patient_id: str
    doctor_id: str


class CallInitiate(BaseModel):
    """Request to initiate a call"""
    patient_id: str
    reason: Optional[str] = None  # Optional context for this specific call


class Call(CallBase):
    id: str = Field(alias="_id")
    workflow_id: str
    vapi_call_id: Optional[str] = None
    
    status: str  # "scheduled", "in_progress", "completed", "failed", "no_answer", "voicemail"
    direction: str = "outbound"
    
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration: Optional[int] = None  # seconds
    
    # Content
    transcript: Optional[str] = None
    transcript_segments: List[TranscriptSegment] = []
    summary: Optional[str] = None
    
    # Extracted data (populated by triage agent)
    extracted_data: Optional[ExtractedCallData] = None
    
    # Triage results (for DOCTOR review, never shown to patient)
    urgency_score: Optional[int] = None
    urgency_level: Optional[str] = None  # low, medium, high, critical
    escalated: bool = False
    escalation_reason: Optional[str] = None
    
    created_at: datetime
    
    class Config:
        populate_by_name = True

