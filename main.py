"""
Main Application - Geelark Automation Scheduler & Username Pool Service
"""
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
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
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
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
        
        logger.info(f"📊 Spreadsheet ID: {config.SPREADSHEET_ID}")
        logger.info(f"📋 Sheet Name: {config.SHEET_NAME}")
        logger.info(f"⏱️  Stagger Time: {config.STAGGER_MINUTES} minutes")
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
    lifespan=lifespan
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
            "health": "/health"
        }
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
            "stagger_minutes": scheduler.stagger_minutes,
            "database": scheduler.db_path,
            "timestamp": datetime.now().isoformat()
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
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error getting logs: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scheduler/trigger/{phone_tag}")
def manual_trigger(phone_tag: str, automation_id: str = "follow_usernames_task"):
    """Manually trigger automation for specific phone"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")
    
    try:
        logger.info(f"Manual trigger requested for {phone_tag}")
        result = scheduler.trigger_automation(phone_tag, automation_id)
        
        # Log execution
        log_data = {
            "scheduled_at": datetime.now().isoformat(),
            "executed_at": datetime.now().isoformat(),
            "phoneTag": phone_tag,
            "automationId": automation_id,
            "status": result['status'],
            "error_message": result.get('error', ''),
            "retry_count": result.get('retry_count', 0)
        }
        scheduler.log_execution(log_data)
        
        return {
            "status": "success",
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error in manual trigger: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health_check():
    """Comprehensive health check endpoint"""
    import sqlite3
    
    health_status = {
        "status": "healthy",
        "service": "geelark_automation_system",
        "timestamp": datetime.now().isoformat(),
        "components": {}
    }
    
    # Check scheduler
    if scheduler:
        try:
            active_tags = scheduler.get_active_phone_tags()
            health_status["components"]["scheduler"] = {
                "status": "healthy",
                "active_phones": len(active_tags),
                "database": scheduler.db_path
            }
        except Exception as e:
            health_status["status"] = "degraded"
            health_status["components"]["scheduler"] = {
                "status": "error",
                "error": str(e)
            }
    else:
        health_status["status"] = "degraded"
        health_status["components"]["scheduler"] = {
            "status": "not_initialized"
        }
    
    # Check database connectivity
    try:
        conn = sqlite3.connect(config.DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM execution_logs")
        log_count = cursor.fetchone()[0]
        conn.close()
        health_status["components"]["database"] = {
            "status": "healthy",
            "total_logs": log_count
        }
    except Exception as e:
        health_status["status"] = "degraded"
        health_status["components"]["database"] = {
            "status": "error",
            "error": str(e)
        }
    
    # Check configuration
    config_issues = []
    if not config.GEELARK_AUTH_TOKEN:
        config_issues.append("GEELARK_AUTH_TOKEN not configured")
    if not config.SPREADSHEET_ID:
        config_issues.append("SPREADSHEET_ID not configured")
    
    health_status["components"]["configuration"] = {
        "status": "warning" if config_issues else "healthy",
        "issues": config_issues,
        "spreadsheet_configured": bool(config.SPREADSHEET_ID),
        "auth_configured": bool(config.GEELARK_AUTH_TOKEN)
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
            "timestamp": datetime.now().isoformat()
        }
    )


if __name__ == "__main__":
    logger.info("Starting Geelark Automation System...")
    logger.info(f"API Host: {config.API_HOST}")
    logger.info(f"API Port: {config.API_PORT}")
    
    uvicorn.run(
        app,
        host=config.API_HOST,
        port=config.API_PORT,
        log_level=config.LOG_LEVEL.lower()
    )
