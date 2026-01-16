# Geelark Automation System

Complete automation scheduler and username pool service for Geelark automation.

## 🎯 Features

### 1. **Scheduler Service**
- ✅ Triggers Geelark automations by phone tag
- ✅ 28-minute staggering between phones
- ✅ Dynamic phone tag detection (skip inactive phones)
- ✅ Automatic resume when phones come back online
- ✅ SQLite logging for execution history
- ✅ Retry mechanism with configurable attempts

### 2. **Username Pool Service**
- ✅ Google Sheets integration for username database
- ✅ API endpoint for Geelark automation to fetch usernames
- ✅ Automatic marking of used usernames
- ✅ Prevents duplicate username usage
- ✅ Manual username addition support
- ✅ Pool statistics and health monitoring

## 📁 Project Structure

```
python/
├── main.py                      # Main FastAPI application
├── scheduler.py                 # Scheduler logic with 28-min staggering
├── username_pool_service.py     # Username API service
├── sheet_manager.py             # Google Sheets read/write manager
├── google_sheet.py              # Base Google Sheets reader
├── config.py                    # Configuration settings
├── setup_sheet.py               # Sheet setup utility
├── requirements.txt             # Python dependencies
├── .env.example                 # Environment variables template
├── pitch-invest-483611-69c366c1e0c9.json  # Service account credentials
└── scheduler.db                 # SQLite database (auto-created)
```

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

Copy `.env.example` to `.env` and update:

```bash
cp .env.example .env
```

Edit `.env`:
```env
SPREADSHEET_ID=your_spreadsheet_id_here
SHEET_NAME=Usernames
GEELARK_API_URL=https://api.geelark.com/v1
GEELARK_AUTH_TOKEN=your_token_here
```

### 3. Setup Google Sheet

Create a Google Sheet with this structure:

| username | status | reserved_at | used_at | phoneTag |
|----------|--------|-------------|---------|----------|
| user123  | NEW    |             |         |          |
| user456  | NEW    |             |         |          |
| user789  | NEW    |             |         |          |

Share the sheet with your service account email:
`google-sheets-reader@pitch-invest-483611.iam.gserviceaccount.com`

Run setup to verify:
```bash
py setup_sheet.py
```

### 4. Run the Application

```bash
py main.py
```

The server will start on `http://localhost:8000`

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
  "stagger_minutes": 28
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
| `STAGGER_MINUTES` | 28 | Minutes between phone starts |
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
