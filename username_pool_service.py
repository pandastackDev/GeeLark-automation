"""
Username Pool Service - API for managing username distribution
"""
from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from datetime import datetime
import logging
from sheet_manager import GoogleSheetManager
import config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["usernames"])


class UsernamePoolManager:
    """Manages username pool operations"""
    
    def __init__(self):
        self.sheet_manager = None
        self.sheet_name = config.SHEET_NAME
    
    def _ensure_sheet_manager(self):
        """Lazy initialization of sheet manager"""
        if self.sheet_manager is None:
            self.sheet_manager = GoogleSheetManager(
                spreadsheet_id=config.SPREADSHEET_ID,
                credentials_path=config.CREDENTIALS_FILE
            )
    
    def fetch_usernames(self, count: int, phone_tag: str, job_id: Optional[str] = None) -> dict:
        """
        Fetch usernames and mark them as used
        
        Args:
            count: Number of usernames to fetch
            phone_tag: Phone tag requesting usernames
            job_id: Optional job identifier
        
        Returns:
            Dictionary with usernames and metadata
        """
        try:
            self._ensure_sheet_manager()
            
            # Read available usernames (status = NEW)
            available = self.sheet_manager.read_usernames(self.sheet_name, status_filter="NEW")
            
            if len(available) < count:
                return {
                    "status": "partial",
                    "message": f"Only {len(available)} usernames available (requested {count})",
                    "usernames": [row['username'] for row in available[:count]],
                    "count": len(available),
                    "phoneTag": phone_tag,
                    "timestamp": datetime.now().isoformat()
                }
            
            # Get requested count
            selected = available[:count]
            usernames = [row['username'] for row in selected]
            
            # Mark as USED
            success = self.sheet_manager.mark_usernames_used(
                self.sheet_name,
                usernames,
                phone_tag
            )
            
            if not success:
                logger.warning(f"Failed to mark usernames as used for {phone_tag}")
            
            return {
                "status": "success",
                "usernames": usernames,
                "count": len(usernames),
                "phoneTag": phone_tag,
                "jobId": job_id,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error fetching usernames: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    def get_pool_status(self) -> dict:
        """Get current status of username pool"""
        try:
            self._ensure_sheet_manager()
            stats = self.sheet_manager.get_sheet_stats(self.sheet_name)
            return {
                "status": "success",
                "stats": stats,
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error getting pool status: {e}")
            raise HTTPException(status_code=500, detail=str(e))


# Initialize manager
pool_manager = UsernamePoolManager()


@router.get("/usernames")
def get_usernames(
    count: int = Query(10, ge=1, le=100, description="Number of usernames to fetch"),
    phoneTag: str = Query(..., description="Phone tag requesting usernames"),
    jobId: Optional[str] = Query(None, description="Optional job identifier")
):
    """
    Fetch usernames for Geelark automation
    
    This endpoint is called by Geelark automation to get fresh usernames.
    Returns usernames and immediately marks them as USED to prevent duplicates.
    """
    logger.info(f"Username request: count={count}, phoneTag={phoneTag}, jobId={jobId}")
    
    result = pool_manager.fetch_usernames(count, phoneTag, jobId)
    return result


@router.get("/pool/status")
def get_pool_status():
    """
    Get current status of the username pool
    
    Returns statistics about available, used, and reserved usernames.
    """
    return pool_manager.get_pool_status()


@router.get("/pool/health")
def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "username_pool",
        "timestamp": datetime.now().isoformat()
    }
