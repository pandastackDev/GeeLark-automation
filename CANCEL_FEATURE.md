# Cancel/Stop Scheduled Tasks Feature

## Overview

Implemented a comprehensive cancel/stop feature for scheduled tasks that allows you to:
- Cancel scheduled tasks before they execute
- View all scheduled tasks with their status
- See cancelled tasks in Google Sheets
- Prevent cancelled tasks from executing

## Features Implemented

### 1. Database Tracking
- **New Table**: `scheduled_tasks` table tracks all scheduled tasks
- **Status Tracking**: Tasks can have status: `pending`, `cancelled`, `executed`, `replaced`, `skipped`
- **Cancellation Info**: Stores `cancelled_at` timestamp and `cancelled_by` identifier

### 2. Cancel Functionality
- **Cancel Specific Task**: Cancel a task for a specific phone at a specific time
- **Cancel All Tasks**: Cancel all pending tasks for a phone
- **Automatic Skip**: Cancelled tasks are automatically skipped during execution

### 3. Google Sheets Integration
- **Status Column**: Shows "Pending" or "Cancelled" status
- **Auto-Update**: Google Sheets automatically reflects cancellation status
- **Real-time Sync**: Status updates when tasks are cancelled

### 4. API Endpoints

#### Cancel Task
```
POST /scheduler/cancel/{phone_tag}?scheduled_at={iso_timestamp}
```
- **Parameters**:
  - `phone_tag` (path): Phone tag to cancel task for
  - `scheduled_at` (query, optional): Specific scheduled time (ISO format). If omitted, cancels all pending tasks for the phone
  - `account_id` (query, optional): Account ID filter

- **Response**:
```json
{
  "status": "success",
  "message": "Cancelled 1 task(s)",
  "phoneTag": "States",
  "cancelled_count": 1,
  "timestamp": "2026-01-20T15:00:00"
}
```

#### Get Scheduled Tasks
```
GET /scheduler/scheduled?status={status}&phone_tag={tag}&limit={limit}
```
- **Parameters**:
  - `status` (query, optional): Filter by status (`pending`, `cancelled`, `executed`, `replaced`)
  - `phone_tag` (query, optional): Filter by phone tag
  - `limit` (query, optional): Maximum number of tasks (default: 100)

- **Response**:
```json
{
  "status": "success",
  "count": 5,
  "tasks": [
    {
      "id": 1,
      "scheduled_at": "2026-01-21T18:30:00+00:00",
      "phoneTag": "States",
      "automationId": "follow_usernames_task",
      "account_id": 1,
      "tag": "States",
      "phone_id": "595712329128411237",
      "status": "pending",
      "cancelled_at": null,
      "cancelled_by": null,
      "created_at": "2026-01-20T14:00:00"
    }
  ],
  "timestamp": "2026-01-20T15:00:00"
}
```

## How It Works

### Scheduling Flow
1. **Daily Schedule Generation**: `schedule_daily_tasks()` creates tasks
2. **Save to Database**: Tasks saved to `scheduled_tasks` table with status `pending`
3. **Save to Google Sheets**: Tasks saved to Google Sheets with status `Pending`
4. **Execution Check**: Before executing, scheduler checks if task is cancelled

### Cancellation Flow
1. **API Call**: User calls `/scheduler/cancel/{phone_tag}`
2. **Database Update**: Task status updated to `cancelled` in database
3. **Google Sheets Update**: Google Sheets refreshed to show `Cancelled` status
4. **Execution Skip**: Scheduler skips cancelled tasks during execution

### Execution Flow
1. **Pre-execution Check**: Before waiting, scheduler checks if task is cancelled
2. **Wait Period**: If not cancelled, scheduler waits until scheduled time
3. **Pre-execution Re-check**: Before executing, scheduler checks again (in case cancelled during wait)
4. **Skip if Cancelled**: If cancelled, task is skipped and status updated to `skipped`
5. **Execute if Pending**: If still pending, automation is triggered

## Usage Examples

### Cancel All Tasks for a Phone
```bash
curl -X POST "http://localhost:8000/scheduler/cancel/States"
```

### Cancel Specific Task
```bash
curl -X POST "http://localhost:8000/scheduler/cancel/States?scheduled_at=2026-01-21T18:30:00+00:00"
```

### View All Scheduled Tasks
```bash
curl "http://localhost:8000/scheduler/scheduled"
```

### View Only Cancelled Tasks
```bash
curl "http://localhost:8000/scheduler/scheduled?status=cancelled"
```

### View Tasks for Specific Phone
```bash
curl "http://localhost:8000/scheduler/scheduled?phone_tag=States"
```

## Database Schema

### scheduled_tasks Table
```sql
CREATE TABLE scheduled_tasks (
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
```

**Status Values**:
- `pending`: Task is scheduled and waiting to execute
- `cancelled`: Task was cancelled by user
- `executed`: Task has been executed
- `replaced`: Task was replaced by a new schedule
- `skipped`: Task was skipped because it was cancelled

## Integration with Existing Features

### Google Sheets
- **Status Column**: Shows current status (`Pending` or `Cancelled`)
- **Auto-Refresh**: When tasks are cancelled, Google Sheets is updated
- **Visibility**: All scheduled tasks visible in one place

### Scheduler
- **Automatic Skip**: Cancelled tasks are automatically skipped
- **No Manual Intervention**: No need to manually remove cancelled tasks
- **Clean Execution**: Only pending tasks are executed

### Execution Logs
- **Cancelled Tasks**: Don't appear in execution logs (they never execute)
- **Executed Tasks**: Appear in execution logs as normal
- **Status Tracking**: Full audit trail of task lifecycle

## Benefits

1. **Control**: Cancel tasks before they execute
2. **Visibility**: See all scheduled tasks and their status
3. **Flexibility**: Cancel specific tasks or all tasks for a phone
4. **Integration**: Works seamlessly with Google Sheets and existing scheduler
5. **Reliability**: Double-check cancellation before execution (even during wait period)

## Limitations

- **GeeLark Native Scheduler**: Custom automations cannot be cancelled from GeeLark dashboard (GeeLark limitation)
- **Execution Logs**: Cancelled tasks don't appear in GeeLark Logs (they never execute)
- **Real-time Updates**: Google Sheets updates when schedule is regenerated (not instant)

## Future Enhancements

Possible improvements:
- Real-time Google Sheets updates via webhook
- Bulk cancellation by tag or account
- Scheduled cancellation (cancel at specific time)
- Cancellation history and audit log
