"""
Run Single Scheduled Task

This script creates a single GeeLark automation task with specified parameters.

Usage:
    python run_single_task.py

Example:
    Execution ID: 603271378203841208
    Phone Name: phone 110
    Phone ID: 539
    Scheduled Time: 2026-01-22 20:01
"""

import os
from datetime import datetime
from dotenv import load_dotenv
from geelark_api import GeeLarkAPI
from sheet_manager import GoogleSheetManager
import config
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


def parse_scheduled_time(time_str: str) -> int:
    """
    Parse scheduled time string to Unix timestamp
    
    Args:
        time_str: Time string like "2026-01-22 20:01" or "20:01" (today)
    
    Returns:
        Unix timestamp
    """
    try:
        if " " in time_str:
            # Full datetime: "2026-01-22 20:01"
            dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M")
        else:
            # Time only: "20:01" (use today)
            time_obj = datetime.strptime(time_str, "%H:%M")
            today = datetime.now().date()
            dt = datetime(today.year, today.month, today.day, time_obj.hour, time_obj.minute)
        
        return int(dt.timestamp())
    except Exception as e:
        logger.error(f"Failed to parse time: {e}")
        return None


def get_usernames_for_phone(account_id: int, count: int = 10) -> list:
    """
    Get available usernames from account's Google Sheet
    
    Args:
        account_id: Account number (1, 2, 3)
        count: Number of usernames to get
    
    Returns:
        List of usernames
    """
    account = config.GEELARK_ACCOUNTS[account_id - 1] if account_id <= len(config.GEELARK_ACCOUNTS) else None
    
    if not account:
        logger.error(f"Account {account_id} not found in config")
        return []
    
    try:
        sheet_manager = GoogleSheetManager(
            spreadsheet_id=account.get("spreadsheet_id"),
            credentials_path=config.CREDENTIALS_FILE
        )
        
        # Read available usernames (status = NEW)
        data = sheet_manager.read_usernames(
            sheet_name=account.get("sheet_name", "Sheet1"),
            status_filter="NEW"
        )
        
        usernames = [row["username"] for row in data[:count]]
        logger.info(f"Found {len(usernames)} available usernames from account {account_id}")
        return usernames
    
    except Exception as e:
        logger.error(f"Failed to get usernames: {e}")
        return []


def run_single_task(
    account_id: int,
    phone_id: str,
    phone_name: str,
    scheduled_time_str: str,
    tag_name: str = "Custom",
    usernames: list = None,
    usernames_count: int = 10
):
    """
    Create a single GeeLark task
    
    Args:
        account_id: Account number (1, 2, 3)
        phone_id: Phone ID (e.g., "539")
        phone_name: Phone name (e.g., "phone 110")
        scheduled_time_str: Scheduled time (e.g., "2026-01-22 20:01")
        tag_name: Tag name for task (default: "Custom")
        usernames: List of usernames (if None, will fetch from sheet)
        usernames_count: How many usernames to fetch if not provided
    """
    logger.info("=" * 70)
    logger.info("Run Single Scheduled Task")
    logger.info("=" * 70)
    
    # Get account config
    if account_id > len(config.GEELARK_ACCOUNTS):
        logger.error(f"Account {account_id} not found")
        return False
    
    account = config.GEELARK_ACCOUNTS[account_id - 1]
    
    logger.info(f"Account: {account_id}")
    logger.info(f"Phone ID: {phone_id}")
    logger.info(f"Phone Name: {phone_name}")
    logger.info(f"Scheduled Time: {scheduled_time_str}")
    logger.info(f"Tag: {tag_name}")
    
    # Initialize API
    api = GeeLarkAPI(
        api_key=account.get("api_key"),
        auth_token=account.get("auth_token"),
        app_id=account.get("app_id")
    )
    
    # Get flow ID
    flow_id = account.get("flow_id") or os.getenv("GEELARK_FLOW_ID")
    if not flow_id:
        logger.error("No flow ID configured")
        return False
    
    logger.info(f"Flow ID: {flow_id}")
    
    # Get usernames
    if not usernames:
        logger.info(f"Fetching {usernames_count} usernames from Google Sheet...")
        usernames = get_usernames_for_phone(account_id, usernames_count)
        
        if not usernames:
            logger.error("No usernames available")
            return False
    
    logger.info(f"Usernames: {len(usernames)}")
    
    # Upload usernames to phone remark
    logger.info("Uploading usernames to phone...")
    remark_result = api.upload_usernames_to_phone(
        phone_id=phone_id,
        usernames=usernames
    )
    
    if remark_result.get("success"):
        logger.info(f"✓ Uploaded {len(usernames)} usernames to phone remark")
    else:
        logger.warning(f"⚠ Could not upload usernames: {remark_result.get('error')}")
    
    # Parse scheduled time
    scheduled_timestamp = parse_scheduled_time(scheduled_time_str)
    if not scheduled_timestamp:
        logger.error("Invalid scheduled time format")
        return False
    
    # Create task
    task_name = f"[{tag_name}] Follow users + scroll + watch stories"
    logger.info(f"Creating task: {task_name}")
    
    task_result = api.create_custom_task(
        phone_id=phone_id,
        flow_id=flow_id,
        schedule_at=scheduled_timestamp,
        name=task_name
    )
    
    if not task_result.get("success"):
        logger.error(f"✗ Failed to create task: {task_result.get('error')}")
        return False
    
    task_id = task_result.get("task_id")
    logger.info(f"✓ Task created successfully!")
    logger.info(f"✓ Execution ID: {task_id}")
    
    # Mark usernames as USED in account sheet
    try:
        account_sheet = GoogleSheetManager(
            spreadsheet_id=account.get("spreadsheet_id"),
            credentials_path=config.CREDENTIALS_FILE
        )
        account_sheet.mark_usernames_used(
            sheet_name=account.get("sheet_name", "Sheet1"),
            usernames=usernames,
            phone_tag=f"{phone_name} ({tag_name})"
        )
        logger.info(f"✓ Marked {len(usernames)} usernames as USED in account sheet")
    except Exception as e:
        logger.warning(f"⚠ Could not mark usernames as USED: {e}")
    
    # Record in scheduled tasks sheet
    try:
        scheduled_tasks_sheet = GoogleSheetManager(
            spreadsheet_id=config.SCHEDULED_TASKS_SHEET_ID,
            credentials_path=config.CREDENTIALS_FILE
        )
        scheduled_tasks_sheet.record_scheduled_task(
            sheet_name=config.SCHEDULED_TASKS_SHEET_NAME,
            usernames=usernames,
            phone_tag=f"{phone_name} ({tag_name})",
            execution_id=task_id,
            cloud_phone_name=phone_name,
            scheduled_time=scheduled_time_str
        )
        logger.info(f"✓ Recorded task in scheduled tasks sheet")
    except Exception as e:
        logger.warning(f"⚠ Could not record to scheduled tasks sheet: {e}")
    
    logger.info("=" * 70)
    logger.info("✓ Task creation complete!")
    logger.info("=" * 70)
    
    return True


def main():
    """Main function - Interactive mode"""
    print("=" * 70)
    print("Run Single Scheduled Task")
    print("=" * 70)
    print()
    
    # Get inputs
    account_id = int(input("Account ID (1, 2, 3): ").strip())
    phone_id = input("Phone ID (e.g., 539): ").strip()
    phone_name = input("Phone Name (e.g., phone 110): ").strip()
    scheduled_time = input("Scheduled Time (e.g., 2026-01-22 20:01 or 20:01): ").strip()
    tag_name = input("Tag Name (default: Custom): ").strip() or "Custom"
    usernames_count = input("How many usernames? (default: 10): ").strip() or "10"
    usernames_count = int(usernames_count)
    
    print()
    
    # Run the task
    success = run_single_task(
        account_id=account_id,
        phone_id=phone_id,
        phone_name=phone_name,
        scheduled_time_str=scheduled_time,
        tag_name=tag_name,
        usernames_count=usernames_count
    )
    
    if success:
        print("\n✓ Task created successfully!")
    else:
        print("\n✗ Failed to create task")


if __name__ == "__main__":
    main()
