"""Event, guest, table, constraint CRUD and validated manual seating moves."""

from __future__ import annotations

import uuid
from typing import Any

from backend.models.domain import (
    AuditRecord,
    Event,
    Guest,
    GuestRelationship,
    PlanMode,
    SeatingConstraint,
    SeatingPlan,
    SolverStatus,
    Table,
    utc_now,
)
from backend.repositories.dynamodb_repo import (
    DynamoEventStore,
    InMemoryEventStore,
    NotFoundError,
    ValidationError,
)
from backend.validators.input_validator import (
    compute_seating_input_fingerprint,
    evaluate_event_invitation_readiness,
    evaluate_guest_email_requirement,
    export_guests_csv,
    is_valid_email,
    parse_guests_csv,
    validate_problem_input,
)
from solver.diagnostics.verifier import compute_disruption_metrics, verify_solution
from solver.models import RsvpStatus, SolverProblem

StoreType = DynamoEventStore | InMemoryEventStore


class EventService:
    def __init__(self, store: StoreType) -> None:
        self.store = store

    def _audit(
        self,
        event_id: str,
        actor_id: str,
        action: str,
        summary: str,
        ver_before: int,
        ver_after: int,
    ) -> None:
        self.store.put_audit(
            AuditRecord(
                audit_id=f"AUD-{uuid.uuid4().hex[:12]}",
                event_id=event_id,
                actor_id=actor_id,
                action=action,
                summary=summary,
                event_version_before=ver_before,
                event_version_after=ver_after,
            )
        )

    def create_event(self, organizer_id: str, payload: dict[str, Any]) -> Event:
        event_id = payload.get("event_id") or f"evt-{uuid.uuid4().hex[:10]}"
        ev = Event(
            event_id=event_id,
            organizer_id=organizer_id,
            name=payload["name"],
            event_date=payload["event_date"],
            venue=payload.get("venue", "Main Venue"),
            target_capacity=payload.get("target_capacity", 420),
            zones=payload.get("zones") or Event.model_fields["zones"].default_factory(),
        )
        return self.store.create_event(ev)

    def list_events(self, organizer_id: str) -> list[Event]:
        return self.store.list_events_by_organizer(organizer_id)

    def get_event_summary(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        all_guests = self.store.list_all_guests(event_id)
        tables = self.store.list_tables(event_id)
        plans = self.store.list_plans(event_id, limit=1, include_deleted=False)
        latest_plan = plans[0] if plans else None

        active_plan: SeatingPlan | None = None
        if ev.accepted_plan_version is not None:
            if latest_plan and latest_plan.plan_version == ev.accepted_plan_version:
                active_plan = latest_plan
            else:
                try:
                    candidate = self.store.get_plan(event_id, ev.accepted_plan_version)
                    if not candidate.is_deleted:
                        active_plan = candidate
                except NotFoundError:
                    pass

        confirmed_ids = set()
        pending = cancelled = 0
        for g in all_guests:
            if g.rsvp_status == RsvpStatus.CONFIRMED:
                confirmed_ids.add(g.guest_id)
            elif g.rsvp_status == RsvpStatus.PENDING:
                pending += 1
            elif g.rsvp_status == RsvpStatus.CANCELLED:
                cancelled += 1
        confirmed = len(confirmed_ids)
        table_ids = {t.table_id for t in tables}
        avail_seats = sum(t.capacity for t in tables if t.is_available)
        if active_plan:
            active_assignments = {
                gid: tid
                for gid, tid in active_plan.assignments.items()
                if gid in confirmed_ids and tid in table_ids
            }
            assigned_count = len(active_assignments)
            active_plan_payload = active_plan.model_dump(mode="json", exclude={"assignments"})
            active_plan_payload["assignments"] = active_assignments
        else:
            assigned_count = sum(
                1 for g in all_guests if g.guest_id in confirmed_ids and g.assigned_table_id in table_ids
            )
            active_plan_payload = None

        seating_changed = False
        if ev.accepted_plan_version is None:
            if latest_plan is None:
                lifecycle_state = "NO_PLAN"
                can_generate = True
                recommended_mode = "INITIAL"
                lifecycle_msg = "No seating plan generated yet."
            else:
                lifecycle_state = "DRAFT"
                can_generate = True
                recommended_mode = "INITIAL"
                lifecycle_msg = f"Draft Plan v{latest_plan.plan_version} is available for review, regeneration, or finalization."
        else:
            # The fingerprint is only meaningful (and only computed) once a plan has been finalized.
            current_fp = compute_seating_input_fingerprint(
                all_guests, tables, self.store.list_relationships(event_id),
                self.store.list_constraints(event_id), ev.weights
            )
            seating_changed = (
                ev.finalized_seating_fingerprint is not None
                and current_fp != ev.finalized_seating_fingerprint
            )
            if not seating_changed:
                lifecycle_state = "FINALIZED_LOCKED"
                can_generate = False
                recommended_mode = "INCREMENTAL"
                lifecycle_msg = (
                    f"Plan v{ev.accepted_plan_version} is finalized and matches your current seating inputs. "
                    "Reoptimization is locked until seating details change."
                )
            else:
                lifecycle_state = "FINALIZED_CHANGES_PENDING"
                can_generate = True
                recommended_mode = "INCREMENTAL"
                lifecycle_msg = (
                    f"Seating configuration changed since Plan v{ev.accepted_plan_version} was finalized. "
                    "Update seating incrementally while preserving your finalized plan until approved."
                )

        return {
            "event": ev.model_dump(mode="json"),
            "metrics": {
                "total_guests": len(all_guests),
                "confirmed_guests": confirmed,
                "pending_rsvps": pending,
                "cancelled_guests": cancelled,
                "total_tables": len(tables),
                "available_seats": avail_seats,
                "assigned_guests": assigned_count,
                "unassigned_guests": max(0, confirmed - assigned_count),
                "satisfaction_score": active_plan.satisfaction_score if active_plan else 0.0,
                "mandatory_violations": active_plan.mandatory_violations if active_plan else 0,
                "optimization_status": active_plan.solver_status.value if active_plan else "NOT_RUN",
            },
            "active_plan": active_plan_payload,
            "latest_plan_version": latest_plan.plan_version if latest_plan else None,
            "latest_plan_status": latest_plan.status if latest_plan else None,
            "invitations_sent_count": max(
                ev.invitations_sent_count,
                active_plan.invitations_sent_count if active_plan else 0,
                latest_plan.invitations_sent_count if latest_plan else 0,
            ),
            "seating_lifecycle": {
                "state": lifecycle_state,
                "can_generate_plan": can_generate,
                "requires_reoptimization": seating_changed,
                "recommended_mode": recommended_mode,
                "accepted_plan_version": ev.accepted_plan_version,
                "latest_plan_version": latest_plan.plan_version if latest_plan else None,
                "seating_changed": seating_changed,
                "message": lifecycle_msg,
            },
        }

    def update_event(
        self,
        event_id: str,
        organizer_id: str,
        expected_version: int,
        updates: dict[str, Any],
    ) -> Event:
        self.store.get_event(event_id, organizer_id=organizer_id)
        allowed = {
            k: v
            for k, v in updates.items()
            if k in {"name", "event_date", "venue", "target_capacity", "zones", "weights"}
        }
        updated = self.store.bump_event_version(event_id, expected_version, allowed)
        self._audit(event_id, organizer_id, "UPDATE_EVENT", "Updated event settings", expected_version, updated.event_version)
        return updated

    # --- Guests ---

    def list_guests(self, event_id: str, organizer_id: str, limit: int = 200, cursor: str | None = None) -> dict[str, Any]:
        self.store.get_event(event_id, organizer_id=organizer_id)
        guests, next_cursor = self.store.list_guests(event_id, limit=limit, cursor=cursor)
        return {
            "items": [g.model_dump(mode="json") for g in guests],
            "next_cursor": next_cursor,
        }

    def get_invitation_readiness(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        self.store.get_event(event_id, organizer_id=organizer_id)
        guests = self.store.list_all_guests(event_id)
        return evaluate_event_invitation_readiness(guests)

    def upsert_guest(
        self,
        event_id: str,
        organizer_id: str,
        payload: dict[str, Any],
        merge_existing: bool = False,
        enforce_email_validation: bool = False,
        save_as_draft: bool = False,
    ) -> tuple[Guest, int]:
        guest, version, _ = self.save_guest(
            event_id, organizer_id, payload, merge_existing, enforce_email_validation, save_as_draft,
            include_readiness=False,
        )
        return guest, version

    def save_guest(
        self,
        event_id: str,
        organizer_id: str,
        payload: dict[str, Any],
        merge_existing: bool = False,
        enforce_email_validation: bool = False,
        save_as_draft: bool = False,
        *,
        include_readiness: bool,
    ) -> tuple[Guest, int, dict[str, Any] | None]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        data = {
            k: v
            for k, v in payload.items()
            if k not in {"enforce_email_validation", "save_as_draft"}
        }
        if merge_existing and data.get("guest_id"):
            existing = self.store.get_guest(event_id, data["guest_id"])
            if not existing:
                raise NotFoundError(f"Guest '{data['guest_id']}' not found.")
            merged = existing.model_dump()
            merged.update(data)
            data = merged
        guest = Guest.model_validate(data)

        needs_email_check = enforce_email_validation and not save_as_draft
        needs_rep_demotion = bool(guest.is_family_representative and guest.family_id)
        needs_family = guest.family_id and not guest.invite_individually and guest.rsvp_status != RsvpStatus.CANCELLED
        needs_list = include_readiness or needs_rep_demotion or (needs_email_check and needs_family)
        all_guests = self.store.list_all_guests(event_id) if needs_list else []

        if needs_email_check:
            required, reason = evaluate_guest_email_requirement(guest, all_guests)
            if required and not is_valid_email(guest.email):
                raise ValidationError(reason)

        to_commit: list[Guest] = [guest]
        if guest.is_family_representative and guest.family_id:
            for other in all_guests:
                if (
                    other.guest_id != guest.guest_id
                    and other.family_id == guest.family_id
                    and other.is_family_representative
                ):
                    other_copy = other.model_copy(update={"is_family_representative": False})
                    to_commit.append(other_copy)

        updated_ev = self.store.commit_edit(ev, to_commit)
        self._audit(event_id, organizer_id, "UPSERT_GUEST", f"Updated guest {guest.guest_id}", ev.event_version, updated_ev.event_version)
        readiness = None
        if include_readiness:
            # Preserve repository order for fallback family representatives.
            merged_guests = {g.guest_id: g for g in all_guests}
            merged_guests.update((g.guest_id, g) for g in to_commit)
            readiness = evaluate_event_invitation_readiness([merged_guests[k] for k in sorted(merged_guests)])
        return guest, updated_ev.event_version, readiness

    def set_family_representative(
        self,
        event_id: str,
        organizer_id: str,
        family_id: str,
        guest_id: str,
    ) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        clean_fam = family_id.strip()
        all_guests = self.store.list_all_guests(event_id)
        fam_members = [g for g in all_guests if (g.family_id or "").strip() == clean_fam]
        if not fam_members:
            raise NotFoundError(f"Family '{clean_fam}' has no guests in this event.")

        target = next((g for g in fam_members if g.guest_id == guest_id), None)
        if not target:
            raise ValidationError(f"Guest '{guest_id}' does not belong to family '{clean_fam}'.")
        if target.rsvp_status == RsvpStatus.CANCELLED:
            raise ValidationError("Cancelled guests cannot serve as family representative.")
        if not is_valid_email(target.email):
            raise ValidationError(
                f"Guest '{target.name}' needs a valid email address before becoming representative of '{clean_fam}'."
            )

        modified: list[Guest] = []
        refreshed_all: list[Guest] = []
        for g in all_guests:
            if (g.family_id or "").strip() == clean_fam:
                if g.guest_id == guest_id:
                    updated_g = g.model_copy(
                        update={"is_family_representative": True, "invite_individually": False}
                    )
                elif g.is_family_representative:
                    updated_g = g.model_copy(update={"is_family_representative": False})
                else:
                    updated_g = g
                if updated_g != g:
                    modified.append(updated_g)
                refreshed_all.append(updated_g)
            else:
                refreshed_all.append(g)

        updated_ev = self.store.commit_edit(ev, modified) if modified else ev
        if modified:
            self._audit(
                event_id,
                organizer_id,
                "SET_FAMILY_REPRESENTATIVE",
                f"Set {target.name} ({target.guest_id}) as representative for family {clean_fam}",
                ev.event_version,
                updated_ev.event_version,
            )

        return {
            "family_id": clean_fam,
            "representative_guest_id": target.guest_id,
            "event_version": updated_ev.event_version,
            "invitation_readiness": evaluate_event_invitation_readiness(refreshed_all),
        }

    def delete_guest(self, event_id: str, organizer_id: str, guest_id: str) -> int:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        related = tuple(
            rel.rel_id for rel in self.store.list_relationships(event_id)
            if guest_id in (rel.guest_a_id, rel.guest_b_id)
        )
        updated_ev = self.store.commit_edit(ev, [], delete_guest_id=guest_id, delete_rel_ids=related)
        self._audit(event_id, organizer_id, "DELETE_GUEST", f"Deleted guest {guest_id}", ev.event_version, updated_ev.event_version)
        return updated_ev.event_version

    def import_guests_csv(self, event_id: str, organizer_id: str, csv_text: str) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        guests, errors = parse_guests_csv(csv_text)
        if errors:
            raise ValidationError("; ".join(errors[:5]))
        self.store.batch_put_guests(event_id, guests)
        updated_ev = self.store.bump_event_version(event_id, ev.event_version)
        self._audit(event_id, organizer_id, "IMPORT_GUESTS", f"Imported {len(guests)} guests", ev.event_version, updated_ev.event_version)
        return {"imported_count": len(guests), "event_version": updated_ev.event_version}

    def export_guests_csv(self, event_id: str, organizer_id: str) -> str:
        self.store.get_event(event_id, organizer_id=organizer_id)
        guests = self.store.list_all_guests(event_id)
        return export_guests_csv(guests)

    # --- Relationships, Tables, Constraints ---

    def upsert_relationship(self, event_id: str, organizer_id: str, payload: dict[str, Any]) -> tuple[GuestRelationship, int]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        rel = GuestRelationship.model_validate(payload)
        if not all(self.store.get_guest(event_id, gid) for gid in (rel.guest_a_id, rel.guest_b_id)):
            raise ValidationError("Relationship references unknown guest ID.")
        self.store.put_relationship(event_id, rel)
        updated_ev = self.store.bump_event_version(event_id, ev.event_version)
        self._audit(event_id, organizer_id, "UPSERT_RELATIONSHIP", f"Saved relationship {rel.rel_id}", ev.event_version, updated_ev.event_version)
        return rel, updated_ev.event_version

    def delete_relationship(self, event_id: str, organizer_id: str, rel_id: str) -> int:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        self.store.delete_relationship(event_id, rel_id)
        updated_ev = self.store.bump_event_version(event_id, ev.event_version)
        return updated_ev.event_version

    @staticmethod
    def _grid_position(index: int) -> tuple[int, int]:
        return 100 + (index % 7) * 140, 125 + (index // 7) * 145

    def planner_tables(self, event_id: str) -> list[Table]:
        # Legacy numbered tables predate creation metadata. Use their sequence,
        # then row-major position for unnumbered legacy cards.
        def order(t: Table):
            if t.grid_order is not None:
                return (0, t.grid_order, t.table_id)
            if t.creation_order is not None:
                return (3, t.creation_order, t.table_id)
            number = t.table_id.removeprefix("T-")
            if number.isdecimal():
                return (1, int(number), t.table_id)
            return (2, t.y, t.x, t.table_id)

        result = []
        ordered = sorted(self.store.list_tables(event_id), key=order)
        for i, table in enumerate(ordered):
            x, y = self._grid_position(i)
            # Preserve inferred order when the first drag overwrites old coordinates.
            created = table.creation_order if table.creation_order is not None else i - len(ordered)
            result.append(table.model_copy(update={"x": x, "y": y, "creation_order": created}))
        return result

    def upsert_table(self, event_id: str, organizer_id: str, payload: dict[str, Any], merge_existing: bool = False) -> tuple[Table, int]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        data = dict(payload)
        data.pop("creation_order", None)
        data.pop("grid_order", None)
        existing = self.store.get_table(event_id, data["table_id"]) if data.get("table_id") else None
        if merge_existing and data.get("table_id"):
            if not existing:
                raise NotFoundError(f"Table '{data['table_id']}' not found.")
            merged = existing.model_dump()
            merged.update(data)
            data = merged
        if existing:
            data.update(creation_order=existing.creation_order, grid_order=existing.grid_order)
            data.setdefault("x", existing.x)
            data.setdefault("y", existing.y)
        else:
            x, y = self._grid_position(len(self.store.list_tables(event_id)))
            data.update(creation_order=ev.event_version + 1, x=x, y=y)
        table = Table.model_validate(data)
        updated_ev = self.store.commit_edit(ev, [], tables=[table])
        self._audit(event_id, organizer_id, "UPSERT_TABLE", f"Updated table {table.table_id}", ev.event_version, updated_ev.event_version)
        return table, updated_ev.event_version

    def arrange_tables(self, event_id: str, organizer_id: str, table_ids: list[str]) -> dict[str, int]:
        """Apply the planner's requested table order in one versioned edit."""
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        if not isinstance(table_ids, list) or not all(isinstance(tid, str) for tid in table_ids):
            raise ValidationError("table_ids must be an ordered list of table IDs.")
        tables = {t.table_id: t for t in self.planner_tables(event_id)}
        if len(table_ids) != len(tables) or set(table_ids) != tables.keys():
            raise ValidationError("The table list changed or contains duplicates. Refresh and retry.")
        changed = []
        for i, tid in enumerate(table_ids):
            table = tables[tid]
            x, y = self._grid_position(i)
            if (table.x, table.y, table.grid_order) != (x, y, i):
                changed.append(table.model_copy(update={"x": x, "y": y, "grid_order": i}))
        if not changed:
            return {"moved": 0, "event_version": ev.event_version}
        updated = self.store.commit_edit(ev, [], tables=changed)
        self._audit(event_id, organizer_id, "ARRANGE_TABLES", f"Arranged {len(changed)} tables",
                    ev.event_version, updated.event_version)
        return {"moved": len(changed), "event_version": updated.event_version}

    def delete_table(self, event_id: str, organizer_id: str, table_id: str) -> int:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        self.store.delete_table(event_id, table_id)
        for g in self.store.list_all_guests(event_id):
            if g.assigned_table_id == table_id:
                g.assigned_table_id = None
                g.is_locked = False
                self.store.put_guest(event_id, g)
        updated_ev = self.store.bump_event_version(event_id, ev.event_version)
        return updated_ev.event_version

    def upsert_constraint(self, event_id: str, organizer_id: str, payload: dict[str, Any]) -> tuple[SeatingConstraint, int]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        con = SeatingConstraint.model_validate(payload)
        self.store.put_constraint(event_id, con)
        updated_ev = self.store.bump_event_version(event_id, ev.event_version)
        return con, updated_ev.event_version

    # --- Validated Manual Drag-and-Drop Moves ---

    def _build_problem_snapshot(self, ev: Event) -> SolverProblem:
        return SolverProblem(
            event_id=ev.event_id,
            event_version=ev.event_version,
            guests=self.store.list_all_guests(ev.event_id),
            tables=self.store.list_tables(ev.event_id),
            relationships=self.store.list_relationships(ev.event_id),
            constraints=self.store.list_constraints(ev.event_id),
            weights=ev.weights,
        )

    @staticmethod
    def _sanitize_assignments(
        raw_assignments: dict[str, str],
        guests: list[Guest],
        tables: list[Table],
    ) -> dict[str, str]:
        """Drop stale references to deleted tables or deleted/non-confirmed guests."""
        confirmed_ids = {g.guest_id for g in guests if g.rsvp_status == RsvpStatus.CONFIRMED}
        table_ids = {t.table_id for t in tables}
        return {
            gid: tid
            for gid, tid in raw_assignments.items()
            if gid in confirmed_ids and tid in table_ids
        }

    def validate_manual_move(
        self,
        event_id: str,
        organizer_id: str,
        guest_id: str,
        target_table_id: str,
    ) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        problem = self._build_problem_snapshot(ev)
        rep = validate_problem_input(problem)
        if not rep.is_valid:
            return {"valid": False, "violations": rep.errors}

        if target_table_id not in {t.table_id for t in problem.tables}:
            return {"valid": False, "violations": [f"Target table '{target_table_id}' does not exist."]}

        if ev.accepted_plan_version is None:
            raw_base = {
                g.guest_id: g.assigned_table_id
                for g in problem.guests
                if g.rsvp_status == RsvpStatus.CONFIRMED and g.assigned_table_id
            }
        else:
            plan = self.store.get_plan(event_id, ev.accepted_plan_version)
            raw_base = dict(plan.assignments)

        candidate = self._sanitize_assignments(raw_base, problem.guests, problem.tables)
        # Allow moving a locked guest explicitly ONLY if unlocked or target matches lock;
        # verifier enforces H6 lock unless lock flag is changed separately.
        candidate[guest_id] = target_table_id
        ver = verify_solution(problem, candidate, allow_partial=True)
        return {
            "valid": ver.is_valid,
            "violations": ver.violations,
            "satisfaction_score": ver.satisfaction_score,
        }

    def execute_manual_move(
        self,
        event_id: str,
        organizer_id: str,
        guest_id: str,
        target_table_id: str,
        lock_guest: bool | None = None,
    ) -> SeatingPlan:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        guests = self.store.list_all_guests(event_id)
        tables = self.store.list_tables(event_id)
        guest_map = {g.guest_id: g for g in guests}
        if guest_id not in guest_map:
            raise NotFoundError(f"Guest '{guest_id}' not found.")
        if target_table_id not in {t.table_id for t in tables}:
            raise ValidationError(f"Target table '{target_table_id}' does not exist.")

        guest = guest_map[guest_id]
        if lock_guest is not None:
            guest.is_locked = lock_guest
        if guest.is_locked and guest.assigned_table_id and guest.assigned_table_id != target_table_id:
            if lock_guest is not True:
                raise ValidationError(
                    f"Guest '{guest.name}' is locked to '{guest.assigned_table_id}'. Unlock before moving."
                )

        if ev.accepted_plan_version is not None:
            raw_prev = dict(self.store.get_plan(event_id, ev.accepted_plan_version).assignments)
        else:
            raw_prev = {
                g.guest_id: g.assigned_table_id
                for g in guests
                if g.rsvp_status == RsvpStatus.CONFIRMED and g.assigned_table_id
            }

        prev_assignments = self._sanitize_assignments(raw_prev, guests, tables)

        # Temporarily reflect target table if locking onto new seat
        if lock_guest is True:
            guest.assigned_table_id = target_table_id

        problem = SolverProblem(
            event_id=ev.event_id,
            event_version=ev.event_version,
            guests=list(guest_map.values()),
            tables=tables,
            relationships=self.store.list_relationships(event_id),
            constraints=self.store.list_constraints(event_id),
            weights=ev.weights,
        )
        candidate = dict(prev_assignments)
        candidate[guest_id] = target_table_id

        ver = verify_solution(problem, candidate, allow_partial=True)
        if not ver.is_valid:
            raise ValidationError("; ".join(ver.violations))

        guest.assigned_table_id = target_table_id
        new_fp = compute_seating_input_fingerprint(
            list(guest_map.values()),
            problem.tables,
            problem.relationships,
            problem.constraints,
            ev.weights,
        )
        new_ver_num = self.store.next_plan_version(event_id)
        plan = SeatingPlan(
            plan_version=new_ver_num,
            base_event_version=ev.event_version + 1,
            mode=PlanMode.INCREMENTAL,
            status="ACCEPTED",
            solver_status=SolverStatus.FEASIBLE,
            satisfaction_score=ver.satisfaction_score,
            mandatory_violations=0,
            seating_fingerprint=new_fp,
            assignments=candidate,
            disruption_metrics=compute_disruption_metrics(prev_assignments, candidate),
            created_at=utc_now(),
        )
        updated_ev = self.store.commit_edit(
            ev,
            [guest],
            plan,
            event_updates={
                "accepted_plan_version": plan.plan_version,
                "finalized_seating_fingerprint": new_fp,
            },
        )
        self._audit(
            event_id,
            organizer_id,
            "MANUAL_MOVE",
            f"Moved {guest_id} to {target_table_id} in Plan v{new_ver_num}",
            ev.event_version,
            updated_ev.event_version,
        )
        return plan
