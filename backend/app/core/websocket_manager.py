"""
WebSocket connection manager for real-time notifications.

Enables pushing notifications to connected doctor dashboards
when calls complete, escalations occur, etc.
"""
from typing import Dict, List, Set, Any
from fastapi import WebSocket
import json
from datetime import datetime


class ConnectionManager:
    """
    Manages WebSocket connections for real-time notifications.
    
    Connections are organized by doctor_id to enable targeted notifications.
    """
    
    def __init__(self):
        # Map of doctor_id -> set of active WebSocket connections
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        # All connections for broadcast
        self.all_connections: Set[WebSocket] = set()
    
    async def connect(self, websocket: WebSocket, doctor_id: str = None):
        """
        Accept a new WebSocket connection.
        
        Args:
            websocket: The WebSocket connection
            doctor_id: Optional doctor ID to associate with connection
        """
        await websocket.accept()
        self.all_connections.add(websocket)
        
        if doctor_id:
            if doctor_id not in self.active_connections:
                self.active_connections[doctor_id] = set()
            self.active_connections[doctor_id].add(websocket)
        
        print(f"🔌 WebSocket connected: doctor_id={doctor_id}, total={len(self.all_connections)}")
    
    def disconnect(self, websocket: WebSocket, doctor_id: str = None):
        """
        Remove a WebSocket connection.
        
        Args:
            websocket: The WebSocket connection to remove
            doctor_id: Doctor ID the connection was associated with
        """
        self.all_connections.discard(websocket)
        
        if doctor_id and doctor_id in self.active_connections:
            self.active_connections[doctor_id].discard(websocket)
            if not self.active_connections[doctor_id]:
                del self.active_connections[doctor_id]
        
        print(f"🔌 WebSocket disconnected: doctor_id={doctor_id}, total={len(self.all_connections)}")
    
    async def send_to_doctor(self, doctor_id: str, message: Dict[str, Any]):
        """
        Send a message to all connections for a specific doctor.
        
        Args:
            doctor_id: Target doctor ID
            message: Message payload to send
        """
        if doctor_id not in self.active_connections:
            return
        
        disconnected = []
        message_json = json.dumps(message, default=str)
        
        for connection in self.active_connections[doctor_id]:
            try:
                await connection.send_text(message_json)
            except Exception as e:
                print(f"⚠️ Error sending to WebSocket: {e}")
                disconnected.append(connection)
        
        # Clean up disconnected
        for conn in disconnected:
            self.disconnect(conn, doctor_id)
    
    async def broadcast(self, message: Dict[str, Any]):
        """
        Broadcast a message to all connected clients.
        
        Args:
            message: Message payload to send
        """
        disconnected = []
        message_json = json.dumps(message, default=str)
        
        for connection in self.all_connections:
            try:
                await connection.send_text(message_json)
            except Exception:
                disconnected.append(connection)
        
        # Clean up disconnected
        for conn in disconnected:
            self.all_connections.discard(conn)
    
    async def send_notification(
        self,
        doctor_id: str,
        notification_type: str,
        title: str,
        message: str,
        urgency_level: str = "low",
        data: Dict[str, Any] = None
    ):
        """
        Send a notification to a specific doctor.
        
        Args:
            doctor_id: Target doctor ID
            notification_type: Type of notification (escalation, call_completed, etc.)
            title: Notification title
            message: Notification message
            urgency_level: low, medium, high, critical
            data: Additional data payload
        """
        payload = {
            "type": "notification",
            "notification": {
                "type": notification_type,
                "title": title,
                "message": message,
                "urgency_level": urgency_level,
                "timestamp": datetime.utcnow().isoformat(),
                "data": data or {}
            }
        }
        
        await self.send_to_doctor(doctor_id, payload)
        print(f"📤 Sent notification to {doctor_id}: {title}")
    
    async def send_call_update(
        self,
        doctor_id: str,
        call_id: str,
        status: str,
        patient_name: str,
        details: Dict[str, Any] = None
    ):
        """
        Send a call status update to a doctor.
        
        Args:
            doctor_id: Target doctor ID
            call_id: Call ID
            status: Call status
            patient_name: Patient name
            details: Additional call details
        """
        payload = {
            "type": "call_update",
            "call": {
                "call_id": call_id,
                "status": status,
                "patient_name": patient_name,
                "timestamp": datetime.utcnow().isoformat(),
                "details": details or {}
            }
        }
        
        await self.send_to_doctor(doctor_id, payload)
    
    def get_connection_count(self, doctor_id: str = None) -> int:
        """Get count of active connections."""
        if doctor_id:
            return len(self.active_connections.get(doctor_id, set()))
        return len(self.all_connections)


# Singleton instance
ws_manager = ConnectionManager()

