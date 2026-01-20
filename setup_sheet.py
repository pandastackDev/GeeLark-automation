"""
Setup Google Sheet - Initialize username pool sheet structure
"""

from sheet_manager import GoogleSheetManager
import config
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def setup_username_sheet(account_id: int = None):
    """
    Setup the username pool Google Sheet with proper headers for one or all accounts

    Expected structure:
    | username | status | reserved_at | used_at | phoneTag |

    Args:
        account_id: Optional account ID (1-based). If None, checks all accounts.
    """

    if not config.GEELARK_ACCOUNTS:
        logger.error("No GeeLark accounts configured")
        logger.info(
            "Please configure accounts in .env file with GEELARK1_*, GEELARK2_*, etc."
        )
        return

    accounts_to_check = []
    if account_id:
        if 1 <= account_id <= len(config.GEELARK_ACCOUNTS):
            accounts_to_check = [(account_id, config.GEELARK_ACCOUNTS[account_id - 1])]
        else:
            logger.error(
                f"Account {account_id} not found. Available accounts: 1-{len(config.GEELARK_ACCOUNTS)}"
            )
            return
    else:
        accounts_to_check = [
            (idx + 1, acc) for idx, acc in enumerate(config.GEELARK_ACCOUNTS)
        ]

    for acc_id, account in accounts_to_check:
        logger.info("=" * 80)
        logger.info(f"Setting up Account {acc_id}...")
        logger.info(f"Spreadsheet ID: {account.get('spreadsheet_id')}")
        logger.info(f"Sheet Name: {account.get('sheet_name', 'Usernames')}")
        logger.info("=" * 80)

        try:
            manager = GoogleSheetManager(
                spreadsheet_id=account["spreadsheet_id"],
                credentials_path=config.CREDENTIALS_FILE,
            )

            sheet_name = account.get("sheet_name", "Usernames")

            # Check if sheet exists and has proper headers
            try:
                data = manager.read_sheet_with_service_account(
                    config.CREDENTIALS_FILE, sheet_name
                )

                if data:
                    logger.info(f"✅ Sheet '{sheet_name}' found with {len(data)} rows")

                    # Check headers
                    if data[0]:
                        headers = list(data[0].keys())
                        logger.info(f"Headers: {headers}")

                        required_headers = ["username", "status"]
                        missing = [h for h in required_headers if h not in headers]

                        if missing:
                            logger.warning(f"⚠️  Missing headers: {missing}")
                            logger.info("Please add these columns to your sheet:")
                            for header in [
                                "username",
                                "status",
                                "reserved_at",
                                "used_at",
                                "phoneTag",
                            ]:
                                logger.info(f"  - {header}")
                        else:
                            logger.info("✅ All required headers present")

                            # Show status distribution
                            new_count = len(
                                [
                                    r
                                    for r in data
                                    if r.get("status", "").upper() == "NEW"
                                ]
                            )
                            used_count = len(
                                [
                                    r
                                    for r in data
                                    if r.get("status", "").upper() == "USED"
                                ]
                            )

                            logger.info("📊 Status distribution:")
                            logger.info(f"   NEW: {new_count}")
                            logger.info(f"   USED: {used_count}")
                            logger.info(
                                f"   Other: {len(data) - new_count - used_count}"
                            )
                else:
                    logger.warning("⚠️  Sheet is empty")
                    logger.info("\nPlease add the following headers to your sheet:")
                    logger.info(
                        "  username | status | reserved_at | used_at | phoneTag"
                    )
                    logger.info("\nExample data:")
                    logger.info("  user123  | NEW    |             |         |")
                    logger.info("  user456  | NEW    |             |         |")

            except Exception as e:
                logger.error(f"❌ Error reading sheet: {e}")
                logger.info("\nMake sure:")
                logger.info(f"1. Sheet '{sheet_name}' exists in your spreadsheet")
                logger.info(f"2. Service account {config.CREDENTIALS_FILE} has access")
                logger.info("3. Sheet is shared with the service account email")

        except Exception as e:
            logger.error(f"❌ Failed to setup sheet for account {acc_id}: {e}")
            import traceback

            traceback.print_exc()

        logger.info("")  # Blank line between accounts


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
