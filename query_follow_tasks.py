"""
Query Follow Tasks - Check status of scheduled follow tasks

This script queries the GeeLark API to check the status of 
previously scheduled follow tasks.

Usage:
    python query_follow_tasks.py
    python query_follow_tasks.py --file logs/follow_tasks_20250120.json

Status Codes:
    1 = Waiting
    2 = In progress  
    3 = Completed
    4 = Failed
    7 = Cancelled
"""
import os
import sys
import json
import argparse
import logging
from datetime import datetime
from glob import glob

import config
from geelark_api import GeeLarkAPI, TaskStatus
from sheet_manager import GoogleSheetManager

logger = logging.getLogger(__name__)


def load_tasks_from_file(filepath: str) -> list:
    """Load tasks from JSON file"""
    with open(filepath, "r") as f:
        data = json.load(f)
    return data.get("tasks", [])


def find_latest_task_file() -> str:
    """Find the most recent task file in logs directory"""
    pattern = "logs/follow_tasks_*.json"
    files = glob(pattern)
    if not files:
        return None
    return max(files, key=os.path.getmtime)


def query_all_tasks(tasks: list) -> dict:
    """
    Query status for all tasks
    
    Returns:
        Dict mapping account_id -> task statuses
    """
    # Group tasks by account
    by_account = {}
    for task in tasks:
        acc_id = task.get("account_id", 1)
        if acc_id not in by_account:
            by_account[acc_id] = []
        by_account[acc_id].append(task)
    
    results = {}
    
    for acc_idx, (acc_id, acc_tasks) in enumerate(by_account.items()):
        if acc_idx >= len(config.GEELARK_ACCOUNTS):
            logger.warning(f"No config for account {acc_id}")
            continue
        
        account = config.GEELARK_ACCOUNTS[acc_idx]
        api = GeeLarkAPI(
            api_key=account.get("api_key"),
            auth_token=account.get("auth_token"),
            app_id=account.get("app_id")
        )
        
        # Get task IDs for this account
        task_ids = [t["task_id"] for t in acc_tasks if t.get("task_id")]
        
        if not task_ids:
            continue
        
        logger.info(f"\nQuerying {len(task_ids)} tasks for account {acc_id}...")
        
        # Query in batches of 100
        all_status = []
        for i in range(0, len(task_ids), 100):
            batch = task_ids[i:i+100]
            result = api.query_tasks(batch)
            
            if result.get("success"):
                all_status.extend(result.get("tasks", []))
            else:
                logger.error(f"Query failed: {result.get('error')}")
        
        results[acc_id] = {
            "tasks": all_status,
            "api": api  # Keep reference for printing
        }
    
    return results


def print_summary(results: dict):
    """Print status summary"""
    print("\n" + "=" * 80)
    print("TASK STATUS SUMMARY")
    print("=" * 80)
    
    total_by_status = {
        "waiting": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
        "cancelled": 0
    }
    
    for acc_id, data in results.items():
        tasks = data.get("tasks", [])
        api = data.get("api")
        
        print(f"\n--- Account {acc_id} ({len(tasks)} tasks) ---")
        
        if api and tasks:
            api.print_tasks_table(tasks)
        
        # Count by status
        for task in tasks:
            status = task.get("runStatus")
            if status == TaskStatus.WAITING:
                total_by_status["waiting"] += 1
            elif status == TaskStatus.IN_PROGRESS:
                total_by_status["running"] += 1
            elif status == TaskStatus.COMPLETED:
                total_by_status["completed"] += 1
            elif status == TaskStatus.FAILED:
                total_by_status["failed"] += 1
            elif status == TaskStatus.CANCELLED:
                total_by_status["cancelled"] += 1
    
    # Print overall summary
    print("\n" + "=" * 80)
    print("OVERALL STATUS:")
    print(f"  ⏳ Waiting:    {total_by_status['waiting']}")
    print(f"  🔄 Running:    {total_by_status['running']}")
    print(f"  ✅ Completed:  {total_by_status['completed']}")
    print(f"  ❌ Failed:     {total_by_status['failed']}")
    print(f"  🚫 Cancelled:  {total_by_status['cancelled']}")
    print("=" * 80)

def sync_task_statuses(tasks: list = None, dry_run: bool = False):
    """
    Scan the Scheduled Tasks sheet for PENDING rows, query GeeLark for each `task_id`,
    and update the Scheduled Tasks row status and the account username pool accordingly.

    Dry-run mode will only print planned actions.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logger.info("Starting scheduled tasks status sync (dry_run=%s)", dry_run)

    # Initialize sheet manager for scheduled tasks
    sched_mgr = None
    try:
        sched_mgr = GoogleSheetManager(config.SCHEDULED_TASKS_SHEET_ID, config.CREDENTIALS_FILE)
    except Exception as e:
        logger.error(f"Failed to init scheduled tasks sheet manager: {e}")
        return

    # If tasks provided (from logs file), use them to find username and account mapping
    updates = 0

    if tasks:
        logger.info(f"Using {len(tasks)} tasks from log file to reconcile sheet rows")

        # Read scheduled tasks once for lookup
        try:
            sheet_res = sched_mgr.service.spreadsheets().values().get(
                spreadsheetId=sched_mgr.spreadsheet_id,
                range=f"{config.SCHEDULED_TASKS_SHEET_NAME}!A:H"
            ).execute()
            sheet_values = sheet_res.get('values', [])
        except Exception as e:
            logger.error(f"Failed to read scheduled tasks sheet for lookup: {e}")
            return

        # Build index: map (username.lower(), account_id_str) -> row_number
        lookup = {}
        for i, row in enumerate(sheet_values, start=1):
            uname = (row[4].strip() if len(row) > 4 and row[4] else "").strip()
            acc = (row[5].strip() if len(row) > 5 and row[5] else "").strip()
            status = (row[7].strip().upper() if len(row) > 7 and row[7] else "").strip()
            if uname and acc:
                lookup[(uname.lower(), acc)] = (i, status)

        # Iterate tasks
        for t in tasks:
            task_id = str(t.get("task_id") or t.get("execution_id") or "").strip()
            username = (t.get("username") or t.get("user") or "").strip()
            account_id = str(t.get("account_id") or t.get("account") or "").strip()

            if not task_id or not username or not account_id:
                logger.debug(f"Skipping incomplete task entry: {t}")
                continue

            # Query GeeLark for task status using account mapping
            try:
                account = config.get_account_by_id(int(account_id))
            except Exception:
                account = None

            if not account:
                logger.warning(f"No account config for task {task_id} account {account_id}")
                continue

            api = GeeLarkAPI(api_key=account.get("api_key"), auth_token=account.get("auth_token"), app_id=account.get("app_id"))
            res = api.get_task_status(task_id)
            if not res.get("success"):
                logger.error(f"Failed to query task {task_id}: {res.get('error')}")
                continue

            task = res.get("task", {})
            task_status = task.get("status") or task.get("runStatus")

            if task_status == GeeLarkAPI.STATUS_COMPLETED:
                new_status = "USED"
            elif task_status == GeeLarkAPI.STATUS_FAILED:
                new_status = "FAILED"
            else:
                logger.debug(f"Task {task_id} status {task_status} - skipping")
                continue

            key = (username.lower(), account_id)
            entry = lookup.get(key)
            if not entry:
                logger.warning(f"Could not find scheduled-tasks row for username {username} account {account_id}")
                continue

            row_num, current_status = entry

            if current_status == new_status:
                logger.info(f"Row {row_num} already {new_status} - skipping")
                continue

            logger.info(f"Would update row {row_num} (username={username}) -> {new_status} (task {task_id})")

            if not dry_run:
                try:
                    sched_mgr.update_scheduled_task_status_by_row(config.SCHEDULED_TASKS_SHEET_NAME, row_num, new_status)
                except Exception as e:
                    logger.error(f"Failed to update scheduled tasks sheet row {row_num}: {e}")
                    continue

                # Update account username pool
                account_sheet = GoogleSheetManager(account.get("spreadsheet_id"), config.CREDENTIALS_FILE)
                uname_row = account_sheet.find_username_row(account.get("sheet_name"), username)
                if uname_row:
                    try:
                        account_sheet.update_username_status(account.get("sheet_name"), uname_row, "USED" if new_status == "USED" else "NEW")
                    except Exception as e:
                        logger.error(f"Failed to update username row {uname_row} in account sheet: {e}")
                else:
                    logger.warning(f"Username {username} not found in account sheet for account {account_id}")

            updates += 1

        logger.info(f"Status sync complete. Rows updated: {updates}")
        return
    # Fallback: no tasks file provided — read scheduled tasks sheet directly and reconcile by task_id
    logger.info("No tasks file provided — scanning Scheduled Tasks sheet for PENDING rows")
    try:
        result = sched_mgr.service.spreadsheets().values().get(
            spreadsheetId=sched_mgr.spreadsheet_id,
            range=f"{config.SCHEDULED_TASKS_SHEET_NAME}!A:I"
        ).execute()
        values = result.get('values', [])
    except Exception as e:
        logger.error(f"Failed to read scheduled tasks sheet: {e}")
        return

    if not values or len(values) < 2:
        logger.info("No scheduled tasks rows to process")
        return

    start_row = 2
    for idx, row in enumerate(values[start_row - 1 :], start=start_row):
        status = (row[7].strip().upper() if len(row) > 7 and row[7] else "")
        task_id = (row[8].strip() if len(row) > 8 and row[8] else "")

        if status != "PENDING" or not task_id:
            continue

        username = (row[4].strip() if len(row) > 4 and row[4] else "").strip()
        account_id_raw = (row[5].strip() if len(row) > 5 and row[5] else "").strip()

        try:
            account_id = int(account_id_raw)
        except Exception:
            logger.warning(f"Invalid account id on row {idx}: {account_id_raw}")
            continue

        account = config.get_account_by_id(account_id)
        if not account:
            logger.warning(f"No account config for id {account_id} (row {idx})")
            continue

        api = GeeLarkAPI(api_key=account.get("api_key"), auth_token=account.get("auth_token"), app_id=account.get("app_id"))
        res = api.get_task_status(task_id)
        if not res.get("success"):
            logger.error(f"Failed to query task {task_id}: {res.get('error')}")
            continue

        task = res.get("task", {})
        task_status = task.get("status") or task.get("runStatus")

        if task_status == GeeLarkAPI.STATUS_COMPLETED:
            new_status = "USED"
        elif task_status == GeeLarkAPI.STATUS_FAILED:
            new_status = "FAILED"
        else:
            logger.debug(f"Task {task_id} status {task_status} - skipping")
            continue

        logger.info(f"Updating row {idx}: task {task_id} -> {new_status}")

        if not dry_run:
            try:
                sched_mgr.update_scheduled_task_status_by_row(config.SCHEDULED_TASKS_SHEET_NAME, idx, new_status)
            except Exception as e:
                logger.error(f"Failed to update scheduled tasks sheet row {idx}: {e}")
                continue

            # Update account username pool row
            account_sheet = GoogleSheetManager(account.get("spreadsheet_id"), config.CREDENTIALS_FILE)
            uname_row = account_sheet.find_username_row(account.get("sheet_name"), username)
            if uname_row:
                try:
                    account_sheet.update_username_status(account.get("sheet_name"), uname_row, "USED" if new_status == "USED" else "NEW")
                except Exception as e:
                    logger.error(f"Failed to update username row {uname_row} in account sheet: {e}")
            else:
                logger.warning(f"Username {username} not found in account sheet for account {account_id}")

        updates += 1

    logger.info(f"Fallback status sync complete. Rows updated: {updates}")
    


def main():
    """Main function"""
    parser = argparse.ArgumentParser(description="Query follow task statuses")
    parser.add_argument("--file", "-f", help="Path to tasks JSON file")
    parser.add_argument("--sync", action="store_true", help="Sync scheduled tasks sheet with GeeLark task statuses")
    parser.add_argument("--dry-run", action="store_true", help="When used with --sync, only print actions without writing")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    args = parser.parse_args()
    
    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )
    
    # Find task file
    task_file = args.file
    if not task_file:
        task_file = find_latest_task_file()
        if not task_file:
            logger.error("No task file found. Use --file to specify one.")
            sys.exit(1)
    
    if not os.path.exists(task_file):
        logger.error(f"File not found: {task_file}")
        sys.exit(1)
    
    logger.info(f"Loading tasks from: {task_file}")
    
    # Load tasks
    tasks = load_tasks_from_file(task_file)
    
    if not tasks:
        logger.error("No tasks found in file")
        sys.exit(1)
    
    logger.info(f"Found {len(tasks)} tasks")
    
    # If --sync requested, perform sheet sync using task_ids found in the scheduled-tasks sheet
    if args.sync:
        sync_task_statuses(tasks=tasks, dry_run=args.dry_run)
        return

    # Query statuses
    results = query_all_tasks(tasks)

    # Print summary
    print_summary(results)


if __name__ == "__main__":
    main()

