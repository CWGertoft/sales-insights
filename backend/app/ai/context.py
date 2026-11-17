"""Session-bound analytical context for presentation-only follow-ups."""

import base64
import binascii
import hashlib
import hmac
import re
import secrets

from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.charts import VisualizationResult

_SIGNING_KEY = secrets.token_bytes(32)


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
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def sign_context(
    result: VisualizationResult, session_hash: str, authorized_ids: set[str]
) -> str:
    payload = result.model_dump_json().encode()
    signature = _signature(payload, session_hash, authorized_ids)
    return ".".join(
        base64.urlsafe_b64encode(part).rstrip(b"=").decode()
        for part in (payload, signature)
    )


def read_context(
    token: str, session_hash: str, authorized_ids: set[str]
) -> VisualizationResult:
    try:
        payload_text, signature_text = token.split(".", 1)
        payload, signature = _decode(payload_text), _decode(signature_text)
        expected = _signature(payload, session_hash, authorized_ids)
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid context signature")
        return VisualizationResult.model_validate_json(payload)
    except (ValueError, ValidationError, binascii.Error) as exc:
        raise HTTPException(
            status_code=422, detail="Invalid conversation context"
        ) from exc


def is_presentation_followup(question: str) -> bool:
    return bool(
        re.search(r"\b(that|same data|same results|it|those)\b", question, re.I)
        and re.search(r"\b(chart|graph|table|visualiz\w*|plot)\b", question, re.I)
        and not re.search(r"\b\d{4}(-\d{2})?|\bQ[1-4]\b", question, re.I)
    )
