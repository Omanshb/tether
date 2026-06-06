"""
Background task scheduler using APScheduler
"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.services.orchestrator import orchestrator

# Global scheduler instance
scheduler = AsyncIOScheduler()


def setup_scheduler():
    """Configure and start the scheduler"""
    
    # Check for due workflows every minute
    scheduler.add_job(
        orchestrator.execute_scheduled_workflows,
        trigger=IntervalTrigger(minutes=1),
        id="execute_scheduled_workflows",
        name="Execute scheduled patient check-in workflows",
        replace_existing=True
    )
    
    # Recovery check on startup and every 5 minutes
    scheduler.add_job(
        orchestrator.recover_incomplete_workflows,
        trigger=IntervalTrigger(minutes=5),
        id="recover_incomplete_workflows",
        name="Recover incomplete workflows after failures",
        replace_existing=True
    )
    
    scheduler.start()
    print("Scheduler started")


def shutdown_scheduler():
    """Shutdown the scheduler"""
    scheduler.shutdown()
    print("Scheduler shutdown")

