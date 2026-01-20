"""
Startup Validation Script
Checks system configuration and dependencies before running
"""

import os
import sys
import json
import sqlite3


def print_status(message, status="INFO"):
    """Print formatted status message"""
    symbols = {"OK": "✅", "ERROR": "❌", "WARNING": "⚠️", "INFO": "ℹ️"}
    print(f"{symbols.get(status, 'ℹ️')} {message}")


def check_python_version():
    """Check Python version"""
    print("\n" + "=" * 80)
    print("PYTHON VERSION CHECK")
    print("=" * 80)

    version = sys.version_info
    print_status(f"Python {version.major}.{version.minor}.{version.micro}", "INFO")

    if version.major >= 3 and version.minor >= 8:
        print_status("Python version OK (>= 3.8)", "OK")
        return True
    else:
        print_status("Python version too old (need >= 3.8)", "ERROR")
        return False


def check_dependencies():
    """Check if required packages are installed"""
    print("\n" + "=" * 80)
    print("DEPENDENCY CHECK")
    print("=" * 80)

    required = {
        "fastapi": "FastAPI",
        "uvicorn": "Uvicorn",
        "dotenv": "python-dotenv",
        "googleapiclient": "google-api-python-client",
        "google.oauth2": "google-auth",
        "requests": "requests",
    }

    all_ok = True
    for module, package_name in required.items():
        try:
            __import__(module)
            print_status(f"{package_name} installed", "OK")
        except ImportError:
            print_status(f"{package_name} NOT installed", "ERROR")
            all_ok = False

    if not all_ok:
        print("\n" + "=" * 80)
        print_status("Install missing packages:", "INFO")
        print("py -m pip install -r requirements.txt")
        print("=" * 80)

    return all_ok


def check_configuration():
    """Check configuration files"""
    print("\n" + "=" * 80)
    print("CONFIGURATION CHECK")
    print("=" * 80)

    all_ok = True

    # Check .env file
    if os.path.exists(".env"):
        print_status(".env file exists", "OK")
    else:
        print_status(".env file NOT found", "WARNING")
        print_status("Copy .env.example to .env and configure", "INFO")
        all_ok = False

    # Check credentials file
    creds_file = os.getenv("CREDENTIALS_FILE", "pitch-invest-483611-69c366c1e0c9.json")
    if os.path.exists(creds_file):
        print_status(f"Credentials file exists: {creds_file}", "OK")

        # Validate JSON structure
        try:
            with open(creds_file, "r") as f:
                creds = json.load(f)
                if "type" in creds and creds["type"] == "service_account":
                    print_status("Credentials file is valid service account", "OK")
                else:
                    print_status(
                        "Credentials file may not be a service account", "WARNING"
                    )
        except json.JSONDecodeError:
            print_status("Credentials file is not valid JSON", "ERROR")
            all_ok = False
    else:
        print_status(f"Credentials file NOT found: {creds_file}", "ERROR")
        all_ok = False

    return all_ok


def check_environment_variables():
    """Check environment variables for multi-account setup"""
    print("\n" + "=" * 80)
    print("ENVIRONMENT VARIABLES CHECK")
    print("=" * 80)

    from dotenv import load_dotenv

    load_dotenv()

    checks = []
    accounts_found = 0

    # Check for multi-account configuration
    for i in range(1, 10):  # Support up to 9 accounts
        app_id = os.getenv(f"GEELARK{i}_APP_ID")
        api_key = os.getenv(f"GEELARK{i}_API_KEY")
        auth_token = os.getenv(f"GEELARK{i}_AUTH_TOKEN")
        spreadsheet_id = os.getenv(f"GEELARK{i}_SPREADSHEET_ID")
        tags_str = os.getenv(f"GEELARK{i}_TAGS")

        if app_id and api_key and auth_token and spreadsheet_id and tags_str:
            accounts_found += 1
            print_status(f"Account {i}: Configured", "OK")
            print_status(f"  App ID: {app_id[:20]}...", "INFO")
            print_status(f"  Spreadsheet: {spreadsheet_id[:20]}...", "INFO")
            print_status(f"  Tags: {tags_str}", "INFO")
            checks.append(True)
        elif any([app_id, api_key, auth_token, spreadsheet_id, tags_str]):
            # Partially configured
            print_status(
                f"Account {i}: Partially configured (missing some variables)", "WARNING"
            )
            checks.append(False)

    if accounts_found == 0:
        print_status("No GeeLark accounts configured", "ERROR")
        print_status(
            "Please configure at least one account with GEELARK1_* variables", "INFO"
        )
        checks.append(False)
    else:
        print_status(f"Total accounts configured: {accounts_found}", "OK")

    # Optional global settings
    api_url = os.getenv("GEELARK_API_URL", "https://api.geelark.com/v1")
    print_status(f"GEELARK_API_URL: {api_url}", "INFO")

    # Note: New architecture uses random scheduling within tag time windows
    # Phones are NOT scheduled sequentially - each phone gets a random time in its tag's window
    # Example: States tag (18-21) means phones run randomly between 18:00-21:00
    print_status(
        "Scheduling: Random within tag time windows (no sequential staggering)", "INFO"
    )

    return all(checks)


def check_database():
    """Check database setup"""
    print("\n" + "=" * 80)
    print("DATABASE CHECK")
    print("=" * 80)

    db_path = os.getenv("DATABASE_PATH", "scheduler.db")

    if os.path.exists(db_path):
        print_status(f"Database exists: {db_path}", "OK")

        # Check tables
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]

            required_tables = ["execution_logs", "phone_tags"]
            for table in required_tables:
                if table in tables:
                    cursor.execute(f"SELECT COUNT(*) FROM {table}")
                    count = cursor.fetchone()[0]
                    print_status(f"Table '{table}': {count} records", "OK")
                else:
                    print_status(f"Table '{table}' missing", "WARNING")

            conn.close()
            return True

        except Exception as e:
            print_status(f"Database error: {e}", "ERROR")
            return False
    else:
        print_status(f"Database will be created on first run: {db_path}", "INFO")
        return True


def check_google_sheets_access():
    """Check Google Sheets API access for all configured accounts"""
    print("\n" + "=" * 80)
    print("GOOGLE SHEETS API CHECK")
    print("=" * 80)

    try:
        from sheet_manager import GoogleSheetManager
        from dotenv import load_dotenv
        import config

        load_dotenv()

        creds_file = os.getenv(
            "CREDENTIALS_FILE", "pitch-invest-483611-69c366c1e0c9.json"
        )

        if not os.path.exists(creds_file):
            print_status(f"Credentials file not found: {creds_file}", "ERROR")
            return False

        if not config.GEELARK_ACCOUNTS:
            print_status(
                "No accounts configured - cannot test Google Sheets", "WARNING"
            )
            return False

        all_ok = True
        for idx, account in enumerate(config.GEELARK_ACCOUNTS):
            account_id = idx + 1
            spreadsheet_id = account.get("spreadsheet_id")
            sheet_name = account.get("sheet_name", "Usernames")

            print_status(
                f"Testing Account {account_id}: {spreadsheet_id[:20]}...", "INFO"
            )

            try:
                manager = GoogleSheetManager(spreadsheet_id, creds_file)
                data = manager.read_usernames(sheet_name, status_filter="")

                if data is not None:
                    print_status("  ✅ Connected successfully", "OK")
                    print_status(f"  📊 Found {len(data)} total rows", "INFO")

                    if data:
                        new_count = len(
                            [r for r in data if r.get("status", "").upper() == "NEW"]
                        )
                        used_count = len(
                            [r for r in data if r.get("status", "").upper() == "USED"]
                        )
                        print_status(
                            f"  📈 NEW: {new_count}, USED: {used_count}", "INFO"
                        )
                else:
                    print_status("  ⚠️  Connected but no data found", "WARNING")

            except Exception as e:
                print_status(f"  ❌ Failed: {e}", "ERROR")
                all_ok = False

        return all_ok

    except Exception as e:
        print_status(f"Google Sheets access check failed: {e}", "ERROR")
        print_status("This is non-critical - system can still run", "INFO")
        print_status("Username pool will be loaded on first API call", "INFO")
        return False


def check_file_structure():
    """Check if all required files exist"""
    print("\n" + "=" * 80)
    print("FILE STRUCTURE CHECK")
    print("=" * 80)

    required_files = [
        "main.py",
        "scheduler.py",
        "username_pool_service.py",
        "sheet_manager.py",
        "google_sheet.py",
        "config.py",
        "requirements.txt",
    ]

    all_ok = True
    for file in required_files:
        if os.path.exists(file):
            print_status(f"{file}", "OK")
        else:
            print_status(f"{file} MISSING", "ERROR")
            all_ok = False

    return all_ok


def main():
    """Run all validation checks"""
    print("\n")
    print("╔" + "=" * 78 + "╗")
    print("║" + " " * 20 + "GEELARK AUTOMATION SYSTEM" + " " * 33 + "║")
    print("║" + " " * 25 + "Startup Validation" + " " * 35 + "║")
    print("╚" + "=" * 78 + "╝")

    results = {
        "Python Version": check_python_version(),
        "Dependencies": check_dependencies(),
        "File Structure": check_file_structure(),
        "Configuration": check_configuration(),
        "Environment Variables": check_environment_variables(),
        "Database": check_database(),
        "Google Sheets Access": check_google_sheets_access(),
    }

    # Summary
    print("\n" + "=" * 80)
    print("VALIDATION SUMMARY")
    print("=" * 80)

    for check, passed in results.items():
        status = (
            "OK"
            if passed
            else (
                "ERROR"
                if check in ["Python Version", "Dependencies", "File Structure"]
                else "WARNING"
            )
        )
        print_status(f"{check}: {'PASSED' if passed else 'FAILED'}", status)

    print("\n" + "=" * 80)

    critical_checks = ["Python Version", "Dependencies", "File Structure"]
    critical_passed = all(results[check] for check in critical_checks)

    if critical_passed:
        print_status("System is ready to start!", "OK")
        print("\nTo start the system, run:")
        print("  py main.py")
        print("\nOr for production:")
        print("  py -m uvicorn main:app --host 0.0.0.0 --port 8000")
        print("\nAPI Documentation: http://localhost:8000/docs")
        print("Health Check: http://localhost:8000/health")
        return 0
    else:
        print_status("System has critical errors - fix them before starting", "ERROR")
        return 1


if __name__ == "__main__":
    sys.exit(main())
