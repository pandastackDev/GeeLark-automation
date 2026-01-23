"""
Status Poller - runs periodic sync of Scheduled Tasks
"""
import time
import logging
import signal
import sys

import config
from query_follow_tasks import sync_task_statuses

logger = logging.getLogger(__name__)

stop_requested = False


def _signal_handler(sig, frame):
    global stop_requested
    logger.info("Signal received, stopping poller...")
    stop_requested = True


def run_poll_loop():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logger.info("Starting status poller (interval=%ss)", config.POLL_INTERVAL_SECONDS)

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    while not stop_requested:
        try:
            sync_task_statuses(tasks=None, dry_run=False)
        except Exception as e:
            logger.error("Poll error: %s", e)

        # Sleep until next poll or until stopped
        for _ in range(int(config.POLL_INTERVAL_SECONDS)):
            if stop_requested:
                break
            time.sleep(1)

    logger.info("Status poller stopped")


if __name__ == "__main__":
    run_poll_loop()
