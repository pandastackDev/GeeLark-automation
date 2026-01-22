"""
Follower Scheduler - Schedules Instagram follow tasks for GeeLark Cloud Phones

This module handles:
- Scheduling follow tasks for each account/tag
- Uploading usernames to phone environment variables
- Creating custom automation tasks that appear in GeeLark Logs
- Random time scheduling within time windows

Usage:
    from follower_scheduler import FollowerScheduler
    scheduler = FollowerScheduler()
    scheduler.schedule_all_accounts()
"""
import os
import json
import random
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import config
from geelark_api import GeeLarkAPI
from sheet_manager import GoogleSheetManager

logger = logging.getLogger(__name__)


class FollowerScheduler:
    """
    Schedules Instagram follow tasks for GeeLark cloud phones
    
    Workflow:
    1. For each GeeLark account
    2. For each tag in the account
    3. Get phones with that tag
    4. Get usernames from Google Sheet
    5. Upload usernames to phone environment (for envRandom)
    6. Schedule custom task (appears in GeeLark Logs)
    """
    
    def __init__(self):
        """Initialize the follower scheduler"""
        self.flow_id = os.getenv("GEELARK_FLOW_ID", "")
        self.credentials_file = config.CREDENTIALS_FILE
        self.created_tasks = []
        
        # Initialize sheet manager for scheduled tasks tracking
        self.scheduled_tasks_sheet = GoogleSheetManager(
            config.SCHEDULED_TASKS_SHEET_ID,
            self.credentials_file
        )
        
    def get_random_time_in_window(self, base_date, start_hour: int, end_hour: int) -> int:
        """
        Get random timestamp within time window
        
        Args:
            base_date: Date object for scheduling
            start_hour: Start hour (0-23)
            end_hour: End hour (0-23), can be < start for overnight windows
            
        Returns:
            Unix timestamp
        """
        # Handle overnight windows (e.g., 23-01)
        if end_hour <= start_hour:
            # Pick either before midnight or after midnight
            if random.random() < 0.5:
                # Before midnight
                hour = random.randint(start_hour, 23)
            else:
                # After midnight (next day)
                hour = random.randint(0, end_hour - 1)
                base_date = base_date + timedelta(days=1)
        else:
            hour = random.randint(start_hour, end_hour - 1)
        
        minute = random.randint(0, 59)
        
        dt = datetime(base_date.year, base_date.month, base_date.day, hour, minute)
        return int(dt.timestamp())
    
    def parse_time_window(self, window_str: str) -> Tuple[int, int]:
        """Parse '18-21' to (18, 21)"""
        parts = window_str.split("-")
        return int(parts[0]), int(parts[1])
    
    def get_usernames_from_sheet(self, spreadsheet_id: str, sheet_name: str) -> List[str]:
        """
        Get unused usernames from Google Sheet
        
        Looks for usernames with status = NEW, empty status, or no status column.
        If no 'status' column exists, all usernames are considered available.
        
        Args:
            spreadsheet_id: Google Sheet ID
            sheet_name: Sheet/tab name
            
        Returns:
            List of usernames
        """
        try:
            sheet_manager = GoogleSheetManager(spreadsheet_id, self.credentials_file)
            
            # Read all data from the sheet
            data = sheet_manager.read_sheet_with_service_account(self.credentials_file, sheet_name)
            
            if not data:
                logger.warning("No data found in sheet")
                return []
            
            # Check if 'status' column exists
            first_row = data[0] if data else {}
            has_status_column = 'status' in first_row or 'Status' in first_row
            
            # Extract usernames
            usernames = []
            for row in data:
                # If status column exists, only get NEW or empty status
                if has_status_column:
                    status = str(row.get("status", row.get("Status", ""))).strip().upper()
                    if status and status not in ["NEW", ""]:
                        continue  # Skip USED, RESERVED, etc.
                
                # Get username from various possible column names
                username = None
                for key in ["username", "Username", "USERNAME", "user", "User"]:
                    if key in row and row[key]:
                        username = row[key]
                        break
                
                # If no named column found, try first column
                if not username and row:
                    values = [v for v in row.values() if v]
                    if values:
                        username = values[0]
                
                if username:
                    username = str(username).strip()
                    if username.startswith("@"):
                        username = username[1:]
                    # Skip header-like values
                    if username and username.lower() not in ["username", "user", ""]:
                        usernames.append(username)
            
            logger.info(f"Loaded {len(usernames)} available usernames from Google Sheet")
            return usernames
            
        except Exception as e:
            logger.error(f"Failed to load usernames from sheet: {e}")
            return []
    
    def schedule_for_account(
        self,
        account_id: int,
        account_config: Dict,
        schedule_date: datetime = None
    ) -> List[Dict]:
        """
        Schedule follow tasks for a single GeeLark account
        
        Args:
            account_id: Account index (1-based)
            account_config: Account configuration dict
            schedule_date: Date to schedule for (default: tomorrow)
            
        Returns:
            List of created task info
        """
        if schedule_date is None:
            schedule_date = datetime.now().date() + timedelta(days=1)
        
        logger.info(f"\n{'='*60}")
        logger.info(f"Processing Account {account_id}: {account_config.get('app_id')}")
        logger.info(f"{'='*60}")
        
        # Check flow ID - prefer per-account flow_id, fallback to global
        account_flow_id = account_config.get("flow_id") or self.flow_id
        if not account_flow_id:
            logger.error(f"Missing flow ID for account {account_id}")
            logger.error("Set GEELARK_FLOW_ID or GEELARK{i}_FLOW_ID in .env")
            logger.error("Run: python get_flow_id.py to find your flow ID")
            return []
        
        logger.info(f"Using Flow ID: {account_flow_id}")
        
        # Initialize API for this account
        api = GeeLarkAPI(
            api_key=account_config.get("api_key"),
            auth_token=account_config.get("auth_token"),
            app_id=account_config.get("app_id")
        )
        
        # Get usernames from Google Sheet
        usernames = self.get_usernames_from_sheet(
            spreadsheet_id=account_config.get("spreadsheet_id"),
            sheet_name=account_config.get("sheet_name", "Sheet1")
        )
        
        if not usernames:
            logger.warning(f"No usernames found for account {account_id}")
            return []
        
        logger.info(f"Usernames available: {len(usernames)}")
        
        # Get tags for this account
        tags = account_config.get("tags", [])
        
        if not tags:
            logger.warning(f"No tags configured for account {account_id}")
            return []
        
        account_tasks = []
        username_idx = 0
        
        # Process each tag
        for tag_config in tags:
            tag_name = tag_config.get("name")
            time_window = tag_config.get("window", "18-21")
            
            logger.info(f"\n--- Tag: {tag_name} (Window: {time_window}) ---")
            
            # Get phones with this tag
            phones = api.get_phones_by_tag(tag_name)
            
            if not phones:
                logger.warning(f"No phones found with tag '{tag_name}'")
                continue
            
            logger.info(f"Phones with tag '{tag_name}': {len(phones)}")
            
            # Parse time window
            start_hour, end_hour = self.parse_time_window(time_window)
            
            # Calculate usernames per phone
            remaining_usernames = len(usernames) - username_idx
            usernames_per_phone = max(1, remaining_usernames // len(phones))
            
            logger.info(f"Usernames per phone: ~{usernames_per_phone}")
            
            # Schedule each phone
            for phone in phones:
                if username_idx >= len(usernames):
                    logger.warning("No more usernames available")
                    break
                
                phone_id = phone.get("id")
                phone_name = phone.get("serialName") or phone.get("name", "Unknown")
                
                # Get usernames for this phone
                phone_usernames = usernames[username_idx:username_idx + usernames_per_phone]
                username_idx += usernames_per_phone
                
                if not phone_usernames:
                    continue
                
                logger.info(f"\n  📱 {phone_name} ({phone_id})")
                logger.info(f"     Usernames: {len(phone_usernames)}")
                
                # Upload usernames to phone's remark field (for ${_ENV_REMARK_})
                remark_result = api.upload_usernames_to_phone(
                    phone_id=phone_id,
                    usernames=phone_usernames
                )
                
                if remark_result.get("success"):
                    logger.info(f"     ✓ Uploaded {len(phone_usernames)} usernames to phone remark")
                else:
                    logger.warning(f"     ⚠ Could not upload usernames: {remark_result.get('error')}")
                    # Continue anyway - phone might already have usernames
                
                # Get scheduled time
                scheduled_time = self.get_random_time_in_window(schedule_date, start_hour, end_hour)
                scheduled_str = datetime.fromtimestamp(scheduled_time).strftime('%Y-%m-%d %H:%M')
                
                logger.info(f"     Scheduled: {scheduled_str}")
                
                # Create the task
                task_name = f"[{tag_name}] Follow users + scroll + watch stories"
                
                task_result = api.create_custom_task(
                    phone_id=phone_id,
                    flow_id=account_flow_id,  # Use account-specific flow ID
                    schedule_at=scheduled_time,
                    name=task_name
                )
                
                if task_result.get("success"):
                    task_id = task_result.get("task_id")
                    logger.info(f"     ✓ Task ID: {task_id}")
                    
                    # Record scheduled task with assigned usernames in SCHEDULED_TASKS_SHEET
                    try:
                        self.scheduled_tasks_sheet.mark_usernames_used(
                            sheet_name=config.SCHEDULED_TASKS_SHEET_NAME,
                            usernames=phone_usernames,
                            phone_tag=f"{phone_name} ({tag_name})"
                        )
                        logger.info(f"     ✓ Recorded {len(phone_usernames)} usernames to scheduled tasks sheet")
                    except Exception as e:
                        logger.warning(f"     ⚠ Could not record to scheduled tasks sheet: {e}")
                    
                    task_info = {
                        "task_id": task_id,
                        "account_id": account_id,
                        "phone_id": phone_id,
                        "phone_name": phone_name,
                        "tag": tag_name,
                        "scheduled_at": scheduled_time,
                        "scheduled_str": scheduled_str,
                        "usernames_count": len(phone_usernames),
                        "usernames": phone_usernames
                    }
                    account_tasks.append(task_info)
                    self.created_tasks.append(task_info)
                else:
                    logger.error(f"     ✗ Failed: {task_result.get('error')}")
        
        logger.info(f"\n✓ Created {len(account_tasks)} tasks for account {account_id}")
        return account_tasks
    
    def schedule_all_accounts(self, schedule_date: datetime = None) -> List[Dict]:
        """
        Schedule follow tasks for all configured GeeLark accounts
        
        Args:
            schedule_date: Date to schedule for (default: tomorrow)
            
        Returns:
            List of all created tasks
        """
        logger.info("=" * 70)
        logger.info("Instagram Follow Task Scheduler")
        logger.info(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("=" * 70)
        
        if not config.GEELARK_ACCOUNTS:
            logger.error("No GeeLark accounts configured in .env")
            return []
        
        logger.info(f"Accounts to process: {len(config.GEELARK_ACCOUNTS)}")
        
        self.created_tasks = []
        
        for account_id, account_config in enumerate(config.GEELARK_ACCOUNTS, 1):
            try:
                self.schedule_for_account(account_id, account_config, schedule_date)
            except Exception as e:
                logger.error(f"Error processing account {account_id}: {e}")
                import traceback
                logger.debug(traceback.format_exc())
                continue
        
        # Summary
        logger.info("\n" + "=" * 70)
        logger.info("SUMMARY")
        logger.info("=" * 70)
        logger.info(f"Total tasks created: {len(self.created_tasks)}")
        
        # Group by account
        by_account = {}
        for task in self.created_tasks:
            acc_id = task.get("account_id")
            if acc_id not in by_account:
                by_account[acc_id] = []
            by_account[acc_id].append(task)
        
        for acc_id, tasks in sorted(by_account.items()):
            logger.info(f"  Account {acc_id}: {len(tasks)} tasks")
        
        logger.info(f"\n👉 Check GeeLark > Automation > Logs to see scheduled tasks")
        logger.info("\n" + "=" * 70)
        logger.info(f"Completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("=" * 70)
        
        return self.created_tasks
    
    def save_tasks_to_file(self, filepath: str = None) -> str:
        """
        Save created tasks to JSON file
        
        Args:
            filepath: Output file path (default: auto-generated)
            
        Returns:
            Path to saved file
        """
        if filepath is None:
            os.makedirs("logs", exist_ok=True)
            filepath = f"logs/follow_tasks_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        with open(filepath, "w") as f:
            json.dump({
                "created_at": datetime.now().isoformat(),
                "total_tasks": len(self.created_tasks),
                "tasks": self.created_tasks
            }, f, indent=2)
        
        logger.info(f"Tasks saved to: {filepath}")
        return filepath
    
    def query_task_statuses(self, task_ids: List[str] = None) -> Dict:
        """
        Query status of created tasks
        
        Args:
            task_ids: List of task IDs (default: all created tasks)
            
        Returns:
            Query result with task statuses
        """
        if task_ids is None:
            task_ids = [t["task_id"] for t in self.created_tasks]
        
        if not task_ids:
            return {"success": False, "error": "No tasks to query"}
        
        # Use first account's API to query (tasks are account-specific but query might work)
        if not config.GEELARK_ACCOUNTS:
            return {"success": False, "error": "No accounts configured"}
        
        account = config.GEELARK_ACCOUNTS[0]
        api = GeeLarkAPI(
            api_key=account.get("api_key"),
            auth_token=account.get("auth_token"),
            app_id=account.get("app_id")
        )
        
        return api.query_tasks(task_ids[:100])


def run_scheduler():
    """
    Main function to run the follower scheduler
    Called from command line or main.py
    """
    scheduler = FollowerScheduler()
    tasks = scheduler.schedule_all_accounts()
    
    if tasks:
        scheduler.save_tasks_to_file()
        
        # Query and display statuses
        logger.info("\n--- Querying Task Statuses ---")
        result = scheduler.query_task_statuses()
        
        if result.get("success"):
            # Find API instance to print
            if config.GEELARK_ACCOUNTS:
                account = config.GEELARK_ACCOUNTS[0]
                api = GeeLarkAPI(
                    api_key=account.get("api_key"),
                    auth_token=account.get("auth_token"),
                    app_id=account.get("app_id")
                )
                api.print_tasks_table(result.get("tasks", []))
    
    return tasks


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    run_scheduler()
