"""
Geelark Scheduler - Multi-account, tag-based scheduling with time windows
"""

import asyncio
import sqlite3
import requests
import random
import os
import uuid
import time
import hashlib
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional, Tuple
import logging
import config
from sheet_manager import GoogleSheetManager

logger = logging.getLogger(__name__)


# Helper function to get current UTC time
def utc_now():
    """Get current UTC datetime"""
    return datetime.now(timezone.utc)


class GeelarkScheduler:
    """Scheduler for Geelark automation with dynamic tag detection"""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or config.DATABASE_PATH
        self.max_retries = config.MAX_RETRIES
        self.retry_delay = config.RETRY_DELAY_SECONDS
        self.init_database()

    def init_database(self):
        """Initialize SQLite database for logging with multi-account support"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Update execution_logs table to include account_id, tag, and execution tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS execution_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scheduled_at TEXT NOT NULL,
                executed_at TEXT,
                phoneTag TEXT NOT NULL,
                automationId TEXT NOT NULL,
                account_id INTEGER,
                tag TEXT,
                status TEXT NOT NULL,
                retry_count INTEGER DEFAULT 0,
                error_message TEXT,
                execution_id TEXT,
                execution_duration_minutes INTEGER,
                geelark_status TEXT,
                runtime_start TEXT,
                runtime_end TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Add new columns if they don't exist (for existing databases)
        try:
            cursor.execute("ALTER TABLE execution_logs ADD COLUMN account_id INTEGER")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE execution_logs ADD COLUMN tag TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Add execution tracking columns
        try:
            cursor.execute("ALTER TABLE execution_logs ADD COLUMN execution_id TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute(
                "ALTER TABLE execution_logs ADD COLUMN execution_duration_minutes INTEGER"
            )
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE execution_logs ADD COLUMN geelark_status TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE execution_logs ADD COLUMN runtime_start TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE execution_logs ADD COLUMN runtime_end TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Update phone_tags table to include account_id
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS phone_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tag TEXT NOT NULL,
                account_id INTEGER,
                phone_id TEXT,
                is_active INTEGER DEFAULT 1,
                last_checked TEXT,
                last_executed TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(tag, account_id)
            )
        """)

        # Add account_id column if it doesn't exist
        try:
            cursor.execute("ALTER TABLE phone_tags ADD COLUMN account_id INTEGER")
        except sqlite3.OperationalError:
            pass

        try:
            cursor.execute("ALTER TABLE phone_tags ADD COLUMN phone_id TEXT")
        except sqlite3.OperationalError:
            pass

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_scheduled_at ON execution_logs(scheduled_at)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_phone_tag ON execution_logs(phoneTag)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_account_tag ON execution_logs(account_id, tag)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_phone_account ON phone_tags(account_id, tag)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_execution_id ON execution_logs(execution_id)
        """)

        # Create scheduled_tasks table to track scheduled tasks and cancellation
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS scheduled_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scheduled_at TEXT NOT NULL,
                phoneTag TEXT NOT NULL,
                automationId TEXT NOT NULL,
                account_id INTEGER,
                tag TEXT,
                phone_id TEXT,
                status TEXT DEFAULT 'pending',
                cancelled_at TEXT,
                cancelled_by TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(scheduled_at, phoneTag, automationId)
            )
        """)

        # Add cancelled_at column if it doesn't exist
        try:
            cursor.execute("ALTER TABLE scheduled_tasks ADD COLUMN cancelled_at TEXT")
        except sqlite3.OperationalError:
            pass

        try:
            cursor.execute("ALTER TABLE scheduled_tasks ADD COLUMN cancelled_by TEXT")
        except sqlite3.OperationalError:
            pass

        # Add geelark_task_id column to track GeeLark native scheduler task IDs
        try:
            cursor.execute("ALTER TABLE scheduled_tasks ADD COLUMN geelark_task_id TEXT")
        except sqlite3.OperationalError:
            pass

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_at ON scheduled_tasks(scheduled_at)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_status ON scheduled_tasks(status)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_phone ON scheduled_tasks(phoneTag)
        """)

        conn.commit()
        conn.close()

        logger.info(f"Database initialized: {self.db_path}")

    def parse_time_window(self, window_str: str) -> Tuple[int, int]:
        """
        Parse time window string (e.g., "18-21", "23-01") into start and end hours

        Args:
            window_str: Time window in format "HH-HH" (24-hour format)

        Returns:
            Tuple of (start_hour, end_hour)
        """
        try:
            start_str, end_str = window_str.split("-")
            start_hour = int(start_str.strip())
            end_hour = int(end_str.strip())

            # Handle next-day windows (e.g., 23-01 means 23:00 to 01:00 next day)
            if end_hour < start_hour:
                # This is a next-day window, but we'll handle it in scheduling
                pass

            return start_hour, end_hour
        except Exception as e:
            logger.error(f"Failed to parse time window '{window_str}': {e}")
            return 0, 23  # Default to full day

    def _process_devices_from_response(self, devices: List[Dict]) -> List[Dict]:
        """
        Helper method to process a list of device dictionaries and extract phone info

        Args:
            devices: List of device dictionaries from API response

        Returns:
            List of processed phone dicts with phone_id, tag, tags, and status
        """
        phones = []
        for device in devices:
            if isinstance(device, dict):
                phone_id = (
                    device.get("id")
                    or device.get("device_id")
                    or device.get("phoneId")
                    or device.get("phone_id")
                )
                status = device.get("status", device.get("state", "unknown"))

                # Extract tags from the tags array: tags: [{'name': 'M3'}]
                device_tags = device.get("tags", [])
                tag_names = []
                if device_tags and isinstance(device_tags, list):
                    tag_names = [
                        tag.get("name")
                        for tag in device_tags
                        if isinstance(tag, dict) and tag.get("name")
                    ]

                # Use first tag as primary tag, or fallback to serialName/ID
                phone_tag = (
                    tag_names[0]
                    if tag_names
                    else device.get("serialName") or device.get("name") or phone_id
                )

                logger.debug(
                    f"Device: id={phone_id}, tags={tag_names}, primary_tag={phone_tag}, status={status}"
                )

                # Add device with all its tags for proper filtering
                phones.append(
                    {
                        "phone_id": phone_id,
                        "tag": phone_tag,  # Primary tag (first one)
                        "tags": tag_names,  # All tags for filtering
                        "status": status,
                        "device_data": device,
                    }
                )
                logger.info(
                    f"Added device: {phone_tag} (tags: {tag_names}, status: {status})"
                )
            else:
                logger.warning(f"Device is not a dict: {type(device)}, value: {device}")
        return phones

    def fetch_phones_from_geelark(self, account: Dict) -> List[Dict]:
        """
        Fetch phones and their tags from GeeLark API for a specific account with pagination support

        Args:
            account: Account configuration dict with API credentials

        Returns:
            List of phone dicts with phone_id, tag, and status
        """
        try:
            # Build API URL - GeeLark API uses openapi.geelark.com/open/v1
            api_url = os.getenv(
                "GEELARK_API_URL", "https://openapi.geelark.com/open/v1"
            )

            # GeeLark API uses POST method with JSON body
            # Try different endpoint patterns based on API documentation
            endpoints_to_try = [
                "/phone/list",
                "/phone/query",
                "/phone/getList",
                "/cloud-phone/list",
                "/cloud-phone/query",
                "/devices/list",
                "/devices",
            ]

            phones = []
            for endpoint in endpoints_to_try:
                try:
                    full_url = f"{api_url}{endpoint}"
                    logger.info(f"Trying endpoint: {full_url}")

                    # First, try with empty body to get page 1 and understand pagination
                    try:
                        response = requests.post(
                            full_url,
                            json={},
                            headers={
                                "Authorization": f"Bearer {account['auth_token']}",
                                "X-API-Key": account["api_key"],
                                "App-Id": account["app_id"],
                                "Content-Type": "application/json",
                            },
                            timeout=10,
                        )

                        logger.info(
                            f"Response status: {response.status_code} for endpoint {endpoint}"
                        )

                        if response.status_code == 200:
                            try:
                                result = response.json()
                                logger.info(f"✅ Got 200 response from {endpoint}")

                                # Extract data object which contains pagination info
                                data = result.get("data", {})

                                # Check if data is a dict with pagination info (total, pageSize, items)
                                if isinstance(data, dict):
                                    total = data.get("total", 0)
                                    page_size = data.get("pageSize", 10)
                                    current_page = data.get("page", 1)

                                    # Extract devices from items
                                    devices = data.get("items", [])

                                    if isinstance(devices, list) and len(devices) > 0:
                                        logger.info(
                                            f"Found pagination info: total={total}, pageSize={page_size}, current_page={current_page}"
                                        )
                                        logger.info(
                                            f"Found {len(devices)} devices on page {current_page}"
                                        )

                                        # Process devices from first page
                                        phones.extend(
                                            self._process_devices_from_response(devices)
                                        )

                                        # Calculate total pages needed
                                        if total > 0 and page_size > 0:
                                            total_pages = (
                                                total + page_size - 1
                                            ) // page_size  # Ceiling division
                                            logger.info(
                                                f"Total devices: {total}, pageSize: {page_size}, total pages: {total_pages}"
                                            )

                                            # Fetch remaining pages
                                            for page in range(2, total_pages + 1):
                                                try:
                                                    logger.info(
                                                        f"Fetching page {page}/{total_pages}"
                                                    )
                                                    page_response = requests.post(
                                                        full_url,
                                                        json={
                                                            "page": page,
                                                            "pageSize": page_size,
                                                        },
                                                        headers={
                                                            "Authorization": f"Bearer {account['auth_token']}",
                                                            "X-API-Key": account[
                                                                "api_key"
                                                            ],
                                                            "App-Id": account["app_id"],
                                                            "Content-Type": "application/json",
                                                        },
                                                        timeout=10,
                                                    )

                                                    if page_response.status_code == 200:
                                                        page_result = (
                                                            page_response.json()
                                                        )
                                                        page_data = page_result.get(
                                                            "data", {}
                                                        )
                                                        page_devices = page_data.get(
                                                            "items", []
                                                        )

                                                        if isinstance(
                                                            page_devices, list
                                                        ):
                                                            logger.info(
                                                                f"Fetched {len(page_devices)} devices from page {page}"
                                                            )
                                                            phones.extend(
                                                                self._process_devices_from_response(
                                                                    page_devices
                                                                )
                                                            )
                                                        else:
                                                            logger.warning(
                                                                f"Page {page} returned non-list devices: {type(page_devices)}"
                                                            )
                                                    else:
                                                        logger.warning(
                                                            f"Page {page} returned status {page_response.status_code}"
                                                        )
                                                except Exception as e:
                                                    logger.error(
                                                        f"Error fetching page {page}: {e}"
                                                    )
                                                    continue

                                        if phones:
                                            logger.info(
                                                f"✅ Fetched {len(phones)} phones total using endpoint {endpoint} (across all pages)"
                                            )
                                            return phones
                                    else:
                                        # Try fallback parsing if items is not found
                                        logger.warning(
                                            "No 'items' found in data, trying fallback parsing"
                                        )
                                        devices = result.get(
                                            "data",
                                            result.get(
                                                "devices",
                                                result.get(
                                                    "list",
                                                    result.get(
                                                        "items",
                                                        result
                                                        if isinstance(result, list)
                                                        else [],
                                                    ),
                                                ),
                                            ),
                                        )

                                        if not isinstance(devices, list) and isinstance(
                                            devices, dict
                                        ):
                                            nested_devices = (
                                                devices.get("list")
                                                or devices.get("items")
                                                or devices.get("phones")
                                                or devices.get("data")
                                            )
                                            if isinstance(nested_devices, list):
                                                devices = nested_devices

                                        if isinstance(devices, list):
                                            logger.info(
                                                f"Found {len(devices)} devices using fallback parsing"
                                            )
                                            phones.extend(
                                                self._process_devices_from_response(
                                                    devices
                                                )
                                            )
                                            if phones:
                                                logger.info(
                                                    f"✅ Fetched {len(phones)} phones using endpoint {endpoint}"
                                                )
                                                return phones
                                elif isinstance(data, list):
                                    # Data is directly a list of devices
                                    logger.info(
                                        f"Data is directly a list with {len(data)} items"
                                    )
                                    phones.extend(
                                        self._process_devices_from_response(data)
                                    )
                                    if phones:
                                        logger.info(
                                            f"✅ Fetched {len(phones)} phones using endpoint {endpoint}"
                                        )
                                        return phones
                                else:
                                    # Try other parsing methods
                                    devices = result.get(
                                        "devices",
                                        result.get(
                                            "list",
                                            result.get(
                                                "items",
                                                result
                                                if isinstance(result, list)
                                                else [],
                                            ),
                                        ),
                                    )

                                    if not isinstance(devices, list) and isinstance(
                                        devices, dict
                                    ):
                                        nested_devices = (
                                            devices.get("list")
                                            or devices.get("items")
                                            or devices.get("phones")
                                            or devices.get("data")
                                        )
                                        if isinstance(nested_devices, list):
                                            devices = nested_devices

                                    if isinstance(devices, list):
                                        logger.info(
                                            f"Found {len(devices)} devices using alternative parsing"
                                        )
                                        phones.extend(
                                            self._process_devices_from_response(devices)
                                        )
                                        if phones:
                                            logger.info(
                                                f"✅ Fetched {len(phones)} phones using endpoint {endpoint}"
                                            )
                                            return phones

                                    logger.warning(
                                        f"Endpoint {endpoint} returned 200 but no devices found"
                                    )
                                    logger.warning(f"Response structure: {result}")

                            except ValueError as e:
                                logger.error(
                                    f"Failed to parse JSON response from {endpoint}: {e}"
                                )
                                logger.error(
                                    f"Response text (first 1000 chars): {response.text[:1000]}"
                                )
                        else:
                            try:
                                error_body = response.text[:500]
                                logger.warning(
                                    f"❌ Endpoint {endpoint} returned status {response.status_code}: {error_body}"
                                )
                            except Exception:
                                logger.warning(
                                    f"❌ Endpoint {endpoint} returned status {response.status_code}"
                                )
                    except requests.exceptions.RequestException as e:
                        logger.warning(f"❌ Endpoint {endpoint} request failed: {e}")

                except Exception as e:
                    logger.warning(f"❌ Endpoint {endpoint} failed: {e}")
                    import traceback

                    logger.debug(f"Traceback: {traceback.format_exc()}")
                    continue

            if not phones:
                logger.warning(
                    f"Could not fetch devices from GeeLark API for account {account.get('app_id')} - all endpoints failed"
                )
            return phones

        except Exception as e:
            logger.error(
                f"Failed to fetch phones from GeeLark API for account {account.get('app_id')}: {e}"
            )
            return []

    def get_phones_by_tag(self, account: Dict, tag_name: str) -> List[Dict]:
        """
        Get all phones with a specific tag for an account

        Args:
            account: Account configuration
            tag_name: Tag name to filter by

        Returns:
            List of phones with the specified tag
        """
        all_phones = self.fetch_phones_from_geelark(account)
        # Filter by checking if tag_name is in the tags list or matches the primary tag
        tagged_phones = [
            p
            for p in all_phones
            if tag_name in p.get("tags", []) or p.get("tag") == tag_name
        ]
        return tagged_phones

    def schedule_random_time_in_window(
        self, base_date: datetime, start_hour: int, end_hour: int
    ) -> datetime:
        """
        Generate a random time within the specified time window

        Args:
            base_date: Base date to schedule on
            start_hour: Start hour (0-23)
            end_hour: End hour (0-23), can be < start_hour for next-day windows

        Returns:
            Random datetime within the window
        """
        # Handle next-day windows (e.g., 23-01)
        if end_hour < start_hour:
            # Window spans midnight, so we need to handle it differently
            # For simplicity, we'll schedule in the first part (start_hour to 23:59)
            # and the second part (00:00 to end_hour) on the next day
            # For now, let's just use the first part
            end_hour_effective = 23
        else:
            end_hour_effective = end_hour

        # Generate random hour and minute within the window
        random_hour = random.randint(start_hour, end_hour_effective)

        # Random minute (0-59)
        random_minute = random.randint(0, 59)

        scheduled_time = base_date.replace(
            hour=random_hour, minute=random_minute, second=0, microsecond=0
        )

        return scheduled_time

    def ensure_no_tag_overlap(
        self,
        account_schedule: List[Dict],
        new_tag: str,
        new_time: datetime,
        tag_window: Tuple[int, int],
    ) -> datetime:
        """
        Ensure no overlap between tags in the same account

        Args:
            account_schedule: Existing schedule for this account
            new_tag: Tag being scheduled
            new_time: Proposed time
            tag_window: Time window tuple (start_hour, end_hour)

        Returns:
            Adjusted time that doesn't overlap with other tags
        """
        start_hour, end_hour = tag_window

        # Get all scheduled times for other tags in this account
        other_tag_times = [
            task["scheduled_at"]
            for task in account_schedule
            if task.get("tag") != new_tag
        ]

        # If no other tags scheduled, return original time
        if not other_tag_times:
            return new_time

        # Check if proposed time conflicts with other tags
        # We need to ensure tags don't run at the same time
        # For simplicity, we'll add a small random offset if there's a conflict
        min_gap_minutes = 5  # Minimum gap between different tags

        for other_time in other_tag_times:
            time_diff = abs((new_time - other_time).total_seconds() / 60)
            if time_diff < min_gap_minutes:
                # Conflict detected, adjust time
                # Try to move it within the window
                if new_time < other_time:
                    # Move earlier
                    new_time = other_time - timedelta(minutes=min_gap_minutes)
                else:
                    # Move later
                    new_time = other_time + timedelta(minutes=min_gap_minutes)

                # Ensure still within window
                if new_time.hour < start_hour or (
                    end_hour >= start_hour and new_time.hour > end_hour
                ):
                    # Re-randomize within window
                    new_time = self.schedule_random_time_in_window(
                        new_time.replace(hour=0, minute=0), start_hour, end_hour
                    )

        return new_time

    def get_active_phone_tags(self) -> List[str]:
        """
        Get list of all active phone tags across all accounts

        Returns:
            List of phone tag strings from all accounts
        """
        try:
            all_tags = []

            # Fetch phones from all configured accounts
            for account_idx, account in enumerate(config.GEELARK_ACCOUNTS):
                phones = self.fetch_phones_from_geelark(account)

                for phone in phones:
                    phone_tag = phone.get("tag") or phone.get("phone_id")
                    if phone_tag:
                        all_tags.append(phone_tag)

            # Also check database for any additional tags
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT tag FROM phone_tags WHERE is_active = 1")
            db_tags = [row[0] for row in cursor.fetchall() if row[0] not in all_tags]
            conn.close()

            all_tags.extend(db_tags)

            if all_tags:
                logger.info(
                    f"Found {len(all_tags)} active phone tags across all accounts"
                )
                return sorted(set(all_tags))  # Remove duplicates and sort

            logger.warning("No active phone tags found")
            return []

        except Exception as e:
            logger.error(f"Failed to get active phone tags: {e}")
            return []

    def _init_phone_tags(self, tags: List[str]):
        """Initialize phone tags in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        for tag in tags:
            cursor.execute(
                "INSERT OR IGNORE INTO phone_tags (tag, is_active) VALUES (?, 1)",
                (tag,),
            )

        conn.commit()
        conn.close()

    def _sync_phone_tags(self, api_tags: List[str]):
        """Sync phone tags from API to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Mark all as inactive first
        cursor.execute("UPDATE phone_tags SET is_active = 0")

        # Add/update tags from API
        for tag in api_tags:
            cursor.execute(
                "INSERT OR REPLACE INTO phone_tags (tag, is_active, last_checked) VALUES (?, 1, ?)",
                (tag, utc_now().isoformat()),
            )

        conn.commit()
        conn.close()
        logger.info(f"Synced {len(api_tags)} phone tags to database")

    def update_phone_tag_status(self, tag: str, is_active: bool):
        """Update phone tag active status"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE phone_tags SET is_active = ?, last_checked = ? WHERE tag = ?",
            (1 if is_active else 0, utc_now().isoformat(), tag),
        )

        conn.commit()
        conn.close()

    def schedule_daily_tasks(self) -> List[Dict]:
        """
        Generate schedule for next day with multi-account, tag-based scheduling

        For each account:
        - For each tag in the account:
          - Fetch all phones with that tag from GeeLark API
          - Schedule each phone randomly within the tag's time window
          - Ensure no overlap between tags in the same account

        Returns:
            List of scheduled tasks with account_id, tag, phoneTag, and scheduled_at
        """
        if not config.GEELARK_ACCOUNTS:
            logger.warning("No GeeLark accounts configured")
            return []

        base_date = utc_now() + timedelta(days=1)
        base_date = base_date.replace(hour=0, minute=0, second=0, microsecond=0)

        all_schedules = []
        automation_id = os.getenv("AUTOMATION_ID", "follow_usernames_task")

        # Process each account
        for account_idx, account in enumerate(config.GEELARK_ACCOUNTS):
            account_id = account_idx + 1
            account_schedule = []

            logger.info(
                f"Processing account {account_id} (App ID: {account.get('app_id', 'unknown')})"
            )

            # Process each tag for this account
            for tag_config in account.get("tags", []):
                tag_name = tag_config.get("name")
                time_window_str = tag_config.get("window", "0-23")

                if not tag_name:
                    continue

                # Parse time window
                start_hour, end_hour = self.parse_time_window(time_window_str)
                logger.info(
                    f"  Tag '{tag_name}': time window {start_hour:02d}:00 - {end_hour:02d}:00"
                )

                # Fetch phones with this tag
                phones = self.get_phones_by_tag(account, tag_name)

                if not phones:
                    logger.warning(
                        f"  No phones found for tag '{tag_name}' in account {account_id}"
                    )
                    continue

                logger.info(f"  Found {len(phones)} phones with tag '{tag_name}'")

                # Schedule each phone randomly within the time window
                for phone in phones:
                    phone_tag = phone.get("tag") or phone.get("phone_id")

                    # Generate random time within window
                    scheduled_time = self.schedule_random_time_in_window(
                        base_date, start_hour, end_hour
                    )

                    # Ensure no overlap with other tags in same account
                    scheduled_time = self.ensure_no_tag_overlap(
                        account_schedule,
                        tag_name,
                        scheduled_time,
                        (start_hour, end_hour),
                    )

                    task = {
                        "phoneTag": phone_tag,
                        "scheduled_at": scheduled_time,
                        "automationId": automation_id,
                        "account_id": account_id,
                        "tag": tag_name,
                        "phone_id": phone.get("phone_id"),
                    }

                    account_schedule.append(task)
                    all_schedules.append(task)

                    logger.debug(
                        f"    Scheduled {phone_tag} at {scheduled_time.strftime('%H:%M')}"
                    )

            logger.info(
                f"Account {account_id}: {len(account_schedule)} tasks scheduled"
            )

        # Sort all schedules by scheduled_at
        all_schedules.sort(key=lambda x: x["scheduled_at"])

        logger.info(
            f"Total schedule: {len(all_schedules)} tasks across {len(config.GEELARK_ACCOUNTS)} accounts"
        )
        if all_schedules:
            logger.info(
                f"First task: {all_schedules[0]['scheduled_at']} ({all_schedules[0].get('tag')})"
            )
            logger.info(
                f"Last task: {all_schedules[-1]['scheduled_at']} ({all_schedules[-1].get('tag')})"
            )

        # Save scheduled tasks to database
        if all_schedules:
            self.save_scheduled_tasks_to_database(all_schedules)

        # Save scheduled tasks to Google Sheets
        if all_schedules:
            self.save_scheduled_tasks_to_sheet(all_schedules)

        # Attempt to schedule tasks in GeeLark's native scheduler (to appear in Logs tab)
        # This allows visibility in GeeLark's Automation > Logs interface
        if all_schedules:
            logger.info("Attempting to schedule tasks in GeeLark's native scheduler...")
            scheduled_count = 0
            for task in all_schedules:
                geelark_task_id = self.schedule_task_in_geelark(
                    phone_tag=task.get("phoneTag"),
                    automation_id=task.get("automationId"),
                    scheduled_at=task.get("scheduled_at"),
                    account_id=task.get("account_id"),
                    phone_id=task.get("phone_id"),
                )
                if geelark_task_id:
                    scheduled_count += 1
                    # Store GeeLark task ID in database for tracking
                    try:
                        conn = sqlite3.connect(self.db_path)
                        cursor = conn.cursor()
                        scheduled_at_str = (
                            task["scheduled_at"].isoformat()
                            if isinstance(task["scheduled_at"], datetime)
                            else task["scheduled_at"]
                        )
                        cursor.execute(
                            """
                            UPDATE scheduled_tasks 
                            SET geelark_task_id = ? 
                            WHERE phoneTag = ? AND scheduled_at = ? AND status = 'pending'
                        """,
                            (geelark_task_id, task.get("phoneTag"), scheduled_at_str),
                        )
                        conn.commit()
                        conn.close()
                    except Exception as e:
                        logger.warning(f"Could not store GeeLark task ID: {e}")

            if scheduled_count > 0:
                logger.info(
                    f"✅ Successfully scheduled {scheduled_count}/{len(all_schedules)} tasks in GeeLark's native scheduler"
                )
            else:
                logger.info(
                    "ℹ️ Tasks were saved locally but could not be scheduled in GeeLark's native scheduler. "
                    "They will still execute at the scheduled time and appear in GeeLark's Logs after execution."
                )

        return all_schedules

    def has_tasks_for_tomorrow(self) -> bool:
        """
        Check if tasks already exist for tomorrow (UTC)
        
        Returns:
            True if pending tasks exist for tomorrow, False otherwise
        """
        try:
            tomorrow_start = (utc_now() + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            tomorrow_end = tomorrow_start + timedelta(days=1)

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT COUNT(*) FROM scheduled_tasks
                WHERE scheduled_at >= ? AND scheduled_at < ? AND status = 'pending'
            """,
                (tomorrow_start.isoformat(), tomorrow_end.isoformat()),
            )

            count = cursor.fetchone()[0]
            conn.close()

            return count > 0
        except Exception as e:
            logger.error(f"Failed to check for existing tasks: {e}")
            return False

    def load_tasks_for_tomorrow(self) -> List[Dict]:
        """
        Load existing scheduled tasks for tomorrow from database
        
        Returns:
            List of task dictionaries in the same format as schedule_daily_tasks
        """
        try:
            tomorrow_start = (utc_now() + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            tomorrow_end = tomorrow_start + timedelta(days=1)

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT scheduled_at, phoneTag, automationId, account_id, tag, phone_id
                FROM scheduled_tasks
                WHERE scheduled_at >= ? AND scheduled_at < ? AND status = 'pending'
                ORDER BY scheduled_at ASC
            """,
                (tomorrow_start.isoformat(), tomorrow_end.isoformat()),
            )

            rows = cursor.fetchall()
            conn.close()

            tasks = []
            for row in rows:
                scheduled_at_str, phone_tag, automation_id, account_id, tag, phone_id = row
                # Parse scheduled_at back to datetime
                scheduled_at = datetime.fromisoformat(scheduled_at_str.replace("Z", "+00:00"))
                if scheduled_at.tzinfo is None:
                    scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

                tasks.append({
                    "scheduled_at": scheduled_at,
                    "phoneTag": phone_tag,
                    "automationId": automation_id,
                    "account_id": account_id,
                    "tag": tag,
                    "phone_id": phone_id,
                })

            logger.info(f"Loaded {len(tasks)} existing tasks for tomorrow from database")
            return tasks
        except Exception as e:
            logger.error(f"Failed to load tasks for tomorrow: {e}")
            return []

    def has_scheduled_today(self) -> bool:
        """
        Check if we've already scheduled tasks today (to avoid duplicate scheduling)
        
        Returns:
            True if tasks were scheduled today, False otherwise
        """
        try:
            today_start = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
            today_end = today_start + timedelta(days=1)

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Check if any tasks were created today (for any date)
            cursor.execute(
                """
                SELECT COUNT(*) FROM scheduled_tasks
                WHERE created_at >= ? AND created_at < ?
            """,
                (today_start.isoformat(), today_end.isoformat()),
            )

            count = cursor.fetchone()[0]
            conn.close()

            return count > 0
        except Exception as e:
            logger.error(f"Failed to check if scheduled today: {e}")
            return False

    def is_scheduling_time(self) -> bool:
        """
        Check if it's time to schedule (configurable via SCHEDULE_HOUR, SCHEDULE_MINUTE, and SCHEDULE_SECOND)
        
        Returns:
            True if current time matches configured schedule time (within 1 second window), False otherwise
        """
        now = utc_now()
        schedule_hour = config.SCHEDULE_HOUR
        schedule_minute = config.SCHEDULE_MINUTE
        schedule_second = config.SCHEDULE_SECOND
        # Check if it's the configured schedule time (within 1 second window)
        return (
            now.hour == schedule_hour
            and now.minute == schedule_minute
            and now.second == schedule_second
        )

    def save_scheduled_tasks_to_database(self, tasks: List[Dict]):
        """Save scheduled tasks to database for tracking and cancellation"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # First, mark all existing pending tasks for tomorrow as 'replaced'
            tomorrow_start = (utc_now() + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            tomorrow_end = tomorrow_start + timedelta(days=1)

            cursor.execute(
                """
                UPDATE scheduled_tasks 
                SET status = 'replaced' 
                WHERE scheduled_at >= ? AND scheduled_at < ? AND status = 'pending'
            """,
                (tomorrow_start.isoformat(), tomorrow_end.isoformat()),
            )

            # Insert new scheduled tasks
            for task in tasks:
                scheduled_at = task["scheduled_at"]
                if isinstance(scheduled_at, datetime):
                    scheduled_at_str = scheduled_at.isoformat()
                else:
                    scheduled_at_str = scheduled_at

                cursor.execute(
                    """
                    INSERT OR REPLACE INTO scheduled_tasks 
                    (scheduled_at, phoneTag, automationId, account_id, tag, phone_id, status)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending')
                """,
                    (
                        scheduled_at_str,
                        task.get("phoneTag", ""),
                        task.get("automationId", ""),
                        task.get("account_id"),
                        task.get("tag"),
                        task.get("phone_id"),
                    ),
                )

            conn.commit()
            conn.close()
            logger.info(f"Saved {len(tasks)} scheduled tasks to database")
        except Exception as e:
            logger.error(f"Failed to save scheduled tasks to database: {e}")

    def cancel_scheduled_task(
        self,
        phone_tag: str,
        scheduled_at: Optional[str] = None,
        account_id: Optional[int] = None,
    ) -> Dict:
        """
        Cancel a scheduled task

        Args:
            phone_tag: Phone tag to cancel task for
            scheduled_at: Optional scheduled time (ISO format). If None, cancels all pending tasks for this phone
            account_id: Optional account ID

        Returns:
            Dictionary with cancellation result
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cancelled_at = utc_now().isoformat()

            if scheduled_at:
                # Cancel specific task
                cursor.execute(
                    """
                    UPDATE scheduled_tasks 
                    SET status = 'cancelled', cancelled_at = ?, cancelled_by = 'api'
                    WHERE phoneTag = ? AND scheduled_at = ? AND status = 'pending'
                """,
                    (cancelled_at, phone_tag, scheduled_at),
                )
            else:
                # Cancel all pending tasks for this phone
                cursor.execute(
                    """
                    UPDATE scheduled_tasks 
                    SET status = 'cancelled', cancelled_at = ?, cancelled_by = 'api'
                    WHERE phoneTag = ? AND status = 'pending'
                """,
                    (cancelled_at, phone_tag),
                )

            rows_affected = cursor.rowcount
            conn.commit()
            conn.close()

            if rows_affected > 0:
                logger.info(
                    f"Cancelled {rows_affected} scheduled task(s) for {phone_tag}"
                )
                return {
                    "status": "success",
                    "message": f"Cancelled {rows_affected} task(s)",
                    "phoneTag": phone_tag,
                    "cancelled_count": rows_affected,
                }
            else:
                return {
                    "status": "not_found",
                    "message": "No pending tasks found to cancel",
                    "phoneTag": phone_tag,
                }
        except Exception as e:
            logger.error(f"Failed to cancel scheduled task: {e}")
            return {"status": "error", "error": str(e), "phoneTag": phone_tag}

    def is_task_cancelled(self, phone_tag: str, scheduled_at: datetime) -> bool:
        """Check if a scheduled task is cancelled"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            scheduled_at_str = (
                scheduled_at.isoformat()
                if isinstance(scheduled_at, datetime)
                else scheduled_at
            )

            cursor.execute(
                """
                SELECT status FROM scheduled_tasks
                WHERE phoneTag = ? AND scheduled_at = ?
            """,
                (phone_tag, scheduled_at_str),
            )

            result = cursor.fetchone()
            conn.close()

            if result:
                return result[0] == "cancelled"
            return False
        except Exception as e:
            logger.error(f"Failed to check if task is cancelled: {e}")
            return False

    def get_scheduled_tasks(
        self,
        status: Optional[str] = None,
        phone_tag: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict]:
        """Get scheduled tasks from database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            query = "SELECT * FROM scheduled_tasks WHERE 1=1"
            params = []

            if status:
                query += " AND status = ?"
                params.append(status)

            if phone_tag:
                query += " AND phoneTag = ?"
                params.append(phone_tag)

            query += " ORDER BY scheduled_at DESC LIMIT ?"
            params.append(limit)

            cursor.execute(query, params)
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            conn.close()

            return [dict(zip(columns, row)) for row in rows]
        except Exception as e:
            logger.error(f"Failed to get scheduled tasks: {e}")
            return []

    def save_scheduled_tasks_to_sheet(self, tasks: List[Dict]):
        """Save scheduled tasks to Google Sheets"""
        try:
            sheet_id = config.SCHEDULED_TASKS_SHEET_ID
            sheet_name = config.SCHEDULED_TASKS_SHEET_NAME
            creds_file = config.CREDENTIALS_FILE

            if not sheet_id or not os.path.exists(creds_file):
                logger.warning(
                    "Scheduled tasks sheet not configured or credentials missing"
                )
                return

            manager = GoogleSheetManager(sheet_id, creds_file)

            # Get cancelled tasks from database to show correct status
            cancelled_tasks = {}
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT scheduled_at, phoneTag, status 
                    FROM scheduled_tasks 
                    WHERE status = 'cancelled'
                """)
                for row in cursor.fetchall():
                    key = f"{row[1]}_{row[0]}"  # phoneTag_scheduled_at
                    cancelled_tasks[key] = row[2]
                conn.close()
            except Exception as e:
                logger.warning(f"Could not fetch cancelled tasks: {e}")

            # Prepare headers
            headers = [
                "Date",
                "Time (UTC)",
                "Phone Tag",
                "Account ID",
                "Tag",
                "Automation ID",
                "Status",
                "Phone ID",
            ]

            # Prepare data rows
            rows = [headers]
            for task in tasks:
                scheduled_dt = task["scheduled_at"]
                if isinstance(scheduled_dt, datetime):
                    date_str = scheduled_dt.strftime("%Y-%m-%d")
                    time_str = scheduled_dt.strftime("%H:%M:%S")
                    scheduled_at_str = scheduled_dt.isoformat()
                else:
                    # Parse if it's a string
                    scheduled_dt = datetime.fromisoformat(
                        scheduled_dt.replace("Z", "+00:00")
                    )
                    date_str = scheduled_dt.strftime("%Y-%m-%d")
                    time_str = scheduled_dt.strftime("%H:%M:%S")
                    scheduled_at_str = (
                        scheduled_dt.isoformat()
                        if isinstance(scheduled_dt, datetime)
                        else scheduled_dt
                    )

                # Check if task is cancelled
                phone_tag = task.get("phoneTag", "")
                task_key = f"{phone_tag}_{scheduled_at_str}"
                status = "Cancelled" if task_key in cancelled_tasks else "Pending"

                rows.append(
                    [
                        date_str,
                        time_str,
                        phone_tag,
                        task.get("account_id", ""),
                        task.get("tag", ""),
                        task.get("automationId", ""),
                        status,
                        task.get("phone_id", ""),
                    ]
                )

            # Get existing data to check if headers exist
            try:
                result = (
                    manager.service.spreadsheets()
                    .values()
                    .get(spreadsheetId=sheet_id, range=sheet_name)
                    .execute()
                )

                existing_values = result.get("values", [])

                # If sheet has headers, append after them, otherwise replace
                if existing_values and len(existing_values) > 0:
                    # Check if first row is headers
                    if existing_values[0] == headers:
                        # Clear old data (keep headers)
                        manager.service.spreadsheets().values().clear(
                            spreadsheetId=sheet_id, range=f"{sheet_name}!A2:Z1000"
                        ).execute()
                        # Append new data starting from row 2
                        manager.service.spreadsheets().values().update(
                            spreadsheetId=sheet_id,
                            range=f"{sheet_name}!A2",
                            valueInputOption="RAW",
                            body={"values": rows[1:]},
                        ).execute()
                    else:
                        # Replace all data
                        manager.service.spreadsheets().values().update(
                            spreadsheetId=sheet_id,
                            range=f"{sheet_name}!A1",
                            valueInputOption="RAW",
                            body={"values": rows},
                        ).execute()
                else:
                    # Sheet is empty, write headers and data
                    manager.service.spreadsheets().values().update(
                        spreadsheetId=sheet_id,
                        range=f"{sheet_name}!A1",
                        valueInputOption="RAW",
                        body={"values": rows},
                    ).execute()

                logger.info(f"Saved {len(tasks)} scheduled tasks to Google Sheet")
            except Exception as e:
                logger.error(f"Failed to save scheduled tasks to Google Sheet: {e}")
        except Exception as e:
            logger.error(f"Error saving scheduled tasks to Google Sheet: {e}")

    def schedule_task_in_geelark(
        self,
        phone_tag: str,
        automation_id: str,
        scheduled_at: datetime,
        account_id: Optional[int] = None,
        phone_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Schedule a custom automation task in GeeLark's native scheduler
        (appears in Automation > Logs tab)
        
        Pattern based on Geelark project's Instagram Reels scheduling:
        - Uses direct endpoint with id, scheduleAt, and automationId
        - Similar structure to /rpa/task/instagramPubReels but for automations

        Args:
            phone_tag: Phone tag to run automation on
            automation_id: Automation identifier (e.g., "follow_usernames_task")
            scheduled_at: When to schedule the task (UTC datetime)
            account_id: Account ID (1-based index into GEELARK_ACCOUNTS)
            phone_id: Optional phone ID from GeeLark

        Returns:
            GeeLark task ID if successful, None otherwise
        """
        try:
            # Get account credentials
            account = None
            if account_id and 1 <= account_id <= len(config.GEELARK_ACCOUNTS):
                account = config.GEELARK_ACCOUNTS[account_id - 1]
            elif config.GEELARK_ACCOUNTS:
                account = config.GEELARK_ACCOUNTS[0]

            if not account:
                logger.error("No GeeLark account configured for scheduling")
                return None

            api_url = os.getenv(
                "GEELARK_API_URL", "https://openapi.geelark.com/open/v1"
            )

            # Format scheduled_at as Unix timestamp in SECONDS (as per API docs)
            schedule_at_timestamp = int(
                scheduled_at.timestamp()
            )  # Seconds, not milliseconds

            # Use phone_id if available, otherwise fallback to phone_tag
            # API requires 'id' to be the Cloud phone ID
            phone_id_to_use = phone_id if phone_id else phone_tag

            # Generate trace ID for request (as per Geelark project)
            trace_id = str(uuid.uuid4())

            # Use API key authentication with signature (as per Geelark project _headers_key method)
            # This is the PRIMARY method used by Geelark project for RPA tasks like Instagram Reels
            ts = str(int(time.time() * 1000))  # Milliseconds timestamp
            nonce = trace_id.replace("-", "")[:6]  # First 6 chars of traceId
            raw = account["app_id"] + trace_id + ts + nonce + account["api_key"]
            sign = hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()
            headers_key = {
                "appId": account["app_id"],
                "traceId": trace_id,
                "ts": ts,
                "nonce": nonce,
                "sign": sign,
                "Content-Type": "application/json",
            }

            # Also try Bearer token authentication (alternative method from Geelark project)
            headers_token = {
                "traceId": trace_id,
                "Authorization": f"Bearer {account['auth_token']}",
                "Content-Type": "application/json",
            }

            # Try different endpoints for scheduling automations
            # Based on Geelark project patterns:
            # - They use /task/add with taskType: 1 for videos (with envId in list)
            # - They use /rpa/task/instagramPubReels for Instagram Reels (with id, scheduleAt, key-based auth)
            # For custom automations, we'll try similar patterns with key-based authentication (PRIMARY)
            endpoints_to_try = [
                # PRIORITY 1: Try RPA-style endpoint with key-based auth (like Instagram Reels)
                # Pattern: {"id": phone_id, "scheduleAt": timestamp, "automationId": "..."}
                {
                    "url": f"{api_url}/rpa/task/automation",
                    "payload": {
                        "id": phone_id_to_use,  # Phone ID (required, like Instagram Reels)
                        "scheduleAt": schedule_at_timestamp,  # Unix timestamp in seconds
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_key,  # Use key-based auth (like Instagram Reels)
                },
                # PRIORITY 2: Try with token auth (alternative)
                {
                    "url": f"{api_url}/rpa/task/automation",
                    "payload": {
                        "id": phone_id_to_use,
                        "scheduleAt": schedule_at_timestamp,
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_token,
                },
                # PRIORITY 3: Try automation-specific RPA endpoint with key auth
                {
                    "url": f"{api_url}/rpa/task/runAutomation",
                    "payload": {
                        "id": phone_id_to_use,
                        "scheduleAt": schedule_at_timestamp,
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_key,
                },
                # PRIORITY 4: Try runCustomAutomation endpoint (variation)
                {
                    "url": f"{api_url}/rpa/task/runCustomAutomation",
                    "payload": {
                        "id": phone_id_to_use,
                        "scheduleAt": schedule_at_timestamp,
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_key,
                },
                # PRIORITY 5: Try executeAutomation endpoint (variation)
                {
                    "url": f"{api_url}/rpa/task/executeAutomation",
                    "payload": {
                        "id": phone_id_to_use,
                        "scheduleAt": schedule_at_timestamp,
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_key,
                },
                # PRIORITY 6: Try /task/add with taskType 2 and key auth (matching Geelark's video pattern)
                {
                    "url": f"{api_url}/task/add",
                    "payload": {
                        "planName": f"AutoSchedule_{automation_id}_{phone_tag}",
                        "taskType": 2,  # 2 for automations (1 is for videos as per Geelark)
                        "list": [
                            {
                                "scheduleAt": schedule_at_timestamp,
                                "envId": phone_id_to_use,  # Use envId as per Geelark project
                                "id": phone_id_to_use,  # Also include id
                                "automationId": automation_id,
                                "tag": phone_tag,
                            }
                        ],
                    },
                    "headers": headers_key,
                },
                # PRIORITY 7: Try /task/add with token auth
                {
                    "url": f"{api_url}/task/add",
                    "payload": {
                        "planName": f"AutoSchedule_{automation_id}_{phone_tag}",
                        "taskType": 2,
                        "list": [
                            {
                                "scheduleAt": schedule_at_timestamp,
                                "envId": phone_id_to_use,
                                "id": phone_id_to_use,
                                "automationId": automation_id,
                                "tag": phone_tag,
                            }
                        ],
                    },
                    "headers": headers_token,
                },
                # PRIORITY 8: Try direct automation schedule with key auth
                {
                    "url": f"{api_url}/automation/schedule",
                    "payload": {
                        "id": phone_id_to_use,
                        "scheduleAt": schedule_at_timestamp,
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_key,
                },
                # PRIORITY 9: Try automation schedule with envId
                {
                    "url": f"{api_url}/automation/schedule",
                    "payload": {
                        "id": phone_id_to_use,
                        "envId": phone_id_to_use,
                        "scheduleAt": schedule_at_timestamp,
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_key,
                },
                # PRIORITY 10: Try automation task add endpoint
                {
                    "url": f"{api_url}/automation/task/add",
                    "payload": {
                        "id": phone_id_to_use,
                        "envId": phone_id_to_use,
                        "scheduleAt": schedule_at_timestamp,
                        "automationId": automation_id,
                        "tag": phone_tag,
                    },
                    "headers": headers_key,
                },
            ]

            for endpoint_config in endpoints_to_try:
                try:
                    # Use headers from endpoint config (may vary per endpoint)
                    endpoint_headers = endpoint_config.get("headers", headers_key)
                    response = requests.post(
                        endpoint_config["url"],
                        json=endpoint_config["payload"],
                        headers=endpoint_headers,
                        timeout=30,
                    )

                    if response.status_code == 200:
                        result = response.json()

                        # Check for success (code 0 or status success)
                        if result.get("code") == 0 or result.get("status") == "success":
                            data = result.get("data", {})

                            # Extract task ID from various possible response structures
                            task_id = (
                                data.get("taskId") or data.get("taskIds", [None])[0]
                                if isinstance(data.get("taskIds"), list)
                                else None or data.get("id") or result.get("taskId")
                            )

                            if task_id:
                                logger.info(
                                    f"✅ Scheduled task in GeeLark for {phone_tag} (ID: {phone_id_to_use}) at {scheduled_at.isoformat()} (Task ID: {task_id})"
                                )
                                return task_id
                            else:
                                logger.warning(
                                    f"Scheduled task in GeeLark but no task ID returned: {result}"
                                )
                                return "scheduled"  # Return placeholder if scheduled but no ID
                        else:
                            # Log the actual error response from GeeLark
                            error_msg = (
                                result.get("msg")
                                or result.get("message")
                                or "Unknown error"
                            )
                            error_code = result.get("code", "N/A")
                            logger.warning(
                                f"❌ {endpoint_config['url']} failed: code={error_code}, msg={error_msg}"
                            )
                            logger.debug(f"Full response: {result}")
                            continue
                    else:
                        # Log non-200 HTTP responses with error body
                        try:
                            error_body = (
                                response.text[:500]
                                if hasattr(response, "text")
                                else str(response.content[:500])
                            )
                            logger.warning(
                                f"❌ {endpoint_config['url']} HTTP {response.status_code}: {error_body}"
                            )
                        except Exception:
                            logger.warning(
                                f"❌ {endpoint_config['url']} HTTP {response.status_code}"
                            )
                        continue

                except requests.exceptions.RequestException as e:
                    logger.warning(
                        f"❌ {endpoint_config['url']} request exception: {e}"
                    )
                    continue
                except Exception as e:
                    logger.warning(f"❌ {endpoint_config['url']} error: {e}")
                    import traceback

                    logger.debug(f"Traceback: {traceback.format_exc()}")
                    continue

            logger.warning(
                f"Could not schedule task in GeeLark for {phone_tag} - all endpoints failed"
            )
            return None

        except Exception as e:
            logger.error(f"Error scheduling task in GeeLark: {e}")
            return None

    def trigger_automation(
        self,
        phone_tag: str,
        automation_id: str,
        account_id: Optional[int] = None,
        retry_count: int = 0,
    ) -> Dict:
        """
        Trigger Geelark automation via API with account-specific credentials

        Args:
            phone_tag: Phone tag to run automation on
            automation_id: Automation identifier
            account_id: Account ID (1-based index into GEELARK_ACCOUNTS)
            retry_count: Current retry attempt

        Returns:
            Result dictionary with status
        """
        try:
            # Get account credentials
            account = None
            if account_id and 1 <= account_id <= len(config.GEELARK_ACCOUNTS):
                account = config.GEELARK_ACCOUNTS[account_id - 1]
            elif config.GEELARK_ACCOUNTS:
                # Default to first account if not specified
                account = config.GEELARK_ACCOUNTS[0]

            if not account:
                logger.error("No GeeLark account configured")
                return {
                    "status": "fail",
                    "error": "No account configured",
                    "phoneTag": phone_tag,
                }

            # Use configured Geelark API endpoint
            api_url = os.getenv(
                "GEELARK_API_URL", "https://openapi.geelark.com/open/v1"
            )
            endpoint = os.getenv("GEELARK_AUTOMATION_ENDPOINT", "/automation/run")
            url = f"{api_url.rstrip('/')}{endpoint}"

            payload = {
                "tag": phone_tag,
                "automationId": automation_id,
                "timestamp": utc_now().isoformat(),
            }

            headers = {
                "Authorization": f"Bearer {account['auth_token']}",
                "X-API-Key": account["api_key"],
                "App-Id": account["app_id"],
                "Content-Type": "application/json",
            }

            # For testing without real API
            if not account.get("auth_token"):
                logger.warning(
                    f"No API token configured - simulating success for {phone_tag}"
                )
                return {
                    "status": "success",
                    "message": f"Simulated trigger for {phone_tag}",
                    "phoneTag": phone_tag,
                }

            execution_start_time = utc_now()
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()

            result = response.json()

            # Extract execution ID from response (handle different response structures)
            execution_id = None
            if isinstance(result, dict):
                # Try data.taskId (for RPA tasks like Instagram Reels)
                data = result.get("data", {})
                if isinstance(data, dict):
                    execution_id = (
                        data.get("taskId")
                        or data.get("executionId")
                        or data.get("id")
                        or data.get("task_id")
                    )

                # If not found in data, try root level
                if not execution_id:
                    execution_id = (
                        result.get("taskId")
                        or result.get("executionId")
                        or result.get("id")
                    )

            if execution_id:
                logger.info(
                    f"Successfully triggered automation for {phone_tag} (account {account_id}), execution ID: {execution_id}"
                )
            else:
                logger.info(
                    f"Successfully triggered automation for {phone_tag} (account {account_id}), but no execution ID found in response"
                )
                logger.debug(f"Response structure: {result}")

            return {
                "status": "success",
                "response": result,
                "phoneTag": phone_tag,
                "account_id": account_id,
                "execution_id": execution_id,
                "execution_start_time": execution_start_time.isoformat(),
            }

        except requests.exceptions.RequestException as e:
            error_msg = str(e)
            logger.error(f"Failed to trigger automation for {phone_tag}: {error_msg}")

            # Retry logic
            if retry_count < self.max_retries:
                logger.info(
                    f"Retrying {phone_tag} (attempt {retry_count + 1}/{self.max_retries})"
                )
                asyncio.sleep(self.retry_delay)
                return self.trigger_automation(
                    phone_tag, automation_id, account_id, retry_count + 1
                )

            return {
                "status": "fail",
                "error": error_msg,
                "phoneTag": phone_tag,
                "account_id": account_id,
                "retry_count": retry_count,
            }
        except Exception as e:
            logger.error(f"Unexpected error triggering automation: {e}")
            return {
                "status": "fail",
                "error": str(e),
                "phoneTag": phone_tag,
                "account_id": account_id,
            }

    def get_execution_status(
        self, execution_id: str, account_id: Optional[int] = None
    ) -> Optional[Dict]:
        """
        Query GeeLark API for execution status by execution ID

        Args:
            execution_id: Execution/task ID from GeeLark
            account_id: Account ID (1-based index into GEELARK_ACCOUNTS)

        Returns:
            Dictionary with execution status, runtime, duration, or None if not found
        """
        try:
            # Get account credentials
            account = None
            if account_id and 1 <= account_id <= len(config.GEELARK_ACCOUNTS):
                account = config.GEELARK_ACCOUNTS[account_id - 1]
            elif config.GEELARK_ACCOUNTS:
                account = config.GEELARK_ACCOUNTS[0]

            if not account:
                logger.error("No GeeLark account configured for status query")
                return None

            # Try different endpoints for querying task status
            api_url = os.getenv(
                "GEELARK_API_URL", "https://openapi.geelark.com/open/v1"
            )
            endpoints_to_try = [
                "/task/query",
                "/task/detail",
                "/rpa/task/query",
                "/automation/status",
            ]

            for endpoint in endpoints_to_try:
                try:
                    url = f"{api_url.rstrip('/')}{endpoint}"
                    payload = {"taskId": execution_id}  # Try taskId first
                    if endpoint == "/automation/status":
                        payload = {"executionId": execution_id}

                    headers = {
                        "Authorization": f"Bearer {account['auth_token']}",
                        "X-API-Key": account["api_key"],
                        "App-Id": account["app_id"],
                        "Content-Type": "application/json",
                    }

                    response = requests.post(
                        url, json=payload, headers=headers, timeout=10
                    )
                    if response.status_code == 200:
                        result = response.json()
                        if result.get("code") == 0 or result.get("status") == "success":
                            data = result.get("data", result)
                            return {
                                "execution_id": execution_id,
                                "status": data.get("status") or data.get("taskStatus"),
                                "runtime_start": data.get("startTime")
                                or data.get("runtimeStart"),
                                "runtime_end": data.get("endTime")
                                or data.get("runtimeEnd"),
                                "duration_minutes": data.get("duration")
                                or data.get("executionTime"),
                                "geelark_status": data.get("status")
                                or data.get("taskStatus"),
                            }
                except Exception as e:
                    logger.debug(f"Endpoint {endpoint} failed: {e}")
                    continue

            logger.warning(f"Could not query execution status for {execution_id}")
            return None

        except Exception as e:
            logger.error(f"Error querying execution status: {e}")
            return None

    def log_execution(self, log_data: Dict):
        """Save execution log to database with account, tag, and execution tracking info"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Calculate execution duration if runtime_start and runtime_end are provided
        execution_duration_minutes = None
        runtime_start = log_data.get("runtime_start") or log_data.get(
            "execution_start_time"
        )
        runtime_end = log_data.get("runtime_end") or log_data.get("executed_at")

        if runtime_start and runtime_end:
            try:
                start_dt = datetime.fromisoformat(runtime_start.replace("Z", "+00:00"))
                end_dt = datetime.fromisoformat(runtime_end.replace("Z", "+00:00"))
                if start_dt.tzinfo is None:
                    start_dt = start_dt.replace(tzinfo=timezone.utc)
                if end_dt.tzinfo is None:
                    end_dt = end_dt.replace(tzinfo=timezone.utc)
                duration = (
                    end_dt - start_dt
                ).total_seconds() / 60  # Convert to minutes
                execution_duration_minutes = int(round(duration))
            except (ValueError, AttributeError) as e:
                logger.warning(f"Could not calculate execution duration: {e}")

        cursor.execute(
            """
            INSERT INTO execution_logs 
            (scheduled_at, executed_at, phoneTag, automationId, account_id, tag, status, retry_count, error_message,
             execution_id, execution_duration_minutes, geelark_status, runtime_start, runtime_end)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                log_data["scheduled_at"],
                log_data.get("executed_at", utc_now().isoformat()),
                log_data["phoneTag"],
                log_data["automationId"],
                log_data.get("account_id"),
                log_data.get("tag"),
                log_data["status"],
                log_data.get("retry_count", 0),
                log_data.get("error_message", ""),
                log_data.get("execution_id"),
                execution_duration_minutes,
                log_data.get("geelark_status"),
                runtime_start,
                runtime_end,
            ),
        )

        # Update last execution time for phone tag
        account_id = log_data.get("account_id")
        tag = log_data.get("tag")
        phone_tag = log_data["phoneTag"]

        if account_id and tag:
            cursor.execute(
                "UPDATE phone_tags SET last_executed = ? WHERE tag = ? AND account_id = ?",
                (log_data.get("executed_at", utc_now().isoformat()), tag, account_id),
            )
        else:
            cursor.execute(
                "UPDATE phone_tags SET last_executed = ? WHERE tag = ?",
                (log_data.get("executed_at", utc_now().isoformat()), phone_tag),
            )

        conn.commit()
        conn.close()

    def get_execution_logs(
        self, limit: int = 100, phone_tag: Optional[str] = None
    ) -> List[Dict]:
        """Retrieve execution logs"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        if phone_tag:
            cursor.execute(
                "SELECT * FROM execution_logs WHERE phoneTag = ? ORDER BY created_at DESC LIMIT ?",
                (phone_tag, limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM execution_logs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )

        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        conn.close()

        return [dict(zip(columns, row)) for row in rows]

    def update_execution_log_from_geelark(
        self, execution_id: str, account_id: Optional[int] = None
    ) -> bool:
        """
        Update execution log with latest status from GeeLark API

        Args:
            execution_id: Execution ID from GeeLark
            account_id: Account ID (optional)

        Returns:
            True if updated successfully, False otherwise
        """
        try:
            # Get status from GeeLark
            geelark_status = self.get_execution_status(execution_id, account_id)
            if not geelark_status:
                return False

            # Update database
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute(
                """
                UPDATE execution_logs 
                SET geelark_status = ?,
                    runtime_start = COALESCE(?, runtime_start),
                    runtime_end = COALESCE(?, runtime_end),
                    execution_duration_minutes = COALESCE(?, execution_duration_minutes)
                WHERE execution_id = ?
            """,
                (
                    geelark_status.get("geelark_status")
                    or geelark_status.get("status"),
                    geelark_status.get("runtime_start"),
                    geelark_status.get("runtime_end"),
                    geelark_status.get("duration_minutes"),
                    execution_id,
                ),
            )

            conn.commit()
            conn.close()

            logger.info(f"Updated execution log for {execution_id} with GeeLark status")
            return True
        except Exception as e:
            logger.error(f"Failed to update execution log from GeeLark: {e}")
            return False

    def sync_execution_logs_from_geelark(
        self,
        limit: int = 100,
        phone_tag: Optional[str] = None,
        account_id: Optional[int] = None,
    ) -> Dict:
        """
        Sync execution logs with GeeLark API to preserve complete log history

        Updates execution logs that have execution_id but missing or outdated GeeLark status

        Args:
            limit: Maximum number of logs to sync
            phone_tag: Optional phone tag filter
            account_id: Optional account ID filter

        Returns:
            Dictionary with sync results
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Get logs that have execution_id but need GeeLark status update
            query = """
                SELECT execution_id, account_id, phoneTag 
                FROM execution_logs 
                WHERE execution_id IS NOT NULL 
                AND (geelark_status IS NULL OR geelark_status = '')
            """
            params = []

            if phone_tag:
                query += " AND phoneTag = ?"
                params.append(phone_tag)

            if account_id:
                query += " AND account_id = ?"
                params.append(account_id)

            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)

            cursor.execute(query, params)
            logs_to_sync = cursor.fetchall()
            conn.close()

            if not logs_to_sync:
                return {
                    "status": "success",
                    "message": "No logs need syncing",
                    "synced_count": 0,
                    "failed_count": 0,
                }

            synced_count = 0
            failed_count = 0

            for execution_id, log_account_id, phone_tag_val in logs_to_sync:
                if self.update_execution_log_from_geelark(execution_id, log_account_id):
                    synced_count += 1
                else:
                    failed_count += 1

            logger.info(
                f"Synced {synced_count} execution logs from GeeLark (failed: {failed_count})"
            )

            return {
                "status": "success",
                "message": f"Synced {synced_count} logs from GeeLark",
                "synced_count": synced_count,
                "failed_count": failed_count,
                "total_checked": len(logs_to_sync),
            }
        except Exception as e:
            logger.error(f"Failed to sync execution logs from GeeLark: {e}")
            return {
                "status": "error",
                "error": str(e),
                "synced_count": 0,
                "failed_count": 0,
            }

    async def run_scheduler(self):
        """
        Main scheduler loop - runs 24/7
        
        Scheduling behavior:
        - Every day at configured time (SCHEDULE_HOUR:SCHEDULE_MINUTE UTC), schedules tasks for tomorrow
        - Executes scheduled tasks as they come due
        - After all tasks complete, waits until next scheduled time to schedule again
        """
        schedule_hour = config.SCHEDULE_HOUR
        schedule_minute = config.SCHEDULE_MINUTE
        schedule_second = config.SCHEDULE_SECOND
        logger.info("Starting scheduler...")
        logger.info(f"📅 Scheduling will occur daily at {schedule_hour:02d}:{schedule_minute:02d}:{schedule_second:02d} UTC")
        logger.info("🔄 Script will run 24/7, executing tasks and scheduling daily")

        while True:
            try:
                now = utc_now()
                
                # Check if it's scheduling time (configurable) and we haven't scheduled today
                schedule_hour = config.SCHEDULE_HOUR
                schedule_minute = config.SCHEDULE_MINUTE
                schedule_second = config.SCHEDULE_SECOND
                if self.is_scheduling_time() and not self.has_scheduled_today():
                    logger.info("=" * 80)
                    logger.info(f"⏰ It's {schedule_hour:02d}:{schedule_minute:02d}:{schedule_second:02d} UTC - Time to schedule tasks for tomorrow!")
                    logger.info("=" * 80)
                    
                    # Schedule tasks for tomorrow
                    schedule = self.schedule_daily_tasks()
                    
                    if schedule:
                        logger.info(
                            f"✅ Scheduled {len(schedule)} tasks for tomorrow ({schedule[0]['scheduled_at'].date()})"
                        )
                        logger.info(
                            f"📊 First task: {schedule[0]['scheduled_at'].strftime('%H:%M')}, "
                            f"Last task: {schedule[-1]['scheduled_at'].strftime('%H:%M')}"
                        )
                    else:
                        logger.warning("⚠️ No tasks were scheduled")
                    
                    # Wait 2 minutes to avoid scheduling multiple times in the same minute
                    await asyncio.sleep(120)
                    continue

                # Load existing tasks for tomorrow (or today if we're past scheduling time)
                if self.has_tasks_for_tomorrow():
                    schedule = self.load_tasks_for_tomorrow()
                    if schedule:
                        logger.debug(
                            f"Loaded {len(schedule)} existing tasks for tomorrow from database"
                        )
                    else:
                        # If no tasks for tomorrow, check if we need to wait for scheduling time
                        schedule_hour = config.SCHEDULE_HOUR
                        schedule_minute = config.SCHEDULE_MINUTE
                        schedule_second = config.SCHEDULE_SECOND
                        if (
                            now.hour < schedule_hour
                            or (now.hour == schedule_hour and now.minute < schedule_minute)
                            or (
                                now.hour == schedule_hour
                                and now.minute == schedule_minute
                                and now.second < schedule_second
                            )
                        ):
                            # Calculate time until scheduled time
                            next_schedule_time = now.replace(
                                hour=schedule_hour,
                                minute=schedule_minute,
                                second=schedule_second,
                                microsecond=0,
                            )
                            wait_seconds = (next_schedule_time - now).total_seconds()

                            if wait_seconds > 0:
                                logger.info(
                                    f"⏳ No tasks scheduled yet. Waiting {wait_seconds:.1f} seconds ({wait_seconds / 60:.1f} minutes) until {schedule_hour:02d}:{schedule_minute:02d}:{schedule_second:02d} UTC to schedule tomorrow's tasks"
                                )
                                await asyncio.sleep(min(wait_seconds, 3600))  # Wait max 1 hour, then recheck
                                continue
                        else:
                            # It's past scheduling time but no tasks - schedule now
                            logger.info("Past scheduling time but no tasks found, scheduling now...")
                            schedule = self.schedule_daily_tasks()
                else:
                    # No tasks for tomorrow - check if we should wait for scheduling time
                    schedule_hour = config.SCHEDULE_HOUR
                    schedule_minute = config.SCHEDULE_MINUTE
                    if now.hour < schedule_hour or (now.hour == schedule_hour and now.minute < schedule_minute):
                        # Calculate time until scheduled time
                        next_schedule_time = now.replace(hour=schedule_hour, minute=schedule_minute, second=0, microsecond=0)
                        wait_seconds = (next_schedule_time - now).total_seconds()
                        
                        if wait_seconds > 0:
                            logger.info(
                                f"⏳ Waiting {wait_seconds / 60:.1f} minutes until {schedule_hour:02d}:{schedule_minute:02d} UTC to schedule tomorrow's tasks"
                            )
                            await asyncio.sleep(min(wait_seconds, 3600))  # Wait max 1 hour, then recheck
                            continue
                    else:
                        # It's past scheduling time but no tasks - schedule now
                        logger.info("Past scheduling time but no tasks found, scheduling now...")
                        schedule = self.schedule_daily_tasks()

                if not schedule:
                    # No tasks to execute, wait 1 minute and check again
                    await asyncio.sleep(60)
                    continue

                # Execute scheduled tasks
                for task in schedule:
                    # Check if task is cancelled
                    scheduled_at = task["scheduled_at"]
                    if isinstance(scheduled_at, datetime):
                        is_cancelled = self.is_task_cancelled(
                            task["phoneTag"], scheduled_at
                        )
                    else:
                        scheduled_dt = datetime.fromisoformat(
                            scheduled_at.replace("Z", "+00:00")
                        )
                        is_cancelled = self.is_task_cancelled(
                            task["phoneTag"], scheduled_dt
                        )

                    if is_cancelled:
                        logger.info(
                            f"⏸️ Skipping cancelled task for {task['phoneTag']} at {scheduled_at}"
                        )
                        # Update task status in database
                        try:
                            conn = sqlite3.connect(self.db_path)
                            cursor = conn.cursor()
                            scheduled_at_str = (
                                scheduled_at.isoformat()
                                if isinstance(scheduled_at, datetime)
                                else scheduled_at
                            )
                            cursor.execute(
                                """
                                UPDATE scheduled_tasks 
                                SET status = 'skipped' 
                                WHERE phoneTag = ? AND scheduled_at = ? AND status = 'cancelled'
                            """,
                                (task["phoneTag"], scheduled_at_str),
                            )
                            conn.commit()
                            conn.close()
                        except Exception as e:
                            logger.warning(f"Failed to update skipped task status: {e}")
                        continue

                    # Calculate wait time
                    now = utc_now()
                    wait_seconds = (task["scheduled_at"] - now).total_seconds()

                    # If scheduled time has passed, execute immediately
                    if wait_seconds > 0:
                        logger.info(
                            f"Waiting {wait_seconds / 60:.1f} minutes for {task['phoneTag']}"
                        )
                        await asyncio.sleep(wait_seconds)

                    # Double-check cancellation before executing (in case it was cancelled during wait)
                    if isinstance(scheduled_at, datetime):
                        is_cancelled = self.is_task_cancelled(
                            task["phoneTag"], scheduled_at
                        )
                    else:
                        scheduled_dt = datetime.fromisoformat(
                            scheduled_at.replace("Z", "+00:00")
                        )
                        is_cancelled = self.is_task_cancelled(
                            task["phoneTag"], scheduled_dt
                        )

                    if is_cancelled:
                        logger.info(
                            f"⏸️ Task for {task['phoneTag']} was cancelled during wait, skipping execution"
                        )
                        continue

                    # Execute automation
                    execution_start = utc_now()
                    logger.info(
                        f"Triggering automation for {task['phoneTag']} (account {task.get('account_id')}, tag {task.get('tag')})"
                    )

                    result = self.trigger_automation(
                        task["phoneTag"],
                        task["automationId"],
                        account_id=task.get("account_id"),
                    )

                    execution_end = utc_now()

                    # Log execution with full details
                    log_data = {
                        "scheduled_at": task["scheduled_at"].isoformat(),
                        "executed_at": execution_end.isoformat(),
                        "phoneTag": task["phoneTag"],
                        "automationId": task["automationId"],
                        "account_id": task.get("account_id"),
                        "tag": task.get("tag"),
                        "status": result["status"],
                        "error_message": result.get("error", ""),
                        "retry_count": result.get("retry_count", 0),
                        "execution_id": result.get("execution_id"),
                        "runtime_start": result.get("execution_start_time")
                        or execution_start.isoformat(),
                        "runtime_end": execution_end.isoformat(),
                        "geelark_status": None,  # Will be updated if we query GeeLark API
                    }

                    self.log_execution(log_data)

                    # Update scheduled_tasks table to mark as executed
                    try:
                        scheduled_at_str = (
                            scheduled_at.isoformat()
                            if isinstance(scheduled_at, datetime)
                            else scheduled_at
                        )
                        conn = sqlite3.connect(self.db_path)
                        cursor = conn.cursor()
                        cursor.execute(
                            """
                            UPDATE scheduled_tasks 
                            SET status = 'executed' 
                            WHERE phoneTag = ? AND scheduled_at = ? AND status = 'pending'
                        """,
                            (task["phoneTag"], scheduled_at_str),
                        )
                        conn.commit()
                        conn.close()
                    except Exception as e:
                        logger.warning(f"Failed to update scheduled_tasks status: {e}")

                    # Try to get GeeLark status if we have execution_id (non-blocking)
                    if result.get("execution_id"):
                        logger.info(
                            f"Execution ID for {task['phoneTag']}: {result['execution_id']}"
                        )
                        # Try to update with GeeLark status immediately (non-blocking)
                        try:
                            self.update_execution_log_from_geelark(
                                result["execution_id"], task.get("account_id")
                            )
                        except Exception as e:
                            logger.debug(
                                f"Could not immediately update GeeLark status: {e}"
                            )
                            # Will be synced later

                # Periodically sync execution logs with GeeLark to preserve log history
                # Sync after completing all tasks to get latest status from GeeLark Logs tab
                logger.info(
                    "Syncing execution logs with GeeLark to preserve log history..."
                )
                sync_result = self.sync_execution_logs_from_geelark(limit=50)
                if sync_result.get("synced_count", 0) > 0:
                    logger.info(
                        f"✅ Synced {sync_result['synced_count']} execution logs from GeeLark"
                    )

                # All tasks completed - wait until next scheduling time (configurable)
                now = utc_now()
                schedule_hour = config.SCHEDULE_HOUR
                schedule_minute = config.SCHEDULE_MINUTE
                schedule_second = config.SCHEDULE_SECOND
                if (
                    now.hour < schedule_hour
                    or (now.hour == schedule_hour and now.minute < schedule_minute)
                    or (
                        now.hour == schedule_hour
                        and now.minute == schedule_minute
                        and now.second < schedule_second
                    )
                ):
                    # Calculate time until scheduled time
                    next_schedule_time = now.replace(
                        hour=schedule_hour,
                        minute=schedule_minute,
                        second=schedule_second,
                        microsecond=0,
                    )
                    wait_seconds = (next_schedule_time - now).total_seconds()
                    logger.info(
                        f"✅ All tasks completed. Waiting {wait_seconds:.1f} seconds ({wait_seconds / 60:.1f} minutes) until {schedule_hour:02d}:{schedule_minute:02d}:{schedule_second:02d} UTC to schedule tomorrow's tasks"
                    )
                    await asyncio.sleep(min(wait_seconds, 3600))  # Wait max 1 hour, then recheck
                else:
                    # It's past scheduling time, wait 1 minute and check for scheduling
                    await asyncio.sleep(60)

            except Exception as e:
                logger.error(f"Error in scheduler loop: {e}")
                await asyncio.sleep(300)  # Wait 5 minutes on error
