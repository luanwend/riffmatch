import os
import time

from app import create_app
from events import dispatch_outbox
from extensions import db


def run():
    app = create_app()
    interval = max(float(os.getenv("OUTBOX_POLL_SECONDS", "1")), 0.1)
    batch_size = max(int(os.getenv("OUTBOX_BATCH_SIZE", "100")), 1)
    with app.app_context():
        app.logger.info("outbox_worker_started")
        while True:
            try:
                dispatched = dispatch_outbox(limit=batch_size)
                if dispatched:
                    app.logger.info("outbox_batch_dispatched", extra={"status": dispatched})
            except Exception:
                db.session.rollback()
                app.logger.exception("outbox_batch_failed")
            time.sleep(interval)


if __name__ == "__main__":
    run()
