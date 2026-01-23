@echo off
REM Run scheduled sync for GeeLark scheduled tasks
cd /d "%~dp0"
if not exist logs mkdir logs
echo --- Sync run %DATE% %TIME% >> logs\sync.log
python query_follow_tasks.py --sync >> logs\sync.log 2>&1
echo --- Done %DATE% %TIME% >> logs\sync.log
