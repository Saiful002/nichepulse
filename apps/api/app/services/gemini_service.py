"""Central reusable Google Gemini service using the official google-genai SDK (M03E.09-10)."""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.competitor_discovery import AIUsageLog

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class GeminiServiceError(Exception):
    """Base safe exception for Gemini integration errors."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


@dataclass
class GroundingCitation:
    url: str
    title: str
    reference: str | None = None


@dataclass
class GeminiCallResult:
    text: str
    parsed: BaseModel | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    search_grounding_used: bool = False
    search_queries: list[str] = field(default_factory=list)
    citations: list[GroundingCitation] = field(default_factory=list)
    duration_ms: int = 0
    retry_count: int = 0


def _extract_grounding_metadata(response: object) -> tuple[list[str], list[GroundingCitation]]:
    """Extract search queries and grounding chunk citations from a google-genai response."""
    queries: list[str] = []
    citations: list[GroundingCitation] = []
    seen_urls: set[str] = set()

    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        gm = getattr(cand, "grounding_metadata", None)
        if gm is None:
            continue
        web_queries = getattr(gm, "web_search_queries", None) or []
        for q in web_queries:
            if isinstance(q, str) and q.strip() and q.strip() not in queries:
                queries.append(q.strip())

        chunks = getattr(gm, "grounding_chunks", None) or []
        for idx, chunk in enumerate(chunks):
            web = getattr(chunk, "web", None)
            if web is None:
                continue
            uri = getattr(web, "uri", None) or ""
            title = getattr(web, "title", None) or ""
            if uri and uri not in seen_urls:
                seen_urls.add(uri)
                citations.append(
                    GroundingCitation(
                        url=str(uri)[:1024],
                        title=str(title)[:300],
                        reference=f"grounding_chunk_{idx}",
                    )
                )
    return queries, citations


def _extract_usage(response: object) -> tuple[int | None, int | None]:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return None, None
    in_tok = getattr(meta, "prompt_token_count", None)
    out_tok = getattr(meta, "candidates_token_count", None)
    return (
        int(in_tok) if in_tok is not None else None,
        int(out_tok) if out_tok is not None else None,
    )


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


class GeminiService:
    """Single-model Google Gemini client with retries, grounding, and usage tracking."""

    def __init__(self, settings: Settings, client: object | None = None) -> None:
        self.settings = settings
        self._client = client

    def _get_client(self) -> object:
        if self._client is not None:
            return self._client
        if not self.settings.gemini_api_key.strip():
            raise GeminiServiceError(
                "gemini_not_configured",
                "Gemini API key is not configured on the server.",
                retryable=False,
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise GeminiServiceError(
                "gemini_sdk_missing",
                "Google Gen AI SDK is not installed.",
                retryable=False,
            ) from exc

        http_opts = types.HttpOptions(timeout=self.settings.gemini_request_timeout_seconds * 1000)
        self._client = genai.Client(api_key=self.settings.gemini_api_key, http_options=http_opts)
        return self._client

    def estimate_cost_usd(
        self, input_tokens: int | None, output_tokens: int | None
    ) -> Decimal | None:
        """Deterministically compute estimated USD cost using configured per-1M token pricing."""
        if input_tokens is None and output_tokens is None:
            return None
        in_cost = (Decimal(input_tokens or 0) / Decimal(1_000_000)) * Decimal(
            str(self.settings.gemini_input_price_per_1m_usd)
        )
        out_cost = (Decimal(output_tokens or 0) / Decimal(1_000_000)) * Decimal(
            str(self.settings.gemini_output_price_per_1m_usd)
        )
        return (in_cost + out_cost).quantize(Decimal("0.000001"))

    def check_budget_guardrails(
        self, db: Session | None, *, organization_id: uuid.UUID | None
    ) -> None:
        """Enforce daily/monthly global and per-organization AI spend caps (M08.10)."""
        if db is None:
            return
        now = datetime.now(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = day_start.replace(day=1)

        if self.settings.gemini_daily_budget_usd > 0:
            daily_spend = (
                db.execute(
                    select(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0)).where(
                        AIUsageLog.created_at >= day_start
                    )
                ).scalar_one()
                or Decimal("0")
            )
            if Decimal(str(daily_spend)) >= Decimal(str(self.settings.gemini_daily_budget_usd)):
                raise GeminiServiceError(
                    "gemini_daily_budget_exceeded",
                    "Daily Gemini AI budget cap reached.",
                    retryable=False,
                )

        if self.settings.gemini_monthly_budget_usd > 0:
            monthly_spend = (
                db.execute(
                    select(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0)).where(
                        AIUsageLog.created_at >= month_start
                    )
                ).scalar_one()
                or Decimal("0")
            )
            if Decimal(str(monthly_spend)) >= Decimal(str(self.settings.gemini_monthly_budget_usd)):
                raise GeminiServiceError(
                    "gemini_monthly_budget_exceeded",
                    "Monthly Gemini AI budget cap reached.",
                    retryable=False,
                )

        if organization_id is not None and self.settings.gemini_org_daily_budget_usd > 0:
            org_daily = (
                db.execute(
                    select(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0)).where(
                        AIUsageLog.organization_id == organization_id,
                        AIUsageLog.created_at >= day_start,
                    )
                ).scalar_one()
                or Decimal("0")
            )
            if Decimal(str(org_daily)) >= Decimal(str(self.settings.gemini_org_daily_budget_usd)):
                raise GeminiServiceError(
                    "gemini_org_budget_exceeded",
                    "Organization daily Gemini AI budget cap reached.",
                    retryable=False,
                )

    def _record_usage(
        self,
        db: Session | None,
        *,
        organization_id: uuid.UUID | None,
        discovery_job_id: uuid.UUID | None,
        ai_operation: str,
        input_tokens: int | None,
        output_tokens: int | None,
        search_grounding_used: bool,
        search_grounding_queries: int | None,
        duration_ms: int,
        request_status: str,
        retry_count: int,
        error_code: str | None = None,
    ) -> None:
        if db is None or organization_id is None:
            return
        log = AIUsageLog(
            organization_id=organization_id,
            discovery_job_id=discovery_job_id,
            ai_operation=ai_operation,
            model_name=self.settings.gemini_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            search_grounding_used=search_grounding_used,
            search_grounding_queries=search_grounding_queries,
            request_duration_ms=duration_ms,
            request_status=request_status,
            retry_count=retry_count,
            estimated_cost_usd=self.estimate_cost_usd(input_tokens, output_tokens),
            error_code=error_code,
        )
        db.add(log)
        db.flush()

    def _invoke_model(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel] | None = None,
        use_search_grounding: bool = False,
        temperature: float = 0.2,
    ) -> tuple[object, int, int]:
        """Execute a bounded-retry Gemini call and return (response, duration_ms, retry_count)."""
        client = self._get_client()
        from google.genai import types

        config_kwargs: dict[str, object] = {
            "system_instruction": system_prompt,
            "temperature": temperature,
            "max_output_tokens": self.settings.gemini_max_output_tokens,
        }
        if use_search_grounding:
            config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
        if response_schema is not None and not use_search_grounding:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = response_schema

        config = types.GenerateContentConfig(**config_kwargs)

        max_retries = self.settings.gemini_max_retries
        last_exc: Exception | None = None
        started = time.monotonic()

        for attempt in range(max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self.settings.gemini_model,
                    contents=user_prompt,
                    config=config,
                )
                duration_ms = int((time.monotonic() - started) * 1000)
                return response, duration_ms, attempt
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                is_auth = any(k in msg for k in ("401", "403", "api key", "permission", "unauth"))
                is_not_found = "404" in msg or "not found" in msg
                is_rate_limit = "429" in msg or "quota" in msg or "resource_exhausted" in msg
                is_timeout = "timeout" in msg or "timed out" in msg or "deadline" in msg

                if is_auth:
                    raise GeminiServiceError(
                        "gemini_auth_failed",
                        "Gemini API authentication or permission failed.",
                        retryable=False,
                    ) from exc
                if is_not_found:
                    raise GeminiServiceError(
                        "gemini_model_unavailable",
                        f"Configured Gemini model '{self.settings.gemini_model}' is unavailable.",
                        retryable=False,
                    ) from exc

                if attempt < max_retries and (is_rate_limit or is_timeout or "503" in msg):
                    backoff = min(2**attempt, 8)
                    time.sleep(backoff)
                    continue

                if is_rate_limit:
                    raise GeminiServiceError(
                        "gemini_rate_limited",
                        "Gemini API quota or rate limit was exceeded.",
                        retryable=True,
                    ) from exc
                if is_timeout:
                    raise GeminiServiceError(
                        "gemini_timeout",
                        "Gemini API request timed out.",
                        retryable=True,
                    ) from exc

                raise GeminiServiceError(
                    "gemini_request_failed",
                    "Gemini API request failed unexpectedly.",
                    retryable=False,
                ) from exc

        raise GeminiServiceError(
            "gemini_request_failed",
            "Gemini API request exhausted retries.",
            retryable=False,
        ) from last_exc

    def generate_structured(
        self,
        *,
        operation: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        db: Session | None = None,
        organization_id: uuid.UUID | None = None,
        discovery_job_id: uuid.UUID | None = None,
    ) -> GeminiCallResult:
        """Invoke Gemini for validated structured JSON output with one bounded repair pass."""
        try:
            response, duration_ms, retries = self._invoke_model(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=schema,
                use_search_grounding=False,
            )
        except GeminiServiceError as exc:
            self._record_usage(
                db,
                organization_id=organization_id,
                discovery_job_id=discovery_job_id,
                ai_operation=operation,
                input_tokens=None,
                output_tokens=None,
                search_grounding_used=False,
                search_grounding_queries=None,
                duration_ms=0,
                request_status="failed",
                retry_count=0,
                error_code=exc.code,
            )
            raise

        raw_text = getattr(response, "text", None) or ""
        in_tok, out_tok = _extract_usage(response)

        try:
            parsed = schema.model_validate_json(_strip_json_fences(raw_text))
        except (ValidationError, json.JSONDecodeError) as first_err:
            # One bounded repair attempt
            repair_prompt = (
                "The previous JSON response failed schema validation. "
                "Fix the JSON structure without inventing facts. Return valid JSON only.\n\n"
                f"Validation error: {str(first_err)[:400]}\n\n"
                f"Previous output:\n{raw_text[:4000]}"
            )
            try:
                rep_resp, rep_ms, rep_retries = self._invoke_model(
                    system_prompt=system_prompt,
                    user_prompt=repair_prompt,
                    response_schema=schema,
                    use_search_grounding=False,
                    temperature=0.0,
                )
                rep_text = getattr(rep_resp, "text", None) or ""
                r_in, r_out = _extract_usage(rep_resp)
                duration_ms += rep_ms
                retries += 1 + rep_retries
                if r_in is not None:
                    in_tok = (in_tok or 0) + r_in
                if r_out is not None:
                    out_tok = (out_tok or 0) + r_out
                parsed = schema.model_validate_json(_strip_json_fences(rep_text))
                raw_text = rep_text
            except Exception as second_err:
                self._record_usage(
                    db,
                    organization_id=organization_id,
                    discovery_job_id=discovery_job_id,
                    ai_operation=operation,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    search_grounding_used=False,
                    search_grounding_queries=None,
                    duration_ms=duration_ms,
                    request_status="validation_failed",
                    retry_count=retries,
                    error_code="invalid_structured_output",
                )
                raise GeminiServiceError(
                    "invalid_structured_output",
                    "AI output did not match the required validation schema.",
                    retryable=False,
                ) from second_err

        self._record_usage(
            db,
            organization_id=organization_id,
            discovery_job_id=discovery_job_id,
            ai_operation=operation,
            input_tokens=in_tok,
            output_tokens=out_tok,
            search_grounding_used=False,
            search_grounding_queries=None,
            duration_ms=duration_ms,
            request_status="succeeded",
            retry_count=retries,
        )
        return GeminiCallResult(
            text=raw_text,
            parsed=parsed,
            input_tokens=in_tok,
            output_tokens=out_tok,
            search_grounding_used=False,
            duration_ms=duration_ms,
            retry_count=retries,
        )

    def generate_grounded_and_extract(
        self,
        *,
        operation: str,
        research_system_prompt: str,
        research_user_prompt: str,
        extraction_schema: type[T],
        db: Session | None = None,
        organization_id: uuid.UUID | None = None,
        discovery_job_id: uuid.UUID | None = None,
    ) -> GeminiCallResult:
        """Two-step grounded research -> structured extraction preserving real grounding citations.

        Never falls back to ungrounded guessing if search grounding is disabled or unavailable.
        """
        if not self.settings.gemini_search_grounding_enabled:
            raise GeminiServiceError(
                "search_grounding_disabled",
                "Gemini Google Search grounding is disabled in server configuration.",
                retryable=False,
            )

        try:
            grounded_resp, g_ms, g_retries = self._invoke_model(
                system_prompt=research_system_prompt,
                user_prompt=research_user_prompt,
                response_schema=None,
                use_search_grounding=True,
                temperature=0.2,
            )
        except GeminiServiceError as exc:
            self._record_usage(
                db,
                organization_id=organization_id,
                discovery_job_id=discovery_job_id,
                ai_operation=f"{operation}_grounded_research",
                input_tokens=None,
                output_tokens=None,
                search_grounding_used=True,
                search_grounding_queries=0,
                duration_ms=0,
                request_status="failed",
                retry_count=0,
                error_code=exc.code,
            )
            raise

        g_text = getattr(grounded_resp, "text", None) or ""
        g_in, g_out = _extract_usage(grounded_resp)
        queries, citations = _extract_grounding_metadata(grounded_resp)

        self._record_usage(
            db,
            organization_id=organization_id,
            discovery_job_id=discovery_job_id,
            ai_operation=f"{operation}_grounded_research",
            input_tokens=g_in,
            output_tokens=g_out,
            search_grounding_used=True,
            search_grounding_queries=len(queries),
            duration_ms=g_ms,
            request_status="succeeded",
            retry_count=g_retries,
        )

        # Step 2: Structured extraction from grounded notes + real citation list
        citation_lines = "\n".join(f"- [{c.reference}] {c.title}: {c.url}" for c in citations[:40])
        extraction_prompt = (
            "Convert the grounded competitive research notes below into strict JSON matching "
            "the target schema. Only cite URLs that appear in the grounded research notes or "
            "verified citation list below. Do not invent URLs or facts.\n\n"
            f"Verified Grounding Citations:\n{citation_lines or '(none)'}\n\n"
            f"Grounded Research Notes:\n{g_text[:12000]}"
        )
        extracted = self.generate_structured(
            operation=f"{operation}_structured_extraction",
            system_prompt=(
                "You extract structured competitor candidate JSON strictly from provided "
                "grounded research notes. Never fabricate brands, websites, or citations."
            ),
            user_prompt=extraction_prompt,
            schema=extraction_schema,
            db=db,
            organization_id=organization_id,
            discovery_job_id=discovery_job_id,
        )

        return GeminiCallResult(
            text=extracted.text,
            parsed=extracted.parsed,
            input_tokens=(
                (g_in or 0) + (extracted.input_tokens or 0)
                if (g_in is not None or extracted.input_tokens is not None)
                else None
            ),
            output_tokens=(
                (g_out or 0) + (extracted.output_tokens or 0)
                if (g_out is not None or extracted.output_tokens is not None)
                else None
            ),
            search_grounding_used=True,
            search_queries=queries,
            citations=citations,
            duration_ms=g_ms + extracted.duration_ms,
            retry_count=g_retries + extracted.retry_count,
        )

    def diagnose_capabilities(self, *, run_live_probe: bool = False) -> dict[str, object]:
        """Administrative diagnostic for Gemini configuration & optional live probe (M03E.10)."""
        has_key = bool(self.settings.gemini_api_key.strip())
        result: dict[str, object] = {
            "api_key_configured": has_key,
            "configured_model": self.settings.gemini_model,
            "search_grounding_enabled": self.settings.gemini_search_grounding_enabled,
            "discovery_enabled": self.settings.competitor_discovery_enabled,
            "sdk_available": False,
            "live_probe_executed": False,
            "live_probe_status": "skipped",
            "live_probe_error": None,
        }
        try:
            import google.genai  # noqa: F401

            result["sdk_available"] = True
        except ImportError:
            return result

        if run_live_probe and has_key:
            result["live_probe_executed"] = True
            try:
                client = self._get_client()
                model_info = client.models.get(model=self.settings.gemini_model)
                result["live_probe_status"] = "healthy"
                result["model_display_name"] = getattr(
                    model_info, "display_name", self.settings.gemini_model
                )
            except Exception as exc:
                result["live_probe_status"] = "failed"
                result["live_probe_error"] = type(exc).__name__
        return result
