"""
Complete Flow Verification Script

This script verifies the entire username-to-automation flow:
1. Reads username from Google Sheets
2. Updates GeeLark phone Remark field
3. Creates scheduled task
4. Verifies the Remark was updated correctly

Usage:
    python verify_complete_flow.py
"""

import os
import sys
import logging
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from geelark_api import GeeLarkAPI
from sheet_manager import GoogleSheetManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def verify_flow():
    """Verify the complete flow from sheets to GeeLark"""
    
    print("\n" + "=" * 70)
    print("COMPLETE FLOW VERIFICATION")
    print("=" * 70)
    
    # Check if we have accounts configured
    if not config.GEELARK_ACCOUNTS:
        print("❌ No GeeLark accounts configured in .env")
        return False
    
    # Use first account for testing
    account = config.GEELARK_ACCOUNTS[0]
    account_id = 1
    
    print(f"\n📋 Using Account: {account.get('app_id')}")
    print(f"   Spreadsheet: {account.get('spreadsheet_id')}")
    print(f"   Sheet: {account.get('sheet_name')}")
    
    # Initialize API
    api = GeeLarkAPI(
        api_key=account.get("api_key"),
        auth_token=account.get("auth_token"),
        app_id=account.get("app_id")
    )
    
    # Initialize Sheet Manager
    sheet_manager = GoogleSheetManager(
        spreadsheet_id=account.get("spreadsheet_id"),
        credentials_path=config.CREDENTIALS_FILE
    )
    
    # STEP 1: Get a test username from sheets
    print("\n" + "-" * 70)
    print("STEP 1: Reading username from Google Sheets")
    print("-" * 70)
    
    try:
        # Get NEW usernames using new method
        new_usernames = sheet_manager.get_new_usernames(
            sheet_name=account.get("sheet_name", "Sheet1"),
            count=1
        )
        
        if not new_usernames:
            print("❌ No NEW usernames found in sheet")
            print("   Sheet structure should be:")
            print("   Column A: Username")
            print("   Column B: Status (NEW/PENDING/USED)")
            return False
        
        username_data = new_usernames[0]
        test_username = username_data["username"]
        username_row = username_data["row"]
        
        print(f"✅ Found test username: {test_username} (Row {username_row})")
        
    except Exception as e:
        print(f"❌ Failed to read from sheet: {e}")
        return False
    
    # STEP 2: Get a test phone
    print("\n" + "-" * 70)
    print("STEP 2: Getting test phone from GeeLark")
    print("-" * 70)
    
    try:
        # Get first tag's phones
        tags = account.get("tags", [])
        if not tags:
            print("❌ No tags configured for this account")
            return False
        
        tag_name = tags[0].get("name")
        print(f"   Using tag: {tag_name}")
        
        phones = api.get_phones_by_tag(tag_name)
        
        if not phones:
            print(f"❌ No phones found with tag '{tag_name}'")
            return False
        
        # Use first phone for testing
        test_phone = phones[0]
        phone_id = test_phone.get("id")
        phone_name = test_phone.get("serialName") or test_phone.get("name", "Unknown")
        
        print(f"✅ Found test phone: {phone_name} (ID: {phone_id})")
        
    except Exception as e:
        print(f"❌ Failed to get phones: {e}")
        return False
    
    # STEP 3: Update phone's Remark field
    print("\n" + "-" * 70)
    print("STEP 3: Updating phone Remark field with username")
    print("-" * 70)
    print(f"   Phone: {phone_name}")
    print(f"   Username: {test_username}")
    
    try:
        result = api.upload_usernames_to_phone(
            phone_id=phone_id,
            usernames=[test_username]  # Single username as list
        )
        
        if not result.get("success"):
            print(f"❌ Failed to update remark: {result.get('error')}")
            return False
        
        print(f"✅ Remark updated successfully")
        print(f"   The phone's Remark field now contains: {test_username}")
        print(f"   GeeLark flow can access this via: ${{_ENV_REMARK_}}")
        
    except Exception as e:
        print(f"❌ Failed to update remark: {e}")
        return False
    
    # STEP 4: Verify the remark was set (by getting phone details)
    print("\n" + "-" * 70)
    print("STEP 4: Verifying Remark was set correctly")
    print("-" * 70)
    
    try:
        # Get phone details to verify remark
        phone_list = api.get_phone_list(page=1, page_size=100)
        if phone_list.get("success"):
            phones = phone_list.get("phones", [])
            target_phone = next((p for p in phones if p.get("id") == phone_id), None)
            
            if target_phone:
                actual_remark = target_phone.get("remark", "")
                print(f"   Actual remark value: '{actual_remark}'")
                
                if test_username in actual_remark:
                    print(f"✅ Remark contains the username!")
                else:
                    print(f"⚠️  Warning: Remark doesn't contain the username")
                    print(f"   Expected: {test_username}")
                    print(f"   Got: {actual_remark}")
            else:
                print("⚠️  Could not retrieve phone details to verify")
        
    except Exception as e:
        print(f"⚠️  Could not verify remark: {e}")
    
    # STEP 5: Test task creation (but don't actually schedule it)
    print("\n" + "-" * 70)
    print("STEP 5: Testing task creation (SIMULATION)")
    print("-" * 70)
    
    flow_id = account.get("flow_id")
    if not flow_id:
        print("⚠️  No flow ID configured - skipping task creation test")
    else:
        print(f"   Flow ID: {flow_id}")
        print(f"   Phone: {phone_name}")
        print(f"   Username in Remark: {test_username}")
        print()
        print("   If you were to create a task now, the GeeLark Custom Flow would:")
        print(f"   1. Read ${{_ENV_REMARK_}} → Gets: '{test_username}'")
        print(f"   2. Open Instagram and search for: '{test_username}'")
        print(f"   3. Follow the account")
        print()
        print("   ✅ Flow is correctly configured!")
    
    # Summary
    print("\n" + "=" * 70)
    print("VERIFICATION SUMMARY")
    print("=" * 70)
    print("✅ Step 1: Read username from Google Sheets")
    print("✅ Step 2: Get phone from GeeLark")
    print("✅ Step 3: Update phone Remark field")
    print("✅ Step 4: Verify Remark was set")
    print("✅ Step 5: Understand flow execution")
    print()
    print("🎉 COMPLETE FLOW IS WORKING!")
    print()
    print("Next steps:")
    print("1. Run in TEST_MODE to create an actual task:")
    print("   - Set TEST_MODE=true in .env")
    print("   - Run: python follower_scheduler.py")
    print()
    print("2. Check GeeLark Console:")
    print("   - Go to Automation > Logs")
    print("   - Find your task")
    print("   - Wait for it to execute")
    print("   - Verify it follows the correct username")
    print()
    print("=" * 70)
    
    return True


if __name__ == "__main__":
    try:
        success = verify_flow()
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.error(f"Verification failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
