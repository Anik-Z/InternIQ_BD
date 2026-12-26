"""Phase 12 deterministic communication automations.

Two idempotent sweeps (no AI provider required):

- ``interview_reminders``: reminds students (in-app + enabled external channels)
  about scheduled/confirmed interviews starting within
  ``INTERVIEW_REMINDER_HOURS`` (default 24h).
- ``application_reminders``: nudges students with saved/preparing applications
  for open listings whose structured ``expires_at`` falls within
  ``APPLICATION_DEADLINE_REMINDER_DAYS`` (default 3 days).

Each reminder uses a stable ``dedupe_key`` so repeated sweeps never send the
same reminder twice. Every sweep writes an ``AutomationRun`` observability row.
``run_automations`` flushes but does not commit; the caller owns the transaction.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import notifications as notify_service
from .matching import ensure_utc
from .models import (
    Application, AutomationRun, Company, Internship, InterviewSchedule,
    Notification, User,
)


def _interval_hours() -> float:
    try:
        return max(1.0, float(os.getenv("INTERVIEW_REMINDER_HOURS", "24")))
    except ValueError:
        return 24.0


def _deadline_days() -> float:
    try:
        return max(0.5, float(os.getenv("APPLICATION_DEADLINE_REMINDER_DAYS", "3")))
    except ValueError:
        return 3.0


def _already_sent(db: Session, dedupe_key: str) -> bool:
    return db.scalar(select(Notification.id).where(Notification.dedupe_key == dedupe_key)) is not None


def automation_run_dict(run: AutomationRun) -> dict:
    created = run.created_at
    if created is not None and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return {
        "id": run.id,
        "run_type": run.run_type,
        "triggered_by_user_id": run.triggered_by_user_id,
        "scanned": run.scanned or 0,
        "sent": run.sent or 0,
        "skipped": run.skipped or 0,
        "details": run.details or {},
        "created_at": created.isoformat() if created else None,
    }


def run_interview_reminders(db: Session, now: datetime | None = None) -> dict:
    now = ensure_utc(now) or datetime.now(timezone.utc)
    hours = _interval_hours()
    window_end = now + timedelta(hours=hours)
    schedules = db.scalars(select(InterviewSchedule).where(
        InterviewSchedule.status.in_(["scheduled", "confirmed"]),
        InterviewSchedule.scheduled_at > now,
        InterviewSchedule.scheduled_at <= window_end,
    ).order_by(InterviewSchedule.scheduled_at.asc())).all()
    scanned = sent = skipped = 0
    for schedule in schedules:
        scanned += 1
        when = ensure_utc(schedule.scheduled_at)
        if when is None:
            skipped += 1
            continue
        dedupe_key = f"interview_reminder:{schedule.id}:{when.isoformat()}"
        if _already_sent(db, dedupe_key):
            skipped += 1
            continue
        student = db.get(User, schedule.candidate_user_id)
        if not student or not student.is_active:
            skipped += 1
            continue
        pref = notify_service.get_preferences(db, student)
        if not pref.interview_reminders:
            skipped += 1
            continue
        listing = db.get(Internship, schedule.internship_id)
        company = db.get(Company, schedule.company_id) if schedule.company_id else (
            listing.company if listing else None)
        job_title = listing.title if listing else "your interview"
        company_name = company.name if company else "the employer"
        row = notify_service.notify(
            db, student, type="interview_reminder",
            subject=f"Interview reminder: {job_title} at {company_name}",
            body=(
                f"Hello {student.full_name},\n\n"
                f"This is a reminder that your interview for {job_title} at {company_name} "
                f"starts at {when.isoformat()} ({schedule.mode}, {schedule.duration_minutes} minutes)"
                f"{f' - {schedule.location}' if schedule.location else ''}.\n\n"
                "Open InternIQ BD to review the interview details and confirm your attendance.\n"
            ),
            application_id=schedule.application_id,
            interview_schedule_id=schedule.id,
            category="interview", action_url="/interviews", dedupe_key=dedupe_key,
        )
        if row is None:
            skipped += 1
        else:
            sent += 1
    db.flush()
    return {"scanned": scanned, "sent": sent, "skipped": skipped}


def run_application_reminders(db: Session, now: datetime | None = None) -> dict:
    now = ensure_utc(now) or datetime.now(timezone.utc)
    days = _deadline_days()
    window_end = now + timedelta(days=days)
    rows = db.scalars(select(Application).join(
        Internship, Application.internship_id == Internship.id).where(
        Application.status.in_(["saved", "preparing"]),
        Internship.status.in_(["open", "sample"]),
        Internship.expires_at.is_not(None),
        Internship.expires_at > now,
        Internship.expires_at <= window_end,
    ).order_by(Internship.expires_at.asc())).all()
    scanned = sent = skipped = 0
    for application in rows:
        scanned += 1
        listing = db.get(Internship, application.internship_id)
        expires = ensure_utc(listing.expires_at) if listing else None
        if not listing or expires is None:
            skipped += 1
            continue
        dedupe_key = f"application_deadline_reminder:{application.id}:{expires.isoformat()}"
        if _already_sent(db, dedupe_key):
            skipped += 1
            continue
        student = db.get(User, application.user_id)
        if not student or not student.is_active:
            skipped += 1
            continue
        pref = notify_service.get_preferences(db, student)
        if not pref.application_updates:
            skipped += 1
            continue
        company_name = listing.company.name if listing.company else "the employer"
        status_label = "saved" if application.status == "saved" else "being prepared"
        row = notify_service.notify(
            db, student, type="application_deadline_reminder",
            subject=f"Closing soon: {listing.title} at {company_name}",
            body=(
                f"Hello {student.full_name},\n\n"
                f"The listing {listing.title} at {company_name} that you have {status_label} "
                f"closes on {expires.isoformat()}. Submit your application before it expires.\n\n"
                "Open InternIQ BD to finish your application.\n"
            ),
            application_id=application.id, category="application",
            action_url=f"/applications/{application.id}", dedupe_key=dedupe_key,
        )
        if row is None:
            skipped += 1
        else:
            sent += 1
    db.flush()
    return {"scanned": scanned, "sent": sent, "skipped": skipped}


SWEEPS = {
    "interview_reminders": run_interview_reminders,
    "application_reminders": run_application_reminders,
}


def run_automations(db: Session, sweep: str = "all", *,
                    triggered_by_user_id: str | None = None,
                    run_type: str | None = None,
                    now: datetime | None = None) -> AutomationRun:
    """Run one or all automation sweeps and record an AutomationRun row."""
    if sweep == "all":
        selected = list(SWEEPS)
    elif sweep in SWEEPS:
        selected = [sweep]
    else:
        raise ValueError(f"Unknown automation sweep: {sweep}")
    now = ensure_utc(now) or datetime.now(timezone.utc)
    results = {name: SWEEPS[name](db, now) for name in selected}
    details = {
        "ran_at": now.isoformat(),
        "reminder_window_hours": _interval_hours(),
        "deadline_window_days": _deadline_days(),
        "sweeps": results,
    }
    run = AutomationRun(
        run_type=run_type or sweep, triggered_by_user_id=triggered_by_user_id,
        scanned=sum(r["scanned"] for r in results.values()),
        sent=sum(r["sent"] for r in results.values()),
        skipped=sum(r["skipped"] for r in results.values()),
        details=details,
    )
    db.add(run)
    db.flush()
    return run
