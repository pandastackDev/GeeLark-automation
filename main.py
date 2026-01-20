"""
Main Application - Geelark Automation Scheduler & Username Pool Service
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from typing import Optional
import uvicorn
import asyncio
import logging
from datetime import datetime

# Import routers and services
from username_pool_service import router as username_router
from scheduler import GeelarkScheduler
import config

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Global scheduler instance
scheduler = None
scheduler_task = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown events"""
    global scheduler, scheduler_task

    # Startup
    logger.info("=" * 80)
    logger.info("🚀 Starting Geelark Automation System")
    logger.info("=" * 80)

    try:
        # Initialize scheduler
        scheduler = GeelarkScheduler()
        logger.info("✅ Scheduler initialized")

        # Start scheduler in background
        scheduler_task = asyncio.create_task(scheduler.run_scheduler())
        logger.info("✅ Scheduler task started")

        logger.info(f"📊 Configured Accounts: {len(config.GEELARK_ACCOUNTS)}")
        for idx, account in enumerate(config.GEELARK_ACCOUNTS):
            logger.info(
                f"   Account {idx + 1}: {len(account.get('tags', []))} tags, Sheet: {account.get('spreadsheet_id', 'N/A')}"
            )
        logger.info(f"🗄️  Database: {config.DATABASE_PATH}")
        logger.info("=" * 80)

    except Exception as e:
        logger.error(f"❌ Failed to start scheduler: {e}")
        raise

    yield  # Application runs here

    # Shutdown
    logger.info("🛑 Shutting down Geelark Automation System")
    if scheduler_task:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
    logger.info("✅ Shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="Geelark Automation System",
    description="Scheduler and Username Pool Service for Geelark Automation",
    version="1.0.0",
    lifespan=lifespan,
)


# Include routers
app.include_router(username_router)


# Root endpoint
@app.get("/")
def root():
    """Root endpoint with system information"""
    return {
        "service": "Geelark Automation System",
        "version": "1.0.0",
        "status": "running",
        "timestamp": datetime.now().isoformat(),
        "endpoints": {
            "usernames": "/api/usernames",
            "pool_status": "/api/pool/status",
            "scheduler_status": "/scheduler/status",
            "logs": "/scheduler/logs",
            "execution_status": "/scheduler/execution/{execution_id}/status",
            "manual_trigger": "/scheduler/trigger/{phone_tag}",
            "scheduled_tasks": "/scheduler/scheduled",
            "cancel_task": "/scheduler/cancel/{phone_tag}",
            "sync_logs": "/scheduler/logs/sync",
            "health": "/health",
        },
    }


# Scheduler endpoints
@app.get("/scheduler/status")
def get_scheduler_status():
    """Get scheduler status and statistics"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")

    try:
        active_tags = scheduler.get_active_phone_tags()

        return {
            "status": "running",
            "active_phones": len(active_tags),
            "phone_tags": active_tags[:10],  # Show first 10
            "database": scheduler.db_path,
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Error getting scheduler status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/scheduler/logs")
def get_scheduler_logs(limit: int = 50, phoneTag: str = None):
    """Get execution logs"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")

    try:
        logs = scheduler.get_execution_logs(limit=limit, phone_tag=phoneTag)
        return {
            "status": "success",
            "count": len(logs),
            "logs": logs,
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Error getting logs: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scheduler/trigger/{phone_tag}")
def manual_trigger(
    phone_tag: str,
    automation_id: str = Query("follow_usernames_task", description="Automation ID"),
    account_id: Optional[int] = Query(None, description="Account ID (optional)"),
):
    """Manually trigger automation for specific phone"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")

    try:
        from datetime import timezone as tz

        logger.info(f"Manual trigger requested for {phone_tag} (account: {account_id})")
        execution_start = datetime.now(tz.utc)
        result = scheduler.trigger_automation(
            phone_tag, automation_id, account_id=account_id
        )
        execution_end = datetime.now(tz.utc)

        # Log execution with full details
        log_data = {
            "scheduled_at": execution_start.isoformat(),
            "executed_at": execution_end.isoformat(),
            "phoneTag": phone_tag,
            "automationId": automation_id,
            "account_id": account_id,
            "status": result["status"],
            "error_message": result.get("error", ""),
            "retry_count": result.get("retry_count", 0),
            "execution_id": result.get("execution_id"),
            "runtime_start": result.get("execution_start_time")
            or execution_start.isoformat(),
            "runtime_end": execution_end.isoformat(),
            "geelark_status": None,
        }
        scheduler.log_execution(log_data)

        return {
            "status": "success",
            "result": result,
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Error in manual trigger: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/scheduler/execution/{execution_id}/status")
def get_execution_status(
    execution_id: str,
    account_id: Optional[int] = Query(None, description="Account ID (optional)"),
):
    """Query GeeLark API for execution status by execution ID"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")

    try:
        status = scheduler.get_execution_status(execution_id, account_id=account_id)
        if status:
            return {
                "status": "success",
                "execution_id": execution_id,
                "details": status,
                "timestamp": datetime.now().isoformat(),
            }
        else:
            return {
                "status": "not_found",
                "execution_id": execution_id,
                "message": "Execution status not found or could not be queried",
                "timestamp": datetime.now().isoformat(),
            }
    except Exception as e:
        logger.error(f"Error getting execution status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scheduler/cancel/{phone_tag}")
def cancel_scheduled_task(
    phone_tag: str,
    scheduled_at: Optional[str] = Query(
        None,
        description="Scheduled time (ISO format). If not provided, cancels all pending tasks for this phone",
    ),
    account_id: Optional[int] = Query(None, description="Account ID (optional)"),
):
    """Cancel a scheduled task or all pending tasks for a phone"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")

    try:
        result = scheduler.cancel_scheduled_task(
            phone_tag=phone_tag, scheduled_at=scheduled_at, account_id=account_id
        )

        # Update Google Sheets to reflect cancellation
        if result.get("status") == "success":
            try:
                # Refresh Google Sheets with updated status
                tasks = scheduler.get_scheduled_tasks(
                    phone_tag=phone_tag, status="pending"
                )
                if tasks:
                    # Re-save to Google Sheets to update status
                    from datetime import datetime as dt

                    formatted_tasks = []
                    for task in tasks:
                        scheduled_dt = dt.fromisoformat(
                            task["scheduled_at"].replace("Z", "+00:00")
                        )
                        formatted_tasks.append(
                            {
                                "scheduled_at": scheduled_dt,
                                "phoneTag": task["phoneTag"],
                                "automationId": task["automationId"],
                                "account_id": task.get("account_id"),
                                "tag": task.get("tag"),
                                "phone_id": task.get("phone_id"),
                            }
                        )
                    scheduler.save_scheduled_tasks_to_sheet(formatted_tasks)
            except Exception as e:
                logger.warning(
                    f"Could not update Google Sheets after cancellation: {e}"
                )

        return {
            "status": result.get("status"),
            "message": result.get("message"),
            "phoneTag": phone_tag,
            "cancelled_count": result.get("cancelled_count", 0),
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Error cancelling scheduled task: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/scheduler/scheduled")
def get_scheduled_tasks(
    status: Optional[str] = Query(
        None, description="Filter by status (pending, cancelled, executed, replaced)"
    ),
    phone_tag: Optional[str] = Query(None, description="Filter by phone tag"),
    limit: int = Query(100, description="Maximum number of tasks to return"),
):
    """Get scheduled tasks from database"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")

    try:
        tasks = scheduler.get_scheduled_tasks(
            status=status, phone_tag=phone_tag, limit=limit
        )
        return {
            "status": "success",
            "count": len(tasks),
            "tasks": tasks,
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Error getting scheduled tasks: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scheduler/logs/sync")
def sync_execution_logs(
    limit: int = Query(100, description="Maximum number of logs to sync"),
    phone_tag: Optional[str] = Query(None, description="Filter by phone tag"),
    account_id: Optional[int] = Query(None, description="Filter by account ID"),
):
    """
    Sync execution logs with GeeLark API to preserve complete log history

    Updates execution logs that have execution_id but missing GeeLark status.
    This ensures our database has the same detailed information as GeeLark's Logs tab.
    """
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")

    try:
        result = scheduler.sync_execution_logs_from_geelark(
            limit=limit, phone_tag=phone_tag, account_id=account_id
        )
        return {**result, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        logger.error(f"Error syncing execution logs: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health_check():
    """Comprehensive health check endpoint"""
    import sqlite3

    health_status = {
        "status": "healthy",
        "service": "geelark_automation_system",
        "timestamp": datetime.now().isoformat(),
        "components": {},
    }

    # Check scheduler
    if scheduler:
        try:
            active_tags = scheduler.get_active_phone_tags()
            health_status["components"]["scheduler"] = {
                "status": "healthy",
                "active_phones": len(active_tags),
                "database": scheduler.db_path,
            }
        except Exception as e:
            health_status["status"] = "degraded"
            health_status["components"]["scheduler"] = {
                "status": "error",
                "error": str(e),
            }
    else:
        health_status["status"] = "degraded"
        health_status["components"]["scheduler"] = {"status": "not_initialized"}

    # Check database connectivity
    try:
        conn = sqlite3.connect(config.DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM execution_logs")
        log_count = cursor.fetchone()[0]
        conn.close()
        health_status["components"]["database"] = {
            "status": "healthy",
            "total_logs": log_count,
        }
    except Exception as e:
        health_status["status"] = "degraded"
        health_status["components"]["database"] = {"status": "error", "error": str(e)}

    # Check configuration
    config_issues = []
    if not config.GEELARK_ACCOUNTS:
        config_issues.append("No GeeLark accounts configured")
    else:
        for idx, account in enumerate(config.GEELARK_ACCOUNTS):
            account_num = idx + 1
            if not account.get("auth_token"):
                config_issues.append(f"GEELARK{account_num}_AUTH_TOKEN not configured")
            if not account.get("spreadsheet_id"):
                config_issues.append(
                    f"GEELARK{account_num}_SPREADSHEET_ID not configured"
                )
            if not account.get("tags"):
                config_issues.append(f"GEELARK{account_num}_TAGS not configured")

    health_status["components"]["configuration"] = {
        "status": "warning" if config_issues else "healthy",
        "issues": config_issues,
        "accounts_configured": len(config.GEELARK_ACCOUNTS),
        "total_tags": sum(len(acc.get("tags", [])) for acc in config.GEELARK_ACCOUNTS),
    }

    return health_status


# Error handlers
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc),
            "timestamp": datetime.now().isoformat(),
        },
    )


if __name__ == "__main__":
    logger.info("Starting Geelark Automation System...")
    logger.info(f"API Host: {config.API_HOST}")
    logger.info(f"API Port: {config.API_PORT}")

    uvicorn.run(
        app,
        host=config.API_HOST,
        port=config.API_PORT,
        log_level=config.LOG_LEVEL.lower(),
    )
