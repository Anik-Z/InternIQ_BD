"""Subscription plans and monthly entitlement quotas.

Kept in a standalone module so both the API routes and background delivery /
automation services share the exact same quota enforcement (``check_entitlement``).
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import UsageRecord, User

# `recruiter_messages_per_month` limits recruiter-originated messages (each new
# thread message counts). Student replies are not metered. `whatsapp_notifications_per_month`
# caps outbound WhatsApp copies of notifications; in-app notifications stay unlimited.
PLANS = {
    "free": {"name": "Free", "price_bdt": 0, "entitlements": {
        "ai_plans_per_month": 2, "mock_interviews_per_month": 2,
        "ai_assistant_per_month": 10, "cv_analyses_per_month": 2,
        "premium_resources": False, "advanced_feedback": False,
        "recruiter_messages_per_month": 20, "whatsapp_notifications_per_month": 5,
        "coding_submissions_per_month": 60,
    }},
    "plus": {"name": "Plus", "price_bdt": 199, "entitlements": {
        "ai_plans_per_month": 15, "mock_interviews_per_month": 12,
        "ai_assistant_per_month": 60, "cv_analyses_per_month": 10,
        "premium_resources": True, "advanced_feedback": True,
        "recruiter_messages_per_month": 150, "whatsapp_notifications_per_month": 60,
        "coding_submissions_per_month": 400,
    }},
    "pro": {"name": "Pro", "price_bdt": 399, "entitlements": {
        "ai_plans_per_month": 60, "mock_interviews_per_month": 60,
        "ai_assistant_per_month": 250, "cv_analyses_per_month": 30,
        "premium_resources": True, "advanced_feedback": True,
        "recruiter_messages_per_month": 500, "whatsapp_notifications_per_month": 300,
        "coding_submissions_per_month": 1500,
    }},
}

FEATURE_LIMIT_KEYS = {
    "ai_plan": "ai_plans_per_month",
    "mock_interview": "mock_interviews_per_month",
    "ai_assistant": "ai_assistant_per_month",
    "cv_analysis": "cv_analyses_per_month",
    "recruiter_message": "recruiter_messages_per_month",
    "whatsapp_notification": "whatsapp_notifications_per_month",
    "coding_submission": "coding_submissions_per_month",
}


def check_entitlement(user: User, feature: str, db: Session):
    """Atomically (per request transaction) consume one unit of a monthly quota.

    Raises HTTP 402 with a structured ``PLAN_LIMIT_REACHED`` detail when the
    user's active plan has no remaining quota for ``feature``.
    """
    sub = user.subscription
    code = sub.plan_code if sub and sub.status == "active" else "free"
    limits = PLANS.get(code, PLANS["free"])["entitlements"]
    limit_key = FEATURE_LIMIT_KEYS.get(feature)
    if not limit_key:
        raise HTTPException(400, f"Unknown entitlement feature: {feature}")
    limit = int(limits.get(limit_key, 0) or 0)
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    record = db.scalar(select(UsageRecord).where(
        UsageRecord.user_id == user.id, UsageRecord.feature == feature,
        UsageRecord.period_key == period))
    used = record.count if record else 0
    if used >= limit:
        raise HTTPException(402, detail={
            "code": "PLAN_LIMIT_REACHED",
            "message": f"Monthly {feature.replace('_', ' ')} limit reached. Upgrade your plan to continue.",
            "plan_code": code, "limit": limit, "used": used,
        })
    if record:
        record.count += 1
    else:
        db.add(UsageRecord(user_id=user.id, feature=feature, period_key=period, count=1))
    return {"plan_code": code, "limit": limit, "used": used + 1, "remaining": limit - used - 1}
