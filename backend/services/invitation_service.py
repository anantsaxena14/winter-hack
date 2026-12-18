"""Invitation template storage, validation, personalized preview, and test dispatch."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid
from typing import Any

from backend.models.domain import AuditRecord, InvitationRecord, InvitationTemplateConfig, utc_now
from backend.repositories.dynamodb_repo import DynamoEventStore, InMemoryEventStore, NotFoundError, ValidationError
from backend.services.email_service import EmailService
from backend.services.email_templates import render_email_template
from backend.validators.input_validator import evaluate_event_invitation_readiness, is_valid_email
from solver.models import RsvpStatus

StoreType = DynamoEventStore | InMemoryEventStore

MAX_TEMPLATE_BYTES = 3 * 1024 * 1024  # 3 MB raw file cleanly fits API GW / Lambda limits
ALLOWED_TEMPLATE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "application/pdf": ".pdf",
}
_EXT_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".pdf": "application/pdf",
}


def _detect_magic_mime(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def validate_invitation_template_file(
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
) -> tuple[str, str, str]:
    """Validate uploaded invitation design using magic bytes, extension, MIME, and size."""
    if not raw_bytes:
        raise ValidationError("Uploaded invitation template file cannot be empty.")
    if len(raw_bytes) > MAX_TEMPLATE_BYTES:
        raise ValidationError("Invitation template file must be 3 MB or smaller.")

    base = re.sub(r"[^A-Za-z0-9._-]", "_", (filename or "invitation").split("/")[-1].split("\\")[-1]).strip("._")
    if not base:
        base = "invitation"

    ext = ""
    if "." in base:
        ext = "." + base.rsplit(".", 1)[1].lower()
    if ext not in _EXT_TO_MIME:
        raise ValidationError("Unsupported file type. Upload a PNG, JPG/JPEG, or PDF invitation design.")

    magic_mime = _detect_magic_mime(raw_bytes)
    if magic_mime not in ALLOWED_TEMPLATE_TYPES:
        raise ValidationError("Invalid file contents: uploaded file is not a valid PNG, JPEG, or PDF.")

    expected_mime = _EXT_TO_MIME[ext]
    if magic_mime != expected_mime:
        raise ValidationError("File extension does not match actual binary file header.")

    if content_type:
        norm_ct = content_type.strip().lower()
        if norm_ct == "image/jpg":
            norm_ct = "image/jpeg"
        if norm_ct and norm_ct != magic_mime:
            raise ValidationError(f"Declared content type '{norm_ct}' does not match detected '{magic_mime}'.")

    canonical_ext = ALLOWED_TEMPLATE_TYPES[magic_mime]
    safe_name = base if base.lower().endswith((".png", ".jpg", ".jpeg", ".pdf")) else f"{base}{canonical_ext}"
    return safe_name, magic_mime, canonical_ext


class InvitationService:
    def __init__(self, store: StoreType, email_service: EmailService | None = None) -> None:
        self.store = store
        self.email_service = email_service or EmailService(store=store)

    def get_template_state(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        cfg = ev.invitation_config
        return {
            "event_id": ev.event_id,
            "event_version": ev.event_version,
            "invitation_config": cfg.model_dump(mode="json"),
            "has_custom_template": bool(cfg.custom_template_key),
            "supported_formats": ["PNG", "JPG", "JPEG", "PDF"],
            "max_size_bytes": MAX_TEMPLATE_BYTES,
        }

    def update_template_config(
        self,
        event_id: str,
        organizer_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        cfg = ev.invitation_config.model_dump()
        for field in ("mode", "event_time", "venue_address", "custom_message", "arrival_instructions", "rsvp_instructions"):
            if field in updates and updates[field] is not None:
                cfg[field] = str(updates[field]).strip()
        if cfg.get("mode") == "CUSTOM" and not cfg.get("custom_template_key"):
            raise ValidationError("Upload a custom PNG, JPG, or PDF design before switching to CUSTOM template mode.")
        cfg["updated_at"] = utc_now()
        validated = InvitationTemplateConfig.model_validate(cfg)
        # Note: updates ONLY invitation_config; never touches seating_fingerprint!
        updated = self.store.bump_event_version(
            event_id,
            ev.event_version,
            {"invitation_config": validated.model_dump(mode="json")},
        )
        return {
            "event_id": updated.event_id,
            "event_version": updated.event_version,
            "invitation_config": updated.invitation_config.model_dump(mode="json"),
            "has_custom_template": bool(updated.invitation_config.custom_template_key),
        }

    def upload_custom_template(
        self,
        event_id: str,
        organizer_id: str,
        *,
        filename: str,
        content_type: str | None,
        data_base64: str,
    ) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        try:
            raw_b64 = data_base64.split(",", 1)[-1] if data_base64.startswith("data:") else data_base64
            raw_bytes = base64.b64decode(raw_b64, validate=True)
        except Exception as exc:
            raise ValidationError("Invalid base64 upload payload.") from exc

        safe_name, mime, ext = validate_invitation_template_file(filename, content_type, raw_bytes)
        new_key = f"templates/{event_id}/{uuid.uuid4().hex[:12]}{ext}"
        old_key = ev.invitation_config.custom_template_key

        self.store.save_binary_asset(new_key, raw_bytes, mime)
        if old_key and old_key != new_key:
            self.store.delete_binary_asset(old_key)

        cfg = ev.invitation_config.model_copy(
            update={
                "mode": "CUSTOM",
                "custom_template_key": new_key,
                "custom_template_filename": safe_name,
                "custom_template_content_type": mime,
                "custom_template_size_bytes": len(raw_bytes),
                "updated_at": utc_now(),
            }
        )
        updated = self.store.bump_event_version(
            event_id,
            ev.event_version,
            {"invitation_config": cfg.model_dump(mode="json")},
        )
        return {
            "event_id": updated.event_id,
            "event_version": updated.event_version,
            "invitation_config": updated.invitation_config.model_dump(mode="json"),
            "has_custom_template": True,
        }

    def get_custom_template_asset(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        key = ev.invitation_config.custom_template_key
        if not key:
            raise NotFoundError("No custom invitation template is currently uploaded for this event.")
        data, content_type = self.store.load_binary_asset(key)
        encoded = base64.b64encode(data).decode("ascii")
        return {
            "filename": ev.invitation_config.custom_template_filename or "invitation",
            "content_type": content_type,
            "size_bytes": len(data),
            "data_url": f"data:{content_type};base64,{encoded}",
        }

    def delete_custom_template(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        old_key = ev.invitation_config.custom_template_key
        if old_key:
            self.store.delete_binary_asset(old_key)
        cfg = ev.invitation_config.model_copy(
            update={
                "mode": "DEFAULT",
                "custom_template_key": None,
                "custom_template_filename": None,
                "custom_template_content_type": None,
                "custom_template_size_bytes": None,
                "updated_at": utc_now(),
            }
        )
        updated = self.store.bump_event_version(
            event_id,
            ev.event_version,
            {"invitation_config": cfg.model_dump(mode="json")},
        )
        return {
            "event_id": updated.event_id,
            "event_version": updated.event_version,
            "invitation_config": updated.invitation_config.model_dump(mode="json"),
            "has_custom_template": False,
        }

    def resolve_invitation_targets(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        """Resolve non-duplicated individual & combined-family recipient envelopes with sanitized seating info."""
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        guests = [g for g in self.store.list_all_guests(event_id) if g.rsvp_status != RsvpStatus.CANCELLED]
        tables = {t.table_id: t for t in self.store.list_tables(event_id)}
        plans = self.store.list_plans(event_id, limit=5, include_deleted=False)

        finalized_plan = None
        if ev.accepted_plan_version is not None:
            try:
                p = self.store.get_plan(event_id, ev.accepted_plan_version)
                if not p.is_deleted:
                    finalized_plan = p
            except NotFoundError:
                finalized_plan = None

        source_plan = finalized_plan or (plans[0] if plans else None)
        is_finalized = finalized_plan is not None
        assignments = source_plan.assignments if source_plan else {}

        def _seat_row(g) -> dict[str, Any]:
            tid = assignments.get(g.guest_id) or g.assigned_table_id
            table = tables.get(tid) if tid else None
            # Privacy filter: share table name/zone & neutral arrival convenience, NEVER solver reasons, age, VIP, or conflicts!
            hint = ""
            if table and table.is_accessible:
                hint = "Step-free table access"
            elif table and table.near_entrance:
                hint = "Near main hall entrance"
            return {
                "guest_id": g.guest_id,
                "guest_name": g.name,
                "table_id": table.table_id if table else None,
                "table_name": table.name if table else "Assigned at reception",
                "zone": table.zone if table else "Venue Welcome Desk",
                "rsvp_status": g.rsvp_status.value,
                "arrival_hint": hint,
            }

        by_family: dict[str, list[Any]] = {}
        individuals: list[Any] = []
        for g in guests:
            if g.family_id:
                by_family.setdefault(g.family_id, []).append(g)
            else:
                individuals.append(g)

        targets: list[dict[str, Any]] = []

        # Single / independent guests -> individual invitation
        for g in individuals:
            targets.append(
                {
                    "target_key": f"IND:{g.guest_id}",
                    "kind": "INDIVIDUAL",
                    "recipient_label": g.name,
                    "recipient_email": g.email,
                    "representative_guest_id": g.guest_id,
                    "family_id": None,
                    "covered_guest_ids": [g.guest_id],
                    "rsvp_summary": g.rsvp_status.value,
                    "seating_rows": [_seat_row(g)],
                }
            )

        # Family groups: individual-flagged members get personal invite; remaining combined members share one invite
        for fam_id in sorted(by_family.keys()):
            members = by_family[fam_id]
            if len(members) == 1:
                g = members[0]
                targets.append(
                    {
                        "target_key": f"IND:{g.guest_id}",
                        "kind": "INDIVIDUAL",
                        "recipient_label": g.name,
                        "recipient_email": g.email,
                        "representative_guest_id": g.guest_id,
                        "family_id": fam_id,
                        "covered_guest_ids": [g.guest_id],
                        "rsvp_summary": g.rsvp_status.value,
                        "seating_rows": [_seat_row(g)],
                    }
                )
                continue

            indiv_members = [m for m in members if m.invite_individually]
            combined_members = [m for m in members if not m.invite_individually]

            for m in indiv_members:
                targets.append(
                    {
                        "target_key": f"IND:{m.guest_id}",
                        "kind": "INDIVIDUAL",
                        "recipient_label": m.name,
                        "recipient_email": m.email,
                        "representative_guest_id": m.guest_id,
                        "family_id": fam_id,
                        "covered_guest_ids": [m.guest_id],
                        "rsvp_summary": m.rsvp_status.value,
                        "seating_rows": [_seat_row(m)],
                    }
                )

            if combined_members:
                explicit_rep = next(
                    (m for m in combined_members if m.is_family_representative and is_valid_email(m.email)), None
                )
                fallback_rep = explicit_rep or next(
                    (m for m in combined_members if is_valid_email(m.email)), None
                )
                rep = fallback_rep or combined_members[0]
                last_word = rep.name.strip().split()[-1] if rep.name.strip() else fam_id
                label = f"{last_word} Family ({fam_id})" if len(combined_members) > 1 else rep.name
                rsvp_vals = sorted({m.rsvp_status.value for m in combined_members})
                targets.append(
                    {
                        "target_key": f"FAM:{fam_id}",
                        "kind": "FAMILY",
                        "recipient_label": label,
                        "recipient_email": rep.email,
                        "representative_guest_id": rep.guest_id,
                        "family_id": fam_id,
                        "covered_guest_ids": [m.guest_id for m in combined_members],
                        "rsvp_summary": ", ".join(rsvp_vals),
                        "seating_rows": [_seat_row(m) for m in combined_members],
                    }
                )

        return {
            "event": ev,
            "is_finalized": is_finalized,
            "plan_version": source_plan.plan_version if source_plan else None,
            "targets": targets,
        }

    def preview_invitation(
        self,
        event_id: str,
        organizer_id: str,
        target_key: str | None = None,
    ) -> dict[str, Any]:
        resolved = self.resolve_invitation_targets(event_id, organizer_id)
        ev = resolved["event"]
        targets = resolved["targets"]
        org = self.store.get_organizer(organizer_id)
        org_name = org.display_name if org else "Wedding Hosts"
        cfg = ev.invitation_config

        if not targets:
            sample_target = {
                "target_key": "SAMPLE",
                "kind": "INDIVIDUAL",
                "recipient_label": "Honored Guest",
                "recipient_email": None,
                "representative_guest_id": None,
                "family_id": None,
                "covered_guest_ids": [],
                "rsvp_summary": "CONFIRMED",
                "seating_rows": [
                    {
                        "guest_id": "SAMPLE",
                        "guest_name": "Honored Guest",
                        "table_name": "Table 1 (Sample)",
                        "zone": ev.zones[0] if ev.zones else "Warm Indoor Pavilion",
                        "arrival_hint": "",
                    }
                ],
            }
        else:
            sample_target = next((t for t in targets if t["target_key"] == target_key), targets[0])

        custom_preview_url: str | None = None
        inline_cid: str | None = None
        has_custom_attachment = False
        if cfg.mode == "CUSTOM" and cfg.custom_template_key:
            try:
                raw_bytes, ctype = self.store.load_binary_asset(cfg.custom_template_key)
                encoded = base64.b64encode(raw_bytes).decode("ascii")
                custom_preview_url = f"data:{ctype};base64,{encoded}"
                has_custom_attachment = True
                if ctype.startswith("image/"):
                    inline_cid = "custom_invite_preview"
            except NotFoundError:
                custom_preview_url = None

        ctx = {
            "recipient_label": sample_target["recipient_label"],
            "event_name": ev.name,
            "event_date": ev.event_date,
            "event_time": cfg.event_time,
            "venue_address": cfg.venue_address or ev.venue,
            "organizer_name": org_name,
            "custom_message": cfg.custom_message,
            "arrival_instructions": cfg.arrival_instructions,
            "rsvp_summary": sample_target["rsvp_summary"],
            "seating_rows": sample_target["seating_rows"],
            "is_finalized": resolved["is_finalized"],
            "has_custom_attachment": has_custom_attachment,
            "inline_image_cid": inline_cid,
        }
        subject, html_body, text_body = render_email_template("wedding_invitation_full", ctx)
        if custom_preview_url and inline_cid:
            preview_html = html_body.replace(f"cid:{inline_cid}", custom_preview_url)
        else:
            preview_html = html_body

        warnings: list[str] = []
        if not resolved["is_finalized"]:
            warnings.append(
                "Seating plan is not finalized yet. This preview reflects draft/unfinalized assignments."
            )

        return {
            "event_id": ev.event_id,
            "is_finalized": resolved["is_finalized"],
            "plan_version": resolved["plan_version"],
            "mode": cfg.mode,
            "selected_target": sample_target,
            "available_targets": [
                {
                    "target_key": t["target_key"],
                    "kind": t["kind"],
                    "recipient_label": t["recipient_label"],
                    "recipient_email": t["recipient_email"],
                    "covered_count": len(t["covered_guest_ids"]),
                }
                for t in targets
            ],
            "subject": subject,
            "html_body": preview_html,
            "text_body": text_body,
            "custom_asset": (
                {
                    "filename": cfg.custom_template_filename,
                    "content_type": cfg.custom_template_content_type,
                    "data_url": custom_preview_url,
                }
                if custom_preview_url
                else None
            ),
            "warnings": warnings,
        }

    def send_test_invitation(
        self,
        event_id: str,
        organizer_id: str,
        *,
        to_email: str,
        target_key: str | None = None,
    ) -> dict[str, Any]:
        if not is_valid_email(to_email):
            raise ValidationError("Provide a valid recipient email address for the test invitation.")
        preview = self.preview_invitation(event_id, organizer_id, target_key=target_key)
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        cfg = ev.invitation_config
        org = self.store.get_organizer(organizer_id)
        org_name = org.display_name if org else "Wedding Hosts"

        attachments: list[dict[str, Any]] = []
        inline_cid: str | None = None
        if cfg.mode == "CUSTOM" and cfg.custom_template_key:
            try:
                raw_bytes, ctype = self.store.load_binary_asset(cfg.custom_template_key)
                if ctype.startswith("image/"):
                    inline_cid = "custom_invite_card"
                attachments.append(
                    {
                        "filename": cfg.custom_template_filename or "invitation",
                        "content_type": ctype,
                        "data": raw_bytes,
                        "inline_cid": inline_cid,
                    }
                )
            except NotFoundError:
                attachments = []

        sample = preview["selected_target"]
        delivery = self.email_service.send_transactional(
            to_email=to_email.strip(),
            template_name="wedding_invitation_full",
            context={
                "recipient_label": sample["recipient_label"],
                "event_name": ev.name,
                "event_date": ev.event_date,
                "event_time": cfg.event_time,
                "venue_address": cfg.venue_address or ev.venue,
                "organizer_name": org_name,
                "custom_message": cfg.custom_message,
                "arrival_instructions": cfg.arrival_instructions,
                "rsvp_summary": sample["rsvp_summary"],
                "seating_rows": sample["seating_rows"],
                "is_finalized": preview["is_finalized"],
                "has_custom_attachment": bool(attachments),
                "inline_image_cid": inline_cid,
            },
            rate_limit_scope="invite_test",
            rate_limit_max=15,
            attachments=attachments or None,
        )
        return {
            "email_delivery": delivery.to_dict(),
            "preview_target": sample["recipient_label"],
            "is_finalized": preview["is_finalized"],
        }

    @staticmethod
    def _seating_hash(seating_rows: list[dict[str, Any]]) -> str:
        canonical = sorted(
            (
                str(r.get("guest_id") or ""),
                str(r.get("table_id") or ""),
                str(r.get("table_name") or ""),
                str(r.get("zone") or ""),
            )
            for r in seating_rows
        )
        return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode("utf-8")).hexdigest()

    def get_dispatch_overview(self, event_id: str, organizer_id: str) -> dict[str, Any]:
        resolved = self.resolve_invitation_targets(event_id, organizer_id)
        ev = resolved["event"]
        all_guests = self.store.list_all_guests(event_id)
        readiness = evaluate_event_invitation_readiness(all_guests)
        history = self.store.list_invitation_records(event_id)
        plan_ver = resolved["plan_version"]
        is_finalized = bool(resolved["is_finalized"] and plan_ver is not None)

        current_plan_by_key: dict[str, InvitationRecord] = {}
        latest_sent_by_key: dict[str, InvitationRecord] = {}
        for rec in history:
            if plan_ver is not None and rec.plan_version == plan_ver and rec.target_key not in current_plan_by_key:
                current_plan_by_key[rec.target_key] = rec
            if rec.status in ("ACCEPTED_BY_SES", "DELIVERED") and rec.target_key not in latest_sent_by_key:
                latest_sent_by_key[rec.target_key] = rec

        enriched_targets: list[dict[str, Any]] = []
        pending_count = 0
        affected_count = 0
        accepted_count = 0
        failed_count = 0
        confirmed_delivery_count = sum(1 for r in history if r.status == "DELIVERED")
        total_guests_covered = 0
        individual_count = 0
        family_count = 0

        for t in resolved["targets"]:
            shash = self._seating_hash(t["seating_rows"])
            tkey = t["target_key"]
            cur_rec = current_plan_by_key.get(tkey)
            prev_sent = latest_sent_by_key.get(tkey)

            total_guests_covered += len(t["covered_guest_ids"])
            if t["kind"] == "INDIVIDUAL":
                individual_count += 1
            else:
                family_count += 1

            previous_rows: list[dict[str, Any]] = []
            if cur_rec and cur_rec.status in ("ACCEPTED_BY_SES", "DELIVERED") and cur_rec.seating_hash == shash:
                dispatch_state = "SENT_CURRENT"
                accepted_count += 1
            elif cur_rec and cur_rec.status in ("FAILED", "RATE_LIMITED", "DISABLED"):
                dispatch_state = "FAILED"
                failed_count += 1
            elif prev_sent is not None:
                if prev_sent.seating_hash == shash:
                    dispatch_state = "UNCHANGED_ALREADY_SENT"
                    accepted_count += 1
                else:
                    dispatch_state = "UPDATE_NEEDED"
                    pending_count += 1
                    affected_count += 1
                    previous_rows = prev_sent.seating_rows
            else:
                dispatch_state = "PENDING"
                pending_count += 1

            enriched_targets.append(
                {
                    **t,
                    "seating_hash": shash,
                    "dispatch_state": dispatch_state,
                    "previous_seating_rows": previous_rows,
                    "last_record": cur_rec.model_dump(mode="json") if cur_rec else (
                        prev_sent.model_dump(mode="json") if prev_sent else None
                    ),
                }
            )

        block_reason: str | None = None
        if not is_finalized:
            block_reason = "Finalize a seating plan before sending official guest invitations."
        elif not readiness["ready"]:
            block_reason = (
                f"{readiness['draft_count']} incomplete guest/family email requirement(s) must be resolved before sending."
            )
        elif ev.is_demo:
            block_reason = "Demo event uses synthetic @example.com recipients; live batch dispatch is disabled to protect sender reputation."

        return {
            "event_id": ev.event_id,
            "is_finalized": is_finalized,
            "is_demo": ev.is_demo,
            "finalized_plan_version": plan_ver if is_finalized else None,
            "readiness": readiness,
            "can_dispatch": is_finalized and readiness["ready"] and not ev.is_demo and len(enriched_targets) > 0,
            "block_reason": block_reason,
            "stats": {
                "total_guests_covered": total_guests_covered,
                "individual_invitations": individual_count,
                "family_invitations": family_count,
                "pending_invitations": pending_count,
                "affected_updates": affected_count,
                "accepted_by_ses": accepted_count,
                "failed_invitations": failed_count,
                "confirmed_deliveries": confirmed_delivery_count,
            },
            "recipients": enriched_targets,
            "history": [r.model_dump(mode="json") for r in history],
        }

    def dispatch_invitations(
        self,
        event_id: str,
        organizer_id: str,
        *,
        dispatch_mode: str = "PENDING_AND_AFFECTED",
        target_keys: list[str] | None = None,
        confirm_dispatch: bool = False,
        idempotency_key: str = "",
    ) -> dict[str, Any]:
        if not confirm_dispatch:
            raise ValidationError("Explicit organizer confirmation is required before sending invitations.")

        overview = self.get_dispatch_overview(event_id, organizer_id)
        ev = self.store.get_event(event_id, organizer_id=organizer_id)
        if not overview["is_finalized"] or overview["finalized_plan_version"] is None:
            raise ValidationError("Finalize a seating plan before sending guest invitations.")
        if not overview["readiness"]["ready"]:
            first_issue = (
                (overview["readiness"]["blocking_guests"][0]["reason"] if overview["readiness"]["blocking_guests"] else None)
                or (overview["readiness"]["family_issues"][0]["reason"] if overview["readiness"]["family_issues"] else None)
                or "Complete all recipient email requirements before sending invitations."
            )
            raise ValidationError(
                f"Cannot dispatch invitations while {overview['readiness']['draft_count']} incomplete recipient(s) remain: {first_issue}"
            )
        if ev.is_demo:
            raise ValidationError(
                "Live invitation dispatch is disabled on the demo account to avoid emailing synthetic addresses. Use Send Test Email with your own address instead."
            )

        plan_version = int(overview["finalized_plan_version"])
        cfg = ev.invitation_config
        org = self.store.get_organizer(organizer_id)
        org_name = org.display_name if org else "Wedding Hosts"

        attachments: list[dict[str, Any]] = []
        inline_cid: str | None = None
        if cfg.mode == "CUSTOM" and cfg.custom_template_key:
            try:
                raw_bytes, ctype = self.store.load_binary_asset(cfg.custom_template_key)
                if ctype.startswith("image/"):
                    inline_cid = "custom_invite_card"
                attachments.append(
                    {
                        "filename": cfg.custom_template_filename or "invitation",
                        "content_type": ctype,
                        "data": raw_bytes,
                        "inline_cid": inline_cid,
                    }
                )
            except NotFoundError:
                attachments = []

        selected_set = set(target_keys) if target_keys else None
        results: list[dict[str, Any]] = []
        accepted_cnt = 0
        skipped_cnt = 0
        failed_cnt = 0

        for rec in overview["recipients"]:
            tkey = rec["target_key"]
            if selected_set is not None and tkey not in selected_set:
                continue

            dstate = rec["dispatch_state"]
            if dstate in ("SENT_CURRENT", "UNCHANGED_ALREADY_SENT"):
                skipped_cnt += 1
                results.append(
                    {
                        "target_key": tkey,
                        "recipient_label": rec["recipient_label"],
                        "status": "SKIPPED_DUPLICATE",
                        "note": "Already sent for the exact same seating arrangement.",
                    }
                )
                continue

            if dispatch_mode == "PENDING_ONLY" and dstate != "PENDING":
                continue
            if dispatch_mode == "AFFECTED_ONLY" and dstate != "UPDATE_NEEDED":
                continue
            if dispatch_mode == "RETRY_FAILED" and dstate != "FAILED":
                continue
            if dispatch_mode == "PENDING_AND_AFFECTED" and dstate not in ("PENDING", "UPDATE_NEEDED"):
                continue

            to_email = str(rec.get("recipient_email") or "").strip()
            if not is_valid_email(to_email):
                failed_cnt += 1
                continue

            last_rec = rec.get("last_record")
            attempt_num = (int(last_rec["send_attempts"]) + 1) if (last_rec and dstate == "FAILED") else 1
            idem_token = (
                f"invite-plan:{event_id}:v{plan_version}:{tkey}:{rec['seating_hash'][:12]}:try{attempt_num}"
            )
            custom_msg = cfg.custom_message
            if dstate == "UPDATE_NEEDED":
                custom_msg = f"[Updated Seating Details for Plan v{plan_version}] {cfg.custom_message}"

            delivery = self.email_service.send_transactional(
                to_email=to_email,
                template_name="wedding_invitation_full",
                context={
                    "recipient_label": rec["recipient_label"],
                    "event_name": ev.name,
                    "event_date": ev.event_date,
                    "event_time": cfg.event_time,
                    "venue_address": cfg.venue_address or ev.venue,
                    "organizer_name": org_name,
                    "custom_message": custom_msg,
                    "arrival_instructions": cfg.arrival_instructions,
                    "rsvp_summary": rec["rsvp_summary"],
                    "seating_rows": rec["seating_rows"],
                    "is_finalized": True,
                    "has_custom_attachment": bool(attachments),
                    "inline_image_cid": inline_cid,
                },
                idempotency_key=idem_token,
                rate_limit_scope="event_invite_dispatch",
                rate_limit_max=100,
                attachments=attachments or None,
            )

            now_ts = utc_now()
            inv_record = InvitationRecord(
                event_id=event_id,
                plan_version=plan_version,
                target_key=tkey,
                kind=rec["kind"],
                recipient_label=rec["recipient_label"],
                recipient_email=to_email,
                representative_guest_id=rec.get("representative_guest_id"),
                family_id=rec.get("family_id"),
                covered_guest_ids=list(rec.get("covered_guest_ids") or []),
                seating_rows=list(rec.get("seating_rows") or []),
                seating_hash=rec["seating_hash"],
                template_mode=cfg.mode,
                status=delivery.status,
                ses_message_id=delivery.ses_message_id,
                status_note=delivery.note,
                send_attempts=attempt_num,
                is_seating_update=(dstate == "UPDATE_NEEDED"),
                sent_at=now_ts,
                updated_at=now_ts,
            )
            if delivery.status != "SKIPPED_DUPLICATE":
                self.store.put_invitation_record(inv_record)

            if delivery.status == "ACCEPTED_BY_SES":
                accepted_cnt += 1
            elif delivery.status == "SKIPPED_DUPLICATE":
                skipped_cnt += 1
            else:
                failed_cnt += 1

            results.append(
                {
                    "target_key": tkey,
                    "recipient_label": rec["recipient_label"],
                    **delivery.to_dict(),
                }
            )

        if accepted_cnt > 0:
            plan = self.store.get_plan(event_id, plan_version)
            plan.invitations_sent_count += accepted_cnt
            self.store.put_plan(event_id, plan)
            updated_ev = self.store.bump_event_version(
                event_id,
                ev.event_version,
                {"invitations_sent_count": ev.invitations_sent_count + accepted_cnt},
            )
            self.store.put_audit(
                AuditRecord(
                    audit_id=f"AUD-{uuid.uuid4().hex[:12]}",
                    event_id=event_id,
                    actor_id=organizer_id,
                    action="SEND_INVITATIONS",
                    summary=f"Dispatched {accepted_cnt} invitation(s) for Plan v{plan_version} ({dispatch_mode})",
                    event_version_before=ev.event_version,
                    event_version_after=updated_ev.event_version,
                    metadata={"plan_version": plan_version, "accepted": accepted_cnt, "failed": failed_cnt},
                )
            )

        return {
            "plan_version": plan_version,
            "dispatch_mode": dispatch_mode,
            "accepted": accepted_cnt,
            "skipped": skipped_cnt,
            "failed": failed_cnt,
            "results": results,
            "overview": self.get_dispatch_overview(event_id, organizer_id),
        }
