"""
Test script to verify scheduled tasks sheet integration
"""
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

import config
from sheet_manager import GoogleSheetManager

def test_scheduled_tasks_sheet():
    """Test writing to scheduled tasks sheet"""
    print("=" * 70)
    print("Testing Scheduled Tasks Sheet Integration")
    print("=" * 70)
    
    print(f"\nSheet ID: {config.SCHEDULED_TASKS_SHEET_ID}")
    print(f"Sheet Name: {config.SCHEDULED_TASKS_SHEET_NAME}")
    print(f"Credentials: {config.CREDENTIALS_FILE}")
    
    # Initialize sheet manager
    sheet_manager = GoogleSheetManager(
        config.SCHEDULED_TASKS_SHEET_ID,
        config.CREDENTIALS_FILE
    )
    
    # Test data
    test_usernames = ["test_user_1", "test_user_2", "test_user_3"]
    test_phone_tag = "Test Phone (States)"
    
    print(f"\n📝 Writing test data:")
    print(f"   Usernames: {test_usernames}")
    print(f"   Phone/Tag: {test_phone_tag}")
    
    # Write to sheet
    success = sheet_manager.mark_usernames_used(
        sheet_name=config.SCHEDULED_TASKS_SHEET_NAME,
        usernames=test_usernames,
        phone_tag=test_phone_tag
    )
    
    if success:
        print("\n✅ Successfully wrote to scheduled tasks sheet!")
        print(f"\n🔗 View sheet: https://docs.google.com/spreadsheets/d/{config.SCHEDULED_TASKS_SHEET_ID}")
    else:
        print("\n❌ Failed to write to sheet")
        return False
    
    # Read back and verify
    print("\n📖 Reading back from sheet...")
    data = sheet_manager.read_sheet_with_service_account(
        config.CREDENTIALS_FILE,
        config.SCHEDULED_TASKS_SHEET_NAME
    )
    
    print(f"\n📊 Sheet has {len(data)} rows")
    
    if data:
        print("\n📋 First 3 rows:")
        for i, row in enumerate(data[:3], 1):
            print(f"\nRow {i}:")
            for key, value in row.items():
                print(f"  {key}: {value}")
    
    # Get stats
    stats = sheet_manager.get_sheet_stats(config.SCHEDULED_TASKS_SHEET_NAME)
    print(f"\n📈 Sheet Statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n" + "=" * 70)
    print("✅ Test completed successfully!")
    print("=" * 70)
    
    return True

if __name__ == "__main__":
    try:
        test_scheduled_tasks_sheet()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
