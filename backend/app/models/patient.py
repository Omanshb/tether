"""
Patient Pydantic models
"""
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class Medication(BaseModel):
    name: str
    dosage: str
    frequency: str
    start_date: datetime


class Availability(BaseModel):
    day_of_week: int  # 0-6, Monday-Sunday
    start_time: str   # "09:00"
    end_time: str     # "17:00"


class PatientNote(BaseModel):
    content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    call_id: Optional[str] = None


class RecentProcedure(BaseModel):
    name: str
    date: Optional[datetime] = None
    notes: Optional[str] = None


class PatientBase(BaseModel):
    first_name: str
    last_name: str
    phone: str
    email: Optional[str] = None
    date_of_birth: datetime
    language: str = "en"
    
    # Medical context
    conditions: List[str] = []
    medications: List[Medication] = []
    allergies: List[str] = []
    recent_procedures: List[RecentProcedure] = []
    
    # Check-in configuration
    check_in_frequency: str = "weekly"  # daily, weekly, biweekly
    preferred_call_time: str = "morning"  # morning, afternoon, evening
    availability: List[Availability] = []


class PatientCreate(PatientBase):
    pass


class PatientNoteCreate(BaseModel):
    content: str


class Patient(PatientBase):
    id: str = Field(alias="_id")
    doctor_id: str
    
    # Aggregated health data (updated by triage agent)
    latest_pain_level: Optional[int] = None
    latest_sentiment: Optional[str] = None
    risk_score: Optional[float] = None
    last_call_date: Optional[datetime] = None
    next_scheduled_call: Optional[datetime] = None
    
    # Notes
    notes: List[PatientNote] = []
    
    created_at: datetime
    updated_at: datetime
    
    class Config:
        populate_by_name = True

