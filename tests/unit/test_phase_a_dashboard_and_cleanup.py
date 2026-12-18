"""Phase A verification tests: Dashboard empty/error/loading states and skeleton toggle removal."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_SRC = ROOT / "frontend" / "src"


def test_skeleton_demo_toggle_removed_across_frontend() -> None:
    for rel in [
        "App.tsx",
        "layouts/AppShell.tsx",
        "pages/DashboardPage.tsx",
        "pages/GuestsPage.tsx",
        "pages/TablesPage.tsx",
        "pages/PlannerPage.tsx",
        "pages/HistoryPage.tsx",
    ]:
        text = (FRONTEND_SRC / rel).read_text(encoding="utf-8")
        assert "showSkeletons" not in text, f"showSkeletons demo prop still present in {rel}"
        assert "onToggleSkeletons" not in text, f"onToggleSkeletons demo toggle still present in {rel}"
        assert "Hide Skeletons" not in text, f"Hide Skeletons button still present in {rel}"


def test_dashboard_distinguishes_loading_error_empty_and_success_states() -> None:
    dash = (FRONTEND_SRC / "pages" / "DashboardPage.tsx").read_text(encoding="utf-8")

    # Loading state shows skeleton only while fetching
    assert "if (isLoading)" in dash
    assert "DashboardSkeleton" in dash

    # Error state includes retry button
    assert "if (error)" in dash
    assert "Unable to load dashboard" in dash
    assert "onRetry" in dash
    assert "Retry" in dash

    # Empty state renders welcome greeting, Create Your First Event CTA, and 4-step workflow
    assert "if (eventsCount === 0 || !summary)" in dash
    assert "Welcome," in dash
    assert "Create Your First Event" in dash
    for step_title in [
        "Create an event",
        "Add guests & configure venue",
        "Generate an optimized plan",
        "Finalize & send invitations",
    ]:
        assert step_title in dash


def test_button_primitive_supports_loading_spinner_and_duplicate_guard() -> None:
    primitives = (FRONTEND_SRC / "components" / "Primitives.tsx").read_text(encoding="utf-8")
    assert "Loader2" in primitives
    assert "animate-spin" in primitives
    assert "loading?: boolean" in primitives
    assert "loadingText?: string" in primitives
    assert "Boolean(disabled || loading)" in primitives
    assert "aria-busy={loading || undefined}" in primitives

    # Async buttons use contextual loading text
    app_shell = (FRONTEND_SRC / "layouts" / "AppShell.tsx").read_text(encoding="utf-8")
    assert 'loadingText="Generating plan..."' in app_shell

    guests = (FRONTEND_SRC / "pages" / "GuestsPage.tsx").read_text(encoding="utf-8")
    assert 'loadingText="Saving guest..."' in guests
    assert 'loadingText="Importing CSV..."' in guests
