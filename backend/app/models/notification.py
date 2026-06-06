"""
Notification Pydantic models
"""
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class NotificationBase(BaseModel):
    doctor_id: str
    patient_id: str
    call_id: Optional[str] = None
    
    type: str  # "escalation", "call_completed", "appointment_request"
    urgency_level: str  # "low", "medium", "high", "critical"
    title: str
    message: str


class NotificationCreate(NotificationBase):
    pass


class Notification(NotificationBase):
    id: str = Field(alias="_id")
    
    read: bool = False
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    
    created_at: datetime
    
    class Config:
        populate_by_name = True

