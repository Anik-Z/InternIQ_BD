"""WhatsApp notification channel adapter (Phase 12).

Supports the official Meta WhatsApp Cloud API when ``WHATSAPP_PHONE_NUMBER_ID``
and ``WHATSAPP_ACCESS_TOKEN`` are configured. With no credentials (local
development / tests) messages are logged and reported as ``logged`` — the same
provider-free pattern used by the email service. Only short notification text
is sent; raw CVs, answers, audio or documents are never transmitted.
"""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlparse

log = logging.getLogger("interniq.whatsapp")

PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v20.0")
GRAPH_BASE = os.getenv("WHATSAPP_GRAPH_BASE", "https://graph.facebook.com").rstrip("/")
TIMEOUT_SECONDS = int(os.getenv("WHATSAPP_TIMEOUT_SECONDS", "10") or "10")
MAX_BODY_CHARS = 4000


def delivery_mode() -> str:
    """``cloud_api`` when Meta Cloud API credentials are present, else ``dev_log``."""
    return "cloud_api" if PHONE_NUMBER_ID and ACCESS_TOKEN else "dev_log"


def normalize_number(raw: str | None) -> str:
    """Normalize a WhatsApp number to E.164-ish ``+<digits>``.

    Accepts Bangladesh local (``01XXXXXXXXX``), Bangladesh international
    (``8801XXXXXXXXX`` / ``+8801XXXXXXXXX``) and generic international numbers
    (optional leading ``+`` or ``00``, 8-15 digits). Raises ``ValueError`` for
    anything else.
    """
    value = re.sub(r"[\s\-().]", "", str(raw or "").strip())
    if not value:
        raise ValueError("WhatsApp number is required")
    if value.startswith("+"):
        value = value[1:]
    elif value.startswith("00"):
        value = value[2:]
    if not value.isdigit():
        raise ValueError("WhatsApp number can contain digits and an optional leading + only")
    if re.fullmatch(r"01[3-9]\d{8}", value):
        return "+880" + value[1:]
    if re.fullmatch(r"8801[3-9]\d{8}", value):
        return "+" + value
    if re.fullmatch(r"[1-9]\d{7,14}", value):
        return "+" + value
    raise ValueError("Enter a valid WhatsApp number, for example +8801XXXXXXXXX")


def _to_digits(number: str) -> str:
    return re.sub(r"\D", "", number or "")


def send_whatsapp(to: str, body: str) -> tuple[bool, str, str]:
    """Send a text message. Returns ``(ok, provider_message_id, error)``.

    Never raises: delivery failures are recorded on the NotificationDelivery row
    and can be retried.
    """
    number = _to_digits(to)
    if len(number) < 8:
        return False, "", "Recipient WhatsApp number is missing or invalid"
    text = (body or "").strip()[:MAX_BODY_CHARS]
    if delivery_mode() == "dev_log":
        log.info("Dev-mode WhatsApp (not sent): to=%s\n%s", to, text)
        return True, "", ""
    if urlparse(GRAPH_BASE).scheme.lower() != "https" or not urlparse(GRAPH_BASE).hostname:
        return False, "", "WHATSAPP_GRAPH_BASE must be an HTTPS URL"
    url = f"{GRAPH_BASE}/{API_VERSION}/{PHONE_NUMBER_ID}/messages"
    payload = json.dumps({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": number,
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }).encode("utf-8")
    request = urllib.request.Request(url, data=payload, method="POST", headers={
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    })
    try:
        # GRAPH_BASE was validated as HTTPS above.
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310
            raw = response.read().decode("utf-8", "replace")
        provider_id = ""
        try:
            parsed = json.loads(raw)
            messages = parsed.get("messages") if isinstance(parsed, dict) else None
            if messages:
                provider_id = str(messages[0].get("id", ""))[:200]
        except (ValueError, TypeError, AttributeError):
            provider_id = ""
        return True, provider_id, ""
    except urllib.error.HTTPError as exc:
        log.warning("WhatsApp Cloud API rejected message with HTTP %s", exc.code)
        return False, "", f"WhatsApp provider returned HTTP {exc.code}"
    except Exception as exc:  # network/timeout/config errors
        log.warning("WhatsApp send failed: %s", type(exc).__name__)
        return False, "", f"WhatsApp delivery failed: {type(exc).__name__}"
