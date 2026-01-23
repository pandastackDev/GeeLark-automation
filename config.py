"""
Configuration settings for Geelark Automation Scheduler
"""

import os
from dotenv import load_dotenv

load_dotenv()


def parse_tags(tags_str):
    # Example: "States:18-21,M2:21-23,M3:23-01" => [{"name": "States", "window": "18-21"}, ...]
    tags = []
    for tag in tags_str.split(","):
        if ":" in tag:
            name, window = tag.split(":", 1)
            tags.append({"name": name.strip(), "window": window.strip()})
    return tags


GEELARK_ACCOUNTS = []
for i in range(1, 10):  # Support up to 9 accounts for future scalability
    app_id = os.getenv(f"GEELARK{i}_APP_ID")
    api_key = os.getenv(f"GEELARK{i}_API_KEY")
    auth_token = os.getenv(f"GEELARK{i}_AUTH_TOKEN")
    spreadsheet_id = os.getenv(f"GEELARK{i}_SPREADSHEET_ID")
    sheet_name = os.getenv(f"GEELARK{i}_SHEET_NAME", "Usernames")
    tags_str = os.getenv(f"GEELARK{i}_TAGS")
    # Support per-account flow ID, fallback to global GEELARK_FLOW_ID
    flow_id = os.getenv(f"GEELARK{i}_FLOW_ID") or os.getenv("GEELARK_FLOW_ID")
    if app_id and api_key and auth_token and spreadsheet_id and tags_str:
        GEELARK_ACCOUNTS.append(
            {
                "app_id": app_id,
                "api_key": api_key,
                "auth_token": auth_token,
                "spreadsheet_id": spreadsheet_id,
                "sheet_name": sheet_name,
                "tags": parse_tags(tags_str),
                "flow_id": flow_id,
            }
        )

# Google API Credentials
CREDENTIALS_FILE = os.getenv(
    "CREDENTIALS_FILE", "pitch-invest-483611-69c366c1e0c9.json"
)

# Scheduler Configuration
SCHEDULE_HOUR = int(os.getenv("SCHEDULE_HOUR", "23"))
SCHEDULE_MINUTE = int(os.getenv("SCHEDULE_MINUTE", "59"))
SCHEDULE_SECOND = int(os.getenv("SCHEDULE_SECOND", "0"))
MAX_PHONES = int(os.getenv("MAX_PHONES", "50"))
AUTOMATION_ID = os.getenv("AUTOMATION_ID", "follow_usernames_task")

# Safety Configuration
TEST_MODE = os.getenv("TEST_MODE", "false").lower() == "true"
TEST_PHONE_COUNT = int(os.getenv("TEST_PHONE_COUNT", "1"))
USERNAMES_PER_PHONE = int(os.getenv("USERNAMES_PER_PHONE", "1"))
VERIFY_TASK_SUCCESS = os.getenv("VERIFY_TASK_SUCCESS", "true").lower() == "true"
MIN_SCHEDULE_INTERVAL_SECONDS = int(os.getenv("MIN_SCHEDULE_INTERVAL_SECONDS", "5"))
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "120"))

# Database Configuration
DATABASE_PATH = os.getenv("DATABASE_PATH", "scheduler.db")

# Scheduled Tasks Google Sheet
SCHEDULED_TASKS_SHEET_ID = os.getenv(
    "SCHEDULED_TASKS_SHEET_ID", "1Q0HcH8_wtodNJKlcrXCSRwwLEY5yhFEMg0vmav70Dyk"
)
SCHEDULED_TASKS_SHEET_NAME = os.getenv("SCHEDULED_TASKS_SHEET_NAME", "Sheet1")

# API Configuration
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))

# Retry Configuration
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_DELAY_SECONDS = int(os.getenv("RETRY_DELAY_SECONDS", "60"))

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


# Helper functions for account management
def get_account_by_id(account_id: int):
    """
    Get account configuration by account ID (1-based)

    Args:
            account_id: Account ID (1, 2, 3, ...)

    Returns:
            Account dict or None if not found
    """
    if 1 <= account_id <= len(GEELARK_ACCOUNTS):
        return GEELARK_ACCOUNTS[account_id - 1]
    return None


def get_account_by_app_id(app_id: str):
    """
    Get account configuration by app ID

    Args:
            app_id: GeeLark App ID

    Returns:
            Account dict or None if not found
    """
    for account in GEELARK_ACCOUNTS:
        if account.get("app_id") == app_id:
            return account
    return None


def get_all_tags_for_account(account_id: int):
    """
    Get all tags for a specific account

    Args:
            account_id: Account ID (1-based)

    Returns:
            List of tag dicts with name and window
    """
    account = get_account_by_id(account_id)
    if account:
        return account.get("tags", [])
    return []


def get_all_accounts_summary():
    """
    Get summary of all configured accounts

    Returns:
            List of account summaries
    """
    summary = []
    for idx, account in enumerate(GEELARK_ACCOUNTS):
        summary.append(
            {
                "account_id": idx + 1,
                "app_id": account.get("app_id"),
                "spreadsheet_id": account.get("spreadsheet_id"),
                "sheet_name": account.get("sheet_name"),
                "tags_count": len(account.get("tags", [])),
                "tags": [tag.get("name") for tag in account.get("tags", [])],
            }
        )
    return summary
