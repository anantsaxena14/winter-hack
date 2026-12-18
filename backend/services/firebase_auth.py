"""Firebase Authentication Admin SDK verifier and Secrets Manager credential loader."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import boto3


@dataclass
class VerifiedFirebaseUser:
    uid: str
    email: str
    email_verified: bool
    display_name: str
    photo_url: str | None
    sign_in_provider: str
    providers: list[str]


class FirebaseAuthError(Exception):
    """Raised when Firebase ID token validation fails."""


class FirebaseAuthService:
    """Wraps Firebase Admin SDK with lazy Secrets Manager initialization (cached in memory)."""

    def __init__(
        self,
        secret_arn: str | None = None,
        credentials_file: str | None = None,
        secrets_client: Any = None,
    ) -> None:
        self.secret_arn = secret_arn if secret_arn is not None else os.getenv("FIREBASE_SECRET_ARN", "").strip()
        self.credentials_file = credentials_file if credentials_file is not None else os.getenv("FIREBASE_CREDENTIALS_FILE", "").strip()
        self._secrets_client = secrets_client
        self._app = None

    def _load_service_account_dict(self) -> dict[str, Any]:
        if self.credentials_file and os.path.isfile(self.credentials_file):
            with open(self.credentials_file, "r", encoding="utf-8") as fh:
                return json.load(fh)
        if self.secret_arn:
            client = self._secrets_client or boto3.client("secretsmanager", region_name=os.getenv("AWS_REGION", "ap-southeast-2"))
            resp = client.get_secret_value(SecretId=self.secret_arn)
            secret_str = resp.get("SecretString") or ""
            if not secret_str:
                raise RuntimeError("Firebase Admin secret in Secrets Manager is empty.")
            return json.loads(secret_str)
        raise RuntimeError("Firebase Admin credentials are not configured (set FIREBASE_SECRET_ARN or FIREBASE_CREDENTIALS_FILE).")

    def _get_app(self) -> Any:
        if self._app is not None:
            return self._app
        import firebase_admin
        from firebase_admin import credentials

        app_name = "shaadi-seating-auth"
        try:
            self._app = firebase_admin.get_app(app_name)
            return self._app
        except ValueError:
            pass

        cred_dict = self._load_service_account_dict()
        cred = credentials.Certificate(cred_dict)
        self._app = firebase_admin.initialize_app(cred, name=app_name)
        return self._app

    def verify_id_token(self, id_token: str) -> VerifiedFirebaseUser:
        """Verify Firebase JWT signature, revocation status, and extract identity claims."""
        from firebase_admin import auth

        try:
            app = self._get_app()
            decoded = auth.verify_id_token(id_token, app=app, check_revoked=True)
        except Exception as exc:
            raise FirebaseAuthError(f"Invalid or expired Firebase ID token ({type(exc).__name__}).") from exc

        uid = str(decoded.get("uid") or decoded.get("sub") or "").strip()
        email = str(decoded.get("email") or "").strip().lower()
        if not uid or not email:
            raise FirebaseAuthError("Firebase token is missing required uid or email claim.")

        fb_meta = decoded.get("firebase") or {}
        identities = fb_meta.get("identities") or {}
        providers = sorted(str(k) for k in identities.keys())
        sign_in_provider = str(fb_meta.get("sign_in_provider") or "")
        if sign_in_provider and sign_in_provider not in providers:
            providers = sorted({*providers, sign_in_provider})

        return VerifiedFirebaseUser(
            uid=uid,
            email=email,
            email_verified=bool(decoded.get("email_verified", False)),
            display_name=str(decoded.get("name") or email.split("@", 1)[0]).strip()[:120],
            photo_url=str(decoded["picture"])[:512] if decoded.get("picture") else None,
            sign_in_provider=sign_in_provider,
            providers=providers,
        )

    def get_user_record(self, uid: str) -> VerifiedFirebaseUser:
        """Read authoritative provider links from Firebase Admin Auth API."""
        from firebase_admin import auth

        try:
            app = self._get_app()
            user = auth.get_user(uid, app=app)
        except Exception as exc:
            raise FirebaseAuthError(f"Unable to read Firebase user ({type(exc).__name__}).") from exc

        providers = sorted({str(p.provider_id) for p in (user.provider_data or []) if p.provider_id})
        email = str(user.email or "").strip().lower()
        return VerifiedFirebaseUser(
            uid=user.uid,
            email=email,
            email_verified=bool(user.email_verified),
            display_name=str(user.display_name or (email.split("@", 1)[0] if email else "Organizer"))[:120],
            photo_url=str(user.photo_url)[:512] if user.photo_url else None,
            sign_in_provider=providers[0] if providers else "",
            providers=providers,
        )

    def generate_password_reset_link(self, email: str, continue_url: str) -> tuple[str, str] | None:
        """Generate a secure single-use Firebase password reset URL without logging it."""
        from firebase_admin import auth

        app = self._get_app()
        try:
            user = auth.get_user_by_email(email.strip().lower(), app=app)
        except auth.UserNotFoundError:
            return None

        settings = auth.ActionCodeSettings(url=continue_url, handle_code_in_app=True)
        link = auth.generate_password_reset_link(user.email, action_code_settings=settings, app=app)
        return link, user.uid

    def mark_email_verified(self, uid: str) -> None:
        """Preserve email_verified=True after a Google-verified user links a password."""
        from firebase_admin import auth

        app = self._get_app()
        auth.update_user(uid, email_verified=True, app=app)

    def upsert_demo_user(
        self,
        *,
        email: str,
        password: str,
        display_name: str = "Hackathon Judge Demo",
        preferred_uid: str = "demo-judge-winter-wedding",
    ) -> VerifiedFirebaseUser:
        """Provision or update an isolated password-verified Firebase demo account cleanly."""
        from firebase_admin import auth

        app = self._get_app()
        clean_email = email.strip().lower()
        try:
            existing = auth.get_user_by_email(clean_email, app=app)
            updated = auth.update_user(
                existing.uid,
                password=password,
                display_name=display_name,
                email_verified=True,
                disabled=False,
                app=app,
            )
        except auth.UserNotFoundError:
            try:
                updated = auth.create_user(
                    uid=preferred_uid,
                    email=clean_email,
                    password=password,
                    display_name=display_name,
                    email_verified=True,
                    app=app,
                )
            except auth.UidAlreadyExistsError:
                updated = auth.update_user(
                    preferred_uid,
                    email=clean_email,
                    password=password,
                    display_name=display_name,
                    email_verified=True,
                    disabled=False,
                    app=app,
                )

        return VerifiedFirebaseUser(
            uid=updated.uid,
            email=clean_email,
            email_verified=True,
            display_name=display_name,
            photo_url=None,
            sign_in_provider="password",
            providers=["password"],
        )
