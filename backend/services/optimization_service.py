"""Asynchronous optimization workflow orchestration and plan lifecycle management."""

from __future__ import annotations

import json
import os
import uuid
from functools import lru_cache
from typing import Any, Callable

import boto3

from backend.models.domain import (
    AuditRecord,
    Event,
    Guest,
    GuestRelationship,
    SeatingConstraint,
    Table,
    JobStatus,
    OptimizationJob,
    PlanMode,
    SeatingPlan,
    SolverStatus,
    utc_now,
)
from backend.repositories.dynamodb_repo import (
    TERMINAL,
    ConflictError,
    DynamoEventStore,
    InMemoryEventStore,
    NotFoundError,
    ValidationError,
)
from backend.services.email_service import EmailService
from backend.services.observability import log_event
from backend.validators.input_validator import (
    compute_seating_input_fingerprint,
    validate_problem_input,
)
from solver.diagnostics.feasibility import run_preliminary_feasibility_checks
from solver.diagnostics.verifier import compute_disruption_metrics, verify_solution
from solver.models import SolverProblem

StoreType = DynamoEventStore | InMemoryEventStore
EventInputs = tuple[list[Guest], list[Table], list[GuestRelationship], list[SeatingConstraint]]
WorkflowStarter = Callable[[str, dict[str, Any]], str]


@lru_cache(maxsize=1)
def _sfn_client():
    return boto3.client("stepfunctions")


def default_sfn_starter(state_machine_arn: str, payload: dict[str, Any]) -> str:
    client = _sfn_client()
    resp = client.start_execution(
        stateMachineArn=state_machine_arn,
        name=f"job-{payload['job_id']}",
        input=json.dumps(payload),
    )
    return str(resp["executionArn"])


class OptimizationService:
    def __init__(
        self,
        store: StoreType,
        workflow_starter: WorkflowStarter | None = None,
        state_machine_arn: str | None = None,
        email_service: EmailService | None = None,
    ) -> None:
        self.store = store
        self.state_machine_arn = state_machine_arn or os.getenv("STATE_MACHINE_ARN", "")
        self.workflow_starter = workflow_starter or default_sfn_starter
        self.email_service = email_service or EmailService(store=store)

    def start_optimization(
        self,
        event_id: str,
        organizer_id: str,
        idempotency_key: str,
        mode: PlanMode = PlanMode.INITIAL,
        allow_partial: bool = False,
        time_limit_seconds: float = 15.0,
    ) -> tuple[OptimizationJob, bool]:
        """Snapshot event state, enforce idempotency, and launch Step Functions workflow."""
        if not idempotency_key or not idempotency_key.strip():
            raise ValidationError("Idempotency-Key header is required.")

        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        prefetched = None
        if ev.accepted_plan_version is not None:
            prefetched = self._read_inputs(event_id)
            current_fp = compute_seating_input_fingerprint(*prefetched, ev.weights)
            seating_changed = (
                ev.finalized_seating_fingerprint is not None
                and current_fp != ev.finalized_seating_fingerprint
            )
            if not seating_changed:
                raise ConflictError(
                    f"Seating plan v{ev.accepted_plan_version} is already finalized and no seating-relevant changes have been made."
                )

        candidate_job_id = f"job-{uuid.uuid4().hex[:12]}"
        job = OptimizationJob(job_id=candidate_job_id, event_id=event_id, organizer_id=organizer_id,
                              snapshot_event_version=ev.event_version, mode=mode)
        claimed_job_id = self.store.claim_job(idempotency_key.strip(), job)
        if claimed_job_id != candidate_job_id:
            existing = self.store.get_job(claimed_job_id, organizer_id=organizer_id)
            if existing.event_id != event_id:
                raise ConflictError("Idempotency key belongs to another event.")
            return existing, True
        try:
            return self._launch(ev, job, allow_partial, time_limit_seconds, prefetched)
        except Exception:
            self.store.update_job(job, JobStatus.FAILED, "Unable to start optimization")
            raise

    def _read_inputs(self, event_id: str) -> EventInputs:
        return (
            self.store.list_all_guests(event_id),
            self.store.list_tables(event_id),
            self.store.list_relationships(event_id),
            self.store.list_constraints(event_id),
        )

    def _launch(
        self, ev: Event, job: OptimizationJob, allow_partial: bool,
        time_limit_seconds: float, prefetched: EventInputs | None = None,
    ) -> tuple[OptimizationJob, bool]:
        event_id, candidate_job_id, mode = job.event_id, job.job_id, job.mode
        guests, tables, relationships, constraints = prefetched or self._read_inputs(event_id)

        previous_assignments: dict[str, str] = {}
        if ev.accepted_plan_version is not None:
            try:
                prev_plan = self.store.get_plan(event_id, ev.accepted_plan_version)
                previous_assignments = dict(prev_plan.assignments)
            except NotFoundError:
                previous_assignments = {}

        problem = SolverProblem(
            event_id=ev.event_id,
            event_version=ev.event_version,
            guests=guests,
            tables=tables,
            relationships=relationships,
            constraints=constraints,
            weights=ev.weights,
            previous_assignments=previous_assignments,
            allow_partial=allow_partial,
            time_limit_seconds=min(max(float(time_limit_seconds), 1.0), 45.0),
        )

        snapshot_ref = self.store.save_snapshot_json(
            event_id,
            candidate_job_id,
            "input",
            problem.model_dump_json(exclude_defaults=True),
        )

        job.input_snapshot_ref = snapshot_ref
        self.store.put_job(job)

        sfn_payload = {
            "event_id": event_id,
            "job_id": candidate_job_id,
            "snapshot_ref": snapshot_ref,
            "mode": mode.value,
        }
        if self.state_machine_arn:
            exec_arn = self.workflow_starter(self.state_machine_arn, sfn_payload)
            self.store.attach_execution(job, exec_arn)
            job = self.store.get_job(job.job_id)

        log_event(
            "info",
            "optimization_started",
            event_id=event_id,
            job_id=job.job_id,
            snapshot_event_version=ev.event_version,
        )
        return job, False

    def _publish(self, payload, job, plan, status, message):
        job.status = status
        job.stage_message = message
        job.updated_at = utc_now()
        job.resulting_plan_version = plan.plan_version
        job.diagnostics = plan.diagnostics
        saved = self.store.publish(job, plan)
        if saved.status == JobStatus.SUCCEEDED:
            org = self.store.get_organizer(saved.organizer_id)
            if org and org.email:
                try:
                    ev = self.store.get_event(saved.event_id)
                    ev_name = ev.name
                except Exception:
                    ev_name = saved.event_id
                is_inc = plan.mode == PlanMode.INCREMENTAL
                template = "arrangement_updated" if is_inc else "optimization_completed"
                self.email_service.send_transactional(
                    to_email=org.email,
                    template_name=template,
                    context={
                        "event_name": ev_name,
                        "plan_version": plan.plan_version,
                        "solver_status": plan.solver_status.value,
                        "seated_count": len(plan.assignments),
                        "satisfaction_score": round(plan.satisfaction_score, 1),
                        "preserved_pct": round(plan.disruption_metrics.preserved_pct, 1),
                        "moved_guests": plan.disruption_metrics.moved_guests,
                        "change_summary": plan.change_summary or "Incremental seating adjustment completed.",
                    },
                    idempotency_key=f"opt-done:{saved.job_id}",
                    rate_limit_scope="event_notify",
                    rate_limit_max=30,
                )
        return {**payload, "outcome": saved.status.value, "plan_version": saved.resulting_plan_version}

    def step_validate_and_precheck(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Step Functions Task 1: Validate input snapshot and run preliminary feasibility."""
        event_id = payload["event_id"]
        job_id = payload["job_id"]
        snapshot_ref = payload["snapshot_ref"]

        job = self.store.get_job(job_id)
        if job.event_id != event_id or job.input_snapshot_ref != snapshot_ref:
            raise ValidationError("Workflow input does not match the queued job.")
        if job.status in TERMINAL:
            return {**payload, "proceed": False, "outcome": job.status.value,
                    "plan_version": job.resulting_plan_version}
        self.store.update_job(job, JobStatus.VALIDATING, "Validating event snapshot and relationships")

        problem = SolverProblem.model_validate_json(self.store.load_snapshot_json(snapshot_ref))

        val_report = validate_problem_input(problem)
        if not val_report.is_valid:
            self.store.update_job(
                job,
                JobStatus.FAILED,
                "Input validation failed",
                error_message="; ".join(val_report.errors),
                diagnostics=val_report.errors,
            )
            return {**payload, "proceed": False, "outcome": "FAILED"}

        # Incremental repairs already build and validate the compatibility index.
        if job.mode == PlanMode.INCREMENTAL and problem.previous_assignments:
            return {**payload, "proceed": True}
        self.store.update_job(job, JobStatus.PRECHECK, "Running preliminary capacity & constraint checks")
        feasibility = run_preliminary_feasibility_checks(problem)
        if not feasibility.is_feasible:
            next_ver = self.store.next_plan_version(event_id)
            infeasible_plan = SeatingPlan(
                plan_version=next_ver,
                base_event_version=job.snapshot_event_version,
                mode=PlanMode(payload.get("mode", PlanMode.INITIAL.value)),
                status="INFEASIBLE",
                solver_status=SolverStatus.INFEASIBLE,
                diagnostics=feasibility.reasons,
                suggested_resolutions=feasibility.suggestions,
            )
            return self._publish({**payload, "proceed": False}, job, infeasible_plan, JobStatus.INFEASIBLE,
                                 "Preliminary feasibility checks found conflicts")

        return {**payload, "proceed": True}

    def step_run_solver(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Step Functions Task 2: Execute CP-SAT solver and store candidate result snapshot."""
        event_id = payload["event_id"]
        job_id = payload["job_id"]
        snapshot_ref = payload["snapshot_ref"]

        job = self.store.get_job(job_id)
        if job.event_id != event_id or job.input_snapshot_ref != snapshot_ref:
            raise ValidationError("Workflow input does not match the queued job.")
        if job.status in TERMINAL:
            return {**payload, "proceed": False, "outcome": job.status.value,
                    "plan_version": job.resulting_plan_version}
        mode = job.mode
        self.store.update_job(job, JobStatus.SOLVING, "Running OR-Tools CP-SAT optimization engine")

        problem = SolverProblem.model_validate_json(self.store.load_snapshot_json(snapshot_ref))

        from solver.engine import SolveOptions, solve_seating
        from solver.incremental.reoptimizer import solve_incremental

        if mode == PlanMode.INCREMENTAL and problem.previous_assignments:
            plan = solve_incremental(problem, SolveOptions(plan_version=1, mode=mode))
        else:
            plan = solve_seating(problem, SolveOptions(plan_version=1, mode=mode))
        result_ref = self.store.save_snapshot_json(
            event_id,
            job_id,
            "result",
            plan.model_dump_json(),
        )
        log_event(
            "info",
            "optimization_solver_finished",
            event_id=event_id,
            job_id=job_id,
            solver_status=plan.solver_status.value,
            execution_ms=plan.execution_ms,
            tier=plan.reoptimization_tier,
            moved=plan.disruption_metrics.moved_guests,
            assigned=len(plan.assignments),
        )
        return {**payload, "result_ref": result_ref}

    def step_verify_and_persist(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Step Functions Task 3: Independently verify result, guard stale versions, and persist."""
        event_id = payload["event_id"]
        job_id = payload["job_id"]
        snapshot_ref = payload["snapshot_ref"]
        result_ref = payload["result_ref"]

        job = self.store.get_job(job_id)
        if job.event_id != event_id or job.input_snapshot_ref != snapshot_ref:
            raise ValidationError("Workflow input does not match the queued job.")
        if job.status in TERMINAL:
            return {**payload, "proceed": False, "outcome": job.status.value,
                    "plan_version": job.resulting_plan_version}
        self.store.update_job(job, JobStatus.VERIFYING, "Verifying hard constraints and checking event freshness")

        current_event = self.store.get_event(event_id)
        if current_event.event_version != job.snapshot_event_version:
            self.store.update_job(
                job,
                JobStatus.STALE,
                "Event changed while optimization was running; result discarded as stale",
                error_message=(
                    f"Snapshot version {job.snapshot_event_version} is stale "
                    f"(current event_version is {current_event.event_version})."
                ),
            )
            log_event("warning", "optimization_stale_discarded", event_id=event_id, job_id=job_id)
            return {**payload, "outcome": "STALE"}

        problem = SolverProblem.model_validate_json(self.store.load_snapshot_json(snapshot_ref))
        plan = SeatingPlan.model_validate_json(self.store.load_snapshot_json(result_ref))

        if plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
            ver = verify_solution(problem, plan.assignments, allow_partial=problem.allow_partial)
            if not ver.is_valid:
                self.store.update_job(
                    job,
                    JobStatus.FAILED,
                    "Post-solve verification rejected candidate solution",
                    error_message="; ".join(ver.violations),
                    diagnostics=ver.violations,
                )
                return {**payload, "outcome": "FAILED"}
            plan.mandatory_violations = 0
            plan.satisfaction_score = ver.satisfaction_score
            plan.disruption_metrics = compute_disruption_metrics(
                problem.previous_assignments, plan.assignments
            )
            plan.status = "CANDIDATE"
        elif plan.solver_status == SolverStatus.INFEASIBLE:
            plan.status = "INFEASIBLE"
        else:
            plan.status = plan.solver_status.value

        plan.plan_version = self.store.next_plan_version(event_id)
        plan.base_event_version = job.snapshot_event_version
        plan.seating_fingerprint = compute_seating_input_fingerprint(
            problem.guests,
            problem.tables,
            problem.relationships,
            problem.constraints,
            problem.weights,
        )
        final_job_status = (
            JobStatus.SUCCEEDED
            if plan.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
            else (
                JobStatus.INFEASIBLE
                if plan.solver_status == SolverStatus.INFEASIBLE
                else JobStatus.FAILED
            )
        )
        return self._publish(payload, job, plan, final_job_status,
                             f"Completed with solver status {plan.solver_status.value}")

    def step_mark_failed(self, payload: dict[str, Any]) -> dict[str, Any]:
        job_id = payload["job_id"]
        job = self.store.get_job(job_id)
        if job.event_id != payload["event_id"]:
            raise ValidationError("Workflow event does not match the queued job.")
        if job.status in TERMINAL:
            return {**payload, "outcome": job.status.value}
        err = str(payload.get("error", "Unhandled optimization workflow error"))
        self.store.update_job(job, JobStatus.FAILED, "Optimization workflow failed", error_message=str(err))
        return {**payload, "outcome": "FAILED"}

    def accept_plan(self, event_id: str, organizer_id: str, plan_version: int) -> tuple[Event, SeatingPlan]:
        """Promote a candidate or historical plan version to be the accepted plan."""
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        plan = self.store.get_plan(event_id, plan_version)
        if plan.solver_status not in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE):
            raise ValidationError(f"Cannot accept plan with status '{plan.solver_status.value}'.")
        if plan.mandatory_violations > 0:
            raise ValidationError("Cannot accept a plan with mandatory constraint violations.")

        plan.status = "ACCEPTED"
        # Sync guests' assigned_table_id with accepted plan
        guests = self.store.list_all_guests(event_id)
        changed = []
        for g in guests:
            new_tid = plan.assignments.get(g.guest_id)
            if g.assigned_table_id != new_tid:
                g.assigned_table_id = new_tid
                if not new_tid:
                    g.is_locked = False
                changed.append(g)

        tables = self.store.list_tables(event_id)
        relationships = self.store.list_relationships(event_id)
        constraints = self.store.list_constraints(event_id)
        finalized_fp = compute_seating_input_fingerprint(
            guests, tables, relationships, constraints, ev.weights
        )
        plan.seating_fingerprint = finalized_fp
        updated_ev = self.store.commit_edit(
            ev,
            changed,
            plan,
            event_updates={
                "accepted_plan_version": plan.plan_version,
                "finalized_seating_fingerprint": finalized_fp,
            },
        )

        self.store.put_audit(
            AuditRecord(
                audit_id=f"AUD-{uuid.uuid4().hex[:12]}",
                event_id=event_id,
                actor_id=organizer_id,
                action="ACCEPT_PLAN",
                summary=f"Accepted seating plan v{plan_version}",
                event_version_before=ev.event_version,
                event_version_after=updated_ev.event_version,
            )
        )
        org = self.store.get_organizer(organizer_id)
        if org and org.email:
            confirmed_cnt = len(plan.assignments)
            self.email_service.send_transactional(
                to_email=org.email,
                template_name="final_plan_confirmation",
                context={
                    "event_name": updated_ev.name,
                    "plan_version": plan.plan_version,
                    "confirmed_count": confirmed_cnt,
                    "satisfaction_score": round(plan.satisfaction_score, 1),
                },
                idempotency_key=f"plan-accept:{event_id}:{plan_version}:{updated_ev.event_version}",
                rate_limit_scope="event_notify",
                rate_limit_max=30,
            )
        return updated_ev, plan

    def archive_latest_plan(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        """Soft-delete / archive the latest active seating plan without removing guests, venue, audits, or invite history."""
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        plans = self.store.list_plans(event_id, limit=5, include_deleted=False)
        if not plans:
            raise NotFoundError("No active seating plan exists to delete.")

        latest = plans[0]
        was_finalized = ev.accepted_plan_version == latest.plan_version
        invites_sent = max(ev.invitations_sent_count, latest.invitations_sent_count)

        latest.is_deleted = True
        latest.status = "ARCHIVED"
        latest.deleted_at = utc_now()
        latest.deleted_by = organizer_id

        event_updates: dict[str, Any] = {}
        changed_guests: list[Any] = []
        if was_finalized or ev.accepted_plan_version is None:
            event_updates["accepted_plan_version"] = None
            event_updates["finalized_seating_fingerprint"] = None
            if was_finalized:
                for g in self.store.list_all_guests(event_id):
                    if g.assigned_table_id is not None and not g.is_locked:
                        g.assigned_table_id = None
                        changed_guests.append(g)

        updated_ev = self.store.commit_edit(
            ev,
            changed_guests,
            latest,
            event_updates=event_updates,
        )
        self.store.put_audit(
            AuditRecord(
                audit_id=f"AUD-{uuid.uuid4().hex[:12]}",
                event_id=event_id,
                actor_id=organizer_id,
                action="ARCHIVE_PLAN",
                summary=(
                    f"Archived latest seating plan v{latest.plan_version}"
                    + (f" ({invites_sent} invitation record(s) preserved in history)" if invites_sent else "")
                ),
                event_version_before=ev.event_version,
                event_version_after=updated_ev.event_version,
                metadata={
                    "archived_plan_version": latest.plan_version,
                    "was_finalized": was_finalized,
                    "invitations_previously_sent": invites_sent,
                },
            )
        )
        log_event(
            "info",
            "seating_plan_archived",
            event_id=event_id,
            plan_version=latest.plan_version,
            was_finalized=was_finalized,
            invitations_sent=invites_sent,
        )
        return {
            "archived_plan_version": latest.plan_version,
            "was_finalized": was_finalized,
            "invitations_previously_sent": invites_sent,
            "event": updated_ev.model_dump(mode="json"),
        }
