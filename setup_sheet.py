"""
Setup Google Sheet - Initialize username pool sheet structure
"""
from sheet_manager import GoogleSheetManager
import config
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def setup_username_sheet():
    """
    Setup the username pool Google Sheet with proper headers
    
    Expected structure:
    | username | status | reserved_at | used_at | phoneTag |
    """
    
    logger.info("Setting up username pool sheet...")
    logger.info(f"Spreadsheet ID: {config.SPREADSHEET_ID}")
    logger.info(f"Sheet Name: {config.SHEET_NAME}")
    
    try:
        manager = GoogleSheetManager(
            spreadsheet_id=config.SPREADSHEET_ID,
            credentials_path=config.CREDENTIALS_FILE
        )
        
        # Check if sheet exists and has proper headers
        try:
            data = manager.read_sheet_with_service_account(
                config.CREDENTIALS_FILE,
                config.SHEET_NAME
            )
            
            if data:
                logger.info(f"✅ Sheet '{config.SHEET_NAME}' found with {len(data)} rows")
                
                # Check headers
                if data[0]:
                    headers = list(data[0].keys())
                    logger.info(f"Headers: {headers}")
                    
                    required_headers = ['username', 'status']
                    missing = [h for h in required_headers if h not in headers]
                    
                    if missing:
                        logger.warning(f"⚠️  Missing headers: {missing}")
                        logger.info("Please add these columns to your sheet:")
                        for header in ['username', 'status', 'reserved_at', 'used_at', 'phoneTag']:
                            logger.info(f"  - {header}")
                    else:
                        logger.info("✅ All required headers present")
                        
                        # Show status distribution
                        new_count = len([r for r in data if r.get('status', '').upper() == 'NEW'])
                        used_count = len([r for r in data if r.get('status', '').upper() == 'USED'])
                        
                        logger.info(f"📊 Status distribution:")
                        logger.info(f"   NEW: {new_count}")
                        logger.info(f"   USED: {used_count}")
                        logger.info(f"   Other: {len(data) - new_count - used_count}")
            else:
                logger.warning("⚠️  Sheet is empty")
                logger.info("\nPlease add the following headers to your sheet:")
                logger.info("  username | status | reserved_at | used_at | phoneTag")
                logger.info("\nExample data:")
                logger.info("  user123  | NEW    |             |         |")
                logger.info("  user456  | NEW    |             |         |")
                
        except Exception as e:
            logger.error(f"❌ Error reading sheet: {e}")
            logger.info("\nMake sure:")
            logger.info(f"1. Sheet '{config.SHEET_NAME}' exists in your spreadsheet")
            logger.info(f"2. Service account {config.CREDENTIALS_FILE} has access")
            logger.info("3. Sheet is shared with the service account email")
            
    except Exception as e:
        logger.error(f"❌ Failed to setup sheet: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    print("=" * 80)
    print("🔧 Google Sheet Setup Tool")
    print("=" * 80)
    print()
    
    setup_username_sheet()
    
    print()
    print("=" * 80)
    print("✅ Setup complete!")
    print("=" * 80)
