"""
Google Sheets Manager - Extended version with write capabilities
"""

from google_sheet import GoogleSheetReader
from google.oauth2 import service_account
from googleapiclient.discovery import build
from typing import List, Dict
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class GoogleSheetManager(GoogleSheetReader):
    """Extended Google Sheets manager with read/write capabilities"""

    def __init__(self, spreadsheet_id: str, credentials_path: str):
        super().__init__(spreadsheet_id)
        self.credentials_path = credentials_path
        self.credentials = None
        self.service = None
        self._init_service()

    def _init_service(self):
        """Initialize Google Sheets API service with write permissions"""
        self.credentials = service_account.Credentials.from_service_account_file(
            self.credentials_path,
            scopes=[
                "https://www.googleapis.com/auth/spreadsheets"
            ],  # Full access, not readonly
        )
        self.service = build("sheets", "v4", credentials=self.credentials)

    def read_usernames(self, sheet_name: str, status_filter: str = "NEW") -> List[Dict]:
        """
        Read usernames with specific status

        Args:
            sheet_name: Sheet name/tab
            status_filter: Filter by status (NEW, RESERVED, USED)

        Returns:
            List of username records
        """
        data = self.read_sheet_with_service_account(self.credentials_path, sheet_name)

        if status_filter:
            data = [
                row
                for row in data
                if row.get("status", "").upper() == status_filter.upper()
            ]

        return data

    def mark_usernames_used(
        self, sheet_name: str, usernames: List[str], phone_tag: str
    ) -> bool:
        """
        Mark usernames as USED in the Google Sheet

        Args:
            sheet_name: Sheet name/tab
            usernames: List of usernames to mark
            phone_tag: Phone tag that used these usernames

        Returns:
            True if successful
        """
        try:
            # Read all data
            result = (
                self.service.spreadsheets()
                .values()
                .get(spreadsheetId=self.spreadsheet_id, range=sheet_name)
                .execute()
            )

            values = result.get("values", [])
            if not values:
                return False

            headers = values[0]

            # Find column indices
            username_col = headers.index("username") if "username" in headers else 0
            status_col = headers.index("status") if "status" in headers else -1
            used_at_col = headers.index("used_at") if "used_at" in headers else -1
            phone_col = headers.index("phoneTag") if "phoneTag" in headers else -1

            if status_col == -1:
                logger.error("No 'status' column found in sheet")
                return False

            # Prepare updates
            updates = []
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            for row_idx, row in enumerate(
                values[1:], start=2
            ):  # Start at row 2 (skip header)
                if row_idx - 1 >= len(values) - 1:
                    break

                current_username = row[username_col] if username_col < len(row) else ""

                if current_username in usernames:
                    # Update status
                    updates.append(
                        {
                            "range": f"{sheet_name}!{self._col_to_letter(status_col + 1)}{row_idx}",
                            "values": [["USED"]],
                        }
                    )

                    # Update used_at if column exists
                    if used_at_col != -1:
                        updates.append(
                            {
                                "range": f"{sheet_name}!{self._col_to_letter(used_at_col + 1)}{row_idx}",
                                "values": [[current_time]],
                            }
                        )

                    # Update phoneTag if column exists
                    if phone_col != -1:
                        updates.append(
                            {
                                "range": f"{sheet_name}!{self._col_to_letter(phone_col + 1)}{row_idx}",
                                "values": [[phone_tag]],
                            }
                        )

            # Batch update
            if updates:
                body = {"valueInputOption": "RAW", "data": updates}
                self.service.spreadsheets().values().batchUpdate(
                    spreadsheetId=self.spreadsheet_id, body=body
                ).execute()

                logger.info(
                    f"Marked {len(usernames)} usernames as USED for {phone_tag}"
                )
                return True

            return False

        except Exception as e:
            logger.error(f"Failed to mark usernames as used: {e}")
            return False

    def _col_to_letter(self, col_num: int) -> str:
        """Convert column number to letter (1 -> A, 2 -> B, etc.)"""
        result = ""
        while col_num > 0:
            col_num -= 1
            result = chr(col_num % 26 + 65) + result
            col_num //= 26
        return result

    def get_sheet_stats(self, sheet_name: str) -> Dict:
        """Get statistics about username pool"""
        try:
            data = self.read_sheet_with_service_account(
                self.credentials_path, sheet_name
            )

            total = len(data)
            
            # Check if status column exists
            has_status = any('status' in str(r.keys()).lower() for r in data[:1]) if data else False
            
            if has_status:
                new_count = len([r for r in data if str(r.get("status", r.get("Status", ""))).strip().upper() in ["NEW", ""]])
                used_count = len([r for r in data if str(r.get("status", r.get("Status", ""))).strip().upper() == "USED"])
                reserved_count = len([r for r in data if str(r.get("status", r.get("Status", ""))).strip().upper() == "RESERVED"])
            else:
                # No status column - all are available
                new_count = total
                used_count = 0
                reserved_count = 0

            return {
                "total": total,
                "new": new_count,
                "used": used_count,
                "reserved": reserved_count,
                "available_percentage": (new_count / total * 100) if total > 0 else 0,
                "has_status_column": has_status
            }
        except Exception as e:
            logger.error(f"Failed to get sheet stats: {e}")
            return {"error": str(e)}
