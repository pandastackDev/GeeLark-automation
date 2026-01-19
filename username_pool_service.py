"""
Username Pool Service - API for managing username distribution (multi-account support)
"""
from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional, Dict
from datetime import datetime
import logging
import sqlite3
from sheet_manager import GoogleSheetManager
import config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["usernames"])


class UsernamePoolManager:
    """Manages username pool operations for multiple accounts"""
    
    def __init__(self):
        self.sheet_managers: Dict[int, GoogleSheetManager] = {}
        self.db_path = config.DATABASE_PATH
    
    def _get_account_for_phone_tag(self, phone_tag: str) -> Optional[Dict]:
        """
        Find which account a phone tag belongs to by querying the database
        
        Args:
            phone_tag: Phone tag to look up
        
        Returns:
            Account dict with spreadsheet_id and sheet_name, or None if not found
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Try to find account_id from execution_logs
            cursor.execute(
                "SELECT account_id FROM execution_logs WHERE phoneTag = ? ORDER BY created_at DESC LIMIT 1",
                (phone_tag,)
            )
            result = cursor.fetchone()
            
            if result:
                account_id = result[0]
                if account_id and 1 <= account_id <= len(config.GEELARK_ACCOUNTS):
                    account = config.GEELARK_ACCOUNTS[account_id - 1]
                    conn.close()
                    return account
            
            # Try to find from phone_tags table
            cursor.execute(
                "SELECT account_id FROM phone_tags WHERE tag = ? LIMIT 1",
                (phone_tag,)
            )
            result = cursor.fetchone()
            
            if result and result[0]:
                account_id = result[0]
                if 1 <= account_id <= len(config.GEELARK_ACCOUNTS):
                    account = config.GEELARK_ACCOUNTS[account_id - 1]
                    conn.close()
                    return account
            
            conn.close()
            
            # Fallback: try to match phone_tag with any account's phones
            # This is a best-effort approach if database doesn't have the mapping yet
            for account in config.GEELARK_ACCOUNTS:
                # Could implement phone tag matching logic here if needed
                pass
            
            # Default to first account if no match found
            if config.GEELARK_ACCOUNTS:
                logger.warning(f"Could not determine account for phone_tag {phone_tag}, using first account")
                return config.GEELARK_ACCOUNTS[0]
            
            return None
            
        except Exception as e:
            logger.error(f"Error finding account for phone_tag {phone_tag}: {e}")
            # Default to first account on error
            if config.GEELARK_ACCOUNTS:
                return config.GEELARK_ACCOUNTS[0]
            return None
    
    def _get_sheet_manager(self, account: Dict) -> GoogleSheetManager:
        """
        Get or create sheet manager for an account
        
        Args:
            account: Account configuration dict
        
        Returns:
            GoogleSheetManager instance for this account
        """
        # Use account index as key
        account_idx = config.GEELARK_ACCOUNTS.index(account) + 1
        
        if account_idx not in self.sheet_managers:
            self.sheet_managers[account_idx] = GoogleSheetManager(
                spreadsheet_id=account['spreadsheet_id'],
                credentials_path=config.CREDENTIALS_FILE
            )
            logger.info(f"Initialized sheet manager for account {account_idx} (sheet: {account['spreadsheet_id']})")
        
        return self.sheet_managers[account_idx]
    
    def fetch_usernames(self, count: int, phone_tag: str, job_id: Optional[str] = None) -> dict:
        """
        Fetch usernames and mark them as used (multi-account support)
        
        Args:
            count: Number of usernames to fetch
            phone_tag: Phone tag requesting usernames
            job_id: Optional job identifier
        
        Returns:
            Dictionary with usernames and metadata
        """
        try:
            # Find which account this phone tag belongs to
            account = self._get_account_for_phone_tag(phone_tag)
            
            if not account:
                raise HTTPException(
                    status_code=404,
                    detail=f"No account found for phone_tag {phone_tag}"
                )
            
            # Get the correct sheet manager for this account
            sheet_manager = self._get_sheet_manager(account)
            sheet_name = account.get('sheet_name', 'Usernames')
            
            logger.info(f"Fetching usernames for {phone_tag} from account {config.GEELARK_ACCOUNTS.index(account) + 1} (sheet: {sheet_name})")
            
            # Read available usernames (status = NEW)
            available = sheet_manager.read_usernames(sheet_name, status_filter="NEW")
            
            if len(available) < count:
                return {
                    "status": "partial",
                    "message": f"Only {len(available)} usernames available (requested {count})",
                    "usernames": [row['username'] for row in available[:count]],
                    "count": len(available),
                    "phoneTag": phone_tag,
                    "account_id": config.GEELARK_ACCOUNTS.index(account) + 1,
                    "timestamp": datetime.now().isoformat()
                }
            
            # Get requested count
            selected = available[:count]
            usernames = [row['username'] for row in selected]
            
            # Mark as USED
            success = sheet_manager.mark_usernames_used(
                sheet_name,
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
                "account_id": config.GEELARK_ACCOUNTS.index(account) + 1,
                "jobId": job_id,
                "timestamp": datetime.now().isoformat()
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error fetching usernames: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    def get_pool_status(self, account_id: Optional[int] = None) -> dict:
        """
        Get current status of username pool(s)
        
        Args:
            account_id: Optional account ID. If None, returns status for all accounts
        """
        try:
            if account_id:
                # Return status for specific account
                if 1 <= account_id <= len(config.GEELARK_ACCOUNTS):
                    account = config.GEELARK_ACCOUNTS[account_id - 1]
                    sheet_manager = self._get_sheet_manager(account)
                    sheet_name = account.get('sheet_name', 'Usernames')
                    stats = sheet_manager.get_sheet_stats(sheet_name)
                    return {
                        "status": "success",
                        "account_id": account_id,
                        "stats": stats,
                        "timestamp": datetime.now().isoformat()
                    }
                else:
                    raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
            else:
                # Return status for all accounts
                all_stats = {}
                for idx, account in enumerate(config.GEELARK_ACCOUNTS):
                    account_id = idx + 1
                    sheet_manager = self._get_sheet_manager(account)
                    sheet_name = account.get('sheet_name', 'Usernames')
                    stats = sheet_manager.get_sheet_stats(sheet_name)
                    all_stats[f"account_{account_id}"] = {
                        "account_id": account_id,
                        "spreadsheet_id": account['spreadsheet_id'],
                        "sheet_name": sheet_name,
                        "stats": stats
                    }
                
                return {
                    "status": "success",
                    "accounts": all_stats,
                    "total_accounts": len(config.GEELARK_ACCOUNTS),
                    "timestamp": datetime.now().isoformat()
                }
        except HTTPException:
            raise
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
def get_pool_status(accountId: Optional[int] = Query(None, description="Optional account ID to get status for specific account")):
    """
    Get current status of the username pool(s)
    
    Returns statistics about available, used, and reserved usernames.
    If accountId is provided, returns status for that account only.
    Otherwise, returns status for all accounts.
    """
    return pool_manager.get_pool_status(account_id=accountId)


@router.get("/pool/health")
def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "username_pool",
        "timestamp": datetime.now().isoformat()
    }
