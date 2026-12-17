"""AWS Step Functions task Lambda handler for async optimization workflow."""

from __future__ import annotations

from typing import Any

from backend.repositories.dynamodb_repo import DynamoEventStore, InMemoryEventStore
from backend.services.observability import log_event, measure_request
from backend.services.optimization_service import OptimizationService

StoreType = DynamoEventStore | InMemoryEventStore

_DEFAULT_STORE: StoreType | None = None


def _get_store() -> StoreType:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = DynamoEventStore()
    return _DEFAULT_STORE


@measure_request("workflow_duration")
def handle_workflow_step(
    event: dict[str, Any],
    store: StoreType | None = None,
) -> dict[str, Any]:
    """Dispatch Step Functions task step (`validate_precheck` | `solve` | `verify_persist` | `mark_failed`)."""
    task = str(event.get("task", ""))
    active_store = store or _get_store()
    svc = OptimizationService(active_store)

    log_event(
        "info",
        "workflow_step_start",
        task=task,
        event_id=event.get("event_id"),
        job_id=event.get("job_id"),
    )

    if task == "validate_precheck":
        return svc.step_validate_and_precheck(event)
    if task == "solve":
        return svc.step_run_solver(event)
    if task == "verify_persist":
        return svc.step_verify_and_persist(event)
    if task == "mark_failed":
        return svc.step_mark_failed(event)

    raise ValueError(f"Unknown workflow task '{task}'.")


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint for Step Functions tasks."""
    _ = context
    return handle_workflow_step(event)
