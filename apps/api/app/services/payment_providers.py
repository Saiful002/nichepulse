"""Provider-independent PaymentProvider interface, MockProvider & StripeProvider (M07.06, M07.43-44)."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.core.config import Settings


@dataclass(frozen=True)
class ProviderCustomerResult:
    provider_customer_id: str


@dataclass(frozen=True)
class ProviderCheckoutResult:
    provider_session_id: str
    checkout_url: str
    expires_at: datetime | None = None


@dataclass(frozen=True)
class ProviderPortalResult:
    portal_url: str


@dataclass(frozen=True)
class ProviderSubscriptionSnapshot:
    provider_subscription_id: str
    provider_status: str
    normalized_status: str
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False


@dataclass(frozen=True)
class NormalizedWebhookEvent:
    provider: str
    provider_event_id: str
    raw_event_type: str
    normalized_type: str
    environment: str
    organization_id: str | None = None
    provider_customer_id: str | None = None
    provider_subscription_id: str | None = None
    provider_session_id: str | None = None
    plan_code: str | None = None
    amount_minor: int = 0
    currency: str = "USD"
    provider_invoice_id: str | None = None
    provider_payment_id: str | None = None
    invoice_number: str | None = None
    invoice_url: str | None = None
    pdf_url: str | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    failure_reason: str | None = None
    refund_amount_minor: int = 0
    dispute_status: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)


STRIPE_STATUS_MAP: dict[str, str] = {
    "incomplete": "pending",
    "incomplete_expired": "expired",
    "trialing": "trialing",
    "active": "active",
    "past_due": "past_due",
    "unpaid": "unpaid",
    "paused": "paused",
    "canceled": "cancelled",
}


class PaymentProvider(ABC):
    """Provider-independent billing adapter boundary."""

    provider_name: str

    @abstractmethod
    def create_customer(
        self, *, organization_id: uuid.UUID, email: str, name: str
    ) -> ProviderCustomerResult: ...

    @abstractmethod
    def create_checkout_session(
        self,
        *,
        organization_id: uuid.UUID,
        provider_customer_id: str,
        provider_price_id: str,
        plan_code: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> ProviderCheckoutResult: ...

    @abstractmethod
    def create_billing_portal_session(
        self, *, provider_customer_id: str, return_url: str
    ) -> ProviderPortalResult: ...

    @abstractmethod
    def update_subscription(
        self, *, provider_subscription_id: str, new_provider_price_id: str, proration: bool = True
    ) -> ProviderSubscriptionSnapshot: ...

    @abstractmethod
    def cancel_subscription(
        self, *, provider_subscription_id: str, at_period_end: bool = True
    ) -> ProviderSubscriptionSnapshot: ...

    @abstractmethod
    def reactivate_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot: ...

    @abstractmethod
    def retrieve_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot: ...

    @abstractmethod
    def verify_and_normalize_webhook(
        self, *, raw_body: bytes, signature_header: str | None
    ) -> NormalizedWebhookEvent: ...


class MockPaymentProvider(PaymentProvider):
    """Deterministic sandbox/development payment provider (blocked in production)."""

    provider_name = "mock"

    def __init__(self, settings: Settings) -> None:
        if settings.is_production and settings.billing_enabled:
            raise RuntimeError("MockPaymentProvider cannot be instantiated in production.")
        self.settings = settings

    def create_customer(
        self, *, organization_id: uuid.UUID, email: str, name: str
    ) -> ProviderCustomerResult:
        return ProviderCustomerResult(provider_customer_id=f"cus_mock_{organization_id.hex[:12]}")

    def create_checkout_session(
        self,
        *,
        organization_id: uuid.UUID,
        provider_customer_id: str,
        provider_price_id: str,
        plan_code: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> ProviderCheckoutResult:
        sess_id = f"cs_mock_{uuid.uuid4().hex[:16]}"
        sep = "&" if "?" in success_url else "?"
        url = f"{success_url}{sep}session_id={sess_id}&plan={plan_code}&mock=1"
        return ProviderCheckoutResult(
            provider_session_id=sess_id,
            checkout_url=url,
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )

    def create_billing_portal_session(
        self, *, provider_customer_id: str, return_url: str
    ) -> ProviderPortalResult:
        sep = "&" if "?" in return_url else "?"
        return ProviderPortalResult(
            portal_url=f"{return_url}{sep}portal=mock&customer={provider_customer_id}"
        )

    def update_subscription(
        self, *, provider_subscription_id: str, new_provider_price_id: str, proration: bool = True
    ) -> ProviderSubscriptionSnapshot:
        now = datetime.now(UTC)
        return ProviderSubscriptionSnapshot(
            provider_subscription_id=provider_subscription_id,
            provider_status="active",
            normalized_status="active",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
            cancel_at_period_end=False,
        )

    def cancel_subscription(
        self, *, provider_subscription_id: str, at_period_end: bool = True
    ) -> ProviderSubscriptionSnapshot:
        now = datetime.now(UTC)
        return ProviderSubscriptionSnapshot(
            provider_subscription_id=provider_subscription_id,
            provider_status="active" if at_period_end else "canceled",
            normalized_status="cancellation_scheduled" if at_period_end else "cancelled",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
            cancel_at_period_end=at_period_end,
        )

    def reactivate_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot:
        now = datetime.now(UTC)
        return ProviderSubscriptionSnapshot(
            provider_subscription_id=provider_subscription_id,
            provider_status="active",
            normalized_status="active",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
            cancel_at_period_end=False,
        )

    def retrieve_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot:
        now = datetime.now(UTC)
        return ProviderSubscriptionSnapshot(
            provider_subscription_id=provider_subscription_id,
            provider_status="active",
            normalized_status="active",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )

    def sign_mock_payload(self, raw_body: bytes) -> str:
        secret = (self.settings.stripe_webhook_secret or self.settings.jwt_secret_key).encode(
            "utf-8"
        )
        return hmac.new(secret, raw_body, hashlib.sha256).hexdigest()

    def verify_and_normalize_webhook(
        self, *, raw_body: bytes, signature_header: str | None
    ) -> NormalizedWebhookEvent:
        expected = self.sign_mock_payload(raw_body)
        if not signature_header or not hmac.compare_digest(signature_header.strip(), expected):
            raise ValueError("Invalid mock webhook signature.")
        payload = json.loads(raw_body.decode("utf-8"))
        raw_type = str(payload.get("type", ""))
        type_map = {
            "checkout.session.completed": "subscription_activated",
            "invoice.paid": "payment_succeeded",
            "invoice.payment_failed": "payment_failed",
            "customer.subscription.updated": "subscription_updated",
            "customer.subscription.deleted": "subscription_cancelled",
            "customer.subscription.trial_will_end": "trial_ending",
            "charge.refunded": "refund_recorded",
            "charge.dispute.created": "dispute_opened",
        }
        data = payload.get("data", {}) or {}
        now = datetime.now(UTC)
        return NormalizedWebhookEvent(
            provider="mock",
            provider_event_id=str(payload.get("id") or f"evt_mock_{uuid.uuid4().hex[:12]}"),
            raw_event_type=raw_type,
            normalized_type=type_map.get(raw_type, raw_type),
            environment=str(payload.get("environment") or self.settings.billing_mode),
            organization_id=data.get("organization_id"),
            provider_customer_id=data.get("provider_customer_id"),
            provider_subscription_id=data.get("provider_subscription_id"),
            provider_session_id=data.get("provider_session_id"),
            plan_code=data.get("plan_code"),
            amount_minor=int(data.get("amount_minor") or 0),
            currency=str(data.get("currency") or "USD").upper(),
            provider_invoice_id=data.get("provider_invoice_id"),
            provider_payment_id=data.get("provider_payment_id"),
            invoice_number=data.get("invoice_number"),
            invoice_url=data.get("invoice_url"),
            pdf_url=data.get("pdf_url"),
            period_start=now,
            period_end=now + timedelta(days=30),
            failure_reason=data.get("failure_reason"),
            refund_amount_minor=int(data.get("refund_amount_minor") or 0),
            dispute_status=data.get("dispute_status"),
            raw_payload=payload,
        )


class StripePaymentProvider(PaymentProvider):
    """Official Stripe Python SDK adapter (sandbox/live mode via environment variables)."""

    provider_name = "stripe"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        if not settings.stripe_secret_key:
            raise ValueError("STRIPE_SECRET_KEY must be configured to use StripePaymentProvider.")
        import stripe  # noqa: PLC0415

        self._stripe = stripe
        self._stripe.api_key = settings.stripe_secret_key

    def create_customer(
        self, *, organization_id: uuid.UUID, email: str, name: str
    ) -> ProviderCustomerResult:
        cust = self._stripe.Customer.create(
            email=email,
            name=name,
            metadata={"organization_id": str(organization_id)},
        )
        return ProviderCustomerResult(provider_customer_id=str(cust["id"]))

    def create_checkout_session(
        self,
        *,
        organization_id: uuid.UUID,
        provider_customer_id: str,
        provider_price_id: str,
        plan_code: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> ProviderCheckoutResult:
        sess = self._stripe.checkout.Session.create(
            customer=provider_customer_id,
            mode="subscription",
            line_items=[{"price": provider_price_id, "quantity": 1}],
            success_url=success_url,
            cancel_url=cancel_url,
            metadata={"organization_id": str(organization_id), "plan_code": plan_code},
            idempotency_key=idempotency_key,
        )
        exp = datetime.fromtimestamp(sess["expires_at"], tz=UTC) if sess.get("expires_at") else None
        return ProviderCheckoutResult(
            provider_session_id=str(sess["id"]),
            checkout_url=str(sess["url"]),
            expires_at=exp,
        )

    def create_billing_portal_session(
        self, *, provider_customer_id: str, return_url: str
    ) -> ProviderPortalResult:
        portal = self._stripe.billing_portal.Session.create(
            customer=provider_customer_id, return_url=return_url
        )
        return ProviderPortalResult(portal_url=str(portal["url"]))

    def update_subscription(
        self, *, provider_subscription_id: str, new_provider_price_id: str, proration: bool = True
    ) -> ProviderSubscriptionSnapshot:
        sub = self._stripe.Subscription.retrieve(provider_subscription_id)
        item_id = sub["items"]["data"][0]["id"]
        updated = self._stripe.Subscription.modify(
            provider_subscription_id,
            items=[{"id": item_id, "price": new_provider_price_id}],
            proration_behavior="create_prorations" if proration else "none",
        )
        return self._to_snapshot(updated)

    def cancel_subscription(
        self, *, provider_subscription_id: str, at_period_end: bool = True
    ) -> ProviderSubscriptionSnapshot:
        if at_period_end:
            sub = self._stripe.Subscription.modify(
                provider_subscription_id, cancel_at_period_end=True
            )
        else:
            sub = self._stripe.Subscription.cancel(provider_subscription_id)
        return self._to_snapshot(sub)

    def reactivate_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot:
        sub = self._stripe.Subscription.modify(provider_subscription_id, cancel_at_period_end=False)
        return self._to_snapshot(sub)

    def retrieve_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot:
        sub = self._stripe.Subscription.retrieve(provider_subscription_id)
        return self._to_snapshot(sub)

    def _to_snapshot(self, sub: dict[str, Any]) -> ProviderSubscriptionSnapshot:
        raw_st = str(sub.get("status", "incomplete"))
        norm = STRIPE_STATUS_MAP.get(raw_st, "pending")
        if sub.get("cancel_at_period_end") and norm == "active":
            norm = "cancellation_scheduled"
        p_start = (
            datetime.fromtimestamp(sub["current_period_start"], tz=UTC)
            if sub.get("current_period_start")
            else None
        )
        p_end = (
            datetime.fromtimestamp(sub["current_period_end"], tz=UTC)
            if sub.get("current_period_end")
            else None
        )
        return ProviderSubscriptionSnapshot(
            provider_subscription_id=str(sub["id"]),
            provider_status=raw_st,
            normalized_status=norm,
            current_period_start=p_start,
            current_period_end=p_end,
            cancel_at_period_end=bool(sub.get("cancel_at_period_end")),
        )

    def verify_and_normalize_webhook(
        self, *, raw_body: bytes, signature_header: str | None
    ) -> NormalizedWebhookEvent:
        if not self.settings.stripe_webhook_secret:
            raise ValueError("STRIPE_WEBHOOK_SECRET is not configured.")
        if not signature_header:
            raise ValueError("Missing Stripe-Signature header.")
        event = self._stripe.Webhook.construct_event(
            payload=raw_body,
            sig_header=signature_header,
            secret=self.settings.stripe_webhook_secret,
        )
        raw_type = str(event["type"])
        obj = event["data"]["object"]
        meta = obj.get("metadata") or {}
        type_map = {
            "checkout.session.completed": "subscription_activated",
            "invoice.paid": "payment_succeeded",
            "invoice.payment_failed": "payment_failed",
            "customer.subscription.updated": "subscription_updated",
            "customer.subscription.deleted": "subscription_cancelled",
            "customer.subscription.trial_will_end": "trial_ending",
            "charge.refunded": "refund_recorded",
            "charge.dispute.created": "dispute_opened",
        }
        return NormalizedWebhookEvent(
            provider="stripe",
            provider_event_id=str(event["id"]),
            raw_event_type=raw_type,
            normalized_type=type_map.get(raw_type, raw_type),
            environment="live" if event.get("livemode") else "test",
            organization_id=meta.get("organization_id"),
            provider_customer_id=obj.get("customer"),
            provider_subscription_id=obj.get("subscription")
            or (obj.get("id") if "subscription" in raw_type else None),
            provider_session_id=obj.get("id") if raw_type.startswith("checkout.") else None,
            plan_code=meta.get("plan_code"),
            amount_minor=int(
                obj.get("amount_paid") or obj.get("amount_total") or obj.get("amount") or 0
            ),
            currency=str(obj.get("currency") or "USD").upper(),
            provider_invoice_id=(
                obj.get("id") if raw_type.startswith("invoice.") else obj.get("invoice")
            ),
            provider_payment_id=obj.get("payment_intent") or obj.get("charge") or obj.get("id"),
            invoice_number=obj.get("number"),
            invoice_url=obj.get("hosted_invoice_url"),
            pdf_url=obj.get("invoice_pdf"),
            refund_amount_minor=int(obj.get("amount_refunded") or 0),
            dispute_status=obj.get("status") if "dispute" in raw_type else None,
            raw_payload={
                "id": event["id"],
                "type": raw_type,
                "livemode": bool(event.get("livemode")),
            },
        )


class PaddlePaymentProvider(PaymentProvider):
    """Paddle Billing (Merchant of Record) adapter — supports Bangladesh + Payoneer payouts."""

    provider_name = "paddle"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base_url = (
            "https://api.paddle.com"
            if settings.billing_mode == "live"
            else "https://sandbox-api.paddle.com"
        )

    def _headers(self) -> dict[str, str]:
        if not self.settings.paddle_api_key:
            raise ValueError("PADDLE_API_KEY must be configured to use PaddlePaymentProvider.")
        return {
            "Authorization": f"Bearer {self.settings.paddle_api_key}",
            "Content-Type": "application/json",
            "Paddle-Version": "1",
        }

    def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        resp = httpx.request(
            method,
            f"{self.base_url}{path}",
            headers=self._headers(),
            json=payload,
            timeout=20.0,
        )
        if resp.status_code >= 400:
            raise ValueError(f"Paddle API error ({resp.status_code}): {resp.text[:250]}")
        return resp.json().get("data", {})

    def create_customer(
        self, *, organization_id: uuid.UUID, email: str, name: str
    ) -> ProviderCustomerResult:
        resp = httpx.post(
            f"{self.base_url}/customers",
            headers=self._headers(),
            json={
                "email": email,
                "name": name,
                "custom_data": {"organization_id": str(organization_id)},
            },
            timeout=20.0,
        )
        if resp.status_code == 409:
            lookup = httpx.get(
                f"{self.base_url}/customers",
                headers=self._headers(),
                params={"email": email},
                timeout=20.0,
            )
            if lookup.status_code == 200:
                items = lookup.json().get("data") or []
                if items:
                    return ProviderCustomerResult(provider_customer_id=str(items[0]["id"]))
        if resp.status_code >= 400:
            raise ValueError(f"Paddle API error ({resp.status_code}): {resp.text[:250]}")
        data = resp.json().get("data", {})
        return ProviderCustomerResult(provider_customer_id=str(data["id"]))

    def create_checkout_session(
        self,
        *,
        organization_id: uuid.UUID,
        provider_customer_id: str,
        provider_price_id: str,
        plan_code: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> ProviderCheckoutResult:
        payload: dict[str, Any] = {
            "customer_id": provider_customer_id,
            "items": [{"price_id": provider_price_id, "quantity": 1}],
            "custom_data": {
                "organization_id": str(organization_id),
                "plan_code": plan_code,
                "idempotency_key": idempotency_key,
            },
        }
        # Paddle rejects unapproved/localhost URLs in `checkout.url`.
        # Omit `checkout` for localhost/HTTP so Paddle uses the Dashboard's Default Payment Link.
        if success_url.startswith("https://") and "localhost" not in success_url and "127.0.0.1" not in success_url:
            payload["checkout"] = {"url": success_url}
        data = self._request("POST", "/transactions", payload)
        checkout_url = (data.get("checkout") or {}).get("url") or success_url
        return ProviderCheckoutResult(
            provider_session_id=str(data["id"]),
            checkout_url=str(checkout_url),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )

    def create_billing_portal_session(
        self, *, provider_customer_id: str, return_url: str
    ) -> ProviderPortalResult:
        data = self._request("POST", f"/customers/{provider_customer_id}/portal-sessions", {})
        urls = data.get("urls") or {}
        general = (urls.get("general") or {}).get("overview") or return_url
        return ProviderPortalResult(portal_url=str(general))

    def _map_status(self, raw_status: str) -> str:
        mapping = {
            "active": "active",
            "trialing": "trialing",
            "past_due": "past_due",
            "paused": "paused",
            "canceled": "cancelled",
        }
        return mapping.get(raw_status.lower(), "pending")

    def _parse_dt(self, val: str | None) -> datetime | None:
        if not val:
            return None
        return datetime.fromisoformat(val.replace("Z", "+00:00"))

    def _to_snapshot(self, data: dict[str, Any]) -> ProviderSubscriptionSnapshot:
        raw_st = str(data.get("status", "pending"))
        sched = data.get("scheduled_change") or {}
        cancel_sched = sched.get("action") == "cancel"
        norm = (
            "cancellation_scheduled"
            if (cancel_sched and raw_st == "active")
            else self._map_status(raw_st)
        )
        period = data.get("current_billing_period") or {}
        return ProviderSubscriptionSnapshot(
            provider_subscription_id=str(data["id"]),
            provider_status=raw_st,
            normalized_status=norm,
            current_period_start=self._parse_dt(period.get("starts_at")),
            current_period_end=self._parse_dt(period.get("ends_at")),
            cancel_at_period_end=cancel_sched,
        )

    def update_subscription(
        self, *, provider_subscription_id: str, new_provider_price_id: str, proration: bool = True
    ) -> ProviderSubscriptionSnapshot:
        data = self._request(
            "PATCH",
            f"/subscriptions/{provider_subscription_id}",
            {
                "items": [{"price_id": new_provider_price_id, "quantity": 1}],
                "proration_billing_mode": "prorated_immediately" if proration else "do_not_bill",
            },
        )
        return self._to_snapshot(data)

    def cancel_subscription(
        self, *, provider_subscription_id: str, at_period_end: bool = True
    ) -> ProviderSubscriptionSnapshot:
        data = self._request(
            "POST",
            f"/subscriptions/{provider_subscription_id}/cancel",
            {"effective_from": "next_billing_period" if at_period_end else "immediately"},
        )
        return self._to_snapshot(data)

    def reactivate_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot:
        data = self._request(
            "PATCH",
            f"/subscriptions/{provider_subscription_id}",
            {"scheduled_change": None},
        )
        return self._to_snapshot(data)

    def retrieve_subscription(
        self, *, provider_subscription_id: str
    ) -> ProviderSubscriptionSnapshot:
        data = self._request("GET", f"/subscriptions/{provider_subscription_id}")
        return self._to_snapshot(data)

    def sign_paddle_payload(self, raw_body: bytes, ts: str | None = None) -> str:
        """Build a valid Paddle-Signature header (ts=...;h1=...) for verification & testing."""
        secret = self.settings.paddle_webhook_secret
        if not secret:
            raise ValueError("PADDLE_WEBHOOK_SECRET is not configured.")
        stamp = ts or str(int(datetime.now(UTC).timestamp()))
        signed_payload = f"{stamp}:".encode("utf-8") + raw_body
        digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        return f"ts={stamp};h1={digest}"

    def verify_and_normalize_webhook(
        self, *, raw_body: bytes, signature_header: str | None
    ) -> NormalizedWebhookEvent:
        secret = self.settings.paddle_webhook_secret
        if not secret:
            raise ValueError("PADDLE_WEBHOOK_SECRET is not configured.")
        if not signature_header:
            raise ValueError("Missing Paddle-Signature header.")

        parts: dict[str, str] = {}
        for item in signature_header.split(";"):
            if "=" in item:
                k, v = item.strip().split("=", 1)
                parts[k.strip()] = v.strip()
        ts = parts.get("ts")
        h1 = parts.get("h1")
        if not ts or not h1:
            raise ValueError("Malformed Paddle-Signature header.")

        expected = hmac.new(
            secret.encode("utf-8"), f"{ts}:".encode("utf-8") + raw_body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(h1, expected):
            raise ValueError("Invalid Paddle webhook signature.")

        payload = json.loads(raw_body.decode("utf-8"))
        raw_type = str(payload.get("event_type", ""))
        data = payload.get("data") or {}
        custom = data.get("custom_data") or {}
        details = data.get("details") or {}
        totals = details.get("totals") or {}
        period = data.get("current_billing_period") or data.get("billing_period") or {}

        type_map = {
            "subscription.activated": "subscription_activated",
            "subscription.created": "subscription_activated",
            "subscription.updated": "subscription_updated",
            "subscription.canceled": "subscription_cancelled",
            "subscription.past_due": "payment_failed",
            "transaction.completed": "payment_succeeded",
            "transaction.paid": "payment_succeeded",
            "transaction.payment_failed": "payment_failed",
            "adjustment.created": "refund_recorded",
        }
        amount_str = totals.get("total") or totals.get("grand_total") or "0"
        try:
            amount_minor = int(amount_str)
        except (TypeError, ValueError):
            amount_minor = 0

        return NormalizedWebhookEvent(
            provider="paddle",
            provider_event_id=str(payload.get("event_id") or f"evt_paddle_{uuid.uuid4().hex[:12]}"),
            raw_event_type=raw_type,
            normalized_type=type_map.get(raw_type, raw_type),
            environment=self.settings.billing_mode,
            organization_id=custom.get("organization_id"),
            provider_customer_id=data.get("customer_id"),
            provider_subscription_id=(
                data.get("subscription_id")
                or (data.get("id") if raw_type.startswith("subscription.") else None)
            ),
            provider_session_id=data.get("id") if raw_type.startswith("transaction.") else None,
            plan_code=custom.get("plan_code"),
            amount_minor=amount_minor,
            currency=str(data.get("currency_code") or "USD").upper(),
            provider_invoice_id=data.get("invoice_id")
            or (data.get("id") if raw_type.startswith("transaction.") else None),
            provider_payment_id=data.get("id") if raw_type.startswith("transaction.") else None,
            invoice_number=data.get("invoice_number"),
            period_start=self._parse_dt(period.get("starts_at")),
            period_end=self._parse_dt(period.get("ends_at")),
            refund_amount_minor=amount_minor if raw_type == "adjustment.created" else 0,
            raw_payload={"event_id": payload.get("event_id"), "event_type": raw_type},
        )


def get_payment_provider(
    settings: Settings, provider_override: str | None = None
) -> PaymentProvider:
    name = (provider_override or settings.billing_provider or "mock").strip().lower()
    if name == "stripe":
        return StripePaymentProvider(settings)
    if name == "paddle":
        return PaddlePaymentProvider(settings)
    return MockPaymentProvider(settings)
