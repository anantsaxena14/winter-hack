"""Structured PII-safe CloudWatch logging, HTTP error envelopes, and bounded retries."""

from __future__ import annotations

import json
import logging
import os
import random
import time
from functools import wraps
from typing import Any, Callable, TypeVar

T = TypeVar("T")

logger = logging.getLogger("shaadi_seating")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

MAX_REQUEST_BODY_BYTES = 512 * 1024  # 512 KB request limit


def log_event(level: str, event_name: str, **fields: Any) -> None:
    """Emit structured JSON log to CloudWatch without guest PII or credentials."""
    safe_fields = {
        k: v
        for k, v in fields.items()
        if k
        not in {
            "password",
            "token",
            "id_token",
            "authorization",
            "secret",
            "email",
            "guest_name",
            "notes",
            "reset_link",
            "oob_code",
            "link",
        }
    }
    payload = {"event": event_name, **safe_fields}
    msg = json.dumps(payload, default=str, separators=(",", ":"))
    getattr(logger, level.lower(), logger.info)(msg)


def cors_headers(origin: str | None = None) -> dict[str, str]:
    """Return restricted CORS headers based on configured ALLOWED_ORIGINS."""
    allowed_raw = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")
    allowed = [o.strip() for o in allowed_raw.split(",") if o.strip()]
    chosen = origin if (origin and origin in allowed) else (allowed[0] if allowed else "http://localhost:5173")
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": chosen,
        "Access-Control-Allow-Headers": "Authorization,Content-Type,Idempotency-Key,If-Match",
        "Access-Control-Allow-Methods": "GET,POST,PATCH,DELETE,OPTIONS",
    }


def json_response(
    status_code: int,
    body: Any,
    origin: str | None = None,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    headers = cors_headers(origin)
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": json.dumps(body, default=str),
    }


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    origin: str | None = None,
) -> dict[str, Any]:
    return json_response(
        status_code,
        {"error": {"code": code, "message": message, "details": details or {}}},
        origin=origin,
    )


def with_backoff(
    fn: Callable[[], T],
    max_attempts: int = 4,
    base_delay_s: float = 0.05,
    retryable_codes: tuple[str, ...] = (
        "ProvisionedThroughputExceededException",
        "ThrottlingException",
        "RequestLimitExceeded",
    ),
) -> T:
    """Execute fn with bounded exponential backoff + jitter for transient AWS throttling."""
    attempt = 0
    while True:
        attempt += 1
        try:
            return fn()
        except Exception as exc:
            err_code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if attempt >= max_attempts or err_code not in retryable_codes:
                raise
            delay = base_delay_s * (2 ** (attempt - 1)) + random.uniform(0, base_delay_s)
            time.sleep(delay)

def measure_request(kind: str):
    """Record handler duration and outcomes without logging payloads or raw routes."""
    def decorate(fn):
        @wraps(fn)
        def measured(event, *args, **kwargs):
            start = time.perf_counter()
            outcome = "exception"
            try:
                result = fn(event, *args, **kwargs)
                outcome = result.get("statusCode", result.get("outcome", "ok"))
                return result
            finally:
                log_event("info", kind, duration_ms=round((time.perf_counter() - start) * 1000, 2),
                          outcome=outcome)
        return measured
    return decorate
