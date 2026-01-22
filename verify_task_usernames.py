"""Verify if tasks got usernames from Google Sheets"""
import os
import json
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

def check_logs():
    """Check the log files to see what usernames were assigned"""
    
    print("=" * 70)
    print("Checking Task Logs for Username Assignments")
    print("=" * 70)
    
    log_dir = "logs"
    
    if not os.path.exists(log_dir):
        print("❌ No logs directory found")
        return
    
    # Find recent log files
    log_files = [f for f in os.listdir(log_dir) if f.endswith('.json')]
    
    if not log_files:
        print("❌ No log files found")
        return
    
    print(f"\n📁 Found {len(log_files)} log files:\n")
    
    for log_file in sorted(log_files)[-5:]:  # Last 5 logs
        filepath = os.path.join(log_dir, log_file)
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            print(f"📄 {log_file}")
            print(f"   Created: {data.get('created_at', 'N/A')}")
            print(f"   Tasks: {data.get('total_tasks', 0)}")
            
            # Check for username assignments
            tasks = data.get('tasks', [])
            for task in tasks[:3]:  # Show first 3 tasks
                phone = task.get('phone_name', 'Unknown')
                # The scheduler records assigned usernames in the 'usernames' field
                usernames = task.get('usernames') or task.get('usernames_count') or []
                # Normalize: if usernames is an int (count) we won't display sample
                if isinstance(usernames, int):
                    print(f"   - {phone}: ~{usernames} usernames (count only)")
                else:
                    print(f"   - {phone}: {len(usernames)} usernames")
                    if usernames:
                        print(f"     First 3: {usernames[:3]}")
            
            if len(tasks) > 3:
                print(f"   ... and {len(tasks) - 3} more tasks")
            
            print()
            
        except Exception as e:
            print(f"   ❌ Error reading: {e}")
    
    print("=" * 70)

def check_sheet_status():
    """Check Google Sheet for used usernames"""
    
    print("\n" + "=" * 70)
    print("Checking Google Sheet Status")
    print("=" * 70)
    
    try:
        # Import the sheet manager (has read/write helpers)
        from sheet_manager import GoogleSheetManager

        spreadsheet_id = os.getenv("GEELARK1_SPREADSHEET_ID")
        # Use env CREDENTIALS_FILE or fallback to the known filename in the repo
        credentials_file = os.getenv("CREDENTIALS_FILE") or "pitch-invest-483611-69c366c1e0c9.json"
        sheet_name = os.getenv("GEELARK1_SHEET_NAME", "Sheet1")

        if not spreadsheet_id:
            print("❌ Missing GEELARK1_SPREADSHEET_ID in environment")
            return

        if not os.path.exists(credentials_file):
            print(f"❌ Credentials file not found: {credentials_file}")
            return

        manager = GoogleSheetManager(spreadsheet_id, credentials_file)

        # Read all rows as list of dicts
        all_rows = manager.read_sheet_with_service_account(credentials_file, sheet_name)

        total = len(all_rows)
        print(f"\n📊 Sheet has {total} rows (excluding header if present)")

        if total == 0:
            print("No rows found in sheet")
            return

        # Determine presence of status/used columns from the first row keys
        first = all_rows[0] if all_rows else {}
        keys = [k.lower() for k in first.keys()] if isinstance(first, dict) else []
        has_status = any("status" in k for k in keys)
        has_used_at = any("used" in k for k in keys) or any("used_at" in k for k in keys)

        used_count = 0
        unused_count = 0

        recent_assigned = []

        for row in all_rows:
            # row is a dict mapping header->value
            status = str(row.get("status") or row.get("Status") or "").strip().upper()
            used_at = row.get("used_at") or row.get("usedAt") or row.get("used") or ""
            phone_tag = row.get("phoneTag") or row.get("phone_tag") or row.get("PhoneTag") or ""

            if status == "USED" or (not status and used_at) or (has_used_at and used_at):
                used_count += 1
                if len(recent_assigned) < 5:
                    recent_assigned.append((row.get("username") or list(row.values())[0] if row else "?", phone_tag, used_at))
            else:
                unused_count += 1

        print(f"\n   ✅ Used: {used_count}")
        print(f"   ⏳ Unused: {unused_count}")

        if recent_assigned:
            print(f"\n   Recent assignments:")
            for u, p, d in recent_assigned:
                print(f"   - {u} → {p or '?'} ({d or '?'})")

    except Exception as e:
        print(f"❌ Error: {e}")
    
    print("=" * 70)

if __name__ == "__main__":
    check_logs()
    check_sheet_status()