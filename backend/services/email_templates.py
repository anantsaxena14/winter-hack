"""Reusable responsive HTML and plain-text transactional email templates.

Maintains the peaceful warm ivory (#F7F6F0) and muted sage (#657C68) design system
with strict HTML escaping and safe URL validation against injection.
"""

from __future__ import annotations

import html
from typing import Any


def _safe_text(value: Any, max_len: int = 300) -> str:
    text = str(value if value is not None else "").strip()
    if len(text) > max_len:
        text = text[: max_len - 1] + "…"
    return html.escape(text, quote=True)


def _plain_text(value: Any, max_len: int = 300) -> str:
    text = " ".join(str(value if value is not None else "").split())
    if len(text) > max_len:
        text = text[: max_len - 1] + "…"
    return text


def _safe_url(value: Any, fallback: str = "https://main.d1qb2aqi9nou91.amplifyapp.com") -> str:
    url = str(value if value is not None else "").strip()
    if url.startswith("https://") or url.startswith("http://"):
        return html.escape(url, quote=True)
    return html.escape(fallback, quote=True)


def _render_layout(
    *,
    badge: str,
    heading: str,
    intro: str,
    detail_rows: list[tuple[str, str]],
    cta_label: str | None = None,
    cta_url: str | None = None,
    footnote: str = "",
) -> str:
    rows_html = ""
    if detail_rows:
        cells = "".join(
            f"""
            <tr>
              <td style="padding:8px 0;color:#5D6B62;font-size:13px;border-bottom:1px solid #E3E6DE;">{_safe_text(k, 80)}</td>
              <td style="padding:8px 0;color:#29352D;font-size:13px;font-weight:600;text-align:right;border-bottom:1px solid #E3E6DE;">{_safe_text(v, 180)}</td>
            </tr>
            """
            for k, v in detail_rows
        )
        rows_html = f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:18px 0 20px;border-collapse:collapse;">{cells}</table>'

    cta_html = ""
    if cta_label and cta_url:
        safe_href = _safe_url(cta_url)
        cta_html = f"""
        <div style="margin:24px 0 18px;">
          <a href="{safe_href}" style="display:inline-block;background-color:#657C68;color:#FFFFFF;text-decoration:none;font-size:14px;font-weight:600;padding:12px 22px;border-radius:6px;">
            {_safe_text(cta_label, 60)}
          </a>
        </div>
        <p style="margin:0 0 16px;font-size:12px;color:#5D6B62;word-break:break-all;">
          If the button does not open, copy this link into your browser:<br />
          <span style="color:#29352D;">{safe_href}</span>
        </p>
        """

    foot_html = f'<p style="margin:18px 0 0;font-size:12px;line-height:1.5;color:#5D6B62;">{_safe_text(footnote, 400)}</p>' if footnote else ""

    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width,initial-scale=1.0" />
    <title>{_safe_text(heading, 120)}</title>
  </head>
  <body style="margin:0;padding:0;background-color:#F7F6F0;font-family:'Plus Jakarta Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#29352D;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#F7F6F0;padding:32px 16px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background-color:#FFFFFF;border:1px solid #E3E6DE;border-top:3px solid #657C68;border-radius:8px;padding:32px 28px;">
            <tr>
              <td>
                <div style="display:inline-block;background-color:#EEF2ED;color:#4D6150;font-size:11px;font-weight:600;letter-spacing:0.04em;text-transform:uppercase;padding:4px 10px;border-radius:4px;">
                  {_safe_text(badge, 60)}
                </div>
                <h1 style="margin:14px 0 10px;font-family:Georgia,'Times New Roman',serif;font-size:24px;line-height:1.25;font-weight:600;color:#29352D;">
                  {_safe_text(heading, 140)}
                </h1>
                <p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:#414F45;">
                  {_safe_text(intro, 600)}
                </p>
                {rows_html}
                {cta_html}
                {foot_html}
                <hr style="border:none;border-top:1px solid #E3E6DE;margin:24px 0 14px;" />
                <p style="margin:0;font-size:12px;color:#6E7D72;">
                  Shaadi Seating Solver &middot; Calm, constraint-verified winter wedding planning
                </p>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""


def render_email_template(template_name: str, data: dict[str, Any]) -> tuple[str, str, str]:
    """Return `(subject, html_body, text_body)` for one of the 8 transactional templates."""
    app_url = str(data.get("app_url") or "https://main.d1qb2aqi9nou91.amplifyapp.com")

    if template_name == "welcome":
        name = _plain_text(data.get("organizer_name") or "Organizer", 80)
        email = _plain_text(data.get("email") or "", 120)
        subject = "Welcome to Shaadi Seating Solver"
        html_body = _render_layout(
            badge="Organizer Onboarding Complete",
            heading=f"Welcome, {name}",
            intro="Your verified Google account and password login are now linked to the same organizer profile. You can sign in using either method anytime.",
            detail_rows=[("Organizer Email", email), ("Sign-In Methods", "Google Sign-In & Email/Password")],
            cta_label="Open Organizer Dashboard",
            cta_url=app_url,
            footnote="All wedding events, guests, constraints, and seating plans are isolated to your account.",
        )
        text_body = (
            f"Welcome to Shaadi Seating Solver, {name}.\n\n"
            f"Your verified Google account ({email}) and password are now linked.\n"
            f"Open your dashboard: {app_url}\n"
        )
        return subject, html_body, text_body

    if template_name == "password_reset":
        reset_link = str(data.get("reset_link") or "")
        subject = "Reset your Shaadi Seating Solver password"
        html_body = _render_layout(
            badge="Account Security",
            heading="Password reset request",
            intro="We received a request to set a new password for your Shaadi Seating Solver organizer account. Use the secure link below to choose a new password.",
            detail_rows=[("Security Notice", "Single-use Firebase recovery link")],
            cta_label="Reset Password",
            cta_url=reset_link,
            footnote="If you did not request a password reset, you can safely ignore this email. Your existing password remains unchanged.",
        )
        text_body = (
            "Password reset request for Shaadi Seating Solver.\n\n"
            f"Open this link to choose a new password:\n{reset_link}\n\n"
            "If you did not request this, you can safely ignore this email.\n"
        )
        return subject, html_body, text_body

    if template_name == "password_changed":
        name = _plain_text(data.get("organizer_name") or "Organizer", 80)
        subject = "Your Shaadi Seating Solver password was updated"
        html_body = _render_layout(
            badge="Security Confirmation",
            heading="Password updated successfully",
            intro=f"Hi {name}, your password has been updated. Both Google Sign-In and your new email/password login continue to access your existing wedding plans.",
            detail_rows=[("Account Status", "Active & Verified")],
            cta_label="Return to Sign In",
            cta_url=app_url,
            footnote="If you did not make this change, sign in with Google immediately and reset your password.",
        )
        text_body = (
            f"Hi {name}, your Shaadi Seating Solver password was updated successfully.\n\n"
            f"Sign in here: {app_url}\n"
        )
        return subject, html_body, text_body

    if template_name == "event_created":
        ev_name = _plain_text(data.get("event_name") or "Wedding Event", 120)
        ev_date = _plain_text(data.get("event_date") or "", 40)
        venue = _plain_text(data.get("venue") or "Main Venue", 120)
        cap = _plain_text(data.get("target_capacity") or 420, 20)
        subject = f"Event created: {ev_name}"
        html_body = _render_layout(
            badge="New Wedding Event",
            heading=ev_name,
            intro="Your wedding workspace is ready in DynamoDB. Add guests, configure warm/accessible tables, and run OR-Tools CP-SAT optimization when ready.",
            detail_rows=[("Event Date", ev_date), ("Venue", venue), ("Target Capacity", f"{cap} seats")],
            cta_label="Manage Event",
            cta_url=app_url,
        )
        text_body = f"Event created: {ev_name}\nDate: {ev_date}\nVenue: {venue}\nCapacity: {cap} seats\nOpen: {app_url}\n"
        return subject, html_body, text_body

    if template_name == "optimization_completed":
        ev_name = _plain_text(data.get("event_name") or "Wedding Event", 120)
        ver = _plain_text(data.get("plan_version") or 1, 20)
        status = _plain_text(data.get("solver_status") or "FEASIBLE", 40)
        score = _plain_text(data.get("satisfaction_score") or "0.0", 20)
        seated = _plain_text(data.get("seated_count") or 0, 20)
        subject = f"Seating Plan v{ver} ready — {ev_name}"
        html_body = _render_layout(
            badge="Optimization Complete",
            heading=f"Plan v{ver} is ready for review",
            intro=f"OR-Tools CP-SAT finished computing a seating arrangement for {ev_name} with zero unverified rule overrides.",
            detail_rows=[
                ("Solver Status", status),
                ("Guests Seated", str(seated)),
                ("Satisfaction Score", f"{score}%"),
                ("Mandatory Violations", "0"),
            ],
            cta_label="Preview & Accept Plan",
            cta_url=f"{app_url}/#results",
            footnote="Your accepted seating plan stays untouched until you explicitly approve this version.",
        )
        text_body = (
            f"Seating Plan v{ver} is ready for {ev_name}.\n"
            f"Status: {status} | Guests seated: {seated} | Satisfaction: {score}%\n"
            f"Review in app: {app_url}/#results\n"
        )
        return subject, html_body, text_body

    if template_name == "rsvp_invitation":
        guest_name = _plain_text(data.get("guest_name") or "Guest", 80)
        ev_name = _plain_text(data.get("event_name") or "Winter Wedding Celebration", 120)
        ev_date = _plain_text(data.get("event_date") or "", 40)
        venue = _plain_text(data.get("venue") or "Main Venue", 120)
        subject = f"Invitation & seating preferences — {ev_name}"
        html_body = _render_layout(
            badge="Wedding Invitation",
            heading=f"Dear {guest_name},",
            intro=f"You are warmly invited to {ev_name}. Please let the organizers know your RSVP status, warmth needs, or wheelchair seating requirements so your table is comfortably prepared.",
            detail_rows=[("Event", ev_name), ("Date", ev_date), ("Venue", venue)],
            footnote="Seating preferences can be updated anytime prior to final table confirmation.",
        )
        text_body = f"Dear {guest_name},\n\nYou are invited to {ev_name} on {ev_date} at {venue}.\nPlease share any warmth or accessibility seating needs with the organizers.\n"
        return subject, html_body, text_body

    if template_name == "arrangement_updated":
        ev_name = _plain_text(data.get("event_name") or "Wedding Event", 120)
        ver = _plain_text(data.get("plan_version") or 1, 20)
        preserved = _plain_text(data.get("preserved_pct") or "100.0", 20)
        moved = _plain_text(data.get("moved_guests") or 0, 20)
        summary = _plain_text(data.get("change_summary") or "Seating updated", 240)
        subject = f"Seating arrangement updated (Plan v{ver}) — {ev_name}"
        html_body = _render_layout(
            badge="Arrangement Updated",
            heading=f"Plan v{ver} published",
            intro=summary,
            detail_rows=[
                ("Event", ev_name),
                ("Seats Preserved", f"{preserved}%"),
                ("Guests Moved", str(moved)),
            ],
            cta_label="View Seating Diff",
            cta_url=f"{app_url}/#history",
        )
        text_body = (
            f"Seating arrangement updated for {ev_name} (Plan v{ver}).\n"
            f"{summary}\nSeats preserved: {preserved}% | Guests moved: {moved}\n"
            f"View history: {app_url}/#history\n"
        )
        return subject, html_body, text_body

    if template_name == "final_plan_confirmation":
        ev_name = _plain_text(data.get("event_name") or "Wedding Event", 120)
        ver = _plain_text(data.get("plan_version") or 1, 20)
        confirmed = _plain_text(data.get("confirmed_count") or 0, 20)
        score = _plain_text(data.get("satisfaction_score") or "0.0", 20)
        subject = f"Final seating plan confirmed (v{ver}) — {ev_name}"
        html_body = _render_layout(
            badge="Final Confirmation",
            heading=f"Plan v{ver} confirmed for {ev_name}",
            intro="Your active wedding seating plan has been confirmed and saved as an auditable snapshot in DynamoDB.",
            detail_rows=[
                ("Active Plan Version", f"v{ver}"),
                ("Confirmed Guests", str(confirmed)),
                ("Satisfaction Score", f"{score}%"),
                ("Mandatory Violations", "0"),
            ],
            cta_label="Open Interactive Planner",
            cta_url=f"{app_url}/#planner",
        )
        text_body = (
            f"Final seating plan v{ver} confirmed for {ev_name}.\n"
            f"Confirmed guests: {confirmed} | Satisfaction: {score}% | Mandatory violations: 0\n"
            f"Open planner: {app_url}/#planner\n"
        )
        return subject, html_body, text_body

    if template_name == "wedding_invitation_full":
        recipient_label = _plain_text(data.get("recipient_label") or "Honored Guest", 120)
        ev_name = _plain_text(data.get("event_name") or "Winter Wedding Celebration", 120)
        ev_date = _plain_text(data.get("event_date") or "", 40)
        ev_time = _plain_text(data.get("event_time") or "6:30 PM IST", 60)
        venue_addr = _plain_text(data.get("venue_address") or data.get("venue") or "Main Venue", 240)
        organizer_name = _plain_text(data.get("organizer_name") or "Wedding Hosts", 120)
        custom_msg = _plain_text(
            data.get("custom_message")
            or "We are delighted to celebrate this winter evening together with you.",
            600,
        )
        arrival_note = _plain_text(
            data.get("arrival_instructions")
            or "Please arrive 30 minutes prior to the ceremony. Our welcome desk will guide you to your table.",
            500,
        )
        rsvp_summary = _plain_text(data.get("rsvp_summary") or "Confirmed", 160)
        is_finalized = bool(data.get("is_finalized", True))
        inline_cid = data.get("inline_image_cid")
        has_custom_attachment = bool(data.get("has_custom_attachment"))
        raw_rows = data.get("seating_rows") or []

        draft_banner_html = ""
        draft_banner_text = ""
        if not is_finalized:
            draft_banner_html = (
                '<div style="margin:0 0 16px;padding:10px 12px;border-radius:6px;background-color:#FDF3E7;'
                'border:1px solid #E7C397;color:#7A4E16;font-size:12px;">'
                "<strong>Preview Notice:</strong> This invitation is previewing draft/unfinalized seating. "
                "Finalize your seating plan before sending official guest invitations.</div>"
            )
            draft_banner_text = "[PREVIEW ONLY — SEATING PLAN NOT YET FINALIZED]\n\n"

        seating_rows_html = ""
        seating_rows_text = []
        for row in raw_rows:
            gname = _safe_text(row.get("guest_name") or "Guest", 100)
            tname = _safe_text(row.get("table_name") or "Assigned at reception", 80)
            zone = _safe_text(row.get("zone") or "Main Hall", 80)
            access_note = _plain_text(row.get("arrival_hint") or "", 120)
            seating_rows_html += f"""
            <tr>
              <td style="padding:8px 6px;border-bottom:1px solid #E3E6DE;font-size:13px;color:#29352D;">{gname}</td>
              <td style="padding:8px 6px;border-bottom:1px solid #E3E6DE;font-size:13px;font-weight:600;color:#29352D;">{tname}</td>
              <td style="padding:8px 6px;border-bottom:1px solid #E3E6DE;font-size:12px;color:#5D6B62;">{zone}</td>
            </tr>"""
            line = f"  - {_plain_text(row.get('guest_name') or 'Guest', 80)}: {_plain_text(row.get('table_name') or 'Reception Desk', 60)} ({_plain_text(row.get('zone') or 'Main Hall', 60)})"
            if access_note:
                line += f" — {access_note}"
            seating_rows_text.append(line)

        if not seating_rows_html:
            seating_rows_html = (
                '<tr><td colspan="3" style="padding:10px 6px;font-size:13px;color:#5D6B62;">'
                "Your table assignment will be confirmed at the welcome desk.</td></tr>"
            )
            seating_rows_text.append("  - Table assignment available at the welcome desk.")

        seating_block_html = f"""
        {draft_banner_html}
        <p style="margin:0 0 14px;font-size:14px;line-height:1.6;color:#29352D;">{_safe_text(custom_msg, 600)}</p>
        {"<div style='margin:0 0 18px;text-align:center;'><img src='cid:" + _safe_text(inline_cid, 60) + "' alt='Wedding Invitation Card' style='max-width:100%;height:auto;border-radius:8px;border:1px solid #E3E6DE;' /></div>" if inline_cid else ""}
        {"<p style='margin:0 0 14px;font-size:12px;color:#5D6B62;'>Your personalized invitation card is attached with this message.</p>" if has_custom_attachment and not inline_cid else ""}
        <div style="margin:18px 0;padding:14px;background-color:#F7F6F0;border:1px solid #E3E6DE;border-radius:8px;">
          <p style="margin:0 0 8px;font-size:12px;font-weight:700;letter-spacing:0.04em;text-transform:uppercase;color:#657C68;">
            Reserved Seating Details
          </p>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;">
            <thead>
              <tr>
                <th align="left" style="padding:6px;border-bottom:1px solid #CBD2C4;font-size:11px;text-transform:uppercase;color:#5D6B62;">Guest</th>
                <th align="left" style="padding:6px;border-bottom:1px solid #CBD2C4;font-size:11px;text-transform:uppercase;color:#5D6B62;">Table</th>
                <th align="left" style="padding:6px;border-bottom:1px solid #CBD2C4;font-size:11px;text-transform:uppercase;color:#5D6B62;">Seating Area</th>
              </tr>
            </thead>
            <tbody>{seating_rows_html}</tbody>
          </table>
        </div>"""

        subject = f"You are invited: {ev_name}"
        html_body = _render_layout(
            badge="Wedding Invitation",
            heading=f"Dear {recipient_label},",
            intro=f"You are warmly invited to join {organizer_name} for {ev_name}.",
            detail_rows=[
                ("Event", ev_name),
                ("Date & Time", f"{ev_date} · {ev_time}" if ev_date else ev_time),
                ("Venue Address", venue_addr),
                ("Host / Organizer", organizer_name),
                ("RSVP Status", rsvp_summary),
            ],
            footnote=arrival_note,
        ).replace(
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:18px 0 20px;border-collapse:collapse;">',
            f'{seating_block_html}<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:18px 0 20px;border-collapse:collapse;">',
            1,
        )
        text_body = (
            f"{draft_banner_text}"
            f"Dear {recipient_label},\n\n"
            f"You are warmly invited to {ev_name}, hosted by {organizer_name}.\n\n"
            f"{custom_msg}\n\n"
            f"Event Details:\n"
            f"- Date & Time: {ev_date} {ev_time}\n"
            f"- Venue: {venue_addr}\n"
            f"- RSVP Status: {rsvp_summary}\n\n"
            f"Reserved Seating:\n"
            + "\n".join(seating_rows_text)
            + f"\n\nArrival Note: {arrival_note}\n"
        )
        return subject, html_body, text_body

    raise ValueError(f"Unknown email template '{template_name}'.")


TEMPLATE_NAMES = (
    "welcome",
    "password_reset",
    "password_changed",
    "event_created",
    "optimization_completed",
    "rsvp_invitation",
    "arrangement_updated",
    "final_plan_confirmation",
    "wedding_invitation_full",
)
