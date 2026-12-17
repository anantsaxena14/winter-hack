"""Phase 7 integration tests for local HTTP API, async CP-SAT polling, partial PATCH, and frontend wiring."""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from scripts.local_api import (
    LOCAL_ORG_ID,
    LocalApiHandler,
    _seed_synthetic_event,
)

ROOT = Path(__file__).resolve().parents[2]


def _http_json(url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Authorization": f"Bearer local:{LOCAL_ORG_ID}", "Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def test_local_http_api_end_to_end_solve_accept_patch_and_move() -> None:
    _seed_synthetic_event(
        "sharma-sangeet-50",
        "Sharma Family Sangeet",
        "2026-12-19",
        "Udaipur Glasshouse Hall",
        ROOT / "datasets" / "synthetic" / "wedding_50.json",
    )

    server = ThreadingHTTPServer(("127.0.0.1", 0), LocalApiHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        base = f"http://127.0.0.1:{port}"
        status, events_body = _http_json(f"{base}/events")
        assert status == 200
        assert any(e["event_id"] == "sharma-sangeet-50" for e in events_body["items"])

        # Partial PATCH on guest (only rsvp_status) & table (only x, y)
        st_g, patched_g = _http_json(
            f"{base}/events/sharma-sangeet-50/guests/G-0010",
            method="PATCH",
            body={"rsvp_status": "CONFIRMED"},
        )
        assert st_g == 200
        assert patched_g["guest"]["name"]

        st_t, patched_t = _http_json(
            f"{base}/events/sharma-sangeet-50/tables/T-01",
            method="PATCH",
            body={"x": 220.0, "y": 180.0},
        )
        assert st_t == 200
        assert patched_t["table"]["x"] == 220.0

        # Launch async CP-SAT optimization over HTTP
        st_opt, opt_body = _http_json(
            f"{base}/events/sharma-sangeet-50/optimize",
            method="POST",
            body={"mode": "INITIAL", "allow_partial": False, "time_limit_seconds": 10},
            headers={"Idempotency-Key": "phase7-e2e-1"},
        )
        assert st_opt == 202
        job_id = opt_body["job"]["job_id"]

        # Poll until completion
        job = {}
        for _ in range(40):
            _, job = _http_json(f"{base}/jobs/{job_id}")
            if job["status"] in ("SUCCEEDED", "INFEASIBLE", "FAILED", "STALE"):
                break
            time.sleep(0.15)
        assert job["status"] == "SUCCEEDED"
        plan_ver = job["resulting_plan_version"]

        # Accept plan
        st_acc, acc_body = _http_json(
            f"{base}/events/sharma-sangeet-50/plans/{plan_ver}/accept",
            method="POST",
        )
        assert st_acc == 200
        assert acc_body["event"]["accepted_plan_version"] == plan_ver

        # Validate & inspect manual move response
        st_val, val_body = _http_json(
            f"{base}/events/sharma-sangeet-50/plans/active/validate-move",
            method="POST",
            body={"guest_id": "G-0010", "target_table_id": "T-01"},
        )
        assert st_val == 200
        assert "valid" in val_body
    finally:
        server.shutdown()
        server.server_close()


def test_frontend_uses_dndkit_query_and_no_static_preview_data() -> None:
    planner_src = (ROOT / "frontend" / "src" / "pages" / "PlannerPage.tsx").read_text(encoding="utf-8")
    assert "@dnd-kit/core" in planner_src
    assert "validateMove" in planner_src
    assert "executeMove" in planner_src

    app_src = (ROOT / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
    assert "samplePreviewData" not in app_src
    assert "QueryClientProvider" in app_src
