"""Single-instance polling worker for registered RSS/Atom sources.

Run one worker replica only unless a distributed lease is introduced.
"""
import logging
import os
import signal
import time
from datetime import datetime, timezone

from sqlalchemy import select, or_

from .database import SessionLocal
from .models import InternshipSource, Internship, AdminAuditLog
from .feed_service import sync_source

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("interniq.feed_worker")
STOP = False


def stop(*_):
    global STOP
    STOP = True


def run_once():
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        sources = db.scalars(select(InternshipSource).where(
            InternshipSource.is_active.is_(True),
            or_(InternshipSource.next_sync_at.is_(None), InternshipSource.next_sync_at <= now)
        ).order_by(InternshipSource.created_at.asc()).limit(25)).all()
        results = []
        expired = db.scalars(select(Internship).where(
            Internship.status == "open", Internship.expires_at.is_not(None), Internship.expires_at <= now
        )).all()
        for listing in expired:
            listing.status = "closed"
            db.add(AdminAuditLog(actor_user_id=None, action="internship.system_auto_expired",
                entity_type="internship", entity_id=listing.id,
                details={"expires_at": listing.expires_at.isoformat() if listing.expires_at else None}))
        if expired:
            db.commit()
            log.info("automatically expired %s listings", len(expired))
        for source in sources:
            source_id = source.id
            try:
                result = sync_source(db, source)
                log.info("source=%s imported=%s duplicates=%s", source_id, result["imported"], result["duplicates"])
                results.append(result)
            except Exception as exc:
                log.warning("source=%s sync_failed=%s", source_id, type(exc).__name__)
        return results
    finally:
        db.close()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    interval = max(30, int(os.getenv("FEED_WORKER_POLL_SECONDS", "60")))
    log.info("Feed worker started; poll interval=%ss", interval)
    while not STOP:
        try:
            run_once()
        except Exception:
            log.exception("Feed worker cycle failed")
        for _ in range(interval):
            if STOP:
                break
            time.sleep(1)
    log.info("Feed worker stopped")
