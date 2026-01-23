Scheduling `query_follow_tasks.py --sync` via Windows Task Scheduler

Overview
- This document shows how to run `python query_follow_tasks.py --sync` regularly using Windows Task Scheduler.
- The repository includes `run_sync.bat` which runs the sync and logs output to `logs/sync.log`.

Recommended settings
- Frequency: every 2 minutes (increase if you have many tasks or API limits).
- Start in: the repository root (the batch file already sets the working directory).
- Run whether user is logged on or not: optional (requires storing credentials).

Steps
1. Open Task Scheduler (Start → type "Task Scheduler").
2. Click "Create Task..." in the right Actions pane.
3. On the "General" tab:
   - Name: GeeLark Sync (or similar)
   - Configure for: Windows 10/11
   - (Optional) Check "Run whether user is logged on or not" and supply credentials.
4. On the "Triggers" tab:
   - Click "New..."
   - Begin the task: On a schedule
   - Settings: Daily
   - Repeat task every: 2 minutes
   - For a duration of: Indefinitely
   - Enabled: checked
   - Click OK.
5. On the "Actions" tab:
   - Click "New..."
   - Action: Start a program
   - Program/script: Browse to `run_sync.bat` in the repo root (or enter full path)
   - Start in (optional): the repo folder path (not required because batch sets CD)
   - Click OK.
6. (Optional) On Conditions/Settings tabs adjust power / retry behavior.
7. Save the task.

Notes
- The batch writes to `logs/sync.log` with timestamps. Monitor that file for output and errors.
- If scheduling under a service account or different user, ensure Python and the environment are available to that account and the service account has permissions for Google service account credentials file.
- If you prefer PowerShell, you can create `run_sync.ps1` that runs the same command.

Troubleshooting
- If the task runs but nothing changes, open `logs/sync.log` to see errors.
- Ensure the system Python used by Task Scheduler has the same packages and environment as your dev shell (use absolute path to python if needed e.g. `C:\Python39\python.exe`).
