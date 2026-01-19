"""
Geelark Scheduler - Multi-account, tag-based scheduling with time windows
"""
import asyncio
import sqlite3
import requests
import random
import os
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional, Tuple
import logging
import config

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
        
        # Update execution_logs table to include account_id and tag
        cursor.execute('''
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
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Add new columns if they don't exist (for existing databases)
        try:
            cursor.execute('ALTER TABLE execution_logs ADD COLUMN account_id INTEGER')
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        try:
            cursor.execute('ALTER TABLE execution_logs ADD COLUMN tag TEXT')
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        # Update phone_tags table to include account_id
        cursor.execute('''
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
        ''')
        
        # Add account_id column if it doesn't exist
        try:
            cursor.execute('ALTER TABLE phone_tags ADD COLUMN account_id INTEGER')
        except sqlite3.OperationalError:
            pass
        
        try:
            cursor.execute('ALTER TABLE phone_tags ADD COLUMN phone_id TEXT')
        except sqlite3.OperationalError:
            pass
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_scheduled_at ON execution_logs(scheduled_at)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_phone_tag ON execution_logs(phoneTag)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_account_tag ON execution_logs(account_id, tag)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_phone_account ON phone_tags(account_id, tag)
        ''')
        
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
                phone_id = device.get('id') or device.get('device_id') or device.get('phoneId') or device.get('phone_id')
                status = device.get('status', device.get('state', 'unknown'))
                
                # Extract tags from the tags array: tags: [{'name': 'M3'}]
                device_tags = device.get('tags', [])
                tag_names = []
                if device_tags and isinstance(device_tags, list):
                    tag_names = [tag.get('name') for tag in device_tags if isinstance(tag, dict) and tag.get('name')]
                
                # Use first tag as primary tag, or fallback to serialName/ID
                phone_tag = tag_names[0] if tag_names else device.get('serialName') or device.get('name') or phone_id
                
                logger.debug(f"Device: id={phone_id}, tags={tag_names}, primary_tag={phone_tag}, status={status}")
                
                # Add device with all its tags for proper filtering
                phones.append({
                    'phone_id': phone_id,
                    'tag': phone_tag,  # Primary tag (first one)
                    'tags': tag_names,  # All tags for filtering
                    'status': status,
                    'device_data': device
                })
                logger.info(f"Added device: {phone_tag} (tags: {tag_names}, status: {status})")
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
            api_url = os.getenv("GEELARK_API_URL", "https://openapi.geelark.com/open/v1")
            
            # GeeLark API uses POST method with JSON body
            # Try different endpoint patterns based on API documentation
            endpoints_to_try = [
                "/phone/list",
                "/phone/query",
                "/phone/getList",
                "/cloud-phone/list",
                "/cloud-phone/query",
                "/devices/list",
                "/devices"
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
                                "X-API-Key": account['api_key'],
                                "App-Id": account['app_id'],
                                "Content-Type": "application/json"
                            },
                            timeout=10
                        )
                        
                        logger.info(f"Response status: {response.status_code} for endpoint {endpoint}")
                        
                        if response.status_code == 200:
                            try:
                                result = response.json()
                                logger.info(f"✅ Got 200 response from {endpoint}")
                                
                                # Extract data object which contains pagination info
                                data = result.get('data', {})
                                
                                # Check if data is a dict with pagination info (total, pageSize, items)
                                if isinstance(data, dict):
                                    total = data.get('total', 0)
                                    page_size = data.get('pageSize', 10)
                                    current_page = data.get('page', 1)
                                    
                                    # Extract devices from items
                                    devices = data.get('items', [])
                                    
                                    if isinstance(devices, list) and len(devices) > 0:
                                        logger.info(f"Found pagination info: total={total}, pageSize={page_size}, current_page={current_page}")
                                        logger.info(f"Found {len(devices)} devices on page {current_page}")
                                        
                                        # Process devices from first page
                                        phones.extend(self._process_devices_from_response(devices))
                                        
                                        # Calculate total pages needed
                                        if total > 0 and page_size > 0:
                                            total_pages = (total + page_size - 1) // page_size  # Ceiling division
                                            logger.info(f"Total devices: {total}, pageSize: {page_size}, total pages: {total_pages}")
                                            
                                            # Fetch remaining pages
                                            for page in range(2, total_pages + 1):
                                                try:
                                                    logger.info(f"Fetching page {page}/{total_pages}")
                                                    page_response = requests.post(
                                                        full_url,
                                                        json={"page": page, "pageSize": page_size},
                                                        headers={
                                                            "Authorization": f"Bearer {account['auth_token']}",
                                                            "X-API-Key": account['api_key'],
                                                            "App-Id": account['app_id'],
                                                            "Content-Type": "application/json"
                                                        },
                                                        timeout=10
                                                    )
                                                    
                                                    if page_response.status_code == 200:
                                                        page_result = page_response.json()
                                                        page_data = page_result.get('data', {})
                                                        page_devices = page_data.get('items', [])
                                                        
                                                        if isinstance(page_devices, list):
                                                            logger.info(f"Fetched {len(page_devices)} devices from page {page}")
                                                            phones.extend(self._process_devices_from_response(page_devices))
                                                        else:
                                                            logger.warning(f"Page {page} returned non-list devices: {type(page_devices)}")
                                                    else:
                                                        logger.warning(f"Page {page} returned status {page_response.status_code}")
                                                except Exception as e:
                                                    logger.error(f"Error fetching page {page}: {e}")
                                                    continue
                                        
                                        if phones:
                                            logger.info(f"✅ Fetched {len(phones)} phones total using endpoint {endpoint} (across all pages)")
                                            return phones
                                    else:
                                        # Try fallback parsing if items is not found
                                        logger.warning(f"No 'items' found in data, trying fallback parsing")
                                        devices = result.get('data', result.get('devices', result.get('list', result.get('items', result if isinstance(result, list) else []))))
                                        
                                        if not isinstance(devices, list) and isinstance(devices, dict):
                                            nested_devices = devices.get('list') or devices.get('items') or devices.get('phones') or devices.get('data')
                                            if isinstance(nested_devices, list):
                                                devices = nested_devices
                                        
                                        if isinstance(devices, list):
                                            logger.info(f"Found {len(devices)} devices using fallback parsing")
                                            phones.extend(self._process_devices_from_response(devices))
                                            if phones:
                                                logger.info(f"✅ Fetched {len(phones)} phones using endpoint {endpoint}")
                                                return phones
                                elif isinstance(data, list):
                                    # Data is directly a list of devices
                                    logger.info(f"Data is directly a list with {len(data)} items")
                                    phones.extend(self._process_devices_from_response(data))
                                    if phones:
                                        logger.info(f"✅ Fetched {len(phones)} phones using endpoint {endpoint}")
                                        return phones
                                else:
                                    # Try other parsing methods
                                    devices = result.get('devices', result.get('list', result.get('items', result if isinstance(result, list) else [])))
                                    
                                    if not isinstance(devices, list) and isinstance(devices, dict):
                                        nested_devices = devices.get('list') or devices.get('items') or devices.get('phones') or devices.get('data')
                                        if isinstance(nested_devices, list):
                                            devices = nested_devices
                                    
                                    if isinstance(devices, list):
                                        logger.info(f"Found {len(devices)} devices using alternative parsing")
                                        phones.extend(self._process_devices_from_response(devices))
                                        if phones:
                                            logger.info(f"✅ Fetched {len(phones)} phones using endpoint {endpoint}")
                                            return phones
                                    
                                    logger.warning(f"Endpoint {endpoint} returned 200 but no devices found")
                                    logger.warning(f"Response structure: {result}")
                                    
                            except ValueError as e:
                                logger.error(f"Failed to parse JSON response from {endpoint}: {e}")
                                logger.error(f"Response text (first 1000 chars): {response.text[:1000]}")
                        else:
                            try:
                                error_body = response.text[:500]
                                logger.warning(f"❌ Endpoint {endpoint} returned status {response.status_code}: {error_body}")
                            except:
                                logger.warning(f"❌ Endpoint {endpoint} returned status {response.status_code}")
                    except requests.exceptions.RequestException as e:
                        logger.warning(f"❌ Endpoint {endpoint} request failed: {e}")
                        
                except Exception as e:
                    logger.warning(f"❌ Endpoint {endpoint} failed: {e}")
                    import traceback
                    logger.debug(f"Traceback: {traceback.format_exc()}")
                    continue
            
            if not phones:
                logger.warning(f"Could not fetch devices from GeeLark API for account {account.get('app_id')} - all endpoints failed")
            return phones
                
        except Exception as e:
            logger.error(f"Failed to fetch phones from GeeLark API for account {account.get('app_id')}: {e}")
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
            p for p in all_phones 
            if tag_name in p.get('tags', []) or p.get('tag') == tag_name
        ]
        return tagged_phones
    
    def schedule_random_time_in_window(self, base_date: datetime, start_hour: int, end_hour: int) -> datetime:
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
            hour=random_hour,
            minute=random_minute,
            second=0,
            microsecond=0
        )
        
        return scheduled_time
    
    def ensure_no_tag_overlap(self, account_schedule: List[Dict], new_tag: str, new_time: datetime, tag_window: Tuple[int, int]) -> datetime:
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
            task['scheduled_at'] for task in account_schedule 
            if task.get('tag') != new_tag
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
                if new_time.hour < start_hour or (end_hour >= start_hour and new_time.hour > end_hour):
                    # Re-randomize within window
                    new_time = self.schedule_random_time_in_window(
                        new_time.replace(hour=0, minute=0),
                        start_hour,
                        end_hour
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
                account_id = account_idx + 1
                phones = self.fetch_phones_from_geelark(account)
                
                for phone in phones:
                    phone_tag = phone.get('tag') or phone.get('phone_id')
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
                logger.info(f"Found {len(all_tags)} active phone tags across all accounts")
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
                (tag,)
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
                (tag, utc_now().isoformat())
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
            (1 if is_active else 0, utc_now().isoformat(), tag)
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
            
            logger.info(f"Processing account {account_id} (App ID: {account.get('app_id', 'unknown')})")
            
            # Process each tag for this account
            for tag_config in account.get('tags', []):
                tag_name = tag_config.get('name')
                time_window_str = tag_config.get('window', '0-23')
                
                if not tag_name:
                    continue
                
                # Parse time window
                start_hour, end_hour = self.parse_time_window(time_window_str)
                logger.info(f"  Tag '{tag_name}': time window {start_hour:02d}:00 - {end_hour:02d}:00")
                
                # Fetch phones with this tag
                phones = self.get_phones_by_tag(account, tag_name)
                
                if not phones:
                    logger.warning(f"  No phones found for tag '{tag_name}' in account {account_id}")
                    continue
                
                logger.info(f"  Found {len(phones)} phones with tag '{tag_name}'")
                
                # Schedule each phone randomly within the time window
                for phone in phones:
                    phone_tag = phone.get('tag') or phone.get('phone_id')
                    
                    # Generate random time within window
                    scheduled_time = self.schedule_random_time_in_window(
                        base_date,
                        start_hour,
                        end_hour
                    )
                    
                    # Ensure no overlap with other tags in same account
                    scheduled_time = self.ensure_no_tag_overlap(
                        account_schedule,
                        tag_name,
                        scheduled_time,
                        (start_hour, end_hour)
                    )
                    
                    task = {
                        "phoneTag": phone_tag,
                        "scheduled_at": scheduled_time,
                        "automationId": automation_id,
                        "account_id": account_id,
                        "tag": tag_name,
                        "phone_id": phone.get('phone_id')
                    }
                    
                    account_schedule.append(task)
                    all_schedules.append(task)
                    
                    logger.debug(f"    Scheduled {phone_tag} at {scheduled_time.strftime('%H:%M')}")
            
            logger.info(f"Account {account_id}: {len(account_schedule)} tasks scheduled")
        
        # Sort all schedules by scheduled_at
        all_schedules.sort(key=lambda x: x['scheduled_at'])
        
        logger.info(f"Total schedule: {len(all_schedules)} tasks across {len(config.GEELARK_ACCOUNTS)} accounts")
        if all_schedules:
            logger.info(f"First task: {all_schedules[0]['scheduled_at']} ({all_schedules[0].get('tag')})")
            logger.info(f"Last task: {all_schedules[-1]['scheduled_at']} ({all_schedules[-1].get('tag')})")
        
        return all_schedules
    
    def trigger_automation(
        self, 
        phone_tag: str, 
        automation_id: str,
        account_id: Optional[int] = None,
        retry_count: int = 0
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
                    "phoneTag": phone_tag
                }
            
            # Use configured Geelark API endpoint
            api_url = os.getenv("GEELARK_API_URL", "https://openapi.geelark.com/open/v1")
            endpoint = os.getenv("GEELARK_AUTOMATION_ENDPOINT", "/automation/run")
            url = f"{api_url.rstrip('/')}{endpoint}"
            
            payload = {
                "tag": phone_tag,
                "automationId": automation_id,
                "timestamp": utc_now().isoformat()
            }
            
            headers = {
                "Authorization": f"Bearer {account['auth_token']}",
                "X-API-Key": account['api_key'],
                "App-Id": account['app_id'],
                "Content-Type": "application/json"
            }
            
            # For testing without real API
            if not account.get('auth_token'):
                logger.warning(f"No API token configured - simulating success for {phone_tag}")
                return {
                    "status": "success",
                    "message": f"Simulated trigger for {phone_tag}",
                    "phoneTag": phone_tag
                }
            
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            
            logger.info(f"Successfully triggered automation for {phone_tag} (account {account_id})")
            return {
                "status": "success",
                "response": result,
                "phoneTag": phone_tag,
                "account_id": account_id
            }
            
        except requests.exceptions.RequestException as e:
            error_msg = str(e)
            logger.error(f"Failed to trigger automation for {phone_tag}: {error_msg}")
            
            # Retry logic
            if retry_count < self.max_retries:
                logger.info(f"Retrying {phone_tag} (attempt {retry_count + 1}/{self.max_retries})")
                asyncio.sleep(self.retry_delay)
                return self.trigger_automation(phone_tag, automation_id, account_id, retry_count + 1)
            
            return {
                "status": "fail",
                "error": error_msg,
                "phoneTag": phone_tag,
                "account_id": account_id,
                "retry_count": retry_count
            }
        except Exception as e:
            logger.error(f"Unexpected error triggering automation: {e}")
            return {
                "status": "fail",
                "error": str(e),
                "phoneTag": phone_tag,
                "account_id": account_id
            }
    
    def log_execution(self, log_data: Dict):
        """Save execution log to database with account and tag info"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO execution_logs 
            (scheduled_at, executed_at, phoneTag, automationId, account_id, tag, status, retry_count, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            log_data['scheduled_at'],
            log_data.get('executed_at', utc_now().isoformat()),
            log_data['phoneTag'],
            log_data['automationId'],
            log_data.get('account_id'),
            log_data.get('tag'),
            log_data['status'],
            log_data.get('retry_count', 0),
            log_data.get('error_message', '')
        ))
        
        # Update last execution time for phone tag
        account_id = log_data.get('account_id')
        tag = log_data.get('tag')
        phone_tag = log_data['phoneTag']
        
        if account_id and tag:
            cursor.execute(
                "UPDATE phone_tags SET last_executed = ? WHERE tag = ? AND account_id = ?",
                (log_data.get('executed_at', utc_now().isoformat()), tag, account_id)
            )
        else:
            cursor.execute(
                "UPDATE phone_tags SET last_executed = ? WHERE tag = ?",
                (log_data.get('executed_at', utc_now().isoformat()), phone_tag)
            )
        
        conn.commit()
        conn.close()
    
    def get_execution_logs(self, limit: int = 100, phone_tag: Optional[str] = None) -> List[Dict]:
        """Retrieve execution logs"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if phone_tag:
            cursor.execute(
                "SELECT * FROM execution_logs WHERE phoneTag = ? ORDER BY created_at DESC LIMIT ?",
                (phone_tag, limit)
            )
        else:
            cursor.execute(
                "SELECT * FROM execution_logs ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
        
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(zip(columns, row)) for row in rows]
    
    async def run_scheduler(self):
        """Main scheduler loop"""
        logger.info("Starting scheduler...")
        
        while True:
            try:
                # Generate schedule for tomorrow
                schedule = self.schedule_daily_tasks()
                
                if not schedule:
                    logger.warning("No tasks scheduled, waiting 1 hour")
                    await asyncio.sleep(3600)
                    continue
                
                # Execute scheduled tasks
                for task in schedule:
                    # Calculate wait time
                    now = utc_now()
                    wait_seconds = (task['scheduled_at'] - now).total_seconds()
                    
                    # If scheduled time has passed, execute immediately
                    if wait_seconds > 0:
                        logger.info(f"Waiting {wait_seconds/60:.1f} minutes for {task['phoneTag']}")
                        await asyncio.sleep(wait_seconds)
                    
                    # Execute automation
                    executed_at = utc_now()
                    logger.info(f"Triggering automation for {task['phoneTag']} (account {task.get('account_id')}, tag {task.get('tag')})")
                    
                    result = self.trigger_automation(
                        task['phoneTag'],
                        task['automationId'],
                        account_id=task.get('account_id')
                    )
                    
                    # Log execution
                    log_data = {
                        "scheduled_at": task['scheduled_at'].isoformat(),
                        "executed_at": executed_at.isoformat(),
                        "phoneTag": task['phoneTag'],
                        "automationId": task['automationId'],
                        "account_id": task.get('account_id'),
                        "tag": task.get('tag'),
                        "status": result['status'],
                        "error_message": result.get('error', ''),
                        "retry_count": result.get('retry_count', 0)
                    }
                    
                    self.log_execution(log_data)
                
                # Wait before next scheduling cycle
                logger.info("All tasks completed for today, waiting for next cycle")
                await asyncio.sleep(3600)  # Check every hour
                
            except Exception as e:
                logger.error(f"Error in scheduler loop: {e}")
                await asyncio.sleep(300)  # Wait 5 minutes on error
