# GeeLark Automation Scheduler - Architecture Update

## Overview

The scheduler has been updated to support **multi-account, tag-based scheduling with time windows**. This replaces the previous single-account, 28-minute stagger approach.

## Key Changes

### 1. Multi-Account Support
- Each GeeLark account has its own:
  - API credentials (APP_ID, API_KEY, AUTH_TOKEN)
  - Google Sheet (SPREADSHEET_ID, SHEET_NAME)
  - Tags with time windows

### 2. Tag-Based Scheduling
- Each account can have multiple tags (e.g., "States", "M2", "M3")
- Each tag has its own time window (e.g., "18-21", "21-23", "23-01")
- Phones are scheduled randomly within their tag's time window
- **No overlap**: Tags from the same account never run at the same time

### 3. Dynamic Phone Detection
- Phones and their tags are fetched dynamically from GeeLark API
- System automatically adapts when phones are added/removed
- No hardcoded phone limits

## Configuration

### Environment Variables (.env)

```env
# Account 1
GEELARK1_APP_ID=GACA34P6BBX70X7777NFPDDZ
GEELARK1_API_KEY=YUONWA5TPIGWFJLG8RXE1UXT6NURFO
GEELARK1_AUTH_TOKEN=XG611QVNP4H7YDWFAB6NR5ZGND4T3F
GEELARK1_SPREADSHEET_ID=18UPLs86T5O5UBB2yCKGgZSnzepWbCxA1kklT4_q7QkI
GEELARK1_SHEET_NAME=Usernames
GEELARK1_TAGS=States:18-21,M2:21-23,M3:23-01

# Account 2 (if needed)
GEELARK2_APP_ID=...
GEELARK2_API_KEY=...
GEELARK2_AUTH_TOKEN=...
GEELARK2_SPREADSHEET_ID=...
GEELARK2_SHEET_NAME=Usernames
GEELARK2_TAGS=Ashley:19-23

# Google Sheets Service Account
CREDENTIALS_FILE=pitch-invest-483611-69c366c1e0c9.json

# Other settings
AUTOMATION_ID=follow_usernames_task
DATABASE_PATH=scheduler.db
```

### Tag Format

Tags are specified as: `TAG_NAME:START_HOUR-END_HOUR`

- **24-hour format**: Hours from 0-23
- **Next-day windows**: Use "23-01" for 23:00 to 01:00 next day
- **Multiple tags**: Separate with commas

Examples:
- `States:18-21` → Phones with "States" tag run between 18:00-21:00
- `M2:21-23` → Phones with "M2" tag run between 21:00-23:00
- `M3:23-01` → Phones with "M3" tag run between 23:00-01:00 (next day)

## How It Works

### Scheduling Flow

1. **For each account** in `GEELARK_ACCOUNTS`:
   - Fetch all phones from GeeLark API using account credentials
   
2. **For each tag** in the account:
   - Filter phones that have this tag
   - Parse time window (e.g., "18-21" → 18:00 to 21:00)
   
3. **For each phone** with the tag:
   - Generate random time within the tag's time window
   - Ensure no overlap with other tags in the same account
   - Schedule the automation

4. **Execution**:
   - At scheduled time, trigger GeeLark automation
   - Automation calls `/api/usernames?phoneTag=...`
   - Username service routes to correct account's Google Sheet
   - Returns usernames and marks them as USED

### Example Schedule

**Account 1:**
- Tag "States" (18-21): 3 phones
  - Phone1: 18:23
  - Phone2: 19:45
  - Phone3: 20:12
  
- Tag "M2" (21-23): 2 phones
  - Phone4: 21:08
  - Phone5: 22:31

- Tag "M3" (23-01): 4 phones
  - Phone6: 23:15
  - Phone7: 00:22 (next day)
  - Phone8: 00:47 (next day)
  - Phone9: 00:58 (next day)

**Account 2:**
- Tag "Ashley" (19-23): 2 phones
  - Phone10: 19:33
  - Phone11: 22:14

## Database Schema Updates

### execution_logs
- Added `account_id` (INTEGER) - Which account this execution belongs to
- Added `tag` (TEXT) - Which tag this phone belongs to

### phone_tags
- Added `account_id` (INTEGER) - Which account this phone belongs to
- Added `phone_id` (TEXT) - GeeLark phone ID

## API Changes

### Username Service (`/api/usernames`)
- Automatically routes to correct account's Google Sheet based on phone tag
- Returns `account_id` in response

### Pool Status (`/api/pool/status`)
- Can query specific account: `/api/pool/status?accountId=1`
- Without accountId: Returns status for all accounts

### Scheduler Status (`/scheduler/status`)
- Shows total active phones across all accounts
- Lists phone tags from all accounts

## Code Structure

### scheduler.py
- `fetch_phones_from_geelark(account)` - Fetch phones for an account
- `get_phones_by_tag(account, tag_name)` - Get phones with specific tag
- `parse_time_window(window_str)` - Parse "18-21" format
- `schedule_random_time_in_window(...)` - Random scheduling within window
- `ensure_no_tag_overlap(...)` - Prevent tag conflicts
- `schedule_daily_tasks()` - Main scheduling logic (completely rewritten)

### username_pool_service.py
- `_get_account_for_phone_tag(phone_tag)` - Find account for a phone tag
- `_get_sheet_manager(account)` - Get sheet manager for account
- Multi-account support throughout

### config.py
- `get_account_by_id(account_id)` - Helper to get account config
- `get_account_by_app_id(app_id)` - Helper to get account by app ID
- `get_all_tags_for_account(account_id)` - Get all tags for account
- `get_all_accounts_summary()` - Get summary of all accounts

## Migration Notes

### For Existing Deployments

1. **Update .env file**:
   - Add `GEELARK1_*` variables for your account
   - Add `GEELARK1_TAGS` with your tag configuration
   - Remove old single-account variables (if any)

2. **Database Migration**:
   - Database schema is automatically updated on first run
   - Old execution logs are preserved
   - New columns (`account_id`, `tag`) are added

3. **Testing**:
   - Test with one account first
   - Verify phones are fetched correctly
   - Verify scheduling works within time windows
   - Add more accounts gradually

## Benefits

1. **Scalability**: Easy to add new accounts - just add to .env
2. **Flexibility**: Each account has its own tags and time windows
3. **Dynamic**: Automatically adapts to phone/tag changes
4. **No Overlap**: Tags from same account never conflict
5. **Random Distribution**: Phones scheduled randomly within windows for natural distribution

## Troubleshooting

### "No phones found for tag"
- Verify phones are assigned to the tag in GeeLark
- Check GeeLark API credentials are correct
- Check API endpoint URL is correct

### "No account found for phone_tag"
- Phone tag not found in database
- May need to run scheduler once to populate database
- Check phone tag matches exactly

### Tags overlapping
- Check time windows don't overlap (e.g., don't use 18-21 and 20-22)
- System will try to adjust, but non-overlapping windows are recommended

## Next Steps

1. Configure your `.env` file with account credentials
2. Set up tags and time windows
3. Test with one account
4. Verify scheduling works correctly
5. Add more accounts as needed

---

**Updated**: 2026-01-15
**Version**: 2.0.0 (Multi-Account Tag-Based Scheduling)
