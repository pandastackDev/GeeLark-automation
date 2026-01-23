"""
Reset Scheduled Tasks Sheet Status to NEW

This script resets all usernames in the Scheduled Tasks Tracking Sheet to "NEW" status.
This is the sheet that tracks which usernames were assigned to which phones.

Usage:
    python reset_scheduled_tasks_sheet.py
"""

import os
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


def reset_scheduled_tasks_sheet():
    """
    Reset all usernames in Scheduled Tasks Sheet to NEW status
    """
    # Get configuration
    spreadsheet_id = os.getenv("SCHEDULED_TASKS_SHEET_ID")
    sheet_name = os.getenv("SCHEDULED_TASKS_SHEET_NAME", "Sheet1")
    credentials_file = os.getenv("CREDENTIALS_FILE", "pitch-invest-483611-69c366c1e0c9.json")
    
    if not spreadsheet_id:
        logger.error("SCHEDULED_TASKS_SHEET_ID not found in .env")
        return False
    
    logger.info("Resetting Scheduled Tasks Sheet")
    logger.info(f"Spreadsheet ID: {spreadsheet_id}")
    logger.info(f"Sheet Name: {sheet_name}")
    
    try:
        # Initialize sheet manager
        sheet_manager = GoogleSheetManager(spreadsheet_id, credentials_file)
        
        # Get sheet values
        result = (
            sheet_manager.service.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range=sheet_name)
            .execute()
        )
        
        values = result.get("values", [])
        
        if not values or len(values) < 2:
            logger.warning("No data rows found in sheet")
            return False
        
        headers = values[0]
        data_rows = len(values) - 1  # Exclude header
        
        logger.info(f"Found {data_rows} data rows")
        
        # Find column indices
        status_col = headers.index("status") if "status" in headers else 1
        used_at_col = headers.index("used_at") if "used_at" in headers else 2
        phone_col = headers.index("phoneTag") if "phoneTag" in headers else 3
        
        # Prepare batch updates
        updates = []
        
        for row_idx in range(2, len(values) + 1):  # Start from row 2 (skip header)
            # Set status to NEW
            updates.append({
                "range": f"{sheet_name}!{sheet_manager._col_to_letter(status_col + 1)}{row_idx}",
                "values": [["NEW"]]
            })
            
            # Clear used_at
            updates.append({
                "range": f"{sheet_name}!{sheet_manager._col_to_letter(used_at_col + 1)}{row_idx}",
                "values": [[""]]
            })
            
            # Clear phoneTag
            updates.append({
                "range": f"{sheet_name}!{sheet_manager._col_to_letter(phone_col + 1)}{row_idx}",
                "values": [[""]]
            })
        
        # Execute batch update
        if updates:
            logger.info(f"Updating {data_rows} rows...")
            body = {"valueInputOption": "RAW", "data": updates}
            sheet_manager.service.spreadsheets().values().batchUpdate(
                spreadsheetId=spreadsheet_id, body=body
            ).execute()
            
            logger.info(f"✓ Successfully reset {data_rows} usernames to NEW status")
            logger.info(f"✓ Cleared used_at and phoneTag columns")
            return True
        else:
            logger.info("No updates needed")
            return True
        
    except Exception as e:
        logger.error(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Main function"""
    print("=" * 70)
    print("Reset Scheduled Tasks Sheet to NEW Status")
    print("=" * 70)
    print("\nThis will reset all usernames in the scheduled tasks tracking sheet")
    print("to NEW status and clear the used_at and phoneTag columns.")
    print()
    
    confirm = input("Are you sure you want to continue? (yes/no): ").strip().lower()
    
    if confirm in ["yes", "y"]:
        print("\nProcessing...")
        success = reset_scheduled_tasks_sheet()
        
        if success:
            print("\n" + "=" * 70)
            print("✓ Done! All usernames reset to NEW status")
            print("=" * 70)
        else:
            print("\n" + "=" * 70)
            print("✗ Failed to reset sheet")
            print("=" * 70)
    else:
        print("\nOperation cancelled.")


if __name__ == "__main__":
    main()
