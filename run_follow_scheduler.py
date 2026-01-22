"""
Run Follower Scheduler - Main entry point to schedule follow tasks

Usage:
    python run_follow_scheduler.py
    python run_follow_scheduler.py --date 2025-01-20
    python run_follow_scheduler.py --query-only

This will:
1. Read usernames from Google Sheets for each account
2. Get phones by tag from GeeLark API
3. Upload usernames to phone environment (for envRandom in Custom Flow)
4. Schedule custom automation tasks within time windows
5. Tasks appear in GeeLark > Automation > Logs

PREREQUISITES:
- Set GEELARK_FOLLOW_TEMPLATE_ID in .env
- Get template ID from: GeeLark > Automation > Custom Flows > Your automation
"""
import os
import sys
import argparse
import logging
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

import config
from follower_scheduler import FollowerScheduler, run_scheduler
from query_follow_tasks import main as query_tasks


def validate_config():
    """Validate required configuration"""
    errors = []
    
    # Check flow ID
    flow_id = os.getenv("GEELARK_FLOW_ID", "")
    if not flow_id:
        errors.append("""
❌ GEELARK_FLOW_ID not set in .env

To get this value:
1. Use GeeLark API - Task flow query to get your automation's flowId
2. Or find it in the Custom Flows URL/details
3. Add to .env: GEELARK_FLOW_ID=your_flow_id_here
""")
    
    # Check accounts
    if not config.GEELARK_ACCOUNTS:
        errors.append("❌ No GeeLark accounts configured in .env")
    
    # Check credentials file
    creds_file = config.CREDENTIALS_FILE
    if not os.path.exists(creds_file):
        errors.append(f"❌ Google credentials file not found: {creds_file}")
    
    return errors


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Schedule Instagram follow tasks for GeeLark cloud phones",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_follow_scheduler.py                 # Schedule for tomorrow
  python run_follow_scheduler.py --date 2025-01-20  # Schedule for specific date
  python run_follow_scheduler.py --query-only    # Just check existing task statuses
  python run_follow_scheduler.py --dry-run       # Show what would be scheduled

Environment Variables Required:
  GEELARK_FOLLOW_TEMPLATE_ID  - Custom Flow automation ID from GeeLark
  GEELARK1_* through GEELARK3_* - Account credentials and tags
  CREDENTIALS_FILE - Path to Google service account JSON
        """
    )
    parser.add_argument(
        "--date", "-d", 
        help="Date to schedule for (YYYY-MM-DD, default: tomorrow)"
    )
    parser.add_argument(
        "--query-only", "-q",
        action="store_true",
        help="Only query existing task statuses"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be scheduled without creating tasks"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging"
    )
    args = parser.parse_args()
    
    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(f"logs/follow_scheduler_{datetime.now().strftime('%Y%m%d')}.log")
        ]
    )
    
    logger = logging.getLogger(__name__)
    
    # Create logs directory
    os.makedirs("logs", exist_ok=True)
    
    print("\n" + "=" * 70)
    print("Instagram Follow Task Scheduler")
    print("=" * 70)
    
    # Query only mode
    if args.query_only:
        print("\n📊 Querying existing task statuses...")
        query_tasks()
        return
    
    # Validate configuration
    errors = validate_config()
    if errors:
        print("\n⚠️ Configuration Issues:\n")
        for error in errors:
            print(error)
        sys.exit(1)
    
    # Parse date
    schedule_date = None
    if args.date:
        try:
            schedule_date = datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            print(f"❌ Invalid date format: {args.date}")
            print("   Use: YYYY-MM-DD (e.g., 2025-01-20)")
            sys.exit(1)
    
    # Display configuration
    print(f"\n📅 Schedule Date: {schedule_date or 'Tomorrow'}")
    print(f"📑 Accounts: {len(config.GEELARK_ACCOUNTS)}")
    
    for idx, acc in enumerate(config.GEELARK_ACCOUNTS, 1):
        tags = acc.get("tags", [])
        tag_str = ", ".join([f"{t['name']}({t['window']})" for t in tags])
        print(f"   Account {idx}: {tag_str or 'No tags'}")
    
    template_id = os.getenv("GEELARK_FLOW_ID", "")
    print(f"🔧 Flow ID: {template_id[:20]}..." if template_id else "🔧 Flow ID: NOT SET")
    
    if args.dry_run:
        print("\n🔍 DRY RUN - No tasks will be created")
        print("\nWould schedule tasks for:")
        
        for idx, acc in enumerate(config.GEELARK_ACCOUNTS, 1):
            print(f"\n--- Account {idx} ---")
            print(f"  App ID: {acc.get('app_id')}")
            print(f"  Sheet: {acc.get('spreadsheet_id')}")
            tags = acc.get("tags", [])
            for tag in tags:
                print(f"  Tag: {tag['name']} @ {tag['window']}")
        
        print("\n✓ Dry run complete")
        return
    
    # Confirm before proceeding
    print("\n" + "-" * 50)
    response = input("Ready to schedule tasks? (y/N): ").strip().lower()
    if response != "y":
        print("Cancelled.")
        return
    
    # Run scheduler
    print("\n🚀 Starting scheduler...\n")
    
    scheduler = FollowerScheduler()
    
    # Convert date to datetime if provided
    schedule_datetime = None
    if schedule_date:
        schedule_datetime = datetime.combine(schedule_date, datetime.min.time())
    
    tasks = scheduler.schedule_all_accounts(schedule_date=schedule_datetime)
    
    if tasks:
        scheduler.save_tasks_to_file()
        print(f"\n✅ Successfully created {len(tasks)} tasks!")
        print("👉 Check GeeLark > Automation > Logs to see them")
    else:
        print("\n⚠️ No tasks were created. Check the logs for details.")


if __name__ == "__main__":
    main()
