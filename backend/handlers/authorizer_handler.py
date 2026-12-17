"""AWS API Gateway HTTP API v2 Lambda Authorizer verifying Firebase ID tokens."""

from __future__ import annotations

from typing import Any

from backend.services.firebase_auth import FirebaseAuthError, FirebaseAuthService
from backend.services.observability import log_event

_FIREBASE_AUTH: FirebaseAuthService | None = None


def _get_firebase_auth() -> FirebaseAuthService:
    global _FIREBASE_AUTH
    if _FIREBASE_AUTH is None:
        _FIREBASE_AUTH = FirebaseAuthService()
    return _FIREBASE_AUTH


def _extract_bearer_token(event: dict[str, Any]) -> str | None:
    headers = event.get("headers") or {}
    auth_header = None
    for k, v in headers.items():
        if k.lower() == "authorization":
            auth_header = str(v)
            break
    if not auth_header:
        sources = event.get("identitySource") or []
        if sources:
            auth_header = str(sources[0])
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return auth_header.strip() or None


def handle_authorizer(
    event: dict[str, Any],
    firebase_auth: FirebaseAuthService | None = None,
) -> dict[str, Any]:
    """Validate Firebase JWT and pass verified claims into API Gateway Lambda context."""
    token = _extract_bearer_token(event)
    if not token:
        return {"isAuthorized": False}

    svc = firebase_auth or _get_firebase_auth()
    try:
        user = svc.verify_id_token(token)
    except FirebaseAuthError as exc:
        log_event("warning", "firebase_authorizer_rejected", reason=type(exc).__name__)
        return {"isAuthorized": False}
    except Exception as exc:
        log_event("error", "firebase_authorizer_error", error_type=type(exc).__name__)
        return {"isAuthorized": False}

    email_trusted = user.email_verified or ("google.com" in user.providers)
    if not email_trusted:
        log_event("warning", "firebase_authorizer_unverified_email", uid=user.uid)
        return {"isAuthorized": False}

    return {
        "isAuthorized": True,
        "context": {
            "firebase_uid": user.uid,
            "email": user.email,
            "email_verified": "true",
            "display_name": user.display_name,
            "photo_url": user.photo_url or "",
            "sign_in_provider": user.sign_in_provider,
            "providers": ",".join(user.providers),
        },
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    _ = context
    return handle_authorizer(event)
