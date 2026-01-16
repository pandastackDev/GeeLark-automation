"""
Demo Mode Script - Test System Without Real Credentials
Run this to test the system functionality without Geelark API or Google Sheets
"""
import os
import sys
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path


def setup_demo_environment():
    """Setup environment for demo mode"""
    print("🎬 Setting up DEMO MODE environment...")
    
    # Create demo .env
    demo_env = """
# DEMO MODE Configuration
SPREADSHEET_ID=demo_spreadsheet_id
SHEET_NAME=Usernames
CREDENTIALS_FILE=demo_credentials.json

GEELARK_API_URL=https://demo.api.geelark.com/v1
GEELARK_AUTH_TOKEN=demo_token_12345
GEELARK_API_KEY=demo_key_67890

STAGGER_MINUTES=1
SCHEDULE_HOUR=9
SCHEDULE_MINUTE=0
MAX_PHONES=5

DATABASE_PATH=demo_scheduler.db
API_HOST=127.0.0.1
API_PORT=8000

MAX_RETRIES=2
RETRY_DELAY_SECONDS=5
LOG_LEVEL=INFO
AUTOMATION_ID=demo_automation
"""
    
    with open('.env.demo', 'w') as f:
        f.write(demo_env.strip())
    
    print("✅ Created .env.demo file")
    
    # Create demo credentials file
    demo_creds = {
        "type": "service_account",
        "project_id": "demo-project",
        "private_key_id": "demo_key_id",
        "private_key": "-----BEGIN PRIVATE KEY-----\nDEMO_KEY\n-----END PRIVATE KEY-----\n",
        "client_email": "demo@demo-project.iam.gserviceaccount.com",
        "client_id": "123456789",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token"
    }
    
    with open('demo_credentials.json', 'w') as f:
        json.dump(demo_creds, f, indent=2)
    
    print("✅ Created demo_credentials.json")


def create_demo_database():
    """Create and populate demo database"""
    print("\n🗄️  Setting up demo database...")
    
    db_path = "demo_scheduler.db"
    
    # Remove existing
    if os.path.exists(db_path):
        os.remove(db_path)
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create tables
    cursor.execute('''
        CREATE TABLE execution_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scheduled_at TEXT NOT NULL,
            executed_at TEXT,
            phoneTag TEXT NOT NULL,
            automationId TEXT NOT NULL,
            status TEXT NOT NULL,
            error_message TEXT,
            retry_count INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE phone_tags (
            tag TEXT PRIMARY KEY,
            is_active INTEGER DEFAULT 1,
            last_checked TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Insert demo phone tags
    demo_phones = [f"demo_phone{i}" for i in range(1, 6)]
    for phone in demo_phones:
        cursor.execute(
            "INSERT INTO phone_tags (tag, is_active, last_checked) VALUES (?, 1, ?)",
            (phone, datetime.now().isoformat())
        )
    
    # Insert demo execution logs
    now = datetime.now()
    for i, phone in enumerate(demo_phones):
        for day in range(3):
            exec_time = now - timedelta(days=day, minutes=i*28)
            status = "success" if i % 3 != 0 else "failed"
            error = "Demo error message" if status == "failed" else ""
            
            cursor.execute('''
                INSERT INTO execution_logs 
                (scheduled_at, executed_at, phoneTag, automationId, status, error_message, retry_count)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                exec_time.isoformat(),
                exec_time.isoformat(),
                phone,
                "demo_automation",
                status,
                error,
                1 if status == "failed" else 0
            ))
    
    conn.commit()
    conn.close()
    
    print(f"✅ Created demo database: {db_path}")
    print(f"   - {len(demo_phones)} phone tags")
    print(f"   - {len(demo_phones) * 3} execution logs")


def create_demo_sheet_data():
    """Create demo username data file"""
    print("\n📊 Creating demo username data...")
    
    demo_data = []
    for i in range(1, 51):
        demo_data.append({
            "Username": f"demo_user_{i:03d}",
            "Status": "NEW" if i > 10 else "USED",
            "Used Date": datetime.now().isoformat() if i <= 10 else "",
            "Notes": f"Demo username {i}"
        })
    
    with open('demo_usernames.json', 'w') as f:
        json.dump(demo_data, f, indent=2)
    
    print(f"✅ Created demo_usernames.json with {len(demo_data)} usernames")


def create_demo_service():
    """Create demo service that serves static data"""
    print("\n🔧 Creating demo service...")
    
    demo_service = '''"""
Demo Username Pool Service - Serves Static Demo Data
"""
from fastapi import APIRouter, HTTPException
from datetime import datetime
import json

router = APIRouter()

# Load demo data
try:
    with open('demo_usernames.json', 'r') as f:
        DEMO_DATA = json.load(f)
except:
    DEMO_DATA = [{"Username": f"demo_user_{i}", "Status": "NEW"} for i in range(1, 51)]

current_index = 0


@router.get("/api/usernames")
def get_demo_usernames(count: int = 10):
    """Return demo usernames"""
    global current_index
    
    available = [u for u in DEMO_DATA if u["Status"] == "NEW"]
    
    if len(available) < count:
        return {
            "status": "error",
            "message": f"Only {len(available)} usernames available (requested {count})"
        }
    
    # Return next batch
    usernames = available[:count]
    
    # Mark as used
    for username in usernames:
        username["Status"] = "USED"
        username["Used Date"] = datetime.now().isoformat()
    
    return {
        "status": "success",
        "usernames": [u["Username"] for u in usernames],
        "count": len(usernames),
        "remaining": len([u for u in DEMO_DATA if u["Status"] == "NEW"]),
        "timestamp": datetime.now().isoformat()
    }


@router.get("/api/pool/status")
def get_demo_pool_status():
    """Return pool status"""
    total = len(DEMO_DATA)
    used = len([u for u in DEMO_DATA if u["Status"] == "USED"])
    available = total - used
    
    return {
        "status": "success",
        "total_usernames": total,
        "used_usernames": used,
        "available_usernames": available,
        "timestamp": datetime.now().isoformat(),
        "demo_mode": True
    }


@router.post("/api/pool/reset")
def reset_demo_pool():
    """Reset all usernames to NEW status"""
    for user in DEMO_DATA:
        user["Status"] = "NEW"
        user["Used Date"] = ""
    
    return {
        "status": "success",
        "message": "Demo pool reset - all usernames marked as NEW",
        "total": len(DEMO_DATA)
    }
'''
    
    with open('demo_username_service.py', 'w') as f:
        f.write(demo_service)
    
    print("✅ Created demo_username_service.py")


def create_demo_main():
    """Create demo main.py"""
    print("\n🚀 Creating demo main application...")
    
    demo_main = '''"""
DEMO MODE - Main Application
Runs without real Geelark API or Google Sheets
"""
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from datetime import datetime
import uvicorn
import logging

# Import demo service
from demo_username_service import router as username_router

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Geelark Automation System (DEMO MODE)",
    description="Demo version - no real API calls",
    version="1.0.0-demo"
)

# Include routers
app.include_router(username_router)


@app.get("/")
def root():
    """Root endpoint"""
    return {
        "service": "Geelark Automation System",
        "mode": "DEMO",
        "version": "1.0.0-demo",
        "status": "running",
        "timestamp": datetime.now().isoformat(),
        "endpoints": {
            "usernames": "/api/usernames?count=10",
            "pool_status": "/api/pool/status",
            "pool_reset": "/api/pool/reset",
            "health": "/health",
            "docs": "/docs"
        }
    }


@app.get("/health")
def health_check():
    """Health check"""
    return {
        "status": "healthy",
        "mode": "demo",
        "timestamp": datetime.now().isoformat()
    }


@app.get("/scheduler/status")
def scheduler_status():
    """Demo scheduler status"""
    return {
        "status": "running",
        "mode": "demo",
        "active_phones": 5,
        "phone_tags": ["demo_phone1", "demo_phone2", "demo_phone3", "demo_phone4", "demo_phone5"],
        "stagger_minutes": 1,
        "database": "demo_scheduler.db",
        "timestamp": datetime.now().isoformat()
    }


if __name__ == "__main__":
    logger.info("=" * 80)
    logger.info("🎬 Starting Geelark Automation System - DEMO MODE")
    logger.info("=" * 80)
    logger.info("📌 This is a DEMO - no real API calls will be made")
    logger.info("📊 Using demo database and static username data")
    logger.info("=" * 80)
    
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        log_level="info"
    )
'''
    
    with open('demo_main.py', 'w') as f:
        f.write(demo_main)
    
    print("✅ Created demo_main.py")


def create_readme():
    """Create demo README"""
    readme = """# DEMO MODE - Geelark Automation System

This is a demonstration version that runs without requiring:
- Real Geelark API credentials
- Real Google Sheets access
- Service account setup

## What's Included

1. **demo_main.py** - Simplified FastAPI application
2. **demo_username_service.py** - Username service with static data
3. **demo_scheduler.db** - Pre-populated SQLite database
4. **demo_usernames.json** - 50 demo usernames
5. **.env.demo** - Demo configuration

## How to Run

1. Start the demo server:
   ```bash
   py demo_main.py
   ```

2. Access the API:
   - API Docs: http://localhost:8000/docs
   - Health Check: http://localhost:8000/health
   - Get Usernames: http://localhost:8000/api/usernames?count=10
   - Pool Status: http://localhost:8000/api/pool/status

## Test the API

### Get Usernames
```bash
curl http://localhost:8000/api/usernames?count=5
```

### Check Pool Status
```bash
curl http://localhost:8000/api/pool/status
```

### Reset Pool
```bash
curl -X POST http://localhost:8000/api/pool/reset
```

### Check Scheduler Status
```bash
curl http://localhost:8000/scheduler/status
```

## Features Demonstrated

✅ FastAPI REST endpoints
✅ Username pool management
✅ Status tracking
✅ Database operations
✅ Logging and monitoring

## Limitations

⚠️ No real Geelark automation triggers
⚠️ Static username data (no Google Sheets sync)
⚠️ No scheduler background tasks
⚠️ Simplified error handling

## Moving to Production

To use the real system:
1. Configure `.env` with real credentials
2. Use `py main.py` instead of `py demo_main.py`
3. Ensure Google Sheets and Geelark API access
"""
    
    with open('DEMO_README.md', 'w') as f:
        f.write(readme)
    
    print("✅ Created DEMO_README.md")


def main():
    """Setup complete demo environment"""
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + " "*15 + "GEELARK AUTOMATION SYSTEM - DEMO MODE SETUP" + " "*20 + "║")
    print("╚" + "="*78 + "╝")
    print()
    
    try:
        setup_demo_environment()
        create_demo_database()
        create_demo_sheet_data()
        create_demo_service()
        create_demo_main()
        create_readme()
        
        print("\n" + "="*80)
        print("✅ DEMO MODE SETUP COMPLETE!")
        print("="*80)
        print()
        print("To start the demo server:")
        print("  py demo_main.py")
        print()
        print("Then visit:")
        print("  http://localhost:8000/docs  - Interactive API documentation")
        print("  http://localhost:8000/health - Health check")
        print("  http://localhost:8000/api/usernames?count=10 - Get usernames")
        print()
        print("Read DEMO_README.md for more information")
        print("="*80)
        
    except Exception as e:
        print(f"\n❌ Error setting up demo: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
