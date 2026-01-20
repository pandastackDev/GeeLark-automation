# GeeLark Native Scheduling Update

## Summary

Updated the scheduler to attempt scheduling tasks in GeeLark's native scheduler (Plans tab) with improved error logging.

## Changes Applied

### 1. Fixed Timestamp Format
**Before:** Used milliseconds timestamp
```python
schedule_at_timestamp = int(scheduled_at.timestamp() * 1000)
```

**After:** Changed to seconds timestamp (per GeeLark API docs)
```python
schedule_at_timestamp = int(scheduled_at.timestamp())  # Seconds, not milliseconds
```

### 2. Fixed Phone ID Parameter
**Before:** Used `phone_tag` or `envId`
```python
"envId": phone_id or phone_tag
```

**After:** Use proper `id` parameter with phone ID
```python
phone_id_to_use = phone_id if phone_id else phone_tag
"id": phone_id_to_use  # Cloud phone ID as per API docs
```

### 3. Improved Error Logging
**Before:** Used `logger.debug()` which wasn't visible
```python
logger.debug(f"Endpoint {url} returned code {code}")
```

**After:** Changed to `logger.warning()` with detailed error info
```python
error_msg = result.get('msg') or result.get('message') or 'Unknown error'
error_code = result.get('code', 'N/A')
logger.warning(f"❌ {url} failed: code={error_code}, msg={error_msg}")
logger.debug(f"Full response: {result}")
```

## How It Works

When `schedule_daily_tasks()` runs:
1. Generates schedule for the next day
2. Saves to Google Sheets (`1Q0HcH8_wtodNJKlcrXCSRwwLEY5yhFEMg0vmav70Dyk`)
3. Attempts to schedule each task in GeeLark's native scheduler
4. Tries multiple endpoints:
   - `/automation/schedule`
   - `/automation/task/add`
   - `/task/add`

## Expected Outcomes

### If Scheduling Works
- Tasks appear in GeeLark's Plans tab (Logs section)
- You can cancel tasks directly in GeeLark dashboard
- Log message: `✅ Scheduled task in GeeLark for {phone_tag} (ID: {phone_id}) at {time} (Task ID: {task_id})`

### If Scheduling Fails
- Error logs will show:
  - `❌ {endpoint} failed: code={code}, msg={error_msg}`
  - Actual error response from GeeLark API
- Tasks are still tracked in:
  - Google Sheets (scheduled tasks)
  - Local SQLite database (execution logs)
  - Our custom scheduler (will trigger at scheduled time)

## Important Notes

### Custom Automations vs RPA Tasks

The GeeLark API documentation shows scheduling endpoints for **predefined RPA tasks**:
- `/rpa/task/instagramPubReels` - Instagram Reels publishing
- `/rpa/task/instagramWarmup` - AI account warmup
- `/rpa/task/instagramLogin` - Auto login

Your automation `follow_usernames_task` is a **custom automation**, which may not have native scheduling support in GeeLark's API.

### Fallback Behavior

If GeeLark native scheduling fails:
- Our custom scheduler still works (triggers automations at scheduled time)
- Scheduled tasks are saved to Google Sheets
- Execution logs are saved to SQLite database
- No functionality is lost

## Testing

Run the scheduler and check the logs:

```bash
python main.py
```

Look for:
- `✅ Scheduled task in GeeLark` - Success
- `❌ {endpoint} failed: code={code}, msg={error}` - Error details
- `⚠️ No tasks were scheduled in GeeLark's native scheduler` - All attempts failed

## Next Steps

If scheduling fails with error messages:

1. **Check the error codes** - Look for specific error messages from GeeLark
2. **Contact GeeLark support** - Ask about scheduling custom automations
3. **Alternative approach** - Use only our custom scheduler (already working)

The system works either way - GeeLark native scheduling is an optional enhancement for unified visibility.
