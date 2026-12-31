"""Safe RSS/Atom ingestion shared by the API and background worker."""
import hashlib
import html
import ipaddress
import re
import socket
import time
import urllib.error
import urllib.request
from defusedxml import ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Company, Internship, InternshipSource

SYNC_INTERVAL_MINUTES = max(5, int(__import__("os").getenv("FEED_SYNC_INTERVAL_MINUTES", "60")))


def validate_public_feed_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(400, "Feed URL must be a public HTTPS URL without embedded credentials")
    if parsed.port not in (None, 443):
        raise HTTPException(400, "Only standard HTTPS port 443 is allowed")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    except OSError:
        raise HTTPException(400, "Feed hostname could not be resolved")
    for item in addresses:
        if not ipaddress.ip_address(item[4][0]).is_global:
            raise HTTPException(400, "Private or reserved network destinations are not allowed")
    return raw_url.strip()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def canonical_url(raw: str) -> str:
    parsed = urlparse(raw.strip())
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "ref", "source"}]
    return urlunparse((parsed.scheme.lower(), (parsed.hostname or "").lower(),
                       parsed.path.rstrip("/") or "/", "", urlencode(sorted(query)), ""))


def fingerprint(raw: str) -> str:
    return hashlib.sha256(canonical_url(raw).encode("utf-8")).hexdigest()


def node_text(node, names):
    for name in names:
        found = node.find(name)
        if found is not None and found.text:
            return " ".join(found.text.split())
    return ""


def fetch_feed(url: str) -> tuple[bytes, int, str]:
    safe_url = validate_public_feed_url(url)
    request = urllib.request.Request(safe_url, headers={
        "User-Agent": "InternIQBD-FeedBot/2.0 (+https://interniq.bd)",
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
    })
    opener = urllib.request.build_opener(NoRedirect())
    last_error = None
    for attempt in range(3):
        try:
            with opener.open(request, timeout=12) as response:
                status = getattr(response, "status", 200)
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                body = response.read(2_000_001)
            if len(body) > 2_000_000:
                raise HTTPException(413, "Feed exceeds the 2 MB limit")
            allowed_types = {"application/rss+xml", "application/atom+xml", "application/xml", "text/xml", "application/rdf+xml"}
            if content_type and content_type not in allowed_types:
                raise HTTPException(415, "Feed response must use an XML/RSS/Atom content type")
            return body, status, content_type
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                raise HTTPException(502, "Feed redirects are not followed; register the final HTTPS feed URL")
            if exc.code not in (408, 425, 429, 500, 502, 503, 504) or attempt == 2:
                raise HTTPException(502, f"Feed returned HTTP {exc.code}")
            last_error = exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt == 2:
                break
        time.sleep(0.5 * (2 ** attempt))
    raise HTTPException(502, "Feed fetch failed after three attempts") from last_error


def sync_source(db: Session, source: InternshipSource) -> dict:
    if not source.is_active:
        raise HTTPException(409, "Source is paused")
    try:
        body, http_status, _content_type = fetch_feed(source.feed_url)
        root = ET.fromstring(body)
        items = root.findall(".//item")
        atom = False
        if not items:
            ns = {"a": "http://www.w3.org/2005/Atom"}
            items = root.findall(".//a:entry", ns)
            atom = True
        company = db.get(Company, source.company_id)
        if not company or not company.is_active:
            raise HTTPException(409, "Source company is missing or archived")
        created = duplicates = skipped = 0
        seen_fingerprints: set[str] = set()
        for item in items[:100]:
            if atom:
                title = node_text(item, ["{http://www.w3.org/2005/Atom}title"])
                summary = node_text(item, ["{http://www.w3.org/2005/Atom}summary", "{http://www.w3.org/2005/Atom}content"])
                link_node = item.find("{http://www.w3.org/2005/Atom}link")
                link = link_node.get("href", "") if link_node is not None else ""
            else:
                title = node_text(item, ["title"])
                summary = node_text(item, ["description", "{http://purl.org/rss/1.0/modules/content/}encoded"])
                link = node_text(item, ["link"])
            if not title or not link or urlparse(link).scheme.lower() != "https" or not urlparse(link).hostname:
                skipped += 1
                continue
            fp = fingerprint(link)
            if fp in seen_fingerprints:
                duplicates += 1
                continue
            exists = db.scalar(select(Internship.id).where(Internship.source_fingerprint == fp))
            if not exists:
                # Backward-compatible check for records created before fingerprints existed.
                exists = db.scalar(select(Internship.id).where(Internship.source_url == link))
            if exists:
                duplicates += 1
                continue
            plain = html.unescape(re.sub(r"<[^>]+>", " ", summary)).strip()
            db.add(Internship(company_id=company.id, title=title[:220], category=source.category,
                location=source.location, work_mode=source.work_mode,
                description=plain[:5000], source_url=link[:700], source_fingerprint=fp,
                source_name=source.name, verification_status="pending", status="open", skills=[]))
            seen_fingerprints.add(fp)
            created += 1
        now = datetime.now(timezone.utc)
        source.last_synced_at = now
        source.last_success_at = now
        source.next_sync_at = now + timedelta(minutes=SYNC_INTERVAL_MINUTES)
        source.last_sync_status = "success"
        source.last_sync_message = f"Imported {created}; duplicates {duplicates}; skipped {skipped}. New listings require admin verification."
        source.consecutive_failures = 0
        source.last_http_status = http_status
        source.last_item_count = len(items)
        source.total_imported = (source.total_imported or 0) + created
        db.commit()
        return {"source_id": source.id, "imported": created, "duplicates": duplicates,
                "skipped": skipped, "items_seen": len(items), "verification_required": True,
                "message": source.last_sync_message}
    except Exception as exc:
        db.rollback()
        fresh = db.get(InternshipSource, source.id)
        if fresh:
            now = datetime.now(timezone.utc)
            fresh.last_synced_at = now
            fresh.consecutive_failures = (fresh.consecutive_failures or 0) + 1
            fresh.last_sync_status = "error"
            fresh.last_sync_message = (str(exc.detail) if isinstance(exc, HTTPException) else "Feed fetch or parsing failed")[:500]
            # Exponential retry interval capped at 24 hours.
            delay = min(24 * 60, 5 * (2 ** min(fresh.consecutive_failures - 1, 8)))
            fresh.next_sync_at = now + timedelta(minutes=delay)
            if isinstance(exc, HTTPException) and "HTTP" in str(exc.detail):
                match = re.search(r"HTTP (\d{3})", str(exc.detail))
                fresh.last_http_status = int(match.group(1)) if match else None
            db.commit()
        raise
