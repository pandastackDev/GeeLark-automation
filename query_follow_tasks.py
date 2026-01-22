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


def main():
    """Main function"""
    parser = argparse.ArgumentParser(description="Query follow task statuses")
    parser.add_argument("--file", "-f", help="Path to tasks JSON file")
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
    
    # Query statuses
    results = query_all_tasks(tasks)
    
    # Print summary
    print_summary(results)


if __name__ == "__main__":
    main()
