"""
Tether Backend - FastAPI Application Entry Point

HIPAA-Compliant Patient Monitoring Backend
The voice agent ONLY collects information - it NEVER provides medical advice.
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api import patients, calls, schedules, notifications, webhooks, doctors
from app.db.mongodb import connect_to_mongo, close_mongo_connection, get_database
from app.core.websocket_manager import ws_manager
from app.core.scheduler import setup_scheduler, shutdown_scheduler
from app.services.orchestrator import orchestrator
from app.core.doctor_scope import resolve_default_doctor_id

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage startup and shutdown events"""
    # Startup
    await connect_to_mongo()
    logger.info("🚀 Tether Backend started")
    logger.info("📡 WebSocket endpoint available at /ws/notifications")
    if not (settings.PUBLIC_BASE_URL or "").strip():
        logger.warning(
            "PUBLIC_BASE_URL is unset — Vapi webhooks cannot reach this host. "
            "Set it to your public https API origin (ngrok/cloudflared) so POST "
            "/api/webhooks/vapi works; otherwise use status polling after each call."
        )
    
    # Start the background scheduler for orchestration
    setup_scheduler()
    logger.info("⏰ Scheduler started - workflows will be executed automatically")
    
    # Run initial recovery of incomplete workflows
    try:
        await orchestrator.recover_incomplete_workflows()
        logger.info("🔧 Initial workflow recovery completed")
    except Exception as e:
        logger.error(f"Error during initial workflow recovery: {e}")
    
    yield
    
    # Shutdown
    shutdown_scheduler()
    logger.info("⏰ Scheduler stopped")
    
    await close_mongo_connection()
    logger.info("👋 Tether Backend shutdown")


app = FastAPI(
    title="Tether API",
    description="HIPAA-Compliant Patient Monitoring Backend. Voice agents collect information only - NO medical advice.",
    version="0.1.0",
    lifespan=lifespan
)

# CORS middleware for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(patients.router, prefix="/api/patients", tags=["patients"])
app.include_router(calls.router, prefix="/api/calls", tags=["calls"])
app.include_router(schedules.router, prefix="/api/schedules", tags=["schedules"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["notifications"])
app.include_router(webhooks.router, prefix="/api/webhooks", tags=["webhooks"])
app.include_router(doctors.router, prefix="/api/doctors", tags=["doctors"])


# ============================================================================
# WebSocket Endpoint for Real-Time Notifications
# ============================================================================

@app.websocket("/ws/notifications")
async def websocket_notifications(websocket: WebSocket):
    """
    WebSocket endpoint for real-time notifications.
    
    Connect with: ws://localhost:8000/ws/notifications?doctor_id=OPTIONAL_ID

    When doctor_id is omitted, the same default as HTTP APIs is used (see DEFAULT_DOCTOR_ID / first doctor in MongoDB).

    Messages sent to client:
    - notification: New notification created
    - call_update: Call status changed
    """
    raw = websocket.query_params.get("doctor_id")
    doctor_id = (raw.strip() if raw else "") or await resolve_default_doctor_id()

    await ws_manager.connect(websocket, doctor_id)
    
    try:
        # Send welcome message
        await websocket.send_json({
            "type": "connected",
            "message": "Connected to Tether notifications",
            "doctor_id": doctor_id,
            "active_connections": ws_manager.get_connection_count(doctor_id)
        })
        
        # Keep connection alive and handle incoming messages
        while True:
            data = await websocket.receive_text()
            
            # Handle ping/pong for connection keep-alive
            if data == "ping":
                await websocket.send_text("pong")
            
            # Could handle other client messages here
            
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, doctor_id)
    except Exception as e:
        print(f"⚠️ WebSocket error: {e}")
        ws_manager.disconnect(websocket, doctor_id)


# ============================================================================
# HTTP Endpoints
# ============================================================================

@app.get("/")
async def root():
    return {
        "service": "Tether API",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
        "websocket": "/ws/notifications"
    }


@app.get("/health")
async def health_check():
    """Liveness + confirms the API still sees the same MongoDB as configured."""
    mongo_ok = False
    try:
        await get_database().command("ping")
        mongo_ok = True
    except Exception:
        pass
    return {
        "status": "healthy" if mongo_ok else "degraded",
        "service": "tether-backend",
        "mongodb_connected": mongo_ok,
        "mongodb_db_name": settings.MONGODB_DB_NAME,
        "websocket_connections": ws_manager.get_connection_count(),
    }
