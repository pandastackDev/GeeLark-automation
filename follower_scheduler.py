"""
Follower Scheduler - Schedules Instagram follow tasks for GeeLark Cloud Phones

This module handles:
- Scheduling follow tasks for each account/tag
- Uploading usernames to phone environment variables
- Creating custom automation tasks that appear in GeeLark Logs
- Random time scheduling within time windows
- Atomic username reservation to prevent duplicate assignments
- TEST_MODE for safe testing

Usage:
    from follower_scheduler import FollowerScheduler
    scheduler = FollowerScheduler()
    scheduler.schedule_all_accounts()
"""
import os
import json
import random
import logging
import time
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
        
        # Safety configuration
        self.test_mode = config.TEST_MODE
        self.test_phone_count = config.TEST_PHONE_COUNT
        self.usernames_per_phone = config.USERNAMES_PER_PHONE
        self.min_schedule_interval = config.MIN_SCHEDULE_INTERVAL_SECONDS
        
        # Initialize sheet manager for scheduled tasks tracking
        self.scheduled_tasks_sheet = GoogleSheetManager(
            config.SCHEDULED_TASKS_SHEET_ID,
            self.credentials_file
        )
        
        if self.test_mode:
            logger.warning("⚠️  TEST MODE ENABLED - Will only process {} phone(s)".format(self.test_phone_count))
        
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
    
    def get_usernames_from_sheet(self, spreadsheet_id: str, sheet_name: str, count: int) -> List[Dict]:
        """
        Get NEW usernames from Google Sheet (no header structure)
        
        Sheet structure:
        Column A: Username
        Column B: Status (NEW/PENDING/USED)
        
        Args:
            spreadsheet_id: Google Sheet ID
            sheet_name: Sheet/tab name
            count: Number of usernames to get
            
        Returns:
            List of dicts with 'username', 'row', 'status'
        """
        try:
            sheet_manager = GoogleSheetManager(spreadsheet_id, self.credentials_file)
            usernames = sheet_manager.get_new_usernames(sheet_name, count)
            
            logger.info(f"Loaded {len(usernames)} NEW usernames from {sheet_name}")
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
        
        # Get tags for this account
        tags = account_config.get("tags", [])
        
        if not tags:
            logger.warning(f"No tags configured for account {account_id}")
            return []
        
        account_tasks = []
        
        # Initialize account sheet manager for username operations
        account_sheet = GoogleSheetManager(
            spreadsheet_id=account_config.get("spreadsheet_id"),
            credentials_path=self.credentials_file
        )
        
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
            
            # Apply TEST_MODE phone limit
            if self.test_mode and len(phones) > self.test_phone_count:
                original_count = len(phones)
                phones = phones[:self.test_phone_count]
                logger.warning(f"⚠️  TEST MODE: Limited to {len(phones)} phones (from {original_count})")
            
            # Parse time window
            start_hour, end_hour = self.parse_time_window(time_window)
            
            # Enforce USERNAMES_PER_PHONE (typically 1 for safety)
            usernames_per_phone = self.usernames_per_phone
            
            logger.info(f"Usernames per phone: {usernames_per_phone} (fixed)")
            
            # Schedule each phone
            for phone_idx, phone in enumerate(phones):
                phone_id = phone.get("id")
                phone_name = phone.get("serialName") or phone.get("name", "Unknown")
                
                logger.info(f"\n  📱 {phone_name} ({phone_id})")
                
                # STEP 1: Get NEW username from account sheet
                username_data_list = account_sheet.get_new_usernames(
                    sheet_name=account_config.get("sheet_name", "Sheet1"),
                    count=self.usernames_per_phone
                )
                
                if not username_data_list:
                    logger.error(f"     ✗ No NEW usernames available")
                    continue
                
                username_data = username_data_list[0]  # Get first username
                username = username_data["username"]
                username_row = username_data["row"]
                
                logger.info(f"     Username assigned: {username} (Row {username_row})")
                
                # STEP 2: Mark username as PENDING in account sheet
                try:
                    account_sheet.update_username_status(
                        sheet_name=account_config.get("sheet_name", "Sheet1"),
                        row_number=username_row,
                        new_status="PENDING"
                    )
                    logger.info(f"     ✓ Marked username as PENDING in account sheet")
                except Exception as e:
                    logger.error(f"     ✗ Failed to mark PENDING: {e}")
                    continue
                
                # STEP 3: Upload username to phone's remark field (for ${_ENV_REMARK_})
                remark_result = api.upload_usernames_to_phone(
                    phone_id=phone_id,
                    usernames=[username]
                )
                
                if not remark_result.get("success"):
                    logger.error(f"     ✗ Failed to upload username: {remark_result.get('error')}")
                    # Rollback: Mark username back as NEW
                    account_sheet.update_username_status(
                        sheet_name=account_config.get("sheet_name", "Sheet1"),
                        row_number=username_row,
                        new_status="NEW"
                    )
                    continue
                
                logger.info(f"     ✓ Uploaded username to phone remark")
                
                # STEP 4: Get scheduled time
                scheduled_time = self.get_random_time_in_window(schedule_date, start_hour, end_hour)
                scheduled_str = datetime.fromtimestamp(scheduled_time).strftime('%Y-%m-%d %H:%M')
                
                logger.info(f"     Scheduled for: {scheduled_str}")
                
                # STEP 5: Create the GeeLark task
                task_name = f"[{tag_name}] Follow {username}"
                
                if self.test_mode:
                    logger.warning(f"     ⚠️  TEST MODE: Creating task (verify in GeeLark Logs)")
                
                task_result = api.create_custom_task(
                    phone_id=phone_id,
                    flow_id=account_flow_id,
                    schedule_at=scheduled_time,
                    name=task_name
                )
                
                if not task_result.get("success"):
                    logger.error(f"     ✗ Task creation failed: {task_result.get('error')}")
                    # Rollback: Mark username back as NEW
                    account_sheet.update_username_status(
                        sheet_name=account_config.get("sheet_name", "Sheet1"),
                        row_number=username_row,
                        new_status="NEW"
                    )
                    continue
                
                task_id = task_result.get("task_id")
                logger.info(f"     ✓ Task created - ID: {task_id}")
                
                # STEP 6: Update username status to USED in account sheet
                try:
                    account_sheet.update_username_status(
                        sheet_name=account_config.get("sheet_name", "Sheet1"),
                        row_number=username_row,
                        new_status="USED"
                    )
                    logger.info(f"     ✓ Marked username as USED in account sheet")
                except Exception as e:
                    logger.warning(f"     ⚠ Could not mark username as USED: {e}")
                
                # STEP 7: Log to Scheduled Tasks Daily sheet
                try:
                    self.scheduled_tasks_sheet.log_scheduled_task(
                        phone_id=phone_id,
                        date=datetime.now().strftime('%Y-%m-%d'),
                        time_utc=scheduled_str.split(' ')[1] if ' ' in scheduled_str else scheduled_str,
                        phone_tag=tag_name,
                        username=username,
                        account_id=str(account_id),
                        automation_id="follow_usernames_task",
                        status="PENDING",
                        task_id=task_id
                    )
                    logger.info(f"     ✓ Logged to scheduled tasks sheet")
                except Exception as e:
                    logger.warning(f"     ⚠ Could not log to scheduled tasks sheet: {e}")
                
                # Store task info
                task_info = {
                    "task_id": task_id,
                    "account_id": account_id,
                    "phone_id": phone_id,
                    "phone_name": phone_name,
                    "tag": tag_name,
                    "scheduled_at": scheduled_time,
                    "scheduled_str": scheduled_str,
                    "username": username,
                    "username_row": username_row
                }
                account_tasks.append(task_info)
                self.created_tasks.append(task_info)
                
                # Add delay between tasks to avoid rate limiting
                if phone_idx < len(phones) - 1:
                    time.sleep(self.min_schedule_interval)
                    logger.debug(f"     Waiting {self.min_schedule_interval}s before next task...")
        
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
        if self.test_mode:
            logger.warning("⚠️  TEST MODE was active - Limited phone processing")
        logger.info(f"Total tasks created: {len(self.created_tasks)}")
        total_usernames = len(self.created_tasks)  # One username per task
        logger.info(f"Total usernames assigned: {total_usernames}")
        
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
