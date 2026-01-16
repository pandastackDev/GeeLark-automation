"""
Configuration settings for Geelark Automation Scheduler
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Google Sheets Configuration
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID", "18UPLs86T5O5UBB2yCKGgZSnzepWbCxA1kklT4_q7QkI")
SHEET_NAME = os.getenv("SHEET_NAME", "Usernames")
CREDENTIALS_FILE = os.getenv("CREDENTIALS_FILE", "pitch-invest-483611-69c366c1e0c9.json")

# Geelark API Configuration
GEELARK_API_URL = os.getenv("GEELARK_API_URL", "https://api.geelark.com/v1")
GEELARK_API_KEY = os.getenv("GEELARK_API_KEY", "")
GEELARK_AUTH_TOKEN = os.getenv("GEELARK_AUTH_TOKEN", "")

# Scheduler Configuration
STAGGER_MINUTES = int(os.getenv("STAGGER_MINUTES", "28"))
SCHEDULE_HOUR = int(os.getenv("SCHEDULE_HOUR", "9"))  # Start time for first phone (24-hour format)
SCHEDULE_MINUTE = int(os.getenv("SCHEDULE_MINUTE", "0"))
MAX_PHONES = int(os.getenv("MAX_PHONES", "50"))
AUTOMATION_ID = os.getenv("AUTOMATION_ID", "follow_usernames_task")

# Database Configuration
DATABASE_PATH = os.getenv("DATABASE_PATH", "scheduler.db")

# API Configuration
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))

# Retry Configuration
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_DELAY_SECONDS = int(os.getenv("RETRY_DELAY_SECONDS", "60"))

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
