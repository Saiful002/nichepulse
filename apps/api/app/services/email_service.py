"""Provider-independent transactional email service (Mailpit / Resend / Console)."""

import base64
import html
import logging
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailDispatchResult:
    accepted: bool
    provider: str
    message_id: str | None = None
    detail: str | None = None


@dataclass(frozen=True)
class CapturedEmail:
    to_email: str
    subject: str
    text_body: str
    html_body: str
    attachment_names: tuple[str, ...] = field(default_factory=tuple)


class EmailService:
    """Supports Mailpit SMTP in dev, Resend in prod, and in-memory capture in tests."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.outbox: list[CapturedEmail] = []

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        attachments: list[tuple[str, bytes, str]] | None = None,
    ) -> EmailDispatchResult:
        """Dispatch an email via the configured provider without failing silently."""
        att_list = attachments or []
        if self.settings.app_env == "test" or self.settings.email_provider == "console":
            self.outbox.append(
                CapturedEmail(
                    to_email=to_email,
                    subject=subject,
                    text_body=text_body,
                    html_body=html_body,
                    attachment_names=tuple(a[0] for a in att_list),
                )
            )
            logger.info("Email captured in local/test transport for subject=%s", subject)
            return EmailDispatchResult(accepted=True, provider="console")

        if self.settings.email_provider == "resend":
            return self._send_via_resend(
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                attachments=att_list,
            )

        return self._send_via_smtp(
            to_email=to_email,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            attachments=att_list,
        )

    def _send_via_smtp(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        attachments: list[tuple[str, bytes, str]] | None = None,
    ) -> EmailDispatchResult:
        provider = self.settings.email_provider
        host = self.settings.smtp_host
        port = self.settings.smtp_port
        username = self.settings.smtp_username.strip()
        password = self.settings.smtp_password.strip()
        use_tls = self.settings.smtp_use_tls
        use_ssl = self.settings.smtp_use_ssl

        if provider == "gmail":
            if host in ("", "mailpit", "localhost", "127.0.0.1"):
                host = "smtp.gmail.com"
            if port == 1025:
                port = 465 if use_ssl else 587
            if not username or not password:
                logger.error("SMTP_USERNAME or SMTP_PASSWORD is missing for gmail provider.")
                return EmailDispatchResult(
                    accepted=False,
                    provider="gmail",
                    detail="Gmail SMTP credentials are not configured.",
                )

        sender = self.settings.email_from
        if provider == "gmail" and (not sender or sender.endswith("@example.com")):
            sender = username

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = f"{self.settings.app_name} <{sender}>" if "<" not in sender else sender
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        for filename, content_bytes, mime_type in attachments or []:
            maintype, _, subtype = mime_type.partition("/")
            msg.add_attachment(
                content_bytes,
                maintype=maintype or "application",
                subtype=subtype or "pdf",
                filename=filename,
            )

        try:
            if provider == "mailpit":
                with smtplib.SMTP(host, port, timeout=10) as smtp:
                    smtp.send_message(msg)
            elif use_ssl:
                with smtplib.SMTP_SSL(host, port, timeout=15) as smtp:
                    if username and password:
                        smtp.login(username, password)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=15) as smtp:
                    smtp.ehlo()
                    if use_tls or provider == "gmail":
                        smtp.starttls()
                        smtp.ehlo()
                    if username and password:
                        smtp.login(username, password)
                    smtp.send_message(msg)

            logger.info("Email accepted by SMTP (%s:%s) subject=%s", host, port, subject)
            return EmailDispatchResult(accepted=True, provider=provider)
        except smtplib.SMTPAuthenticationError:
            logger.error("SMTP authentication failed for provider=%s host=%s", provider, host)
            return EmailDispatchResult(
                accepted=False,
                provider=provider,
                detail="SMTP authentication failed. Verify SMTP_USERNAME and Gmail App Password.",
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("SMTP email dispatch failed (%s): %s", provider, type(exc).__name__)
            return EmailDispatchResult(
                accepted=False,
                provider=provider,
                detail="Email transport unavailable.",
            )

    def _send_via_resend(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        attachments: list[tuple[str, bytes, str]] | None = None,
    ) -> EmailDispatchResult:
        if not self.settings.resend_api_key:
            logger.error("RESEND_API_KEY is missing for resend email provider.")
            return EmailDispatchResult(
                accepted=False,
                provider="resend",
                detail="Resend API key not configured.",
            )
        try:
            body_json: dict[str, object] = {
                "from": self.settings.email_from,
                "to": [to_email],
                "subject": subject,
                "text": text_body,
                "html": html_body,
            }
            if attachments:
                body_json["attachments"] = [
                    {
                        "filename": fname,
                        "content": base64.b64encode(data).decode("ascii"),
                    }
                    for fname, data, _mime in attachments
                ]
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self.settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json=body_json,
                timeout=15.0,
            )
            if response.status_code in (200, 201, 202):
                data = response.json()
                return EmailDispatchResult(
                    accepted=True,
                    provider="resend",
                    message_id=data.get("id"),
                )
            logger.error("Resend API returned HTTP %s", response.status_code)
            return EmailDispatchResult(
                accepted=False,
                provider="resend",
                detail=f"Provider returned HTTP {response.status_code}",
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Resend email dispatch failed: %s", type(exc).__name__)
            return EmailDispatchResult(
                accepted=False,
                provider="resend",
                detail="Email provider request failed.",
            )

    def send_verification_email(
        self, *, to_email: str, full_name: str, token: str
    ) -> EmailDispatchResult:
        link = f"{self.settings.frontend_url.rstrip('/')}/verify-email?token={token}"
        safe_name = html.escape(full_name)
        subject = "Verify your SignalIntel email address"
        text_body = (
            f"Hi {full_name},\n\n"
            f"Please verify your SignalIntel email address by opening this link:\n{link}\n\n"
            f"This link expires in {self.settings.email_verification_expire_hours} hours.\n"
            "If you did not create a SignalIntel account, you can safely ignore this email."
        )
        html_body = (
            f"<p>Hi {safe_name},</p>"
            "<p>Welcome to <strong>SignalIntel</strong>. Please confirm your email address:</p>"
            f'<p><a href="{link}">Verify Email Address</a></p>'
            f"<p>This link expires in {self.settings.email_verification_expire_hours} hours.</p>"
        )
        return self.send(
            to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
        )

    def send_password_reset_email(
        self, *, to_email: str, full_name: str, token: str
    ) -> EmailDispatchResult:
        link = f"{self.settings.frontend_url.rstrip('/')}/reset-password?token={token}"
        safe_name = html.escape(full_name)
        subject = "Reset your SignalIntel password"
        text_body = (
            f"Hi {full_name},\n\n"
            f"We received a request to reset your SignalIntel password:\n{link}\n\n"
            f"This link expires in {self.settings.password_reset_expire_minutes} minutes.\n"
            "If you did not request a password reset, you can safely ignore this email."
        )
        html_body = (
            f"<p>Hi {safe_name},</p>"
            "<p>Use the link below to set a new SignalIntel password:</p>"
            f'<p><a href="{link}">Reset Password</a></p>'
            f"<p>This link expires in {self.settings.password_reset_expire_minutes} minutes.</p>"
        )
        return self.send(
            to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
        )

    def send_invitation_email(
        self,
        *,
        to_email: str,
        organization_name: str,
        inviter_name: str,
        role: str,
        token: str,
    ) -> EmailDispatchResult:
        link = f"{self.settings.frontend_url.rstrip('/')}/accept-invitation?token={token}"
        safe_org = html.escape(organization_name)
        safe_inviter = html.escape(inviter_name)
        safe_role = html.escape(role)
        subject = f"You're invited to join {organization_name} on SignalIntel"
        text_body = (
            f"{inviter_name} invited you to join {organization_name} on SignalIntel "
            f"as a {role}.\n\n"
            f"Accept your invitation here:\n{link}\n\n"
            f"This invitation expires in {self.settings.invitation_expire_hours} hours."
        )
        html_body = (
            f"<p><strong>{safe_inviter}</strong> invited you to join "
            f"<strong>{safe_org}</strong> on SignalIntel as <strong>{safe_role}</strong>.</p>"
            f'<p><a href="{link}">Accept Invitation</a></p>'
            f"<p>This invitation expires in {self.settings.invitation_expire_hours} hours.</p>"
        )
        return self.send(
            to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
        )

    def send_password_changed_notification(
        self, *, to_email: str, full_name: str
    ) -> EmailDispatchResult:
        safe_name = html.escape(full_name)
        subject = "Your SignalIntel password was changed"
        text_body = (
            f"Hi {full_name},\n\n"
            "Your SignalIntel password was recently changed and existing sessions were signed out.\n"
            "If you did not perform this action, reset your password immediately."
        )
        html_body = (
            f"<p>Hi {safe_name},</p>"
            "<p>Your SignalIntel password was changed and prior active sessions were signed out.</p>"
            "<p>If you did not make this change, reset your password immediately.</p>"
        )
        return self.send(
            to_email=to_email, subject=subject, text_body=text_body, html_body=html_body
        )


_shared_email_service: EmailService | None = None


def get_email_service(settings: Settings) -> EmailService:
    """Return an EmailService bound to the active settings while preserving test outbox."""
    global _shared_email_service
    if _shared_email_service is None:
        _shared_email_service = EmailService(settings)
    else:
        _shared_email_service.settings = settings
    return _shared_email_service
