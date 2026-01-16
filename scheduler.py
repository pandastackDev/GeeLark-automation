"""
Geelark Scheduler - Manages automation scheduling with 28-minute staggering
"""
import asyncio
import sqlite3
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import logging
import config

logger = logging.getLogger(__name__)


class GeelarkScheduler:
    """Scheduler for Geelark automation with dynamic tag detection"""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or config.DATABASE_PATH
        self.stagger_minutes = config.STAGGER_MINUTES
        self.max_retries = config.MAX_RETRIES
        self.retry_delay = config.RETRY_DELAY_SECONDS
        self.init_database()
    
    def init_database(self):
        """Initialize SQLite database for logging"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS execution_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scheduled_at TEXT NOT NULL,
                executed_at TEXT,
                phoneTag TEXT NOT NULL,
                automationId TEXT NOT NULL,
                status TEXT NOT NULL,
                retry_count INTEGER DEFAULT 0,
                error_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS phone_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tag TEXT UNIQUE NOT NULL,
                is_active INTEGER DEFAULT 1,
                last_checked TEXT,
                last_executed TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_scheduled_at ON execution_logs(scheduled_at)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_phone_tag ON execution_logs(phoneTag)
        ''')
        
        conn.commit()
        conn.close()
        
        logger.info(f"Database initialized: {self.db_path}")
    
    def get_active_phone_tags(self) -> List[str]:
        """
        Get list of active phone tags from Geelark API
        
        Priority order:
        1. Geelark API if token is configured
        2. Database if tags exist
        3. Default phone tags
        """
        try:
            # Option 1: Call Geelark API (when token is configured)
            if config.GEELARK_AUTH_TOKEN and config.GEELARK_API_KEY:
                try:
                    response = requests.get(
                        f"{config.GEELARK_API_URL}/devices",
                        headers={
                            "Authorization": f"Bearer {config.GEELARK_AUTH_TOKEN}",
                            "X-API-Key": config.GEELARK_API_KEY
                        },
                        timeout=10
                    )
                    if response.status_code == 200:
                        devices = response.json()
                        active_tags = [device.get('tag') or device.get('name') for device in devices if device.get('status') == 'online']
                        if active_tags:
                            logger.info(f"Retrieved {len(active_tags)} active phone tags from Geelark API")
                            # Update database with API results
                            self._sync_phone_tags(active_tags)
                            return active_tags
                except Exception as api_error:
                    logger.warning(f"Geelark API call failed: {api_error}. Falling back to database.")
            
            # Option 2: Use database to track known tags
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT tag FROM phone_tags WHERE is_active = 1 ORDER BY tag")
            db_tags = [row[0] for row in cursor.fetchall()]
            conn.close()
            
            if db_tags:
                logger.info(f"Found {len(db_tags)} active phone tags in database")
                return db_tags
            
            # Option 3: Default phone tags if none in database
            default_tags = [f"phone{i}" for i in range(1, config.MAX_PHONES + 1)]
            
            # Initialize database with default tags
            self._init_phone_tags(default_tags)
            
            logger.warning(f"Using default phone tags (1-{config.MAX_PHONES})")
            return default_tags
            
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
                (tag, datetime.now().isoformat())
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
            (1 if is_active else 0, datetime.now().isoformat(), tag)
        )
        
        conn.commit()
        conn.close()
    
    def schedule_daily_tasks(self) -> List[Dict]:
        """
        Generate schedule for next day with 28-minute stagger
        
        Returns:
            List of scheduled tasks
        """
        active_tags = self.get_active_phone_tags()
        
        if not active_tags:
            logger.warning("No active phone tags found")
            return []
        
        # Calculate base time (next day at configured hour)
        base_time = datetime.now() + timedelta(days=1)
        base_time = base_time.replace(
            hour=config.SCHEDULE_HOUR,
            minute=config.SCHEDULE_MINUTE,
            second=0,
            microsecond=0
        )
        
        schedule = []
        automation_id = os.getenv("AUTOMATION_ID", "follow_usernames_task")
        
        for idx, tag in enumerate(active_tags):
            run_time = base_time + timedelta(minutes=idx * self.stagger_minutes)
            schedule.append({
                "phoneTag": tag,
                "scheduled_at": run_time,
                "automationId": automation_id
            })
        
        logger.info(f"Generated schedule for {len(schedule)} phones")
        logger.info(f"First phone: {schedule[0]['scheduled_at']}")
        logger.info(f"Last phone: {schedule[-1]['scheduled_at']}")
        
        return schedule
    
    def trigger_automation(
        self, 
        phone_tag: str, 
        automation_id: str,
        retry_count: int = 0
    ) -> Dict:
        """
        Trigger Geelark automation via API
        
        Args:
            phone_tag: Phone tag to run automation on
            automation_id: Automation identifier
            retry_count: Current retry attempt
        
        Returns:
            Result dictionary with status
        """
        try:
            # Use configured Geelark API endpoint
            endpoint = os.getenv("GEELARK_AUTOMATION_ENDPOINT", "/automation/run")
            url = f"{config.GEELARK_API_URL.rstrip('/')}{endpoint}"
            
            payload = {
                "tag": phone_tag,
                "automationId": automation_id,
                "timestamp": datetime.now().isoformat()
            }
            
            headers = {
                "Authorization": f"Bearer {config.GEELARK_AUTH_TOKEN}",
                "Content-Type": "application/json"
            }
            
            # For testing without real API
            if not config.GEELARK_AUTH_TOKEN:
                logger.warning(f"No API token configured - simulating success for {phone_tag}")
                return {
                    "status": "success",
                    "message": f"Simulated trigger for {phone_tag}",
                    "phoneTag": phone_tag
                }
            
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            
            logger.info(f"Successfully triggered automation for {phone_tag}")
            return {
                "status": "success",
                "response": result,
                "phoneTag": phone_tag
            }
            
        except requests.exceptions.RequestException as e:
            error_msg = str(e)
            logger.error(f"Failed to trigger automation for {phone_tag}: {error_msg}")
            
            # Retry logic
            if retry_count < self.max_retries:
                logger.info(f"Retrying {phone_tag} (attempt {retry_count + 1}/{self.max_retries})")
                asyncio.sleep(self.retry_delay)
                return self.trigger_automation(phone_tag, automation_id, retry_count + 1)
            
            return {
                "status": "fail",
                "error": error_msg,
                "phoneTag": phone_tag,
                "retry_count": retry_count
            }
        except Exception as e:
            logger.error(f"Unexpected error triggering automation: {e}")
            return {
                "status": "fail",
                "error": str(e),
                "phoneTag": phone_tag
            }
    
    def log_execution(self, log_data: Dict):
        """Save execution log to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO execution_logs 
            (scheduled_at, executed_at, phoneTag, automationId, status, retry_count, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            log_data['scheduled_at'],
            log_data.get('executed_at', datetime.now().isoformat()),
            log_data['phoneTag'],
            log_data['automationId'],
            log_data['status'],
            log_data.get('retry_count', 0),
            log_data.get('error_message', '')
        ))
        
        # Update last execution time for phone tag
        cursor.execute(
            "UPDATE phone_tags SET last_executed = ? WHERE tag = ?",
            (log_data.get('executed_at', datetime.now().isoformat()), log_data['phoneTag'])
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
                    now = datetime.now()
                    wait_seconds = (task['scheduled_at'] - now).total_seconds()
                    
                    # If scheduled time has passed, execute immediately
                    if wait_seconds > 0:
                        logger.info(f"Waiting {wait_seconds/60:.1f} minutes for {task['phoneTag']}")
                        await asyncio.sleep(wait_seconds)
                    
                    # Execute automation
                    executed_at = datetime.now()
                    logger.info(f"Triggering automation for {task['phoneTag']}")
                    
                    result = self.trigger_automation(
                        task['phoneTag'],
                        task['automationId']
                    )
                    
                    # Log execution
                    log_data = {
                        "scheduled_at": task['scheduled_at'].isoformat(),
                        "executed_at": executed_at.isoformat(),
                        "phoneTag": task['phoneTag'],
                        "automationId": task['automationId'],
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
