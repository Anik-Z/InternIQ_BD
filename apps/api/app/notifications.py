"""Phase 12 notifications: in-app records + multi-channel delivery (email / WhatsApp).

Every call to ``notify()`` writes one Notification row (the in-app inbox entry)
and queues per-channel ``NotificationDelivery`` rows according to the user's
``NotificationPreference`` settings:

- Email is attempted immediately (same synchronous behaviour as Phase 8) when
  email is enabled for the notification category.
- WhatsApp is queued when the user opted in with a number and their plan has
  remaining monthly ``whatsapp_notification`` quota (enforced via
  ``check_entitlement``). With no provider credentials messages are logged and
  recorded as ``logged`` rather than ``sent``.
- In-app records are always persisted even if external channels are disabled.
- Delivery failure never breaks the calling workflow; retries are available via
  ``POST /api/v1/notifications/{id}/retry`` and the admin delivery endpoints.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import email as email_service
from . import whatsapp as whatsapp_service
from .entitlements import check_entitlement
from .models import (
    Application, InterviewSchedule, Notification, NotificationDelivery,
    NotificationPreference, User,
)

PREFERENCE_CATEGORY_FIELD = {
    "application": "application_updates",
    "interview": "interview_reminders",
    "messages": "recruiter_messages",
}

MESSAGE_TYPES = {"recruiter_message", "student_message", "message_received"}


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def default_category(notification_type: str) -> str:
    if notification_type.startswith("application_"):
        return "application"
    if notification_type.startswith("interview_"):
        return "interview"
    if notification_type in MESSAGE_TYPES:
        return "messages"
    if notification_type.startswith("university_"):
        return "verification"
    if notification_type.startswith("assessment_"):
        return "assessment"
    if notification_type.startswith("campus_"):
        return "campus"
    return "general"


# --- Preferences -------------------------------------------------------------

def get_preferences(db: Session, user: User) -> NotificationPreference:
    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
    if pref is None:
        pref = NotificationPreference(user_id=user.id)
        db.add(pref)
        db.flush()
    return pref


def preference_dict(pref: NotificationPreference) -> dict:
    return {
        "user_id": pref.user_id,
        "email_enabled": bool(pref.email_enabled),
        "whatsapp_enabled": bool(pref.whatsapp_enabled),
        "whatsapp_number": pref.whatsapp_number or "",
        "whatsapp_opted_in_at": _iso(pref.whatsapp_opted_in_at),
        "application_updates": bool(pref.application_updates),
        "interview_reminders": bool(pref.interview_reminders),
        "recruiter_messages": bool(pref.recruiter_messages),
        "updated_at": _iso(pref.updated_at),
    }


def _category_enabled(pref: NotificationPreference, category: str) -> bool:
    field = PREFERENCE_CATEGORY_FIELD.get(category)
    if not field:
        return True
    return bool(getattr(pref, field, True))


def _whatsapp_ready(pref: NotificationPreference, category: str) -> bool:
    return bool(pref.whatsapp_enabled and (pref.whatsapp_number or "").strip()
                and _category_enabled(pref, category))


# --- Delivery records ---------------------------------------------------------

def delivery_dict(delivery: NotificationDelivery) -> dict:
    return {
        "id": delivery.id,
        "notification_id": delivery.notification_id,
        "channel": delivery.channel,
        "status": delivery.status,
        "attempts": delivery.attempts or 0,
        "provider_message_id": delivery.provider_message_id or "",
        "last_error": delivery.last_error or "",
        "sent_at": _iso(delivery.sent_at),
        "created_at": _iso(delivery.created_at),
        "updated_at": _iso(delivery.updated_at),
    }


def deliveries_for(db: Session, notification_ids: list[str]) -> dict[str, list[NotificationDelivery]]:
    if not notification_ids:
        return {}
    rows = db.scalars(select(NotificationDelivery).where(
        NotificationDelivery.notification_id.in_(notification_ids)).order_by(
        NotificationDelivery.created_at.asc())).all()
    grouped: dict[str, list[NotificationDelivery]] = {}
    for row in rows:
        grouped.setdefault(row.notification_id, []).append(row)
    return grouped


def _sync_summary(row: Notification, deliveries) -> None:
    deliveries = list(deliveries)
    row.attempts = sum(int(d.attempts or 0) for d in deliveries)
    if not deliveries:
        row.status = "in_app"
        row.last_error = ""
        row.sent_at = None
        return
    email_delivery = next((d for d in deliveries if d.channel == "email"), None)
    primary = email_delivery or deliveries[0]
    row.status = primary.status
    row.last_error = next((d.last_error for d in deliveries if d.last_error), "")
    sent_times = [_aware(d.sent_at) for d in deliveries if d.sent_at]
    row.sent_at = min(sent_times) if sent_times else None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def attempt_delivery(db: Session, row: Notification, user: User,
                     delivery: NotificationDelivery,
                     pref: NotificationPreference | None = None) -> NotificationDelivery:
    """Attempt one channel delivery and update the delivery row (never raises)."""
    delivery.attempts = int(delivery.attempts or 0) + 1
    delivery.updated_at = datetime.now(timezone.utc)
    if delivery.channel == "email":
        error = ""
        try:
            ok = email_service.send_email(user.email, row.subject, row.body)
        except Exception as exc:  # never break the calling workflow
            ok, error = False, str(exc)[:500]
        if ok:
            delivery.status = "sent" if email_service.delivery_mode() == "smtp" else "logged"
            delivery.sent_at = datetime.now(timezone.utc)
            delivery.last_error = ""
        else:
            delivery.status = "failed"
            delivery.last_error = error or "SMTP delivery failed; retry available"
    elif delivery.channel == "whatsapp":
        pref = pref or get_preferences(db, user)
        number = (pref.whatsapp_number or "").strip()
        if not number:
            delivery.status = "failed"
            delivery.last_error = "Recipient WhatsApp number is missing"
        else:
            try:
                ok, provider_id, error = whatsapp_service.send_whatsapp(number, row.body)
            except Exception as exc:
                ok, provider_id, error = False, "", str(exc)[:500]
            if ok:
                delivery.status = "sent" if whatsapp_service.delivery_mode() == "cloud_api" else "logged"
                delivery.sent_at = datetime.now(timezone.utc)
                delivery.provider_message_id = (provider_id or "")[:200]
                delivery.last_error = ""
            else:
                delivery.status = "failed"
                delivery.last_error = (error or "WhatsApp delivery failed; retry available")[:500]
    else:
        delivery.status = "failed"
        delivery.last_error = f"Unsupported delivery channel: {delivery.channel}"
    return delivery


# --- Public notify / retry ----------------------------------------------------

def notify(db: Session, user: User | None, *, type: str, subject: str, body: str,
           application_id: str | None = None, interview_schedule_id: str | None = None,
           category: str | None = None, action_url: str = "",
           dedupe_key: str | None = None) -> Notification | None:
    """Create an in-app notification and attempt enabled external channels.

    Passing ``dedupe_key`` makes the call idempotent: if a notification with the
    same key exists it is returned unchanged and nothing new is delivered.
    """
    if user is None:
        return None
    if dedupe_key:
        existing = db.scalar(select(Notification).where(Notification.dedupe_key == dedupe_key))
        if existing:
            return existing
    pref = get_preferences(db, user)
    resolved_category = category or default_category(type)
    row = Notification(
        user_id=user.id, application_id=application_id,
        interview_schedule_id=interview_schedule_id,
        type=type, subject=subject[:220], body=body, channel="in_app", status="in_app",
        attempts=0, last_error="", action_url=(action_url or "")[:500],
        category=resolved_category, dedupe_key=dedupe_key,
    )
    db.add(row)
    db.flush()
    deliveries: list[NotificationDelivery] = []

    if pref.email_enabled and _category_enabled(pref, resolved_category):
        delivery = NotificationDelivery(notification_id=row.id, channel="email", status="queued")
        db.add(delivery)
        db.flush()
        attempt_delivery(db, row, user, delivery, pref=pref)
        deliveries.append(delivery)

    if _whatsapp_ready(pref, resolved_category):
        quota_ok = True
        try:
            check_entitlement(user, "whatsapp_notification", db)
        except HTTPException:
            quota_ok = False
        if quota_ok:
            delivery = NotificationDelivery(notification_id=row.id, channel="whatsapp", status="queued")
            db.add(delivery)
            db.flush()
            attempt_delivery(db, row, user, delivery, pref=pref)
            deliveries.append(delivery)
        else:
            delivery = NotificationDelivery(
                notification_id=row.id, channel="whatsapp", status="skipped",
                last_error="Monthly WhatsApp notification limit reached; in-app notification was kept.",
            )
            db.add(delivery)
            db.flush()
            deliveries.append(delivery)

    _sync_summary(row, deliveries)
    return row


def retry_notification(db: Session, row: Notification) -> Notification:
    """Retry failed (or previously quota-skipped) deliveries for one notification."""
    user = db.get(User, row.user_id)
    if not user:
        row.status, row.last_error = "failed", "Recipient account no longer exists"
        return row
    deliveries = list(db.scalars(select(NotificationDelivery).where(
        NotificationDelivery.notification_id == row.id)).all())
    pref = get_preferences(db, user)
    if not deliveries:
        # Legacy Phase 8 row without per-channel delivery history: attempt email.
        delivery = NotificationDelivery(notification_id=row.id, channel="email", status="queued")
        db.add(delivery)
        db.flush()
        attempt_delivery(db, row, user, delivery, pref=pref)
        deliveries = [delivery]
    else:
        for delivery in deliveries:
            if delivery.status == "failed":
                attempt_delivery(db, row, user, delivery, pref=pref)
            elif delivery.status == "skipped" and delivery.channel == "whatsapp":
                if _whatsapp_ready(pref, row.category or "general"):
                    try:
                        check_entitlement(user, "whatsapp_notification", db)
                    except HTTPException:
                        continue
                    delivery.status = "queued"
                    attempt_delivery(db, row, user, delivery, pref=pref)
    _sync_summary(row, deliveries)
    return row


def retry_delivery(db: Session, delivery: NotificationDelivery) -> NotificationDelivery:
    """Admin retry for a single channel delivery row."""
    row = db.get(Notification, delivery.notification_id)
    if not row:
        delivery.status = "failed"
        delivery.last_error = "Notification no longer exists"
        return delivery
    user = db.get(User, row.user_id)
    if not user:
        delivery.status = "failed"
        delivery.last_error = "Recipient account no longer exists"
        return delivery
    pref = get_preferences(db, user)
    if delivery.status == "skipped" and delivery.channel == "whatsapp":
        if not _whatsapp_ready(pref, row.category or "general"):
            return delivery
        try:
            check_entitlement(user, "whatsapp_notification", db)
        except HTTPException:
            return delivery
        delivery.status = "queued"
    attempt_delivery(db, row, user, delivery, pref=pref)
    deliveries = list(db.scalars(select(NotificationDelivery).where(
        NotificationDelivery.notification_id == row.id)).all())
    _sync_summary(row, deliveries)
    return delivery


# --- Templates ---------------------------------------------------------------

STATUS_LABELS = {
    "saved": "Saved", "applied": "Application submitted", "assessment": "Assessment",
    "interview": "Interview", "offered": "Offer", "rejected": "Update",
    "shortlisted": "Shortlisted", "withdrawn": "Withdrawn",
    "preparing": "Preparing",
}


def application_status_changed(db: Session, application: Application, student: User,
                               job_title: str, company_name: str) -> Notification | None:
    label = STATUS_LABELS.get(application.status, application.status)
    return notify(
        db, student, type="application_status_changed",
        subject=f"{label}: {job_title} at {company_name}",
        body=(
            f"Hello {student.full_name},\n\n"
            f"The status of your application for {job_title} at {company_name} "
            f"has changed to: {label}.\n\n"
            f"Sign in to InternIQ BD to see the details.\n"
        ),
        application_id=application.id, category="application",
        action_url=f"/applications/{application.id}",
    )


def application_shortlisted(db: Session, application: Application, student: User,
                            job_title: str, company_name: str) -> Notification | None:
    return notify(
        db, student, type="application_shortlisted",
        subject=f"You were shortlisted: {job_title} at {company_name}",
        body=(
            f"Hello {student.full_name},\n\n"
            f"You have been shortlisted for {job_title} at {company_name}."
            f"{f' Your match score was {application.match_score}%.' if application.match_score is not None else ''}\n\n"
            f"Sign in to InternIQ BD for next steps.\n"
        ),
        application_id=application.id, category="application",
        action_url=f"/applications/{application.id}",
    )


def application_received(db: Session, application: Application, recruiter: User | None,
                         student: User, job_title: str, company_name: str) -> Notification | None:
    if recruiter is None:
        return None
    return notify(
        db, recruiter, type="application_received",
        subject=f"New application: {job_title} ({student.full_name})",
        body=(
            f"Hello,\n\n{student.full_name} ({student.email}) applied for {job_title} "
            f"at {company_name}."
            f"{f' InternIQ BD match score: {application.match_score}%.' if application.match_score is not None else ''}\n"
        ),
        application_id=application.id, category="application",
        action_url="/company",
    )


def interview_event(db: Session, schedule: InterviewSchedule, student: User,
                    job_title: str, company_name: str, event: str) -> Notification | None:
    when = schedule.scheduled_at.isoformat() if schedule.scheduled_at else "TBD"
    heads = {
        "scheduled": ("Interview scheduled", "scheduled"),
        "rescheduled": ("Interview rescheduled", "rescheduled"),
        "cancelled": ("Interview cancelled", "cancelled"),
        "confirmed": ("Interview confirmed", "confirmed"),
        "declined": ("Interview declined", "declined"),
        "completed": ("Interview completed", "completed"),
    }
    head, kind = heads.get(event, ("Interview update", event))
    return notify(
        db, student, type=f"interview_{kind}",
        subject=f"{head}: {job_title} at {company_name}",
        body=(
            f"Hello {student.full_name},\n\n"
            f"{head} for {job_title} at {company_name} on {when} "
            f"({schedule.mode}, {schedule.duration_minutes} minutes)"
            f"{f' - {schedule.location}' if schedule.location else ''}.\n\n"
            f"Sign in to InternIQ BD to confirm or view details.\n"
        ),
        application_id=schedule.application_id, interview_schedule_id=schedule.id,
        category="interview", action_url="/interviews",
    )


def message_received(db: Session, recipient: User, *, sender_name: str, job_title: str,
                      thread_id: str, application_id: str,
                      recipient_is_student: bool) -> Notification | None:
    """Notify the other party about a new message without copying message text."""
    if recipient_is_student:
        return notify(
            db, recipient, type="recruiter_message",
            subject=f"New message about {job_title}",
            body=(
                f"Hello {recipient.full_name},\n\n"
                f"{sender_name} sent you a message about {job_title}. "
                "For your privacy the message content is not included in email or WhatsApp alerts.\n\n"
                "Open Messages in InternIQ BD to read and reply.\n"
            ),
            application_id=application_id, category="messages",
            action_url=f"/messages?thread={thread_id}",
        )
    return notify(
        db, recipient, type="student_message",
        subject=f"New reply from {sender_name}",
        body=(
            f"Hello,\n\n{sender_name} replied to your message about {job_title}. "
            "Open the recruiter portal Messages panel to read and reply.\n"
        ),
        application_id=application_id, category="messages", action_url="/company",
    )
