# GeeLark Log History Preservation

## Overview

When you trigger an automation via `/automation/run`, GeeLark **automatically logs it** in their "Logs" tab (as shown in your screenshot). This feature ensures we **preserve and sync** that log history in our database.

## How It Works

### 1. Automatic Logging in GeeLark
✅ **When you trigger an automation:**
- GeeLark automatically creates a log entry in their "Logs" tab
- The `execution_id` we capture is the same ID shown in GeeLark Logs
- Execution details (runtime, duration, status) are stored in GeeLark

### 2. Our Database Logging
✅ **We also log to our database:**
- Execution ID is captured when triggering automation
- Basic execution details are saved immediately
- GeeLark status is synced later for complete history

### 3. Automatic Sync
✅ **Periodic sync with GeeLark:**
- After all tasks complete, we sync execution logs with GeeLark API
- Updates our database with latest status, runtime, and duration from GeeLark
- Ensures our database matches GeeLark's Logs tab

## Features Implemented

### 1. Enhanced Execution Logging
- **Execution ID Capture**: Captured when triggering automation
- **Immediate Status Update**: Tries to get GeeLark status immediately after execution
- **Scheduled Tasks Update**: Marks scheduled tasks as 'executed' when completed

### 2. Log Sync Methods

#### `update_execution_log_from_geelark(execution_id, account_id)`
Updates a single execution log with latest GeeLark status.

#### `sync_execution_logs_from_geelark(limit, phone_tag, account_id)`
Syncs multiple execution logs that have `execution_id` but missing GeeLark status.

### 3. Automatic Sync
- **After Task Execution**: Tries to update GeeLark status immediately
- **After All Tasks**: Syncs up to 50 logs that need updating
- **Periodic**: Runs every hour when scheduler completes tasks

### 4. API Endpoint

#### Sync Logs
```
POST /scheduler/logs/sync?limit={limit}&phone_tag={tag}&account_id={id}
```

**Parameters**:
- `limit` (query, optional): Maximum number of logs to sync (default: 100)
- `phone_tag` (query, optional): Filter by phone tag
- `account_id` (query, optional): Filter by account ID

**Response**:
```json
{
  "status": "success",
  "message": "Synced 15 logs from GeeLark",
  "synced_count": 15,
  "failed_count": 0,
  "total_checked": 15,
  "timestamp": "2026-01-20T15:00:00"
}
```

## Database Schema

### execution_logs Table
Our `execution_logs` table stores:
- `execution_id`: GeeLark execution ID (matches GeeLark Logs tab)
- `geelark_status`: Status from GeeLark (e.g., "Task completed")
- `runtime_start`: Actual start time from GeeLark
- `runtime_end`: Actual end time from GeeLark
- `execution_duration_minutes`: Duration in minutes
- All other execution details (phoneTag, account_id, tag, etc.)

## What Gets Preserved

### From GeeLark Logs Tab:
✅ **Execution ID** - Unique identifier  
✅ **Runtime** - Start and end timestamps  
✅ **Execution Duration** - How long the task ran  
✅ **Execution Status** - Task completed, failed, etc.  
✅ **Phone Tag** - Which phone ran the task  
✅ **Scheduled Time** - When it was scheduled to run  

### Additional in Our Database:
✅ **Account ID** - Which GeeLark account  
✅ **Tag** - Which tag group  
✅ **Automation ID** - Which automation was run  
✅ **Error Messages** - If execution failed  
✅ **Retry Count** - How many retries were attempted  

## Usage

### Automatic (No Action Required)
- Logs are automatically synced after task execution
- Periodic sync runs every hour
- Your database always has the latest GeeLark log history

### Manual Sync
If you want to manually sync logs:

```bash
# Sync all logs that need updating
curl -X POST "http://localhost:8000/scheduler/logs/sync"

# Sync specific phone's logs
curl -X POST "http://localhost:8000/scheduler/logs/sync?phone_tag=States"

# Sync with limit
curl -X POST "http://localhost:8000/scheduler/logs/sync?limit=200"
```

### View Logs
```bash
# View all execution logs
curl "http://localhost:8000/scheduler/logs"

# View logs for specific phone
curl "http://localhost:8000/scheduler/logs?phoneTag=States"
```

## Benefits

1. **Complete History**: All GeeLark log history preserved in your database
2. **Permanent Storage**: Logs remain even if GeeLark removes old entries
3. **Enhanced Details**: Additional context (account_id, tag) not in GeeLark
4. **Queryable**: Search and filter logs by any field
5. **Backup**: Your own copy of execution history

## How It Matches GeeLark Logs Tab

| GeeLark Logs Tab | Our Database |
|------------------|--------------|
| Execution ID | `execution_id` |
| Runtime | `runtime_start`, `runtime_end` |
| Execution Duration | `execution_duration_minutes` |
| Execution Status | `geelark_status` |
| Cloud phone | `phoneTag` |
| Scheduled time | `scheduled_at` |
| Task type | `automationId` |

**Plus we have:**
- `account_id` - Which account
- `tag` - Which tag group
- `error_message` - Error details if failed
- `retry_count` - Retry attempts

## Important Notes

1. **Automatic Logging**: GeeLark automatically logs executions when you trigger via `/automation/run`
2. **Sync Timing**: Status sync happens after execution and periodically
3. **GeeLark API**: We query GeeLark API to get latest status (may take a few minutes after execution)
4. **Complete History**: All executions are preserved in our database with full details

## Summary

✅ **Yes, executions automatically appear in GeeLark Logs tab**  
✅ **Yes, we preserve complete log history in our database**  
✅ **Yes, we sync with GeeLark to get latest status and details**  
✅ **Yes, you have permanent backup of all execution logs**

Your log history is now fully preserved and enhanced with additional context!
