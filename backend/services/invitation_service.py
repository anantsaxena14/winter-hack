"""Invitation template storage, validation, personalized preview, and test dispatch."""

from __future__ import annotations

import base64
import re
import uuid
from typing import Any

from backend.models.domain import InvitationTemplateConfig, utc_now
from backend.repositories.dynamodb_repo import DynamoEventStore, InMemoryEventStore, NotFoundError, ValidationError
from backend.services.email_service import EmailService
from backend.services.email_templates import render_email_template
from backend.validators.input_validator import is_valid_email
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
