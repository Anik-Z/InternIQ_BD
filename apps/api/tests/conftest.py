"""Test-process settings.

The suite runs from a single test-client IP, so the production per-IP rate
limits (30 auth/min, 180 api/min) would throttle legitimate test logins when
all test files run in one process. Raise them here only; production defaults
in app.rate_limit are unchanged.
"""
import os

os.environ.setdefault("RATE_LIMIT_AUTH_PER_MINUTE", "100000")
os.environ.setdefault("RATE_LIMIT_API_PER_MINUTE", "100000")
