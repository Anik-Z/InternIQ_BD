"""Single-instance polling worker for Phase 12 communication automations.

Runs the idempotent interview-reminder and application-deadline sweeps on a
fixed interval. Each sweep uses dedupe keys, so running this worker alongside
manual admin sweeps never sends duplicate reminders. Run one replica unless a
distributed lease is introduced.
"""
from __future__ import annotations

import logging
import os
import signal
import time

from .automations import automation_run_dict, run_automations
from .database import SessionLocal

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("interniq.notification_worker")
STOP = False


def stop(*_):
    global STOP
    STOP = True


def run_once() -> dict:
    db = SessionLocal()
    try:
        run = run_automations(db, "all", run_type="scheduled_sweep")
        db.commit()
        db.refresh(run)
        data = automation_run_dict(run)
        log.info("automation sweep run_id=%s scanned=%s sent=%s skipped=%s",
                 data["id"], data["scanned"], data["sent"], data["skipped"])
        return data
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    interval = max(30, int(os.getenv("NOTIFICATION_WORKER_POLL_SECONDS", "300")))
    log.info("Notification automation worker started; poll interval=%ss", interval)
    while not STOP:
        try:
            run_once()
        except Exception:
            log.exception("Notification automation worker cycle failed")
        for _ in range(interval):
            if STOP:
                break
            time.sleep(1)
    log.info("Notification automation worker stopped")
