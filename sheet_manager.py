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

            # If no values or no header row, create header row
            if not values or not any(cell for cell in values[0]):
                headers = ["username", "status", "used_at", "phoneTag", "execution_id", "cloud_phone_name", "scheduled_time"]
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f"{sheet_name}!A1:G1",
                    valueInputOption="RAW",
                    body={"values": [headers]},
                ).execute()

                # Re-read sheet values after creating headers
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

            # Normalize header names for lookup
            norm_headers = [h.strip() if isinstance(h, str) else h for h in headers]

            # Find column indices (fall back to defaults)
            username_col = norm_headers.index("username") if "username" in norm_headers else 0
            status_col = norm_headers.index("status") if "status" in norm_headers else -1
            used_at_col = norm_headers.index("used_at") if "used_at" in norm_headers else -1
            phone_col = norm_headers.index("phoneTag") if "phoneTag" in norm_headers else -1
            execution_id_col = norm_headers.index("execution_id") if "execution_id" in norm_headers else -1
            cloud_phone_col = norm_headers.index("cloud_phone_name") if "cloud_phone_name" in norm_headers else -1
            scheduled_time_col = norm_headers.index("scheduled_time") if "scheduled_time" in norm_headers else -1

            # If status column missing, append it to header row
            header_updates = []
            if status_col == -1:
                headers.append("status")
                header_updates.append({"range": f"{sheet_name}!A1:{self._col_to_letter(len(headers))}1", "values": [headers]})
                status_col = len(headers) - 1

            if used_at_col == -1:
                headers.append("used_at")
                header_updates.append({"range": f"{sheet_name}!A1:{self._col_to_letter(len(headers))}1", "values": [headers]})
                used_at_col = len(headers) - 1

            if phone_col == -1:
                headers.append("phoneTag")
                header_updates.append({"range": f"{sheet_name}!A1:{self._col_to_letter(len(headers))}1", "values": [headers]})
                phone_col = len(headers) - 1
            
            if execution_id_col == -1:
                headers.append("execution_id")
                header_updates.append({"range": f"{sheet_name}!A1:{self._col_to_letter(len(headers))}1", "values": [headers]})
                execution_id_col = len(headers) - 1
            
            if cloud_phone_col == -1:
                headers.append("cloud_phone_name")
                header_updates.append({"range": f"{sheet_name}!A1:{self._col_to_letter(len(headers))}1", "values": [headers]})
                cloud_phone_col = len(headers) - 1
            
            if scheduled_time_col == -1:
                headers.append("scheduled_time")
                header_updates.append({"range": f"{sheet_name}!A1:{self._col_to_letter(len(headers))}1", "values": [headers]})
                scheduled_time_col = len(headers) - 1

            if header_updates:
                self.service.spreadsheets().values().batchUpdate(
                    spreadsheetId=self.spreadsheet_id, body={"valueInputOption": "RAW", "data": header_updates}
                ).execute()

                # Re-read values and headers after header update
                result = (
                    self.service.spreadsheets()
                    .values()
                    .get(spreadsheetId=self.spreadsheet_id, range=sheet_name)
                    .execute()
                )
                values = result.get("values", [])
                headers = values[0]

            # Prepare updates
            updates = []
            append_rows = []
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Map existing usernames to row index for quick lookup
            existing_map = {}
            for row_idx, row in enumerate(values[1:], start=2):
                uname = ""
                try:
                    uname = row[username_col] if username_col < len(row) else ""
                except Exception:
                    uname = ""
                if uname:
                    existing_map[str(uname)] = row_idx

            for uname in usernames:
                if uname in existing_map:
                    row_idx = existing_map[uname]
                    # Update status
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(status_col + 1)}{row_idx}",
                        "values": [["USED"]],
                    })

                    # Update used_at
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(used_at_col + 1)}{row_idx}",
                        "values": [[current_time]],
                    })

                    # Update phoneTag
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(phone_col + 1)}{row_idx}",
                        "values": [[phone_tag]],
                    })
                else:
                    # Append a new row for usernames not present
                    row_vals = [None] * max(len(headers), 4)
                    row_vals[username_col] = uname
                    # set status, used_at, phone where possible
                    if status_col != -1:
                        row_vals[status_col] = "USED"
                    if used_at_col != -1:
                        row_vals[used_at_col] = current_time
                    if phone_col != -1:
                        row_vals[phone_col] = phone_tag

                    append_rows.append(row_vals)

            # Execute batch update and append if needed
            if updates:
                body = {"valueInputOption": "RAW", "data": updates}
                self.service.spreadsheets().values().batchUpdate(
                    spreadsheetId=self.spreadsheet_id, body=body
                ).execute()

            if append_rows:
                self.service.spreadsheets().values().append(
                    spreadsheetId=self.spreadsheet_id,
                    range=sheet_name,
                    valueInputOption="RAW",
                    insertDataOption="INSERT_ROWS",
                    body={"values": append_rows},
                ).execute()

            total_marked = len(updates) // 3 + len(append_rows)
            logger.info(f"Marked {total_marked} usernames as USED for {phone_tag}")
            return True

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

    def record_scheduled_task(
        self, 
        sheet_name: str, 
        usernames: List[str], 
        phone_tag: str,
        execution_id: str = "",
        cloud_phone_name: str = "",
        scheduled_time: str = ""
    ) -> bool:
        """
        Record scheduled task with detailed information in Google Sheet
        
        Args:
            sheet_name: Sheet name/tab
            usernames: List of usernames to record
            phone_tag: Phone tag that used these usernames
            execution_id: GeeLark task execution ID
            cloud_phone_name: Cloud phone name (e.g., "phone 110")
            scheduled_time: Scheduled time (e.g., "2026-01-22 20:01")
        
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

            # If no values or no header row, create header row
            if not values or not any(cell for cell in values[0]):
                headers = ["username", "status", "used_at", "phoneTag", "execution_id", "cloud_phone_name", "scheduled_time"]
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f"{sheet_name}!A1:G1",
                    valueInputOption="RAW",
                    body={"values": [headers]},
                ).execute()

                # Re-read sheet values after creating headers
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

            # Normalize header names for lookup
            norm_headers = [h.strip() if isinstance(h, str) else h for h in headers]

            # Find column indices
            username_col = norm_headers.index("username") if "username" in norm_headers else 0
            status_col = norm_headers.index("status") if "status" in norm_headers else -1
            used_at_col = norm_headers.index("used_at") if "used_at" in norm_headers else -1
            phone_col = norm_headers.index("phoneTag") if "phoneTag" in norm_headers else -1
            execution_id_col = norm_headers.index("execution_id") if "execution_id" in norm_headers else -1
            cloud_phone_col = norm_headers.index("cloud_phone_name") if "cloud_phone_name" in norm_headers else -1
            scheduled_time_col = norm_headers.index("scheduled_time") if "scheduled_time" in norm_headers else -1

            # Add missing columns
            header_updates = []
            if status_col == -1:
                headers.append("status")
                status_col = len(headers) - 1
            if used_at_col == -1:
                headers.append("used_at")
                used_at_col = len(headers) - 1
            if phone_col == -1:
                headers.append("phoneTag")
                phone_col = len(headers) - 1
            if execution_id_col == -1:
                headers.append("execution_id")
                execution_id_col = len(headers) - 1
            if cloud_phone_col == -1:
                headers.append("cloud_phone_name")
                cloud_phone_col = len(headers) - 1
            if scheduled_time_col == -1:
                headers.append("scheduled_time")
                scheduled_time_col = len(headers) - 1

            # Update headers if needed
            if any([execution_id_col == -1, cloud_phone_col == -1, scheduled_time_col == -1]):
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f"{sheet_name}!A1:{self._col_to_letter(len(headers))}1",
                    valueInputOption="RAW",
                    body={"values": [headers]}
                ).execute()

                # Re-read values and headers
                result = (
                    self.service.spreadsheets()
                    .values()
                    .get(spreadsheetId=self.spreadsheet_id, range=sheet_name)
                    .execute()
                )
                values = result.get("values", [])
                headers = values[0]

            # Prepare updates
            updates = []
            append_rows = []
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Map existing usernames to row index
            existing_map = {}
            for row_idx, row in enumerate(values[1:], start=2):
                uname = ""
                try:
                    uname = row[username_col] if username_col < len(row) else ""
                except Exception:
                    uname = ""
                if uname:
                    existing_map[str(uname)] = row_idx

            for uname in usernames:
                if uname in existing_map:
                    row_idx = existing_map[uname]
                    # Update all fields
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(status_col + 1)}{row_idx}",
                        "values": [["USED"]],
                    })
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(used_at_col + 1)}{row_idx}",
                        "values": [[current_time]],
                    })
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(phone_col + 1)}{row_idx}",
                        "values": [[phone_tag]],
                    })
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(execution_id_col + 1)}{row_idx}",
                        "values": [[execution_id]],
                    })
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(cloud_phone_col + 1)}{row_idx}",
                        "values": [[cloud_phone_name]],
                    })
                    updates.append({
                        "range": f"{sheet_name}!{self._col_to_letter(scheduled_time_col + 1)}{row_idx}",
                        "values": [[scheduled_time]],
                    })
                else:
                    # Append new row
                    row_vals = [""] * max(len(headers), 7)
                    row_vals[username_col] = uname
                    row_vals[status_col] = "USED"
                    row_vals[used_at_col] = current_time
                    row_vals[phone_col] = phone_tag
                    row_vals[execution_id_col] = execution_id
                    row_vals[cloud_phone_col] = cloud_phone_name
                    row_vals[scheduled_time_col] = scheduled_time
                    append_rows.append(row_vals)

            # Execute updates
            if updates:
                body = {"valueInputOption": "RAW", "data": updates}
                self.service.spreadsheets().values().batchUpdate(
                    spreadsheetId=self.spreadsheet_id, body=body
                ).execute()

            if append_rows:
                self.service.spreadsheets().values().append(
                    spreadsheetId=self.spreadsheet_id,
                    range=sheet_name,
                    valueInputOption="RAW",
                    insertDataOption="INSERT_ROWS",
                    body={"values": append_rows},
                ).execute()

            total_recorded = len(updates) // 6 + len(append_rows)
            logger.info(f"Recorded {total_recorded} usernames with full details")
            return True

        except Exception as e:
            logger.error(f"Failed to record scheduled task: {e}")
            return False

    def get_new_usernames(self, sheet_name: str, count: int = 1) -> List[Dict]:
        """
        Get NEW usernames from username pool sheet
        
        Sheet structure (NO HEADERS):
        Column A: Username
        Column B: Status (NEW/PENDING/USED)
        
        Args:
            sheet_name: Sheet name/tab
            count: Number of usernames to retrieve
            
        Returns:
            List of dicts with 'username', 'row', 'status'
        """
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range=f"{sheet_name}!A:B"
            ).execute()
            
            values = result.get('values', [])
            
            new_usernames = []
            for i, row in enumerate(values, start=1):
                if len(row) >= 2:
                    username = row[0]
                    status = row[1] if len(row) > 1 else "NEW"
                    
                    if status.upper() == "NEW":
                        new_usernames.append({
                            "username": username,
                            "row": i,
                            "status": status
                        })
                        
                        if len(new_usernames) >= count:
                            break
                elif len(row) == 1:
                    # Username without status - treat as NEW
                    new_usernames.append({
                        "username": row[0],
                        "row": i,
                        "status": "NEW"
                    })
                    
                    if len(new_usernames) >= count:
                        break
            
            logger.info(f"Found {len(new_usernames)} NEW usernames in {sheet_name}")
            return new_usernames
            
        except Exception as e:
            logger.error(f"Failed to get NEW usernames: {e}")
            return []
    
    def update_username_status(self, sheet_name: str, row_number: int, new_status: str) -> bool:
        """
        Update username status in column B
        
        Args:
            sheet_name: Sheet name/tab
            row_number: Row number (1-based index)
            new_status: NEW, PENDING, or USED
            
        Returns:
            True if successful
        """
        try:
            range_name = f"{sheet_name}!B{row_number}"
            
            body = {
                'values': [[new_status]]
            }
            
            self.service.spreadsheets().values().update(
                spreadsheetId=self.spreadsheet_id,
                range=range_name,
                valueInputOption='RAW',
                body=body
            ).execute()
            
            logger.info(f"Updated row {row_number} status to: {new_status}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to update status: {e}")
            return False
    
    def log_scheduled_task(self, phone_id: str, date: str, time_utc: str, 
                          phone_tag: str, username: str, account_id: str, 
                          automation_id: str, status: str, task_id: str = "") -> bool:
        """
        Log to Scheduled Tasks Daily sheet
        
        Columns:
        A: Phone ID
        B: Date
        C: Time (UTC)
        D: Phone Tag
        E: Username
        F: Account ID
        G: Automation ID
        H: Status (PENDING/USED)
        I: GeeLark Task ID (task_id)
        
        Args:
            phone_id: Cloud phone ID
            date: Date (YYYY-MM-DD)
            time_utc: Time (HH:MM:SS)
            phone_tag: Phone tag (e.g., "States", "M3")
            username: Username being followed
            account_id: Account ID (1, 2, 3)
            automation_id: Automation ID (e.g., "follow_usernames_task")
            status: PENDING or USED
            
        Returns:
            True if successful
        """
        try:
            row_data = [
                phone_id,
                date,
                time_utc,
                phone_tag,
                username,
                str(account_id),
                automation_id,
                status,
                task_id
            ]
            
            # Get the sheet name (using self context)
            sheet_name = "Sheet1"  # Default, will be overridden by caller
            
            body = {
                'values': [row_data]
            }
            
            self.service.spreadsheets().values().append(
                spreadsheetId=self.spreadsheet_id,
                range=f"A:I",  # Full range to append to (includes task_id)
                valueInputOption='RAW',
                insertDataOption='INSERT_ROWS',
                body=body
            ).execute()
            
            logger.info(f"Logged scheduled task: {phone_id} → {username} (Status: {status})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to log scheduled task: {e}")
            return False
    
    def update_task_status_by_phone_id(self, phone_id: str, new_status: str) -> bool:
        """
        Update task status in Scheduled Tasks sheet by Phone ID
        
        Args:
            phone_id: Phone ID to find
            new_status: USED (when task completes)
            
        Returns:
            True if successful
        """
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range="A:I"
            ).execute()
            
            values = result.get('values', [])
            
            for i, row in enumerate(values, start=1):
                if len(row) > 0 and row[0] == phone_id:
                    # Update status in column H
                    update_range = f"H{i}"
                    body = {'values': [[new_status]]}
                    
                    self.service.spreadsheets().values().update(
                        spreadsheetId=self.spreadsheet_id,
                        range=update_range,
                        valueInputOption='RAW',
                        body=body
                    ).execute()
                    
                    logger.info(f"Updated task status for {phone_id}: {new_status}")
                    return True
            
            logger.warning(f"Phone ID {phone_id} not found in scheduled tasks")
            return False
            
        except Exception as e:
            logger.error(f"Failed to update task status: {e}")
            return False

    def get_sheet_stats(self, sheet_name: str) -> Dict:
        """Get statistics about username pool"""
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range=f"{sheet_name}!A:B"
            ).execute()
            
            values = result.get('values', [])
            
            total = len(values)
            new_count = 0
            pending_count = 0
            used_count = 0
            
            for row in values:
                if len(row) >= 2:
                    status = row[1].upper()
                    if status == "NEW":
                        new_count += 1
                    elif status == "PENDING":
                        pending_count += 1
                    elif status == "USED":
                        used_count += 1
                elif len(row) == 1:
                    # No status column - treat as NEW
                    new_count += 1

            return {
                "total": total,
                "new": new_count,
                "pending": pending_count,
                "used": used_count,
                "available_percentage": (new_count / total * 100) if total > 0 else 0
            }
        except Exception as e:
            logger.error(f"Failed to get sheet stats: {e}")
            return {"error": str(e)}

    def find_username_row(self, sheet_name: str, username: str) -> int:
        """
        Find the row number for a username in the pool sheet (searches column A)

        Returns the 1-based row number or None if not found.
        """
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range=f"{sheet_name}!A:A"
            ).execute()

            values = result.get('values', [])

            for i, row in enumerate(values, start=1):
                if row and len(row) > 0 and str(row[0]).strip() == str(username).strip():
                    return i

            return None
        except Exception as e:
            logger.error(f"Failed to find username row: {e}")
            return None

    def update_scheduled_task_status_by_row(self, sheet_name: str, row_number: int, new_status: str) -> bool:
        """
        Update the Scheduled Tasks sheet status column (H) for a specific row.

        Args:
            sheet_name: Sheet/tab name for the scheduled tasks sheet
            row_number: 1-based row number to update
            new_status: New status string (e.g., USED, FAILED)

        Returns:
            True if successful
        """
        try:
            range_name = f"{sheet_name}!H{row_number}"
            body = {'values': [[new_status]]}
            self.service.spreadsheets().values().update(
                spreadsheetId=self.spreadsheet_id,
                range=range_name,
                valueInputOption='RAW',
                body=body
            ).execute()

            logger.info(f"Updated scheduled tasks sheet row {row_number} status to: {new_status}")
            return True
        except Exception as e:
            logger.error(f"Failed to update scheduled task status: {e}")
            return False
