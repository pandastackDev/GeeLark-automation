"""
Quick Start Script for Geelark Automation System
Verifies installation and guides through setup
"""
import os
import sys

def print_section(title):
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80)

def check_file(filepath, description):
    """Check if a file exists"""
    exists = os.path.exists(filepath)
    status = "✅" if exists else "❌"
    print(f"{status} {description}: {filepath}")
    return exists

def check_env_var(var_name, required=True):
    """Check if environment variable is set"""
    from dotenv import load_dotenv
    load_dotenv()
    value = os.getenv(var_name)
    has_value = bool(value and value.strip())
    
    if required:
        status = "✅" if has_value else "⚠️ "
        print(f"{status} {var_name}: {'Set' if has_value else 'Not set (required)'}")
    else:
        status = "✅" if has_value else "ℹ️ "
        print(f"{status} {var_name}: {'Set' if has_value else 'Using default'}")
    
    return has_value

def main():
    print_section("🚀 Geelark Automation System - Quick Start")
    
    # Check Python version
    print("\n📌 Python Version:")
    print(f"   {sys.version}")
    
    # Check required files
    print_section("📁 Required Files")
    
    files_ok = True
    files_ok &= check_file("main.py", "Main application")
    files_ok &= check_file("scheduler.py", "Scheduler service")
    files_ok &= check_file("username_pool_service.py", "Username API")
    files_ok &= check_file("sheet_manager.py", "Google Sheets manager")
    files_ok &= check_file("config.py", "Configuration")
    files_ok &= check_file(".env", "Environment variables")
    
    creds_exist = check_file("pitch-invest-483611-69c366c1e0c9.json", "Service account credentials")
    
    # Check dependencies
    print_section("📦 Python Dependencies")
    
    required_packages = [
        "fastapi",
        "uvicorn",
        "python-dotenv",
        "requests",
        "google-api-python-client"
    ]
    
    all_installed = True
    for package in required_packages:
        try:
            __import__(package.replace("-", "_"))
            print(f"✅ {package}")
        except ImportError:
            print(f"❌ {package} (not installed)")
            all_installed = False
    
    if not all_installed:
        print("\n💡 Install missing packages:")
        print("   pip install -r requirements.txt")
    
    # Check environment variables
    print_section("⚙️  Environment Configuration")
    
    check_env_var("SPREADSHEET_ID", required=True)
    check_env_var("SHEET_NAME", required=False)
    check_env_var("CREDENTIALS_FILE", required=True)
    check_env_var("GEELARK_AUTH_TOKEN", required=True)
    check_env_var("GEELARK_API_URL", required=True)
    check_env_var("STAGGER_MINUTES", required=False)
    
    # Database check
    print_section("🗄️  Database")
    
    db_exists = os.path.exists("scheduler.db")
    if db_exists:
        print(f"✅ Database exists: scheduler.db")
        import sqlite3
        conn = sqlite3.connect("scheduler.db")
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM execution_logs")
        log_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM phone_tags WHERE is_active = 1")
        phone_count = cursor.fetchone()[0]
        conn.close()
        print(f"   Execution logs: {log_count}")
        print(f"   Active phones: {phone_count}")
    else:
        print("ℹ️  Database will be created on first run")
    
    # Summary and next steps
    print_section("📊 Setup Status Summary")
    
    ready_to_run = files_ok and all_installed
    
    if ready_to_run and creds_exist:
        print("\n✅ System is ready to run!")
        print("\n🚀 Start the server:")
        print("   py main.py")
        print("\n📖 Then visit:")
        print("   http://localhost:8000          - API root")
        print("   http://localhost:8000/docs     - Interactive API docs")
    else:
        print("\n⚠️  Setup incomplete. Please complete the following:\n")
        
        if not creds_exist:
            print("❌ Missing Google service account credentials")
            print("   1. Add file: pitch-invest-483611-69c366c1e0c9.json")
            print("   2. Or update CREDENTIALS_FILE in .env\n")
        
        if not all_installed:
            print("❌ Missing Python packages")
            print("   Run: pip install -r requirements.txt\n")
    
    print_section("📚 Documentation")
    print("\n📖 Available guides:")
    print("   README.md           - Complete documentation")
    print("   DEPLOYMENT_GUIDE.md - Deployment instructions")
    print("   test_system.py      - Run tests: py test_system.py")
    
    print_section("🧪 Quick Tests")
    print("\n📝 Run these commands to test:")
    print("   py test_system.py              - Full test suite")
    print("   py setup_sheet.py              - Verify Google Sheet setup")
    print("   py main.py                     - Start the server")
    
    print("\n" + "=" * 80 + "\n")

if __name__ == "__main__":
    main()
