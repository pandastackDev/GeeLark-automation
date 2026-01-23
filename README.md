# Geelark Automation System

Complete automation scheduler for Instagram follow tasks using GeeLark Cloud Phones.

## 🎯 Features

### **Follower Task Scheduler**
- ✅ Multi-account support (up to 9 GeeLark accounts)
- ✅ Read usernames from Google Sheets
- ✅ Mark usernames as USED after scheduling
- ✅ Tag-based phone targeting (e.g., States, M2, Ashley)
- ✅ Time window scheduling (e.g., 18-21, 21-23)
- ✅ Random time distribution within windows
- ✅ Tasks appear in GeeLark > Automation > Logs tab
- ✅ Query task statuses (Waiting/Running/Completed/Failed)

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

The `.env` file should contain your GeeLark accounts:

```env
# GeeLark API
GEELARK_API_URL=https://openapi.geelark.com/open/v1

# Account 1 (get credentials from GeeLark > Settings > API)
GEELARK1_APP_ID=your_app_id
GEELARK1_API_KEY=your_api_key
GEELARK1_AUTH_TOKEN=your_auth_token
GEELARK1_SPREADSHEET_ID=your_google_sheet_id
GEELARK1_SHEET_NAME=Sheet1
GEELARK1_TAGS=States:18-21,M2:21-23,M3:01-02
GEELARK1_FLOW_ID=your_flow_id  # Get from get_flow_id.py

# Add more accounts as GEELARK2_*, GEELARK3_*, etc.

# Scheduled Tasks Tracking Sheet
SCHEDULED_TASKS_SHEET_ID=your_tracking_sheet_id
SCHEDULED_TASKS_SHEET_NAME=Sheet1
```

### 3. Get Flow ID

Each account needs its own flow ID:

```bash
python get_flow_id.py
# Or for all accounts:
python get_all_flow_ids.py
```

### 4. Run the Scheduler

```bash
# Schedule tasks for tomorrow
python main.py

# Schedule tasks for today
python main.py --today

# Show Google Sheets statistics
python main.py --stats

# Check task status
python main.py --status

# Test scheduled tasks sheet integration
python test_scheduled_tasks_sheet.py
```

## 📁 Project Structure

```
├── main.py                    # Main CLI entry point
├── follower_scheduler.py      # Scheduling logic
├── geelark_api.py             # GeeLark API client
├── sheet_manager.py           # Google Sheets read/write
├── config.py                  # Configuration loader
├── get_flow_id.py             # Flow ID finder
├── get_all_flow_ids.py        # Flow IDs for all accounts
├── .env                       # Environment configuration
├── requirements.txt           # Python dependencies
└── logs/                      # Task logs (auto-created)
```

## 📋 Google Sheets Setup

### Username Pool Sheets (per account)

Each account has its own username pool sheet:

| username    | status | used_at             | phoneTag            |
|-------------|--------|---------------------|---------------------|
| cooluser123 | NEW    |                     |                     |
| awesome456  | NEW    |                     |                     |
| great789    | USED   | 2026-01-22 18:35:00 | phone 204 (States)  |

**Columns:**
- **username**: Instagram username to follow (required)
- **status**: NEW (available) or USED (already scheduled)
- **used_at**: Timestamp when username was used (auto-filled)
- **phoneTag**: Which phone used this username (auto-filled)

**Important:** When adding new usernames, always set status to "NEW" in column B.

The scheduler will:
1. Read only usernames with status = "NEW"
2. Create tasks for GeeLark phones
3. Automatically update status to "USED"
4. Record timestamp and phone information

### Scheduled Tasks Sheet (tracking)

The system uses a separate sheet to track which usernames were assigned to which phones:

**Sheet ID**: Set in `.env` as `SCHEDULED_TASKS_SHEET_ID`

| username    | status | used_at             | phoneTag            |
|-------------|--------|---------------------|---------------------|
| cooluser123 | USED   | 2026-01-22 18:35:00 | phone 204 (States)  |
| awesome456  | USED   | 2026-01-22 18:35:00 | phone 204 (States)  |
| great789    | USED   | 2026-01-22 21:42:00 | phone 205 (M2)      |

- **username**: The Instagram username assigned
- **status**: USED (auto-filled when task is scheduled)
- **used_at**: Timestamp when assigned (auto-filled)
- **phoneTag**: Phone name and tag that received this username (auto-filled)

This sheet is automatically created/populated when you run the scheduler.

Share the sheet with your service account:
`google-sheets-reader@pitch-invest-483611.iam.gserviceaccount.com`

## 🔧 How It Works

1. **Reads usernames** from Google Sheets (only status = NEW)
2. **Distributes usernames** across phones with matching tags
3. **Schedules tasks** at random times within configured windows
4. **Tasks appear** in GeeLark > Automation > Logs
5. **Marks usernames as USED** in both the account's username pool sheet AND the scheduled tasks tracking sheet
6. **Records metadata**: timestamp, phone name, and tag information

## ⏰ Time Window Configuration

Tags are configured with time windows in 24-hour format:

```env
GEELARK1_TAGS=States:18-21,M2:21-23,M3:01-02
```

This means:
- **States** phones: Tasks scheduled between 18:00-21:00
- **M2** phones: Tasks scheduled between 21:00-23:00  
- **M3** phones: Tasks scheduled between 01:00-02:00 (overnight)

## 📊 CLI Commands

```bash
# Default: Schedule for tomorrow
python main.py

# Schedule for today
python main.py --today

# Schedule for specific date
python main.py --date 2026-01-25

# Check username pool statistics
python main.py --stats

# Check status of created tasks
python main.py --status

# Start FastAPI server (optional)
python main.py --server
```

## 🔍 Troubleshooting

### "resource not found" error
Each GeeLark account has its own Custom Flows. Make sure you set the correct `GEELARK{n}_FLOW_ID` for each account.

### "No phones found with tag"
Ensure phones in GeeLark are tagged with the exact tag name (case-sensitive).

### Tasks not appearing in Logs
Verify your AUTH_TOKEN is correct and the flow ID exists for that account.

## 📝 Notes

- Tasks are scheduled with random times within the window
- The scheduler can be run daily (e.g., via cron or Task Scheduler)
- Usernames are marked USED immediately after task creation
- Each phone gets a proportional share of available usernames

## 📡 API Endpoints

### Username Pool Service

#### Get Usernames
```http
GET /api/usernames?count=10&phoneTag=phone1&jobId=optional
```

**Response:**
```json
{
  "status": "success",
  "usernames": ["user123", "user456", ...],
  "count": 10,
  "phoneTag": "phone1",
  "timestamp": "2026-01-15T10:30:00"
}
```

#### Pool Status
```http
GET /api/pool/status
```

**Response:**
```json
{
  "status": "success",
  "stats": {
    "total": 5000,
    "new": 4500,
    "used": 500,
    "reserved": 0,
    "available_percentage": 90.0
  }
}
```

### Scheduler Service

#### Scheduler Status
```http
GET /scheduler/status
```

**Response:**
```json
{
  "status": "running",
  "active_phones": 50,
  "phone_tags": ["phone1", "phone2", ...],
}
```

#### Execution Logs
```http
GET /scheduler/logs?limit=50&phoneTag=phone1
```

#### Manual Trigger
```http
POST /scheduler/trigger/phone1?automation_id=follow_usernames_task
```

## 🔧 Configuration

All settings in `config.py` can be overridden via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `SPREADSHEET_ID` | - | Google Sheet ID |
| `SHEET_NAME` | Usernames | Sheet tab name |
| `SCHEDULE_HOUR` | 9 | Daily start hour (24h format) |
| `MAX_PHONES` | 50 | Maximum phones to schedule |
| `MAX_RETRIES` | 3 | Retry attempts on failure |
| `DATABASE_PATH` | scheduler.db | SQLite database path |

## 🔄 How It Works

### Daily Workflow

1. **Scheduler generates schedule** (~1 day ahead)
   - Checks active phone tags via database
   - Applies 28-minute staggering
   - Stores schedule in database

2. **At scheduled time, triggers automation**
   ```
   Scheduler → Geelark API → Start automation on phoneX
   ```

3. **Geelark automation requests usernames**
   ```
   Geelark automation → GET /api/usernames?count=10&phoneTag=phoneX
   ```

4. **API returns fresh usernames**
   - Fetches 10 NEW usernames from Google Sheet
   - Marks them as USED immediately
   - Returns to automation

5. **Automation uses usernames**
   - Phone follows those usernames on social media
   - (This logic is built in Geelark - not our code)

6. **Logs execution**
   - Success/failure status
   - Timestamp
   - Retry count
   - Error messages (if any)

### Database Schema

#### execution_logs
```sql
id, scheduled_at, executed_at, phoneTag, automationId, 
status, retry_count, error_message, created_at
```

#### phone_tags
```sql
id, tag, is_active, last_checked, last_executed, created_at
```

## 🧪 Testing

### Test Username API
```bash
curl "http://localhost:8000/api/usernames?count=5&phoneTag=phone1"
```

### Test Pool Status
```bash
curl "http://localhost:8000/api/pool/status"
```

### Manual Trigger
```bash
curl -X POST "http://localhost:8000/scheduler/trigger/phone1"
```

### Health Check
```bash
curl "http://localhost:8000/health"
```

## 📊 Monitoring

View real-time logs in the terminal where you run `main.py`

Check execution logs:
```bash
curl "http://localhost:8000/scheduler/logs?limit=20"
```

Query specific phone:
```bash
curl "http://localhost:8000/scheduler/logs?phoneTag=phone1"
```

## 🔐 Security Notes

- Store `.env` file securely (don't commit to git)
- Keep service account credentials private
- Use HTTPS in production
- Restrict API access via firewall/authentication if exposed

## 🚨 Troubleshooting

### "No 'status' column found"
- Add `status` column to your Google Sheet
- Values should be: NEW, USED, or RESERVED

### "Failed to access user drive: 401"
- Verify service account has access to the sheet
- Check credentials file path is correct

### "No active phone tags found"
- Phone tags are auto-initialized from `phone1` to `phone50`
- Check database: `sqlite3 scheduler.db "SELECT * FROM phone_tags;"`

### Scheduler not triggering
- Verify `GEELARK_AUTH_TOKEN` is set
- Check Geelark API endpoint is correct
- Review logs for error messages

## 📝 Adding Usernames

Simply edit your Google Sheet and add rows:

| username | status | reserved_at | used_at | phoneTag |
|----------|--------|-------------|---------|----------|
| newuser1 | NEW    |             |         |          |
| newuser2 | NEW    |             |         |          |

The system will automatically use them in order.

---

## 📱 Follower Scheduler (Multi-Account)

Schedule Instagram follow tasks across multiple GeeLark accounts with tag-based time windows.

### Setup

#### 1. Get Custom Flow Template ID

1. Open GeeLark App
2. Go to: **Automation > Custom Flows**
3. Click on your "Follow users + scroll + watch stories" automation
4. Copy the **ID** from the URL or automation details
5. Add to `.env`:
   ```
   GEELARK_FOLLOW_TEMPLATE_ID=your_template_id_here
   ```

#### 2. Configure Accounts in `.env`

```env
# Account 1 - States, M2, M3 tags
GEELARK1_APP_ID=your_app_id
GEELARK1_API_KEY=your_api_key
GEELARK1_AUTH_TOKEN=your_auth_token
GEELARK1_SPREADSHEET_ID=google_sheet_id_for_usernames
GEELARK1_SHEET_NAME=Sheet1
GEELARK1_TAGS=States:18-21,M2:21-23,M3:01-02

# Account 2 - Ashley tag
GEELARK2_APP_ID=...
GEELARK2_TAGS=Ashley:19-23

# Account 3 - Summer, Dani tags  
GEELARK3_APP_ID=...
GEELARK3_TAGS=Summer:18-21,Dani:21-01
```

**Tag Format:** `TagName:StartHour-EndHour`
- Example: `States:18-21` = Schedule phones with "States" tag between 6 PM - 9 PM
- Overnight: `M3:23-01` = 11 PM - 1 AM (next day)

### Usage

#### Schedule Follow Tasks

```bash
# Schedule for tomorrow (default)
python run_follow_scheduler.py

# Schedule for specific date
python run_follow_scheduler.py --date 2025-01-20

# Dry run - see what would be scheduled
python run_follow_scheduler.py --dry-run

# Verbose logging
python run_follow_scheduler.py -v
```

#### Check Task Statuses

```bash
# Query most recent tasks
python query_follow_tasks.py

# Query specific task file
python query_follow_tasks.py --file logs/follow_tasks_20250120.json
```

### How It Works

1. **For each account:**
   - Reads usernames from Google Sheet
   - Gets phones by tag from GeeLark API

2. **For each tag:**
   - Parses time window (e.g., 18-21)
   - Distributes usernames across phones
   - Uploads usernames to phone environment (for `envRandom`)

3. **Schedules custom tasks:**
   - Random time within tag's window
   - Task appears in GeeLark > Automation > Logs
   - Uses Custom Flow template (envRandom reads usernames)

### Task Status Codes

| Code | Status | Description |
|------|--------|-------------|
| 1 | Waiting | Task scheduled, not started |
| 2 | In Progress | Currently running |
| 3 | Completed | Successfully finished |
| 4 | Failed | Task failed |
| 7 | Cancelled | Task was cancelled |

### Files

| File | Description |
|------|-------------|
| `geelark_api.py` | GeeLark API client with all methods |
| `follower_scheduler.py` | Main scheduling logic |
| `run_follow_scheduler.py` | CLI entry point |
| `query_follow_tasks.py` | Query task statuses |

---

## 🎯 Next Steps

1. **Set up Geelark API credentials**
   - Get your API endpoint and auth token from Geelark
   - Update `.env` file

2. **Test with one phone**
   - Manually trigger: `POST /scheduler/trigger/phone1`
   - Verify it works

3. **Build Geelark automation**
   - Inside Geelark, create automation that:
     - Calls `GET /api/usernames?count=10&phoneTag={tag}`
     - Uses returned usernames for social actions

4. **Deploy to server**
   - Use systemd service (Linux) or Task Scheduler (Windows)
   - Or deploy to cloud (Heroku, AWS, DigitalOcean)

## 🤝 Support

For issues or questions, check:
- Logs in terminal
- `/scheduler/logs` endpoint
- Database: `scheduler.db`

## 📄 License

MIT License - Free to use and modify

---

**Built for Geelark Automation** 🚀
