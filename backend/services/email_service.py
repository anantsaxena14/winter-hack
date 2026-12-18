"""Amazon SES transactional email service with idempotency, rate limiting, and non-blocking safety."""

from __future__ import annotations

import hashlib
import os
import re
import time
from dataclasses import dataclass
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

import boto3
from botocore.exceptions import ClientError

from backend.services.email_templates import render_email_template
from backend.services.observability import log_event, with_backoff


@dataclass
class EmailDeliveryResult:
    status: str  # ACCEPTED_BY_SES | SKIPPED_DUPLICATE | RATE_LIMITED | DISABLED | FAILED
    template_name: str
    ses_message_id: str | None = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "template_name": self.template_name,
            "ses_message_id": self.ses_message_id,
            "note": self.note,
        }


def _recipient_hash(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:16]


class EmailService:
    """Boto3 Amazon SESv2 sender with idempotency, rate limiting, bounded retries, and safe logging."""

    def __init__(
        self,
        store: Any = None,
        ses_client: Any = None,
        sender_email: str | None = None,
        sender_name: str | None = None,
        region_name: str | None = None,
        app_base_url: str | None = None,
        enabled: bool | None = None,
    ) -> None:
        self.store = store
        self.region_name = region_name or os.getenv("SES_REGION") or os.getenv("AWS_REGION") or "ap-southeast-2"
        self.sender_email = (sender_email if sender_email is not None else os.getenv("SES_SENDER_EMAIL", "anantsaxena860@gmail.com")).strip()
        self.sender_name = (sender_name if sender_name is not None else os.getenv("SES_SENDER_NAME", "Shaadi Seating Solver")).strip()
        self.app_base_url = (app_base_url or os.getenv("APP_BASE_URL", "https://main.d1qb2aqi9nou91.amplifyapp.com")).rstrip("/")
        self._ses = ses_client
        self.enabled = (os.getenv("EMAIL_ENABLED", "true").lower() != "false") if enabled is None else enabled

    @property
    def ses(self) -> Any:
        if self._ses is None:
            self._ses = boto3.client("sesv2", region_name=self.region_name)
        return self._ses

    def _from_address(self) -> str:
        if self.sender_name:
            clean_name = self.sender_name.replace('"', "").replace("<", "").replace(">", "")
            return f"{clean_name} <{self.sender_email}>"
        return self.sender_email

    def send_transactional(
        self,
        *,
        to_email: str,
        template_name: str,
        context: dict[str, Any],
        idempotency_key: str | None = None,
        rate_limit_scope: str | None = None,
        rate_limit_max: int = 10,
        rate_limit_window_seconds: int = 900,
        attachments: list[dict[str, Any]] | None = None,
    ) -> EmailDeliveryResult:
        """Render and send a transactional email safely without raising on SES failure."""
        clean_to = to_email.strip()
        if not clean_to or "@" not in clean_to:
            return EmailDeliveryResult(status="FAILED", template_name=template_name, note="Invalid recipient address.")

        if not self.sender_email or (self._ses is None and not self.enabled):
            log_event("info", "email_disabled", template_name=template_name, recipient_hash=_recipient_hash(clean_to))
            return EmailDeliveryResult(status="DISABLED", template_name=template_name, note="SES sender disabled or unconfigured.")

        if self.store is not None and rate_limit_scope:
            allowed = self.store.consume_rate_limit(
                scope=rate_limit_scope,
                key=_recipient_hash(clean_to),
                max_requests=rate_limit_max,
                window_seconds=rate_limit_window_seconds,
            )
            if not allowed:
                log_event("warning", "email_rate_limited", template_name=template_name, scope=rate_limit_scope, recipient_hash=_recipient_hash(clean_to))
                return EmailDeliveryResult(
                    status="RATE_LIMITED",
                    template_name=template_name,
                    note="Rate limit reached; email deferred to protect sender reputation.",
                )

        if self.store is not None and idempotency_key:
            claimed = self.store.claim_email_idempotency(
                idempotency_key=idempotency_key,
                template_name=template_name,
                ttl_seconds=7 * 86400,
            )
            if not claimed:
                log_event("info", "email_skipped_duplicate", template_name=template_name, idempotency_key=idempotency_key)
                return EmailDeliveryResult(
                    status="SKIPPED_DUPLICATE",
                    template_name=template_name,
                    note="Duplicate delivery prevented by idempotency key.",
                )

        merged_ctx = {"app_url": self.app_base_url, **context}
        subject, html_body, text_body = render_email_template(template_name, merged_ctx)

        try:
            if attachments:
                root_msg = MIMEMultipart("related")
                root_msg["Subject"] = subject
                root_msg["From"] = self._from_address()
                root_msg["To"] = clean_to

                alt = MIMEMultipart("alternative")
                alt.attach(MIMEText(text_body, "plain", "utf-8"))
                alt.attach(MIMEText(html_body, "html", "utf-8"))
                root_msg.attach(alt)

                for att in attachments:
                    data = att["data"]
                    ctype = str(att.get("content_type") or "application/octet-stream")
                    fname = str(att.get("filename") or "invitation-card")
                    inline_cid = att.get("inline_cid")
                    if ctype.startswith("image/"):
                        subtype = ctype.split("/", 1)[1]
                        part = MIMEImage(data, _subtype=subtype)
                        if inline_cid:
                            part.add_header("Content-ID", f"<{inline_cid}>")
                            part.add_header("Content-Disposition", "inline", filename=fname)
                        else:
                            part.add_header("Content-Disposition", "attachment", filename=fname)
                    else:
                        part = MIMEApplication(data, _subtype=ctype.split("/", 1)[-1])
                        part.add_header("Content-Disposition", "attachment", filename=fname)
                    root_msg.attach(part)

                content_payload: dict[str, Any] = {"Raw": {"Data": root_msg.as_bytes()}}
            else:
                content_payload = {
                    "Simple": {
                        "Subject": {"Data": subject, "Charset": "UTF-8"},
                        "Body": {
                            "Html": {"Data": html_body, "Charset": "UTF-8"},
                            "Text": {"Data": text_body, "Charset": "UTF-8"},
                        },
                    }
                }

            resp = with_backoff(
                lambda: self.ses.send_email(
                    FromEmailAddress=self._from_address(),
                    Destination={"ToAddresses": [clean_to]},
                    Content=content_payload,
                ),
                max_attempts=3,
                base_delay_s=0.1,
                retryable_codes=("TooManyRequestsException", "Throttling", "LimitExceededException", "ServiceUnavailableException"),
            )
            msg_id = str(resp.get("MessageId") or "")
            if self.store is not None and idempotency_key:
                self.store.update_email_idempotency(idempotency_key, "ACCEPTED_BY_SES", msg_id)
            log_event(
                "info",
                "email_accepted_by_ses",
                template_name=template_name,
                ses_message_id=msg_id,
                recipient_hash=_recipient_hash(clean_to),
            )
            return EmailDeliveryResult(
                status="ACCEPTED_BY_SES",
                template_name=template_name,
                ses_message_id=msg_id,
                note="Message accepted by Amazon SES for dispatch (inbox delivery depends on recipient server / sandbox status).",
            )
        except ClientError as exc:
            err_info = exc.response.get("Error", {})
            err_code = str(err_info.get("Code") or "ClientError")
            raw_msg = str(err_info.get("Message") or "")
            safe_msg = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[recipient]", raw_msg).strip()
            if self.store is not None and idempotency_key:
                self.store.update_email_idempotency(idempotency_key, f"FAILED:{err_code}", None)
            log_event(
                "error",
                "email_delivery_failed",
                template_name=template_name,
                error_code=err_code,
                error_reason=safe_msg[:180],
                recipient_hash=_recipient_hash(clean_to),
            )
            if err_code == "MessageRejected" and ("not verified" in raw_msg.lower() or "sandbox" in raw_msg.lower()):
                note = (
                    f"Amazon SES Sandbox rejected this recipient ({err_code}): this email address is not verified in "
                    f"{self.region_name}. Verify the recipient in AWS SES or request SES Production Access. Core workflow preserved."
                )
            elif safe_msg:
                note = f"SES rejected or failed ({err_code}: {safe_msg[:180]}). Core workflow preserved."
            else:
                note = f"SES rejected or failed ({err_code}). Core workflow preserved."
            return EmailDeliveryResult(
                status="FAILED",
                template_name=template_name,
                note=note,
            )
        except Exception as exc:
            if self.store is not None and idempotency_key:
                self.store.update_email_idempotency(idempotency_key, f"FAILED:{type(exc).__name__}", None)
            log_event(
                "error",
                "email_delivery_exception",
                template_name=template_name,
                error_type=type(exc).__name__,
                recipient_hash=_recipient_hash(clean_to),
            )
            return EmailDeliveryResult(
                status="FAILED",
                template_name=template_name,
                note=f"Unexpected email error ({type(exc).__name__}). Core workflow preserved.",
            )
