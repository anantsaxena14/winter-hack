"""Phase 10C verification tests for Firebase Auth frontend screens, Google-only registration, and security."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_frontend_migrated_from_cognito_to_firebase_auth() -> None:
    auth_ts = (ROOT / "frontend" / "src" / "services" / "auth.ts").read_text(encoding="utf-8")
    auth_page = (ROOT / "frontend" / "src" / "pages" / "AuthPage.tsx").read_text(encoding="utf-8")
    app_tsx = (ROOT / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")

    # No Cognito left in active frontend auth files
    for content in (auth_ts, auth_page, app_tsx):
        assert "Cognito" not in content
        assert "cognito-idp" not in content

    # Required Firebase Auth capabilities present
    assert "GoogleAuthProvider" in auth_ts
    assert "linkWithCredential" in auth_ts
    assert "signInWithEmailAndPassword" in auth_ts
    assert "verifyPasswordResetCode" in auth_ts
    assert "confirmPasswordReset" in auth_ts
    assert "onIdTokenChanged" in auth_ts

    # All required UI flows and accessibility checks present
    assert "Continue with Google" in auth_page
    assert "Register (Google)" in auth_page
    assert "Create Your Password" in auth_page
    assert "Recover Password" in auth_page
    assert "Choose New Password" in auth_page
    assert "Password Reset Complete" in auth_page
    assert "Show password" in auth_page and "Hide password" in auth_page
    assert "Remember this session" in auth_page
    assert "Organizer Profile" in auth_page
    assert "createUserWithEmailAndPassword" not in auth_ts
    assert "createUserWithEmailAndPassword" not in auth_page

    app_shell = (ROOT / "frontend" / "src" / "layouts" / "AppShell.tsx").read_text(encoding="utf-8")
    assert 'isLoggedIn ? "Profile" : "Organizer Sign In"' in app_shell
    assert "{isLoggedIn ? (" in app_shell
