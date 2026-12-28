"""Provider-independent transactional email service (Mailpit / Resend / Console)."""

import html
import logging
import smtplib
from dataclasses import dataclass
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
    ) -> EmailDispatchResult:
        """Dispatch an email via the configured provider without failing silently."""
        if self.settings.app_env == "test" or self.settings.email_provider == "console":
            self.outbox.append(
                CapturedEmail(
                    to_email=to_email,
                    subject=subject,
                    text_body=text_body,
                    html_body=html_body,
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
            )

        return self._send_via_smtp(
            to_email=to_email,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
        )

    def _send_via_smtp(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
    ) -> EmailDispatchResult:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.settings.email_from
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            with smtplib.SMTP(
                self.settings.smtp_host,
                self.settings.smtp_port,
                timeout=5,
            ) as smtp:
                smtp.send_message(msg)
            logger.info("Email accepted by SMTP (%s) subject=%s", self.settings.smtp_host, subject)
            return EmailDispatchResult(accepted=True, provider="mailpit")
        except Exception as exc:  # noqa: BLE001
            logger.error("SMTP email dispatch failed: %s", type(exc).__name__)
            return EmailDispatchResult(
                accepted=False,
                provider="mailpit",
                detail="Email transport unavailable.",
            )

    def _send_via_resend(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
    ) -> EmailDispatchResult:
        if not self.settings.resend_api_key:
            logger.error("RESEND_API_KEY is missing for resend email provider.")
            return EmailDispatchResult(
                accepted=False,
                provider="resend",
                detail="Resend API key not configured.",
            )
        try:
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self.settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": self.settings.email_from,
                    "to": [to_email],
                    "subject": subject,
                    "text": text_body,
                    "html": html_body,
                },
                timeout=10.0,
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
