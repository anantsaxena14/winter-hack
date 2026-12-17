"""Phase 2 verification tests for UI/UX tokens, skeletons, reduced motion, and 10 pages."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_SRC = ROOT / "frontend" / "src"


def test_design_tokens_and_reduced_motion_exist() -> None:
    tokens = (FRONTEND_SRC / "styles" / "tokens.css").read_text(encoding="utf-8")
    assert "#F7F6F0" in tokens
    assert "#657C68" in tokens
    assert "#29352D" in tokens
    assert "#FFFFFF" in tokens
    assert "#E3E6DE" in tokens

    index_css = (FRONTEND_SRC / "styles" / "index.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in index_css

    app_tsx = (FRONTEND_SRC / "App.tsx").read_text(encoding="utf-8")
    assert 'reducedMotion="user"' in app_tsx


def test_all_ten_application_pages_exist() -> None:
    expected_pages = [
        "AuthPage.tsx",
        "EventsPage.tsx",
        "DashboardPage.tsx",
        "GuestsPage.tsx",
        "TablesPage.tsx",
        "ConstraintsPage.tsx",
        "PlannerPage.tsx",
        "ResultsPage.tsx",
        "HistoryPage.tsx",
        "SettingsPage.tsx",
    ]
    for page in expected_pages:
        assert (FRONTEND_SRC / "pages" / page).is_file(), f"Missing page: {page}"


def test_skeleton_and_stage_components_exist() -> None:
    skeletons = (FRONTEND_SRC / "components" / "Skeletons.tsx").read_text(encoding="utf-8")
    for sym in ["DashboardSkeleton", "TableListSkeleton", "PlannerSkeleton", "HistorySkeleton"]:
        assert sym in skeletons

    stepper = (FRONTEND_SRC / "components" / "JobStageStepper.tsx").read_text(encoding="utf-8")
    for stage in ["QUEUED", "VALIDATING", "PRECHECK", "SOLVING", "VERIFYING", "SUCCEEDED"]:
        assert stage in stepper
