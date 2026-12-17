"""Phase 9 static security hygiene and frontend accessibility verification."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_no_hardcoded_secrets_or_xss_sinks_in_source() -> None:
    scan_dirs = [ROOT / "frontend" / "src", ROOT / "backend", ROOT / "solver", ROOT / "infrastructure"]
    secret_pattern = re.compile(r"(AKIA[0-9A-Z]{16}|aws_secret_access_key\s*=|dangerouslySetInnerHTML)")

    for folder in scan_dirs:
        for path in folder.rglob("*"):
            if path.suffix in {".py", ".ts", ".tsx", ".yaml", ".json"}:
                content = path.read_text(encoding="utf-8", errors="ignore")
                assert not secret_pattern.search(content), f"Security pattern matched in {path}"


def test_frontend_accessibility_and_non_color_status_indicators() -> None:
    planner = (ROOT / "frontend" / "src" / "pages" / "PlannerPage.tsx").read_text(encoding="utf-8")
    assert 'role="alert"' in planner
    assert "aria-label" in planner

    app = (ROOT / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
    assert 'reducedMotion="user"' in app

    tokens = (ROOT / "frontend" / "src" / "styles" / "tokens.css").read_text(encoding="utf-8")
    assert "--color-text-primary: #29352D" in tokens
    assert "--color-canvas: #F7F6F0" in tokens
