"""Bounded, sequential Gemini calls shared by selection and interpretation."""

import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil
from time import monotonic, sleep
from typing import Literal

import httpx
from google import genai
from google.genai import errors, types

logger = logging.getLogger("uvicorn.error")

DEFAULT_PRIMARY_MODEL = "gemini-3.1-flash-lite"
MAX_STAGE_SECONDS = 60
ATTEMPT_TIMEOUT_MS = 20_000
TRANSIENT_STATUSES = {502, 503, 504}
RETRYABLE_TRANSPORT_ERRORS = (
    httpx.TimeoutException,
    httpx.NetworkError,
    httpx.RemoteProtocolError,
)
type RequestStage = Literal["tool_selection", "insight_interpretation"]


@dataclass(frozen=True)
class ModelConfiguration:
    primary: str
    fallback: str | None

    @classmethod
    def from_environment(cls) -> "ModelConfiguration":
        primary = (
            os.getenv("GEMINI_PRIMARY_MODEL", "").strip()
            or os.getenv("GEMINI_MODEL", "").strip()
            or DEFAULT_PRIMARY_MODEL
        )
        fallback = os.getenv("GEMINI_FALLBACK_MODEL", "").strip() or None
        if fallback and fallback.removeprefix("models/") == primary.removeprefix(
            "models/"
        ):
            fallback = None
        return cls(primary=primary, fallback=fallback)


class GeminiNotConfigured(ValueError):
    """Missing backend credentials; never a retry/fallback trigger."""


def retry_after_seconds(error: errors.APIError) -> int | None:
    response = getattr(error, "response", None)
    value = response.headers.get("Retry-After") if response is not None else None
    if not value:
        return None
    try:
        if value.strip().isdigit():
            return int(value.strip())
        until = parsedate_to_datetime(value)
        if until.tzinfo is None:
            return None
        return max(0, ceil((until - datetime.now(UTC)).total_seconds()))
    except (TypeError, ValueError, OverflowError):
        return None


def _failure_category(error: Exception) -> tuple[str, int | None, bool]:
    if isinstance(error, errors.APIError):
        status = error.code if isinstance(error.code, int) else None
        if status == 429:
            return "quota_exhausted", status, False
        if status in TRANSIENT_STATUSES:
            return "transient_provider", status, True
        return "provider_rejected", status, False
    retryable = isinstance(error, RETRYABLE_TRANSPORT_ERRORS)
    return "transient_transport" if retryable else "transport_rejected", None, retryable


def generate_content(
    *,
    stage: RequestStage,
    contents: str,
    config: types.GenerateContentConfig,
) -> types.GenerateContentResponse:
    """Retry only this model stage, never analytical tools or a whole question.

    At most two primary attempts and one optional fallback, within a 60-second
    scheduling budget per stage. SDK retries and automatic tool execution remain
    disabled. No response/schema validation failure is retried here.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiNotConfigured("Gemini backend credentials are not configured")
    models = ModelConfiguration.from_environment()
    route = [models.primary, models.primary]
    if models.fallback:
        route.append(models.fallback)
    started = monotonic()
    deadline = started + MAX_STAGE_SECONDS
    last_error: Exception | None = None
    attempts = 0
    last_model = models.primary
    for index, model in enumerate(route):
        if index:
            delay = float(2 ** (index - 1))
            if isinstance(last_error, errors.APIError):
                delay = max(delay, retry_after_seconds(last_error) or 0)
            if monotonic() + delay >= deadline:
                break
            sleep(delay)
        remaining_ms = int((deadline - monotonic()) * 1000)
        if remaining_ms <= 0:
            break
        attempts = index + 1
        last_model = model
        try:
            with genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=min(ATTEMPT_TIMEOUT_MS, remaining_ms),
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            ) as client:
                response = client.models.generate_content(
                    model=model, contents=contents, config=config
                )
        except (errors.APIError, httpx.RequestError) as error:
            category, status, retryable = _failure_category(error)
            next_decision = (
                "retry_primary" if index == 0 else "fallback" if index == 1 else "stop"
            )
            if not retryable or index + 1 == len(route):
                next_decision = "stop"
            logger.info(
                "Gemini stage=%s model=%s attempt=%d outcome=%s "
                "status=%s category=%s decision=%s elapsed_ms=%d",
                stage,
                model,
                index + 1,
                "provider_rejected"
                if not retryable
                else "attempt_failed"
                if next_decision != "stop"
                else "provider_unavailable",
                status,
                category,
                next_decision,
                int((monotonic() - started) * 1000),
            )
            if not retryable:
                raise
            last_error = error
            continue
        outcome = (
            "primary_success"
            if index == 0
            else "primary_retry_success"
            if index == 1
            else "fallback_success"
        )
        logger.info(
            "Gemini stage=%s model=%s attempt=%d outcome=%s elapsed_ms=%d",
            stage,
            model,
            index + 1,
            outcome,
            int((monotonic() - started) * 1000),
        )
        return response
    logger.info(
        "Gemini stage=%s model=%s attempt=%d outcome=provider_unavailable "
        "decision=stop category=attempt_or_time_budget elapsed_ms=%d",
        stage,
        last_model,
        attempts,
        int((monotonic() - started) * 1000),
    )
    if last_error is not None:
        raise last_error
    raise httpx.ReadTimeout("Gemini stage time budget exhausted")
