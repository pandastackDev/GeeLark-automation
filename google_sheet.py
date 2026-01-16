import requests
import json
from typing import List, Dict, Optional

class GoogleSheetReader:
    """
    Google Sheets Reader - Access Google Sheets data
    
    Two methods:
    1. Public sheet access (no auth required if sheet is shared publicly)
    2. Service Account access (requires credentials.json)
    """
    
    def __init__(self, spreadsheet_id: str):
        """
        Initialize Google Sheet Reader
        
        Args:
            spreadsheet_id: The ID from the Google Sheet URL
                           URL: https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit
        """
        self.spreadsheet_id = spreadsheet_id
        self.base_url = "https://sheets.googleapis.com/v4/spreadsheets"
    
    def read_sheet_public(self, sheet_name: str = "Sheet1", api_key: Optional[str] = None) -> List[Dict]:
        """
        Read data from a publicly shared Google Sheet
        
        Args:
            sheet_name: Name of the sheet/tab to read
            api_key: Google API key (optional, but recommended for higher quota)
            
        Returns:
            List of dictionaries, each representing a row
        """
        # Use export URL for public sheets (CSV format)
        export_url = f"https://docs.google.com/spreadsheets/d/{self.spreadsheet_id}/gviz/tq?tqx=out:json&sheet={sheet_name}"
        
        try:
            response = requests.get(export_url, timeout=30)
            response.raise_for_status()
            
            # Google returns JSONP, we need to extract the JSON
            text = response.text
            # Remove the callback wrapper: google.visualization.Query.setResponse({...})
            start = text.find('(') + 1
            end = text.rfind(')')
            json_str = text[start:end]
            
            data = json.loads(json_str)
            return self._parse_google_response(data)
            
        except Exception as e:
            raise Exception(f"Failed to read public sheet: {str(e)}")
    
    def _parse_google_response(self, data: Dict) -> List[Dict]:
        """
        Parse Google Sheets JSON response into list of dictionaries
        """
        table = data.get("table", {})
        cols = table.get("cols", [])
        rows = table.get("rows", [])
        
        if not cols or not rows:
            return []
        
        # Extract header names
        headers = []
        for col in cols:
            label = col.get("label", "")
            if not label:
                label = col.get("id", f"Column_{len(headers)}")
            headers.append(label)
        
        # If first row has no labels, use first data row as headers
        if all(h == "" or h.startswith("Column_") for h in headers):
            if rows:
                first_row = rows[0].get("c", [])
                headers = []
                for cell in first_row:
                    if cell and cell.get("v"):
                        headers.append(str(cell.get("v")))
                    else:
                        headers.append(f"Column_{len(headers)}")
                rows = rows[1:]  # Remove header row from data
        
        # Convert rows to dictionaries
        result = []
        for row in rows:
            cells = row.get("c", [])
            row_dict = {}
            for i, header in enumerate(headers):
                if i < len(cells) and cells[i]:
                    value = cells[i].get("v")
                    # Handle formatted value if available
                    if cells[i].get("f"):
                        value = cells[i].get("f")
                    row_dict[header] = value
                else:
                    row_dict[header] = None
            result.append(row_dict)
        
        return result
    
    def read_sheet_with_service_account(self, credentials_path: str, sheet_name: str = "Sheet1") -> List[Dict]:
        """
        Read data using Service Account authentication
        
        Args:
            credentials_path: Path to service account credentials JSON file
            sheet_name: Name of the sheet/tab to read
            
        Returns:
            List of dictionaries, each representing a row
        """
        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
        except ImportError:
            raise ImportError(
                "Please install google-api-python-client:\n"
                "pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib"
            )
        
        # Load credentials
        credentials = service_account.Credentials.from_service_account_file(
            credentials_path,
            scopes=['https://www.googleapis.com/auth/spreadsheets.readonly']
        )
        
        # Build the service
        service = build('sheets', 'v4', credentials=credentials)
        
        # Get all data from the sheet
        result = service.spreadsheets().values().get(
            spreadsheetId=self.spreadsheet_id,
            range=sheet_name
        ).execute()
        
        values = result.get('values', [])
        
        if not values:
            return []
        
        # First row is headers
        headers = values[0]
        
        # Convert to list of dictionaries
        rows = []
        for row_data in values[1:]:
            row_dict = {}
            for i, header in enumerate(headers):
                row_dict[header] = row_data[i] if i < len(row_data) else None
            rows.append(row_dict)
        
        return rows


# ===========================================
# MAIN EXECUTION
# ============================================

if __name__ == "__main__":
    # Your Google Sheet URL:
    # https://docs.google.com/spreadsheets/d/1bupYanD_SaDIeUWD2VnL5zeingJfhyrly_n38sPLL1k/edit?gid=0#gid=0
    
    # Extract spreadsheet ID from URL
    SPREADSHEET_ID = "18UPLs86T5O5UBB2yCKGgZSnzepWbCxA1kklT4_q7QkI"
    
    # Sheet name (the tab at the bottom of the spreadsheet)
    SHEET_NAME = "Sheet1"  # Change this to match your sheet tab name
    
    print("🔐 Initializing Google Sheets Reader...")
    print(f"📊 Spreadsheet ID: {SPREADSHEET_ID}")
    print(f"📋 Sheet Name: {SHEET_NAME}")
    print()
    
    # Service account credentials file
    CREDENTIALS_FILE = "pitch-invest-483611-69c366c1e0c9.json"
    SERVICE_ACCOUNT_EMAIL = "google-sheets-reader@pitch-invest-483611.iam.gserviceaccount.com"
    
    try:
        # Initialize reader
        reader = GoogleSheetReader(SPREADSHEET_ID)
        
        print("📊 Reading data from Google Sheet...")
        print(f"   (Using Service Account: {SERVICE_ACCOUNT_EMAIL})")
        print()
        
        # Read using service account authentication
        data = reader.read_sheet_with_service_account(CREDENTIALS_FILE, SHEET_NAME)
        
        print(f"✅ Successfully read {len(data)} rows from '{SHEET_NAME}' sheet!\n")
        
        # Display column headers
        if data:
            print("📋 Columns found:")
            for col in data[0].keys():
                print(f"   - {col}")
            print()
        
        # Display first 5 rows
        print("📋 First 5 rows:")
        print("-" * 100)
        for i, row in enumerate(data[:5], 1):
            print(f"Row {i}:")
            for key, value in row.items():
                # Truncate long values for display
                display_value = str(value)[:60] + "..." if value and len(str(value)) > 60 else value
                print(f"  {key}: {display_value}")
            print()
        
        # Print total count
        print(f"\n📊 Total rows: {len(data)}")
        
        # Save to JSON
        with open("google_sheet_data.json", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)
        print("💾 Data saved to 'google_sheet_data.json'")
        
    except FileNotFoundError:
        print(f"❌ Error: Credentials file '{CREDENTIALS_FILE}' not found!")
        print(f"   Make sure the file is in the same directory as this script.")
        print(f"   Service Account Email: {SERVICE_ACCOUNT_EMAIL}")
        print(f"   Make sure you've shared the Google Sheet with this email address.")
    except ImportError as e:
        print(f"❌ Error: Missing required packages!")
        print(f"   {e}")
        print()
        print("📦 Install required packages:")
        print("   pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib")
    except Exception as e:
        print(f"❌ Error: {e}")
        print()
        print("💡 Troubleshooting:")
        print(f"   1. Make sure '{CREDENTIALS_FILE}' exists in the current directory")
        print(f"   2. Share your Google Sheet with: {SERVICE_ACCOUNT_EMAIL}")
        print("   3. Verify Google Sheets API is enabled in Google Cloud Console")
        print("   4. Check that the service account has proper permissions")
        
        import traceback
        traceback.print_exc()
