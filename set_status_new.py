"""
Set Username Status to NEW - Bulk Update Script

This script sets the status of all usernames in your Google Sheet to "NEW".
Useful when setting up your username pool for the first time.

Usage:
    python set_status_new.py

The script will:
1. Read all usernames from your configured Google Sheet
2. Set their status to "NEW" if currently empty or not USED
3. Clear used_at and phoneTag for NEW usernames
"""

import os
import sys
from dotenv import load_dotenv
from sheet_manager import GoogleSheetManager
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


def set_all_status_new(account_id: int = 1):
    """
    Set all usernames to NEW status for a specific account
    
    Args:
        account_id: Account number (1, 2, 3, etc.)
    """
    # Get configuration for this account
    spreadsheet_id = os.getenv(f"GEELARK{account_id}_SPREADSHEET_ID")
    sheet_name = os.getenv(f"GEELARK{account_id}_SHEET_NAME", "Sheet1")
    credentials_file = os.getenv("CREDENTIALS_FILE", "pitch-invest-483611-69c366c1e0c9.json")
    
    if not spreadsheet_id:
        logger.error(f"GEELARK{account_id}_SPREADSHEET_ID not found in .env")
        return False
    
    logger.info(f"Processing Account {account_id}")
    logger.info(f"Spreadsheet ID: {spreadsheet_id}")
    logger.info(f"Sheet Name: {sheet_name}")
    
    try:
        # Initialize sheet manager
        sheet_manager = GoogleSheetManager(spreadsheet_id, credentials_file)
        
        # Read all data
        data = sheet_manager.read_sheet_with_service_account(credentials_file, sheet_name)
        
        if not data:
            logger.warning("No data found in sheet")
            return False
        
        logger.info(f"Found {len(data)} rows")
        
        # Get sheet values to update
        result = (
            sheet_manager.service.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range=sheet_name)
            .execute()
        )
        
        values = result.get("values", [])
        
        if not values:
            logger.error("Could not read sheet values")
            return False
        
        headers = values[0]
        
        # Find column indices
        username_col = headers.index("username") if "username" in headers else 0
        status_col = headers.index("status") if "status" in headers else -1
        used_at_col = headers.index("used_at") if "used_at" in headers else -1
        phone_col = headers.index("phoneTag") if "phoneTag" in headers else -1
        
        # If status column doesn't exist, add it
        if status_col == -1:
            headers.append("status")
            status_col = len(headers) - 1
            logger.info("Added 'status' column")
        
        if used_at_col == -1:
            headers.append("used_at")
            used_at_col = len(headers) - 1
            logger.info("Added 'used_at' column")
        
        if phone_col == -1:
            headers.append("phoneTag")
            phone_col = len(headers) - 1
            logger.info("Added 'phoneTag' column")
        
        # Update header row first
        sheet_manager.service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"{sheet_name}!A1:{sheet_manager._col_to_letter(len(headers))}1",
            valueInputOption="RAW",
            body={"values": [headers]}
        ).execute()
        
        # Prepare batch updates
        updates = []
        updated_count = 0
        
        for row_idx in range(2, len(values) + 1):  # Start from row 2 (skip header)
            # Set status to NEW
            updates.append({
                "range": f"{sheet_name}!{sheet_manager._col_to_letter(status_col + 1)}{row_idx}",
                "values": [["NEW"]]
            })
            
            # Clear used_at
            if used_at_col != -1:
                updates.append({
                    "range": f"{sheet_name}!{sheet_manager._col_to_letter(used_at_col + 1)}{row_idx}",
                    "values": [[""]]
                })
            
            # Clear phoneTag
            if phone_col != -1:
                updates.append({
                    "range": f"{sheet_name}!{sheet_manager._col_to_letter(phone_col + 1)}{row_idx}",
                    "values": [[""]]
                })
            
            updated_count += 1
        
        # Execute batch update
        if updates:
            body = {"valueInputOption": "RAW", "data": updates}
            sheet_manager.service.spreadsheets().values().batchUpdate(
                spreadsheetId=spreadsheet_id, body=body
            ).execute()
            
            logger.info(f"✓ Successfully updated {updated_count} usernames to NEW status")
            return True
        else:
            logger.info("No updates needed")
            return True
        
    except Exception as e:
        logger.error(f"Error: {e}")
        return False


def main():
    """Main function"""
    print("=" * 70)
    print("Set Username Status to NEW")
    print("=" * 70)
    
    # Ask which account to update
    account_input = input("\nWhich account to update? (1, 2, 3, or 'all'): ").strip()
    
    if account_input.lower() == "all":
        # Update all configured accounts
        for i in range(1, 10):  # Support up to 9 accounts
            if os.getenv(f"GEELARK{i}_SPREADSHEET_ID"):
                print(f"\nProcessing Account {i}...")
                set_all_status_new(i)
            else:
                break  # Stop when no more accounts found
    else:
        try:
            account_id = int(account_input)
            set_all_status_new(account_id)
        except ValueError:
            logger.error("Invalid account number")
            return
    
    print("\n" + "=" * 70)
    print("Done!")
    print("=" * 70)


if __name__ == "__main__":
    main()
