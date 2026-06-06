"""
Workflow orchestrator for prolonged coordination.

Manages the state machine for patient check-in workflows,
handles failures, retries, and recovery.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple

from bson import ObjectId

from app.models.workflow import Workflow, Checkpoint, ReasoningLog
from app.services.vapi_service import vapi_service
from app.core.doctor_scope import get_doctor_voice_name
from app.services.embedding_service import embedding_service
from app.agents.voice_agent import VoiceAgentPromptBuilder
from app.db.mongodb import (
    get_workflows_collection,
    get_patients_collection,
    get_calls_collection,
    get_notifications_collection
)
from app.db.repositories.workflow_repo import WorkflowRepository
from app.db.repositories.call_repo import CallRepository
from app.db.repositories.patient_repo import PatientRepository
from app.core.websocket_manager import ws_manager

logger = logging.getLogger(__name__)


class WorkflowOrchestrator:
    """
    Orchestrates the prolonged coordination workflow.
    
    Workflow States:
    SCHEDULED -> CALLING -> IN_PROGRESS -> TRANSCRIBING -> ANALYZING -> COMPLETE
                    |                                          |
                FAILED_CALL                              ESCALATED
                    |
            RETRY_SCHEDULED (up to 3 attempts)
    """
    
    # Retry delays in minutes: 5min, 15min, 1hr
    RETRY_DELAYS = [5, 15, 60]
    MAX_ATTEMPTS = 3
    
    # Check-in frequency mapping to days
    FREQUENCY_DAYS = {
        "daily": 1,
        "every_other_day": 2,
        "weekly": 7,
        "biweekly": 14,
        "monthly": 30
    }
    
    async def execute_scheduled_workflows(self):
        """
        Called by scheduler every minute to process due workflows.
        Query MongoDB for workflows where:
        - status = SCHEDULED and scheduled_for <= now
        - status = RETRY_SCHEDULED and next_retry_at <= now
        """
        try:
            logger.info("🔄 Checking for due workflows...")
            
            # Get workflows due for execution
            due_workflows = await WorkflowRepository.get_due_workflows()
            
            # Also get workflows scheduled for retry
            retry_workflows = await self._get_due_retry_workflows()
            
            all_workflows = due_workflows + retry_workflows
            
            if not all_workflows:
                logger.debug("No due workflows found")
                return
            
            logger.info(f"📋 Found {len(all_workflows)} due workflow(s)")
            
            for workflow in all_workflows:
                try:
                    await self.start_workflow(workflow.id)
                except Exception as e:
                    logger.error(f"❌ Error starting workflow {workflow.id}: {str(e)}")
                    await self._log_reasoning(
                        workflow.id,
                        "execute_scheduled",
                        f"Error: {str(e)}",
                        "failed_to_start"
                    )
                    
        except Exception as e:
            logger.error(f"❌ Error in execute_scheduled_workflows: {str(e)}")
    
    async def _get_due_retry_workflows(self) -> List[Workflow]:
        """Get workflows that are due for retry"""
        collection = get_workflows_collection()
        
        cursor = collection.find({
            "status": "RETRY_SCHEDULED",
            "next_retry_at": {"$lte": datetime.utcnow()}
        })
        
        workflows = []
        async for doc in cursor:
            doc["_id"] = str(doc["_id"])
            workflows.append(Workflow(**doc))
        
        return workflows
    
    async def start_workflow(self, workflow_id: str):
        """
        Start a scheduled workflow by initiating the call.
        
        Steps:
        1. Load workflow and patient context
        2. Retrieve relevant patient history (semantic search)
        3. Build dynamic prompt (with NO MEDICAL ADVICE rules)
        4. Update status to CALLING
        5. Create call record
        6. Initiate Vapi call
        7. Save checkpoint
        """
        logger.info(f"🚀 Starting workflow {workflow_id}")
        
        # 1. Load workflow
        workflow = await WorkflowRepository.get_by_id(workflow_id)
        if not workflow:
            logger.error(f"Workflow {workflow_id} not found")
            return
        
        # Log reasoning for starting
        await self._log_reasoning(
            workflow_id,
            "start_workflow",
            f"Workflow scheduled for {workflow.scheduled_for}, now executing",
            "initiating_call"
        )
        
        # 2. Load patient context
        patient = await PatientRepository.get_by_id(workflow.patient_id)
        if not patient:
            logger.error(f"Patient {workflow.patient_id} not found")
            await self._mark_workflow_failed(workflow_id, "Patient not found")
            return
        
        patient_name = f"{patient.first_name} {patient.last_name}"
        doctor_name = await get_doctor_voice_name(workflow.doctor_id)

        # Build context from patient data
        context = self._build_patient_context(patient)
        med_block = VoiceAgentPromptBuilder.format_medication_profile_block(
            patient.medications or []
        )
        
        # 3. Get relevant history using semantic search
        relevant_history = ""
        try:
            relevant_history = await embedding_service.get_patient_context(
                patient_id=workflow.patient_id,
                query="recent symptoms, pain levels, concerns, medication issues",
                limit=3
            )
        except Exception as e:
            logger.warning(f"Could not retrieve patient history: {e}")
        
        # 4. Update status to CALLING
        await WorkflowRepository.update_status(
            workflow_id,
            status="CALLING",
            current_step="initiating_call"
        )
        
        # Save checkpoint
        await self._add_checkpoint(workflow_id, "status_calling", {
            "patient_name": patient_name,
            "attempt": workflow.attempt_number
        })
        
        # 5. Create call record
        call_id = await CallRepository.create(
            patient_id=workflow.patient_id,
            doctor_id=workflow.doctor_id,
            workflow_id=workflow_id
        )
        
        # Link call to workflow
        await get_workflows_collection().update_one(
            {"_id": ObjectId(workflow_id)},
            {"$set": {"call_id": call_id}}
        )
        
        # 6. Initiate Vapi call
        try:
            logger.info(f"📞 Initiating call to {patient.phone} for {patient_name}")
            
            vapi_response = await vapi_service.create_call(
                phone_number=patient.phone,
                patient_name=patient_name,
                doctor_name=doctor_name,
                context=context,
                medication_profile_block=med_block,
                relevant_history=relevant_history,
                language=patient.language or "en",
            )
            
            vapi_call_id = vapi_response.get("id")
            
            # Update call record with Vapi call ID
            await get_calls_collection().update_one(
                {"_id": ObjectId(call_id)},
                {"$set": {
                    "vapi_call_id": vapi_call_id,
                    "status": "calling"
                }}
            )
            
            # Update workflow with Vapi call ID
            await WorkflowRepository.update_status(
                workflow_id,
                status="CALLING",
                current_step="call_initiated",
                vapi_call_id=vapi_call_id
            )
            
            # Save checkpoint
            await self._add_checkpoint(workflow_id, "call_initiated", {
                "vapi_call_id": vapi_call_id,
                "call_id": call_id
            })
            
            logger.info(f"✅ Call initiated: vapi_call_id={vapi_call_id}")
            
            # Log reasoning
            await self._log_reasoning(
                workflow_id,
                "call_initiated",
                f"Successfully initiated Vapi call {vapi_call_id} to {patient.phone}",
                "waiting_for_call_events"
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to initiate call: {str(e)}")
            await self.on_call_failed(workflow_id, str(e))
    
    def _build_patient_context(self, patient) -> str:
        """Build a context string describing why we're calling"""
        parts = []
        
        # Safely get conditions
        conditions = getattr(patient, 'conditions', None) or []
        if conditions:
            parts.append(f"has {', '.join(conditions)}")
        
        # Safely get recent_procedures
        recent_procedures = getattr(patient, 'recent_procedures', None) or []
        if recent_procedures:
            try:
                # Get most recent procedure
                recent = sorted(
                    [p for p in recent_procedures if hasattr(p, 'date') and p.date],
                    key=lambda p: p.date,
                    reverse=True
                )
                if recent:
                    proc = recent[0]
                    days_ago = (datetime.utcnow() - proc.date).days if proc.date else 0
                    proc_name = getattr(proc, 'name', 'a procedure')
                    parts.append(f"had {proc_name} {days_ago} days ago")
            except Exception:
                pass  # Skip if we can't process procedures
        
        if not parts:
            parts.append("is due for a routine check-in")
        
        return " and ".join(parts)
    
    async def on_call_started(self, workflow_id: str, vapi_call_id: str):
        """
        Handle call.started webhook - update to IN_PROGRESS.
        Called when Vapi confirms the call has connected.
        """
        logger.info(f"📞 Call started for workflow {workflow_id}")
        
        await WorkflowRepository.update_status(
            workflow_id,
            status="IN_PROGRESS",
            current_step="call_active",
            vapi_call_id=vapi_call_id
        )
        
        await self._add_checkpoint(workflow_id, "call_started", {
            "vapi_call_id": vapi_call_id,
            "started_at": datetime.utcnow().isoformat()
        })
        
        await self._log_reasoning(
            workflow_id,
            "call_started",
            "Patient answered, conversation in progress",
            "collecting_information"
        )
    
    async def on_call_ended(
        self,
        workflow_id: str,
        call_id: str,
        transcript: str,
        call_status: str,
        extracted_data: Optional[Dict[str, Any]] = None,
        summary: Optional[str] = None,
        urgency_score: Optional[int] = None,
        urgency_level: Optional[str] = None,
        should_escalate: bool = False
    ):
        """
        Handle call.ended webhook completion.
        
        This is called AFTER triage processing is complete.
        Steps:
        1. Update workflow to COMPLETE or ESCALATED
        2. Schedule next call based on frequency
        3. Log completion
        """
        logger.info(f"📝 Processing call end for workflow {workflow_id}")
        
        # Determine final status
        final_status = "ESCALATED" if should_escalate else "COMPLETE"
        
        # Update workflow
        await WorkflowRepository.update_status(
            workflow_id,
            status=final_status,
            current_step="finished",
            completed_at=datetime.utcnow()
        )
        
        # Save checkpoint
        await self._add_checkpoint(workflow_id, "call_completed", {
            "call_id": call_id,
            "status": call_status,
            "urgency_score": urgency_score,
            "escalated": should_escalate
        })
        
        # Log reasoning
        await self._log_reasoning(
            workflow_id,
            "call_ended",
            f"Call completed with status={call_status}, urgency={urgency_level}, escalated={should_escalate}",
            final_status
        )
        
        # Schedule next check-in based on patient's check-in frequency
        await self._schedule_next_checkin(workflow_id)
        
        logger.info(f"✅ Workflow {workflow_id} completed with status {final_status}")
    
    async def _schedule_next_checkin(self, completed_workflow_id: str):
        """Schedule the next check-in call based on patient's frequency preference"""
        try:
            # Get the completed workflow to find patient
            workflow = await WorkflowRepository.get_by_id(completed_workflow_id)
            if not workflow:
                return
            
            # Get patient to check their check-in frequency
            patient = await PatientRepository.get_by_id(workflow.patient_id)
            if not patient:
                return
            
            frequency = patient.check_in_frequency or "weekly"
            days = self.FREQUENCY_DAYS.get(frequency, 7)
            
            # Calculate next scheduled time
            next_scheduled = datetime.utcnow() + timedelta(days=days)
            
            # Adjust to preferred call time if set
            if patient.preferred_call_time:
                hour_map = {
                    "morning": 9,
                    "afternoon": 14,
                    "evening": 18
                }
                preferred_hour = hour_map.get(patient.preferred_call_time, 10)
                next_scheduled = next_scheduled.replace(
                    hour=preferred_hour,
                    minute=0,
                    second=0,
                    microsecond=0
                )
            
            # Create new workflow for next check-in
            new_workflow_id = await WorkflowRepository.create(
                patient_id=workflow.patient_id,
                doctor_id=workflow.doctor_id,
                scheduled_for=next_scheduled,
                reason=f"Recurring check-in ({frequency})",
                planning_type="calendar",
            )
            
            # Update patient's next scheduled call
            await get_patients_collection().update_one(
                {"_id": ObjectId(workflow.patient_id)},
                {"$set": {"next_scheduled_call": next_scheduled}}
            )
            
            logger.info(f"📅 Scheduled next check-in {new_workflow_id} for {next_scheduled}")
            
        except Exception as e:
            logger.error(f"Failed to schedule next check-in: {e}")
    
    async def on_call_failed(self, workflow_id: str, error: str):
        """
        Handle failed call - schedule retry with exponential backoff.
        
        Retry delays: 5min, 15min, 1hr
        After max attempts, mark as permanently failed and notify doctor.
        """
        logger.warning(f"⚠️ Call failed for workflow {workflow_id}: {error}")
        
        workflow = await WorkflowRepository.get_by_id(workflow_id)
        if not workflow:
            return
        
        current_attempt = workflow.attempt_number
        
        max_allowed = workflow.max_attempts or self.MAX_ATTEMPTS
        if current_attempt >= max_allowed:
            # Max retries reached - mark as permanently failed
            logger.error(f"❌ Workflow {workflow_id} failed after {current_attempt} attempts")
            
            await WorkflowRepository.update_status(
                workflow_id,
                status="FAILED_CALL",
                current_step="max_retries_exceeded",
                last_error=error,
                failed_at=datetime.utcnow()
            )
            
            # Notify doctor about persistent failure
            await self._notify_persistent_failure(workflow_id, workflow, error)
            
            await self._log_reasoning(
                workflow_id,
                "call_failed",
                f"Failed after {current_attempt} attempts: {error}",
                "permanently_failed"
            )
        else:
            # Schedule retry
            retry_delay = self.RETRY_DELAYS[min(current_attempt - 1, len(self.RETRY_DELAYS) - 1)]
            next_retry = datetime.utcnow() + timedelta(minutes=retry_delay)
            
            await WorkflowRepository.schedule_retry(
                workflow_id,
                next_retry_at=next_retry,
                error=error
            )
            
            logger.info(f"🔄 Retry scheduled for {workflow_id} at {next_retry} (attempt {current_attempt + 1})")
            
            await self._add_checkpoint(workflow_id, "retry_scheduled", {
                "attempt": current_attempt + 1,
                "next_retry": next_retry.isoformat(),
                "error": error
            })
            
            await self._log_reasoning(
                workflow_id,
                "call_failed",
                f"Attempt {current_attempt} failed: {error}. Retry in {retry_delay} minutes.",
                "retry_scheduled"
            )
    
    async def _notify_persistent_failure(self, workflow_id: str, workflow: Workflow, error: str):
        """Create notification for doctor about persistent call failure"""
        try:
            patient = await PatientRepository.get_by_id(workflow.patient_id)
            patient_name = f"{patient.first_name} {patient.last_name}" if patient else "Unknown Patient"
            
            notification = {
                "doctor_id": workflow.doctor_id,
                "patient_id": workflow.patient_id,
                "type": "call_failed",
                "urgency_level": "medium",
                "title": f"📞 Unable to reach {patient_name}",
                "message": f"Failed to complete check-in after {workflow.attempt_number} attempts. Last error: {error[:100]}",
                "read": False,
                "resolved": False,
                "created_at": datetime.utcnow()
            }
            
            await get_notifications_collection().insert_one(notification)
            
            # Send WebSocket notification
            await ws_manager.send_notification(
                doctor_id=workflow.doctor_id,
                notification_type="call_failed",
                title=f"📞 Unable to reach {patient_name}",
                message=f"Failed after {workflow.attempt_number} attempts",
                urgency_level="medium",
                data={
                    "patient_id": workflow.patient_id,
                    "workflow_id": workflow_id,
                    "attempts": workflow.attempt_number
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to send failure notification: {e}")
    
    async def recover_incomplete_workflows(self):
        """
        Called on system startup and periodically to recover incomplete workflows.
        
        Query for workflows in states:
        - CALLING (with no recent activity) - re-initiate
        - IN_PROGRESS (check Vapi for actual status) - query Vapi API
        - TRANSCRIBING - re-process transcript
        - ANALYZING - re-run triage
        
        Resume from last checkpoint.
        """
        try:
            logger.info("🔧 Checking for incomplete workflows to recover...")
            
            incomplete = await WorkflowRepository.get_incomplete_workflows()
            
            if not incomplete:
                logger.debug("No incomplete workflows to recover")
                return
            
            logger.info(f"🔧 Found {len(incomplete)} incomplete workflow(s) to recover")
            
            for workflow in incomplete:
                try:
                    await self._recover_workflow(workflow)
                except Exception as e:
                    logger.error(f"Failed to recover workflow {workflow.id}: {e}")
                    
        except Exception as e:
            logger.error(f"Error in recover_incomplete_workflows: {e}")
    
    async def _recover_workflow(self, workflow: Workflow):
        """Recover a single incomplete workflow based on its state"""
        logger.info(f"🔧 Recovering workflow {workflow.id} in state {workflow.status}")
        
        await self._log_reasoning(
            workflow.id,
            "recovery_started",
            f"System recovery detected workflow in state {workflow.status}",
            "recovering"
        )
        
        if workflow.status == "CALLING":
            # Check if call was initiated too long ago (stale)
            if workflow.updated_at:
                time_since_update = datetime.utcnow() - workflow.updated_at
                if time_since_update > timedelta(minutes=10):
                    # Stale call - treat as failed and retry
                    logger.warning(f"Workflow {workflow.id} stuck in CALLING for {time_since_update}")
                    await self.on_call_failed(workflow.id, "Call initiation timed out")
                    return
            
            # Recent - might still be connecting, leave it
            logger.info(f"Workflow {workflow.id} recently updated, leaving in CALLING state")
            
        elif workflow.status == "IN_PROGRESS":
            # Check Vapi for actual call status
            if workflow.vapi_call_id:
                try:
                    vapi_status = await vapi_service.get_call(workflow.vapi_call_id)
                    call_state = vapi_status.get("status", "unknown")
                    
                    if call_state in ["ended", "completed"]:
                        # Call ended but we missed the webhook - mark for re-processing
                        logger.info(f"Call {workflow.vapi_call_id} ended - marking for transcript processing")
                        await WorkflowRepository.update_status(
                            workflow.id,
                            status="TRANSCRIBING",
                            current_step="awaiting_transcript"
                        )
                    elif call_state in ["failed", "no-answer", "busy"]:
                        await self.on_call_failed(workflow.id, f"Call status: {call_state}")
                    else:
                        # Still in progress - leave it
                        logger.info(f"Call {workflow.vapi_call_id} still in progress")
                        
                except Exception as e:
                    logger.error(f"Could not check Vapi status: {e}")
                    # If we can't reach Vapi, treat as failed after timeout
                    if workflow.updated_at:
                        time_since = datetime.utcnow() - workflow.updated_at
                        if time_since > timedelta(minutes=15):
                            await self.on_call_failed(workflow.id, "Call status unknown - timeout")
        
        elif workflow.status == "TRANSCRIBING":
            # Waiting for transcript - check if call record has it
            if workflow.call_id:
                call = await CallRepository.get_by_id(workflow.call_id)
                if call and call.transcript:
                    # Has transcript - move to analyzing
                    await WorkflowRepository.update_status(
                        workflow.id,
                        status="ANALYZING",
                        current_step="triage_pending"
                    )
                    logger.info(f"Workflow {workflow.id} has transcript - moving to ANALYZING")
            
        elif workflow.status == "ANALYZING":
            # Triage was interrupted - this should be handled by webhooks
            # Just log for now
            logger.info(f"Workflow {workflow.id} in ANALYZING - awaiting triage completion")
    
    async def _add_checkpoint(
        self,
        workflow_id: str,
        step: str,
        data: Optional[Dict[str, Any]] = None
    ):
        """Add a checkpoint for recovery"""
        await WorkflowRepository.add_checkpoint(workflow_id, step, data)
    
    async def _log_reasoning(
        self,
        workflow_id: str,
        step: str,
        reasoning: str,
        decision: str
    ):
        """Log reasoning trace for debugging/audit"""
        await WorkflowRepository.add_reasoning_log(workflow_id, step, reasoning, decision)
    
    async def _mark_workflow_failed(self, workflow_id: str, error: str):
        """Mark a workflow as failed"""
        await WorkflowRepository.update_status(
            workflow_id,
            status="FAILED_CALL",
            current_step="error",
            last_error=error,
            failed_at=datetime.utcnow()
        )


# Singleton instance
orchestrator = WorkflowOrchestrator()
