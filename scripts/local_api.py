"""Local development API server bridging the React UI to real backend handlers and CP-SAT solver."""

from __future__ import annotations

import json
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
os.environ.setdefault("ALLOW_LOCAL_DEV_AUTH", "true")
os.environ.setdefault("EMAIL_ENABLED", "false")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.handlers.api_handler import handle_api_request
from backend.handlers.workflow_handler import handle_workflow_step
from backend.models.domain import Event, Organizer
from backend.repositories.dynamodb_repo import InMemoryEventStore
from backend.services.optimization_service import OptimizationService
from solver.models import SolverProblem

STORE = InMemoryEventStore()
LOCAL_ORG_ID = "local-organizer"
STORE.upsert_organizer(
    Organizer(
        organizer_id=LOCAL_ORG_ID,
        email="organizer@local.dev",
        display_name="Local Organizer",
        auth_providers=["google.com", "password"],
        onboarding_completed=True,
    )
)


def _seed_synthetic_event(event_id: str, name: str, date: str, venue: str, json_path: Path) -> None:
    if event_id in STORE.events:
        return
    prob = SolverProblem.model_validate(json.loads(json_path.read_text(encoding="utf-8")))
    ev = Event(
        event_id=event_id,
        organizer_id=LOCAL_ORG_ID,
        name=name,
        event_date=date,
        venue=venue,
        target_capacity=sum(t.capacity for t in prob.tables),
    )
    STORE.create_event(ev)
    STORE.batch_put_guests(event_id, prob.guests)
    for t in prob.tables:
        STORE.put_table(event_id, t)
    for r in prob.relationships:
        STORE.put_relationship(event_id, r)


def _run_local_step_functions(payload: dict[str, Any]) -> None:
    def _worker() -> None:
        try:
            s1 = handle_workflow_step({**payload, "task": "validate_precheck"}, store=STORE)
            if not s1.get("proceed"):
                return
            s2 = handle_workflow_step({**s1, "task": "solve"}, store=STORE)
            handle_workflow_step({**s2, "task": "verify_persist"}, store=STORE)
        except Exception as exc:
            handle_workflow_step({**payload, "task": "mark_failed", "error": str(exc)}, store=STORE)

    threading.Thread(target=_worker, daemon=True).start()


def _launch_local_workflow(_arn: str, payload: dict[str, Any]) -> str:
    _run_local_step_functions(payload)
    return f"arn:local:states:execution:{payload['job_id']}"


OPT_SERVICE = OptimizationService(
    STORE,
    workflow_starter=_launch_local_workflow,
    state_machine_arn="arn:local:states:shaadi-optimization",
)


class LocalApiHandler(BaseHTTPRequestHandler):
    def _handle(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        query = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
        content_len = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else ""

        headers = {k: v for k, v in self.headers.items()}
        auth = headers.get("Authorization", "")
        sub: str | None = None
        if auth.startswith("Bearer "):
            tok = auth[len("Bearer ") :].strip()
            if tok.startswith("local:"):
                sub = tok[len("local:") :] or LOCAL_ORG_ID
            elif tok:
                sub = LOCAL_ORG_ID

        event: dict[str, Any] = {
            "rawPath": parsed.path,
            "queryStringParameters": query,
            "headers": headers,
            "body": body,
            "requestContext": {
                "http": {"method": method, "path": parsed.path},
                "authorizer": (
                    {
                        "lambda": {
                            "firebase_uid": sub,
                            "email": "organizer@local.dev",
                            "email_verified": "true",
                            "providers": "google.com,password",
                        }
                    }
                    if sub
                    else {}
                ),
            },
        }
        resp = handle_api_request(event, store=STORE, opt_service=OPT_SERVICE)
        self.send_response(int(resp["statusCode"]))
        for k, v in (resp.get("headers") or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write((resp.get("body") or "").encode("utf-8"))

    def do_OPTIONS(self) -> None:
        self._handle("OPTIONS")

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_PATCH(self) -> None:
        self._handle("PATCH")

    def do_DELETE(self) -> None:
        self._handle("DELETE")

    def log_message(self, format: str, *args: Any) -> None:
        return


def main(port: int = 3001) -> None:
    synth = ROOT / "datasets" / "synthetic"
    _seed_synthetic_event(
        "winter-wedding-400",
        "Mehta & Kapoor Winter Reception (400 Guests)",
        "2026-12-21",
        "Jaipur Heritage Courtyard & Heated Pavilion",
        synth / "winter_wedding_400.json",
    )
    _seed_synthetic_event(
        "sharma-sangeet-50",
        "Sharma Family Sangeet (50 Guests)",
        "2026-12-19",
        "Udaipur Glasshouse Hall",
        synth / "wedding_50.json",
    )
    server = ThreadingHTTPServer(("127.0.0.1", port), LocalApiHandler)
    print(f"Shaadi Seating Solver local API running on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
