"""
Test Suite for Geelark Automation System
Run without credentials to test basic functionality
"""

import sys
import os

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

print("=" * 80)
print("🧪 Geelark Automation System - Test Suite")
print("=" * 80)
print()

# Test 1: Configuration
print("📋 Test 1: Configuration Loading")
print("-" * 80)
try:
    import config

    print("✅ Config loaded successfully")
    print(f"   Accounts configured: {len(config.GEELARK_ACCOUNTS)}")
    for idx, account in enumerate(config.GEELARK_ACCOUNTS):
        account_id = idx + 1
        print(f"   Account {account_id}:")
        print(f"     App ID: {account.get('app_id', 'N/A')[:20]}...")
        print(f"     Spreadsheet: {account.get('spreadsheet_id', 'N/A')[:20]}...")
        print(f"     Sheet: {account.get('sheet_name', 'N/A')}")
        print(f"     Tags: {len(account.get('tags', []))}")
    print(f"   Max Phones: {config.MAX_PHONES}")
except Exception as e:
    print(f"❌ Failed to load config: {e}")
    import traceback

    traceback.print_exc()
print()

# Test 2: Database Initialization
print("📋 Test 2: Database Initialization")
print("-" * 80)
try:
    from scheduler import GeelarkScheduler

    scheduler = GeelarkScheduler(db_path="test_scheduler.db")
    print("✅ Scheduler initialized successfully")
    print("   Database: test_scheduler.db")

    # Test phone tag initialization
    tags = scheduler.get_active_phone_tags()
    print(f"   Active phone tags: {len(tags)}")
    print(f"   First 5 tags: {tags[:5]}")
except Exception as e:
    print(f"❌ Failed to initialize scheduler: {e}")
    import traceback

    traceback.print_exc()
print()

# Test 3: Schedule Generation
print("📋 Test 3: Schedule Generation")
print("-" * 80)
try:
    schedule = scheduler.schedule_daily_tasks()
    print("✅ Schedule generated successfully")
    print(f"   Total tasks: {len(schedule)}")
    if schedule:
        print(
            f"   First task: {schedule[0]['phoneTag']} at {schedule[0]['scheduled_at']}"
        )
        print(
            f"   Last task: {schedule[-1]['phoneTag']} at {schedule[-1]['scheduled_at']}"
        )

        # Calculate total duration
        if len(schedule) > 1:
            duration = (
                schedule[-1]["scheduled_at"] - schedule[0]["scheduled_at"]
            ).total_seconds() / 3600
            print(f"   Total duration: {duration:.1f} hours")
except Exception as e:
    print(f"❌ Failed to generate schedule: {e}")
print()

# Test 4: Logging
print("📋 Test 4: Execution Logging")
print("-" * 80)
try:
    from datetime import datetime

    test_log = {
        "scheduled_at": datetime.now().isoformat(),
        "executed_at": datetime.now().isoformat(),
        "phoneTag": "phone1",
        "automationId": "test_automation",
        "status": "success",
        "retry_count": 0,
        "error_message": "",
    }
    scheduler.log_execution(test_log)
    print("✅ Log entry created successfully")

    # Retrieve logs
    logs = scheduler.get_execution_logs(limit=5)
    print(f"   Total logs in database: {len(logs)}")
    if logs:
        print(f"   Latest log: {logs[0]['phoneTag']} - {logs[0]['status']}")
except Exception as e:
    print(f"❌ Failed to test logging: {e}")
print()

# Test 5: FastAPI Application
print("📋 Test 5: FastAPI Application")
print("-" * 80)
try:
    from main import app

    print("✅ FastAPI app imported successfully")
    print(f"   Title: {app.title}")
    print(f"   Version: {app.version}")

    # List routes
    routes = [route.path for route in app.routes if hasattr(route, "path")]
    print(f"   Routes available: {len(routes)}")
    for route in routes[:10]:
        print(f"      - {route}")
except Exception as e:
    print(f"❌ Failed to load FastAPI app: {e}")
    import traceback

    traceback.print_exc()
print()

# Test 6: API Endpoints (without Google Sheets)
print("📋 Test 6: API Endpoint Structure")
print("-" * 80)
try:
    from username_pool_service import router

    print("✅ Username pool service loaded")

    # Check routes
    for route in router.routes:
        if hasattr(route, "path"):
            print(f"   {route.methods} {route.path}")
except Exception as e:
    print(f"❌ Failed to load username service: {e}")
print()

# Cleanup
print("🧹 Cleanup")
print("-" * 80)
try:
    import os

    if os.path.exists("test_scheduler.db"):
        os.remove("test_scheduler.db")
        print("✅ Test database removed")
except Exception:
    pass
print()

print("=" * 80)
print("✅ Test Suite Complete!")
print("=" * 80)
print()
print("📝 Next Steps:")
print("   1. Add your Google service account credentials file")
print("   2. Update .env with your Geelark API credentials")
print("   3. Create/verify Google Sheet with username data")
print("   4. Run: py main.py")
print()
