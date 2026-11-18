"""Small, session-bound verified results for conversational follow-ups."""

import base64
import binascii
import hashlib
import hmac
import re
import secrets
from datetime import date
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.schemas.ai import AnalysisResult, SalesSummary
from app.schemas.charts import VisualizationResult

_SIGNING_KEY = secrets.token_bytes(32)


class ConversationContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    filters: dict[str, str] = Field(default_factory=dict)
    brands: list[str]
    results: list[AnalysisResult | SalesSummary] = Field(max_length=2)
    visual: VisualizationResult | None = None
    ambiguous_scope: bool = False
    entity_dimension: Literal["product", "brand", "store"] | None = None
    entity_ids: list[str] = Field(default_factory=list, max_length=10)


def compact_result(
    result: AnalysisResult | SalesSummary,
) -> AnalysisResult | SalesSummary:
    """Keep verified totals and a few contributors, never generated prose."""
    if isinstance(result, SalesSummary):
        return result
    if result.type == "sales_data":
        return result.model_copy(update={"rows": result.rows[:5]})
    if result.type == "comparison":
        return result.model_copy(update={"rows": result.rows[:5]})
    if result.type == "metrics":
        return result.model_copy(
            update={
                "current": result.current.model_copy(
                    update={"rows": result.current.rows[:5]}
                ),
                "previous": result.previous.model_copy(
                    update={"rows": result.previous.rows[:5]}
                ),
                "groups": result.groups[:5],
            }
        )
    if result.type == "anomalies":
        return result.model_copy(update={"flags": result.flags[:5]})
    if result.type == "visualization":
        return result.model_copy(update={"points": result.points[:20]})
    return result


def _signature(payload: bytes, session_hash: str, authorized_ids: set[str]) -> bytes:
    return hmac.new(
        _SIGNING_KEY,
        session_hash.encode()
        + b"."
        + ",".join(sorted(authorized_ids)).encode()
        + b"."
        + payload,
        hashlib.sha256,
    ).digest()


def _decode(value: str) -> bytes:
    decoded = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if base64.urlsafe_b64encode(decoded).rstrip(b"=").decode() != value:
        raise ValueError("noncanonical context encoding")
    return decoded


def sign_context(
    result: ConversationContext, session_hash: str, authorized_ids: set[str]
) -> str:
    payload = result.model_dump_json().encode()
    signature = _signature(payload, session_hash, authorized_ids)
    return ".".join(
        base64.urlsafe_b64encode(part).rstrip(b"=").decode()
        for part in (payload, signature)
    )


def read_context(
    token: str, session_hash: str, authorized_ids: set[str]
) -> ConversationContext:
    try:
        payload_text, signature_text = token.split(".", 1)
        payload, signature = _decode(payload_text), _decode(signature_text)
        expected = _signature(payload, session_hash, authorized_ids)
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid context signature")
        return ConversationContext.model_validate_json(payload)
    except (ValueError, ValidationError, binascii.Error) as exc:
        raise HTTPException(
            status_code=422,
            detail=(
                "Conversation context expired or is invalid. "
                "Please restate the period and filters."
            ),
        ) from exc


def is_presentation_followup(question: str) -> bool:
    return bool(
        re.search(r"\b(that|same data|same results|it|those)\b", question, re.I)
        and re.search(r"\b(chart|graph|table|visualiz\w*|plot)\b", question, re.I)
        and not re.search(r"\b\d{4}(-\d{2})?|\bQ[1-4]\b", question, re.I)
    )
