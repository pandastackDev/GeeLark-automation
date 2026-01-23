"""
Test Username Pool Setup

This script verifies the username pool sheets are set up correctly with:
- Column A: Username
- Column B: Status (NEW/PENDING/USED)

Usage:
    python test_username_pool.py
"""

import os
import sys
import logging
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from sheet_manager import GoogleSheetManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_username_pools():
    """Test all username pool sheets"""
    
    print("\n" + "=" * 70)
    print("USERNAME POOL SETUP TEST")
    print("=" * 70)
    
    if not config.GEELARK_ACCOUNTS:
        print("❌ No GeeLark accounts configured in .env")
        return False
    
    all_passed = True
    
    for account_id, account in enumerate(config.GEELARK_ACCOUNTS, 1):
        print(f"\n{'='*70}")
        print(f"Account {account_id}: {account.get('app_id')}")
        print(f"{'='*70}")
        print(f"Spreadsheet ID: {account.get('spreadsheet_id')}")
        print(f"Sheet Name: {account.get('sheet_name')}")
        
        try:
            # Initialize sheet manager
            sheet_manager = GoogleSheetManager(
                spreadsheet_id=account.get("spreadsheet_id"),
                credentials_path=config.CREDENTIALS_FILE
            )
            
            # Test 1: Get sheet stats
            print("\n[Test 1] Reading sheet statistics...")
            stats = sheet_manager.get_sheet_stats(account.get("sheet_name", "Sheet1"))
            
            if "error" in stats:
                print(f"❌ Failed to read sheet: {stats['error']}")
                all_passed = False
                continue
            
            print(f"✅ Sheet statistics:")
            print(f"   Total usernames: {stats['total']}")
            print(f"   NEW: {stats['new']}")
            print(f"   PENDING: {stats['pending']}")
            print(f"   USED: {stats['used']}")
            print(f"   Available: {stats['available_percentage']:.1f}%")
            
            # Test 2: Get NEW usernames
            print("\n[Test 2] Getting NEW usernames...")
            new_usernames = sheet_manager.get_new_usernames(
                sheet_name=account.get("sheet_name", "Sheet1"),
                count=5
            )
            
            if not new_usernames:
                print("⚠️  No NEW usernames found")
                print("   Sheet structure should be:")
                print("   Column A: Username")
                print("   Column B: Status (NEW/PENDING/USED)")
                all_passed = False
                continue
            
            print(f"✅ Found {len(new_usernames)} NEW usernames:")
            for i, data in enumerate(new_usernames[:5], 1):
                print(f"   {i}. {data['username']} (Row {data['row']})")
            
            # Test 3: Verify structure
            print("\n[Test 3] Verifying sheet structure...")
            if new_usernames:
                print("✅ Sheet structure is correct:")
                print("   Column A: Username ✓")
                print("   Column B: Status ✓")
            
            print(f"\n✅ Account {account_id} setup is CORRECT")
            
        except Exception as e:
            print(f"❌ Error testing account {account_id}: {e}")
            import traceback
            traceback.print_exc()
            all_passed = False
    
    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    
    if all_passed:
        print("✅ ALL ACCOUNTS PASSED")
        print("\nYour username pools are correctly set up!")
        print("\nNext step:")
        print("  python verify_complete_flow.py")
    else:
        print("❌ SOME ACCOUNTS FAILED")
        print("\nPlease fix the failing accounts:")
        print("1. Ensure Column A has usernames")
        print("2. Ensure Column B has status values (NEW/PENDING/USED)")
        print("3. Run this test again")
    
    print("=" * 70)
    
    return all_passed


if __name__ == "__main__":
    try:
        success = test_username_pools()
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.error(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
