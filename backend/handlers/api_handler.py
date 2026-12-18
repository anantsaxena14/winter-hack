"""AWS Lambda API Gateway HTTP API v2 handler."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from backend.models.domain import Organizer, PlanMode, utc_now
from backend.repositories.dynamodb_repo import (
    ConflictError,
    DynamoEventStore,
    ForbiddenError,
    InMemoryEventStore,
    NotFoundError,
    ValidationError,
)
from backend.services.email_service import EmailService
from backend.services.event_service import EventService
from backend.services.firebase_auth import FirebaseAuthError, FirebaseAuthService, VerifiedFirebaseUser
from backend.services.invitation_service import InvitationService
from backend.services.observability import (
    MAX_REQUEST_BODY_BYTES,
    error_response,
    json_response,
    log_event,
    measure_request,
)
from backend.services.optimization_service import OptimizationService

StoreType = DynamoEventStore | InMemoryEventStore

_DEFAULT_STORE: StoreType | None = None
_DEFAULT_FIREBASE: FirebaseAuthService | None = None
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_GENERIC_RESET_MSG = "If an eligible account exists for this email address, a password reset link will be sent."


def _get_store() -> StoreType:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = DynamoEventStore()
    return _DEFAULT_STORE


def _get_firebase_auth() -> FirebaseAuthService:
    global _DEFAULT_FIREBASE
    if _DEFAULT_FIREBASE is None:
        _DEFAULT_FIREBASE = FirebaseAuthService()
    return _DEFAULT_FIREBASE


def _extract_verified_caller(
    event: dict[str, Any],
    firebase_auth: FirebaseAuthService | None = None,
) -> VerifiedFirebaseUser | None:
    rc = event.get("requestContext") or {}
    authorizer = rc.get("authorizer") or {}
    lam = authorizer.get("lambda") or {}
    if lam.get("firebase_uid"):
        providers_raw = str(lam.get("providers") or "")
        providers = [p.strip() for p in providers_raw.split(",") if p.strip()]
        return VerifiedFirebaseUser(
            uid=str(lam["firebase_uid"]),
            email=str(lam.get("email") or "").lower(),
            email_verified=str(lam.get("email_verified", "true")).lower() == "true",
            display_name=str(lam.get("display_name") or "Organizer"),
            photo_url=str(lam["photo_url"]) if lam.get("photo_url") else None,
            sign_in_provider=str(lam.get("sign_in_provider") or (providers[0] if providers else "google.com")),
            providers=providers or ["google.com", "password"],
        )

    auth_header = _get_header(event, "authorization")
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    token = parts[1].strip() if len(parts) == 2 and parts[0].lower() == "bearer" else auth_header.strip()
    if not token:
        return None

    if os.getenv("ALLOW_LOCAL_DEV_AUTH", "").lower() == "true" and token.startswith("local:"):
        uid = token.split(":", 1)[1].strip() or "local-organizer"
        return VerifiedFirebaseUser(
            uid=uid,
            email="organizer@local.dev",
            email_verified=True,
            display_name="Local Organizer",
            photo_url=None,
            sign_in_provider="google.com",
            providers=["google.com", "password"],
        )

    svc = firebase_auth or _get_firebase_auth()
    try:
        return svc.verify_id_token(token)
    except (FirebaseAuthError, RuntimeError):
        return None


def _get_header(event: dict[str, Any], name: str) -> str | None:
    headers = event.get("headers") or {}
    target = name.lower()
    for k, v in headers.items():
        if k.lower() == target:
            return str(v)
    return None


def _parse_body(event: dict[str, Any], max_bytes: int = MAX_REQUEST_BODY_BYTES) -> dict[str, Any]:
    raw_body = event.get("body") or ""
    if not raw_body:
        return {}
    if event.get("isBase64Encoded"):
        raw_bytes = base64.b64decode(raw_body)
        if len(raw_bytes) > max_bytes:
            raise OverflowError("Request payload exceeds maximum allowed size.")
        raw_body = raw_bytes.decode("utf-8")
    elif len(raw_body.encode("utf-8")) > max_bytes:
        raise OverflowError("Request payload exceeds maximum allowed size.")
    data = json.loads(raw_body)
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def _normalize_path(event: dict[str, Any], path: str) -> str:
    rc = event.get("requestContext") or {}
    stage = str(rc.get("stage") or "").strip("/")
    if stage and stage != "$default":
        prefix = f"/{stage}"
        if path == prefix:
            return "/"
        if path.startswith(prefix + "/"):
            return path[len(prefix) :]
    return path


@measure_request("api_duration")
def handle_api_request(
    event: dict[str, Any],
    store: StoreType | None = None,
    opt_service: OptimizationService | None = None,
    firebase_auth: FirebaseAuthService | None = None,
    email_service: EmailService | None = None,
) -> dict[str, Any]:
    """Route API Gateway HTTP API v2 event with Firebase auth, Google onboarding guard & SES emails."""
    origin = _get_header(event, "origin")
    rc = event.get("requestContext") or {}
    http_info = rc.get("http") or {}
    method = str(http_info.get("method") or event.get("httpMethod") or "GET").upper()
    raw_path = str(event.get("rawPath") or http_info.get("path") or event.get("path") or "/")
    path = _normalize_path(event, raw_path)

    if method == "OPTIONS":
        return json_response(204, {}, origin=origin)

    if method == "GET" and path == "/health":
        return json_response(200, {"status": "ok", "version": "1.0.0"}, origin=origin)

    active_store = store or _get_store()
    email_svc = email_service or EmailService(store=active_store)
    fb_svc = firebase_auth

    # Public enumeration-safe password recovery request
    if method == "POST" and path == "/auth/forgot-password":
        try:
            body = _parse_body(event)
            target_email = str(body.get("email") or "").strip().lower()
            if not target_email or len(target_email) > 254 or not _EMAIL_RE.match(target_email):
                return error_response(400, "VALIDATION_ERROR", "Please enter a valid email address.", origin=origin)
        except OverflowError as exc:
            return error_response(413, "PAYLOAD_TOO_LARGE", str(exc), origin=origin)
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            return error_response(400, "VALIDATION_ERROR", str(exc), origin=origin)

        email_hash = hashlib.sha256(target_email.encode("utf-8")).hexdigest()[:16]
        idem_hdr = _get_header(event, "Idempotency-Key")
        if idem_hdr and not active_store.claim_email_idempotency(f"forgot:{email_hash}:{idem_hdr.strip()}", "password_reset", ttl_seconds=600):
            return json_response(200, {"message": _GENERIC_RESET_MSG}, origin=origin)

        if active_store.consume_rate_limit("forgot_password", email_hash, max_requests=5, window_seconds=900):
            try:
                auth_client = fb_svc or _get_firebase_auth()
                generated = auth_client.generate_password_reset_link(
                    target_email,
                    continue_url=f"{email_svc.app_base_url}/#reset-password",
                )
                if generated:
                    reset_link, uid = generated
                    org = active_store.get_organizer(uid)
                    if org and org.onboarding_completed:
                        email_svc.send_transactional(
                            to_email=target_email,
                            template_name="password_reset",
                            context={"reset_link": reset_link},
                            rate_limit_scope="ses_password_reset",
                            rate_limit_max=5,
                            rate_limit_window_seconds=900,
                        )
            except Exception as exc:
                log_event("warning", "forgot_password_suppressed", error_type=type(exc).__name__)
        return json_response(200, {"message": _GENERIC_RESET_MSG}, origin=origin)

    caller = _extract_verified_caller(event, fb_svc)
    if not caller or not caller.uid:
        return error_response(401, "UNAUTHORIZED", "Valid Firebase authentication token is required.", origin=origin)
    if not (caller.email_verified or "google.com" in caller.providers):
        return error_response(403, "EMAIL_NOT_VERIFIED", "A verified email address is required.", origin=origin)

    organizer_id = caller.uid
    ev_svc = EventService(active_store)
    op_svc = opt_service or OptimizationService(active_store, email_service=email_svc)
    inv_svc = InvitationService(active_store, email_service=email_svc)
    query = event.get("queryStringParameters") or {}

    try:
        segments = [s for s in path.strip("/").split("/") if s]

        # /auth/me (inspect Google verification + password onboarding state)
        if segments == ["auth", "me"] and method == "GET":
            record = caller
            if fb_svc is not None or os.getenv("FIREBASE_SECRET_ARN") or os.getenv("FIREBASE_CREDENTIALS_FILE"):
                try:
                    record = (fb_svc or _get_firebase_auth()).get_user_record(caller.uid)
                except FirebaseAuthError:
                    record = caller
            providers = list(record.providers)
            org = active_store.get_organizer(caller.uid)
            has_google = "google.com" in providers
            has_password = "password" in providers
            eligible = has_google or bool(org and org.onboarding_completed)

            if not eligible:
                return json_response(
                    200,
                    {
                        "firebase_uid": record.uid,
                        "email": record.email,
                        "display_name": record.display_name,
                        "photo_url": record.photo_url,
                        "email_verified": record.email_verified,
                        "auth_providers": providers,
                        "onboarding_completed": False,
                        "needs_password_setup": False,
                        "eligible": False,
                        "blocked_reason": "Registration is only allowed via Google Sign-In.",
                    },
                    origin=origin,
                )

            if org is None:
                org = active_store.upsert_organizer(
                    Organizer(
                        organizer_id=record.uid,
                        email=record.email,
                        display_name=record.display_name,
                        photo_url=record.photo_url,
                        auth_providers=providers,
                        onboarding_completed=False,
                    )
                )
            needs_pw = not org.onboarding_completed or not has_password
            return json_response(
                200,
                {
                    "firebase_uid": record.uid,
                    "email": org.email,
                    "display_name": org.display_name,
                    "photo_url": org.photo_url,
                    "email_verified": record.email_verified,
                    "auth_providers": providers,
                    "onboarding_completed": bool(org.onboarding_completed and has_password),
                    "needs_password_setup": needs_pw,
                    "eligible": True,
                },
                origin=origin,
            )

        # /auth/onboarding/complete
        if segments == ["auth", "onboarding", "complete"] and method == "POST":
            record = caller
            if fb_svc is not None or os.getenv("FIREBASE_SECRET_ARN") or os.getenv("FIREBASE_CREDENTIALS_FILE"):
                record = (fb_svc or _get_firebase_auth()).get_user_record(caller.uid)
            if "google.com" not in record.providers:
                return error_response(403, "GOOGLE_REGISTRATION_REQUIRED", "Registration must be completed through verified Google Sign-In.", origin=origin)
            if "password" not in record.providers:
                return error_response(400, "PASSWORD_NOT_LINKED", "Please link an email/password credential to your Google account first.", origin=origin)
            if not record.email_verified and (fb_svc is not None or os.getenv("FIREBASE_SECRET_ARN") or os.getenv("FIREBASE_CREDENTIALS_FILE")):
                try:
                    (fb_svc or _get_firebase_auth()).mark_email_verified(record.uid)
                except Exception as exc:
                    log_event("warning", "mark_email_verified_skipped", error_type=type(exc).__name__)

            existing = active_store.get_organizer(record.uid)
            now = utc_now()
            profile = Organizer(
                organizer_id=record.uid,
                email=record.email,
                display_name=record.display_name,
                photo_url=record.photo_url,
                auth_providers=record.providers,
                onboarding_completed=True,
                password_configured_at=(existing.password_configured_at if existing and existing.password_configured_at else now),
                welcome_email_sent_at=(existing.welcome_email_sent_at if existing else None),
                created_at=(existing.created_at if existing else now),
                updated_at=now,
            )
            saved_org = active_store.upsert_organizer(profile)
            delivery = email_svc.send_transactional(
                to_email=saved_org.email,
                template_name="welcome",
                context={"organizer_name": saved_org.display_name, "email": saved_org.email},
                idempotency_key=f"welcome:{saved_org.organizer_id}",
                rate_limit_scope="welcome_email",
                rate_limit_max=5,
            )
            if delivery.status == "ACCEPTED_BY_SES" and saved_org.welcome_email_sent_at is None:
                saved_org.welcome_email_sent_at = utc_now()
                saved_org = active_store.upsert_organizer(saved_org)
            return json_response(
                200,
                {"profile": saved_org.model_dump(mode="json"), "welcome_email": delivery.to_dict()},
                origin=origin,
            )

        # /auth/password-changed-notify
        if segments == ["auth", "password-changed-notify"] and method == "POST":
            org = active_store.get_organizer(organizer_id)
            if not org or not org.onboarding_completed:
                return error_response(403, "ONBOARDING_REQUIRED", "Complete Google onboarding first.", origin=origin)
            delivery = email_svc.send_transactional(
                to_email=org.email,
                template_name="password_changed",
                context={"organizer_name": org.display_name},
                rate_limit_scope="password_changed",
                rate_limit_max=5,
            )
            return json_response(200, {"email_delivery": delivery.to_dict()}, origin=origin)

        # Enforce verified Google + password onboarding on ALL application routes
        org_profile = active_store.get_organizer(organizer_id)
        if not org_profile or not org_profile.onboarding_completed:
            return error_response(
                403,
                "ONBOARDING_REQUIRED",
                "Access restricted until Google Sign-In and password onboarding are completed.",
                origin=origin,
            )

        # /events
        if segments == ["events"]:
            if method == "GET":
                evs = ev_svc.list_events(organizer_id)
                return json_response(200, {"items": [e.model_dump(mode="json") for e in evs]}, origin=origin)
            if method == "POST":
                body = _parse_body(event)
                created = ev_svc.create_event(organizer_id, body)
                email_svc.send_transactional(
                    to_email=org_profile.email,
                    template_name="event_created",
                    context={
                        "event_name": created.name,
                        "event_date": created.event_date,
                        "venue": created.venue,
                        "target_capacity": created.target_capacity,
                    },
                    idempotency_key=f"ev-created:{created.event_id}",
                    rate_limit_scope="event_notify",
                    rate_limit_max=30,
                )
                return json_response(201, created.model_dump(mode="json"), origin=origin)

        # /jobs/{jobId}
        if len(segments) == 2 and segments[0] == "jobs" and method == "GET":
            job = active_store.get_job(segments[1], organizer_id=organizer_id)
            return json_response(200, job.model_dump(mode="json"), origin=origin)

        # /events/{eventId}...
        if len(segments) >= 2 and segments[0] == "events":
            event_id = segments[1]

            if len(segments) == 2:
                if method == "GET":
                    return json_response(200, ev_svc.get_event_summary(event_id, organizer_id), origin=origin)
                if method == "PATCH":
                    body = _parse_body(event)
                    expected = body.get("expected_event_version") or _get_header(event, "If-Match")
                    if expected is None:
                        raise ValidationError("expected_event_version or If-Match header is required.")
                    updated = ev_svc.update_event(event_id, organizer_id, int(expected), body)
                    return json_response(200, updated.model_dump(mode="json"), origin=origin)

            sub = segments[2]

            if sub == "guests":
                include_readiness = query.get("include_readiness") != "false"
                if len(segments) == 3:
                    if method == "GET":
                        limit = int(query.get("limit", 200))
                        return json_response(
                            200,
                            ev_svc.list_guests(event_id, organizer_id, limit=limit, cursor=query.get("cursor")),
                            origin=origin,
                        )
                    if method == "POST":
                        body = _parse_body(event)
                        guest, ver, readiness = ev_svc.save_guest(
                            event_id,
                            organizer_id,
                            body,
                            include_readiness=include_readiness,
                            enforce_email_validation=bool(body.get("enforce_email_validation", False)),
                            save_as_draft=bool(body.get("save_as_draft", False)),
                        )
                        return json_response(
                            201,
                            {"guest": guest.model_dump(mode="json"), "event_version": ver,
                             **({"invitation_readiness": readiness} if include_readiness else {})},
                            origin=origin,
                        )
                if len(segments) == 4:
                    if segments[3] == "readiness" and method == "GET":
                        readiness = ev_svc.get_invitation_readiness(event_id, organizer_id)
                        return json_response(200, readiness, origin=origin)
                    if segments[3] == "import" and method == "POST":
                        body = _parse_body(event)
                        res = ev_svc.import_guests_csv(event_id, organizer_id, str(body.get("csv", "")))
                        if include_readiness:
                            res["invitation_readiness"] = ev_svc.get_invitation_readiness(event_id, organizer_id)
                        return json_response(200, res, origin=origin)
                    if segments[3] == "export" and method == "GET":
                        csv_data = ev_svc.export_guests_csv(event_id, organizer_id)
                        return {
                            "statusCode": 200,
                            "headers": {
                                **json_response(200, {}, origin=origin)["headers"],
                                "Content-Type": "text/csv; charset=utf-8",
                                "Content-Disposition": f'attachment; filename="{event_id}-guests.csv"',
                            },
                            "body": csv_data,
                        }
                    guest_id = segments[3]
                    if method == "PATCH":
                        body = _parse_body(event)
                        body["guest_id"] = guest_id
                        guest, ver, readiness = ev_svc.save_guest(
                            event_id,
                            organizer_id,
                            body,
                            merge_existing=True,
                            include_readiness=include_readiness,
                            enforce_email_validation=bool(body.get("enforce_email_validation", False)),
                            save_as_draft=bool(body.get("save_as_draft", False)),
                        )
                        return json_response(
                            200,
                            {"guest": guest.model_dump(mode="json"), "event_version": ver,
                             **({"invitation_readiness": readiness} if include_readiness else {})},
                            origin=origin,
                        )
                    if method == "DELETE":
                        ver = ev_svc.delete_guest(event_id, organizer_id, guest_id)
                        return json_response(
                            200,
                            {"deleted": guest_id, "event_version": ver,
                             **({"invitation_readiness": ev_svc.get_invitation_readiness(event_id, organizer_id)}
                                if include_readiness else {})},
                            origin=origin,
                        )

            if sub == "families" and len(segments) == 5 and segments[4] == "representative" and method == "PATCH":
                from urllib.parse import unquote
                fam_id = unquote(segments[3])
                body = _parse_body(event)
                res = ev_svc.set_family_representative(
                    event_id, organizer_id, fam_id, str(body.get("guest_id", "")).strip()
                )
                return json_response(200, res, origin=origin)

            if sub == "relationships":
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    rels = active_store.list_relationships(event_id)
                    return json_response(200, {"items": [r.model_dump(mode="json") for r in rels]}, origin=origin)
                if len(segments) == 3 and method == "POST":
                    rel, ver = ev_svc.upsert_relationship(event_id, organizer_id, _parse_body(event))
                    return json_response(201, {"relationship": rel.model_dump(mode="json"), "event_version": ver}, origin=origin)
                if len(segments) == 4 and method == "DELETE":
                    ver = ev_svc.delete_relationship(event_id, organizer_id, segments[3])
                    return json_response(200, {"deleted": segments[3], "event_version": ver}, origin=origin)

            if sub == "tables":
                if len(segments) == 4 and segments[3] == "arrange" and method == "POST":
                    result = ev_svc.arrange_tables(event_id, organizer_id, _parse_body(event).get("table_ids"))
                    return json_response(200, result, origin=origin)
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    tables = ev_svc.planner_tables(event_id)
                    return json_response(200, {"items": [t.model_dump(mode="json") for t in tables]}, origin=origin)
                if len(segments) == 3 and method == "POST":
                    table, ver = ev_svc.upsert_table(event_id, organizer_id, _parse_body(event))
                    return json_response(201, {"table": table.model_dump(mode="json"), "event_version": ver}, origin=origin)
                if len(segments) == 4 and method == "PATCH":
                    body = _parse_body(event)
                    body["table_id"] = segments[3]
                    table, ver = ev_svc.upsert_table(event_id, organizer_id, body, merge_existing=True)
                    return json_response(200, {"table": table.model_dump(mode="json"), "event_version": ver}, origin=origin)
                if len(segments) == 4 and method == "DELETE":
                    ver = ev_svc.delete_table(event_id, organizer_id, segments[3])
                    return json_response(200, {"deleted": segments[3], "event_version": ver}, origin=origin)

            if sub == "constraints":
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    cons = active_store.list_constraints(event_id)
                    return json_response(200, {"items": [c.model_dump(mode="json") for c in cons]}, origin=origin)
                if len(segments) == 3 and method == "POST":
                    con, ver = ev_svc.upsert_constraint(event_id, organizer_id, _parse_body(event))
                    return json_response(201, {"constraint": con.model_dump(mode="json"), "event_version": ver}, origin=origin)

            if sub == "optimize" and len(segments) == 3 and method == "POST":
                body = _parse_body(event)
                idem = _get_header(event, "Idempotency-Key") or ""
                job, replayed = op_svc.start_optimization(
                    event_id=event_id,
                    organizer_id=organizer_id,
                    idempotency_key=idem,
                    mode=PlanMode(body.get("mode", PlanMode.INITIAL.value)),
                    allow_partial=bool(body.get("allow_partial", False)),
                    time_limit_seconds=float(body.get("time_limit_seconds", 15.0)),
                )
                return json_response(
                    202,
                    {"job": job.model_dump(mode="json"), "idempotent_replay": replayed},
                    origin=origin,
                )

            if sub == "plans":
                if len(segments) == 3 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    plans = active_store.list_plans(event_id)
                    return json_response(200, {"items": [p.model_dump(mode="json") for p in plans]}, origin=origin)
                if len(segments) == 4 and segments[3] == "latest" and method == "DELETE":
                    res = op_svc.archive_latest_plan(event_id, organizer_id)
                    return json_response(200, res, origin=origin)
                if len(segments) == 4 and method == "GET":
                    active_store.get_event(event_id, organizer_id=organizer_id)
                    plan = active_store.get_plan(event_id, int(segments[3]))
                    if plan.is_deleted:
                        raise NotFoundError(f"Plan version {segments[3]} has been archived.")
                    return json_response(200, plan.model_dump(mode="json"), origin=origin)
                if len(segments) == 5 and segments[4] == "accept" and method == "POST":
                    ev, plan = op_svc.accept_plan(event_id, organizer_id, int(segments[3]))
                    return json_response(
                        200,
                        {"event": ev.model_dump(mode="json"), "plan": plan.model_dump(mode="json")},
                        origin=origin,
                    )
                if len(segments) == 5 and segments[4] == "confirm-email" and method == "POST":
                    ev = active_store.get_event(event_id, organizer_id=organizer_id)
                    plan = active_store.get_plan(event_id, int(segments[3]))
                    idem_hdr = _get_header(event, "Idempotency-Key") or f"{event_id}-{plan.plan_version}"
                    delivery = email_svc.send_transactional(
                        to_email=org_profile.email,
                        template_name="final_plan_confirmation",
                        context={
                            "event_name": ev.name,
                            "plan_version": plan.plan_version,
                            "confirmed_count": len(plan.assignments),
                            "satisfaction_score": round(plan.satisfaction_score, 1),
                        },
                        idempotency_key=f"plan-confirm-manual:{event_id}:{plan.plan_version}:{idem_hdr}",
                        rate_limit_scope="event_notify",
                        rate_limit_max=20,
                    )
                    return json_response(200, {"email_delivery": delivery.to_dict()}, origin=origin)
                if len(segments) == 5 and segments[3] == "active" and method == "POST":
                    body = _parse_body(event)
                    if segments[4] == "validate-move":
                        res = ev_svc.validate_manual_move(
                            event_id, organizer_id, str(body["guest_id"]), str(body["target_table_id"])
                        )
                        return json_response(200, res, origin=origin)
                    if segments[4] == "move":
                        plan = ev_svc.execute_manual_move(
                            event_id,
                            organizer_id,
                            str(body["guest_id"]),
                            str(body["target_table_id"]),
                            lock_guest=body.get("lock_guest"),
                        )
                        return json_response(200, plan.model_dump(mode="json"), origin=origin)

            if sub == "invitations":
                if len(segments) == 4 and segments[3] == "template":
                    if method == "GET":
                        return json_response(200, inv_svc.get_template_state(event_id, organizer_id), origin=origin)
                    if method == "PATCH":
                        res = inv_svc.update_template_config(event_id, organizer_id, _parse_body(event))
                        return json_response(200, res, origin=origin)
                if len(segments) == 5 and segments[3] == "template":
                    if segments[4] == "upload" and method == "POST":
                        body = _parse_body(event, max_bytes=4_500_000)
                        res = inv_svc.upload_custom_template(
                            event_id,
                            organizer_id,
                            filename=str(body.get("filename") or "invitation"),
                            content_type=body.get("content_type"),
                            data_base64=str(body.get("data_base64") or ""),
                        )
                        return json_response(200, res, origin=origin)
                    if segments[4] == "asset" and method == "GET":
                        return json_response(200, inv_svc.get_custom_template_asset(event_id, organizer_id), origin=origin)
                    if segments[4] == "custom" and method == "DELETE":
                        return json_response(200, inv_svc.delete_custom_template(event_id, organizer_id), origin=origin)
                if len(segments) == 4 and segments[3] == "preview" and method == "POST":
                    body = _parse_body(event)
                    res = inv_svc.preview_invitation(
                        event_id,
                        organizer_id,
                        target_key=body.get("target_key"),
                    )
                    return json_response(200, res, origin=origin)
                if len(segments) == 4 and segments[3] == "test-send" and method == "POST":
                    body = _parse_body(event)
                    res = inv_svc.send_test_invitation(
                        event_id,
                        organizer_id,
                        to_email=str(body.get("to_email") or org_profile.email),
                        target_key=body.get("target_key"),
                    )
                    return json_response(200, res, origin=origin)

                if len(segments) == 4 and segments[3] == "recipients" and method == "GET":
                    return json_response(200, inv_svc.get_dispatch_overview(event_id, organizer_id), origin=origin)
                if len(segments) == 4 and segments[3] == "retry" and method == "POST":
                    body = _parse_body(event)
                    res = inv_svc.dispatch_invitations(
                        event_id,
                        organizer_id,
                        dispatch_mode="RETRY_FAILED",
                        target_keys=body.get("target_keys"),
                        confirm_dispatch=True,
                        idempotency_key=_get_header(event, "Idempotency-Key") or "",
                    )
                    return json_response(200, res, origin=origin)

            if sub == "invitations" and len(segments) == 4 and segments[3] == "send" and method == "POST":
                ev = active_store.get_event(event_id, organizer_id=organizer_id)
                body = _parse_body(event)
                raw_recipients = body.get("recipients")
                if not isinstance(raw_recipients, list) or body.get("confirm_dispatch") is not None:
                    res = inv_svc.dispatch_invitations(
                        event_id,
                        organizer_id,
                        dispatch_mode=str(body.get("dispatch_mode") or "PENDING_AND_AFFECTED"),
                        target_keys=body.get("target_keys"),
                        confirm_dispatch=bool(body.get("confirm_dispatch", False)),
                        idempotency_key=_get_header(event, "Idempotency-Key") or "",
                    )
                    return json_response(200, res, origin=origin)

                readiness = ev_svc.get_invitation_readiness(event_id, organizer_id)
                if not readiness["ready"]:
                    first_issue = (
                        (readiness["blocking_guests"][0]["reason"] if readiness["blocking_guests"] else None)
                        or (readiness["family_issues"][0]["reason"] if readiness["family_issues"] else None)
                        or "Complete all guest and family email requirements before dispatching invitations."
                    )
                    raise ValidationError(
                        f"Cannot dispatch invitations while {readiness['draft_count']} draft/incomplete recipient issue(s) remain: {first_issue}"
                    )
                idem_hdr = _get_header(event, "Idempotency-Key") or "default"
                if not isinstance(raw_recipients, list) or not raw_recipients:
                    guests = active_store.list_all_guests(event_id)
                    raw_recipients = [
                        {"email": g.email, "guest_name": g.name}
                        for g in guests
                        if g.email and g.rsvp_status.value != "CANCELLED"
                    ]
                results: list[dict[str, Any]] = []
                for item in raw_recipients[:100]:
                    if not isinstance(item, dict) or not item.get("email"):
                        continue
                    addr = str(item["email"]).strip()
                    gname = str(item.get("guest_name") or "Guest")
                    rhash = hashlib.sha256(addr.lower().encode("utf-8")).hexdigest()[:12]
                    res = email_svc.send_transactional(
                        to_email=addr,
                        template_name="rsvp_invitation",
                        context={
                            "guest_name": gname,
                            "event_name": ev.name,
                            "event_date": ev.event_date,
                            "venue": ev.venue,
                        },
                        idempotency_key=f"invite:{event_id}:{idem_hdr}:{rhash}",
                        rate_limit_scope="rsvp_invite",
                        rate_limit_max=20,
                    )
                    results.append(res.to_dict())
                return json_response(
                    200,
                    {
                        "accepted": sum(1 for r in results if r["status"] == "ACCEPTED_BY_SES"),
                        "skipped": sum(1 for r in results if r["status"] == "SKIPPED_DUPLICATE"),
                        "failed": sum(1 for r in results if r["status"] in {"FAILED", "RATE_LIMITED", "DISABLED"}),
                        "results": results,
                    },
                    origin=origin,
                )

        return error_response(404, "NOT_FOUND", f"Route {method} {path} not found.", origin=origin)

    except OverflowError as exc:
        return error_response(413, "PAYLOAD_TOO_LARGE", str(exc), origin=origin)
    except (ValidationError, PydanticValidationError, ValueError, KeyError, json.JSONDecodeError) as exc:
        return error_response(400, "VALIDATION_ERROR", str(exc), origin=origin)
    except ForbiddenError as exc:
        return error_response(403, "FORBIDDEN", str(exc), origin=origin)
    except NotFoundError as exc:
        return error_response(404, "NOT_FOUND", str(exc), origin=origin)
    except ConflictError as exc:
        return error_response(409, "CONFLICT", str(exc), origin=origin)
    except Exception as exc:
        log_event("error", "unhandled_api_error", path=path, method=method, error_type=type(exc).__name__)
        return error_response(500, "INTERNAL_ERROR", "An unexpected server error occurred.", origin=origin)


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint."""
    _ = context
    return handle_api_request(event)
