"""Provider retry/fallback contracts, with no network calls or real waiting."""

from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from google.genai import errors, types

from app.ai import provider


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[MagicMock, SimpleNamespace]]:
    monkeypatch.setenv("GEMINI_API_KEY", "mock-never-sent")
    monkeypatch.setenv("GEMINI_PRIMARY_MODEL", "test-primary")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "test-fallback")
    clock = SimpleNamespace(now=0.0, delays=[])

    def advance(seconds: float) -> None:
        clock.delays.append(seconds)
        clock.now += seconds

    monkeypatch.setattr(provider, "monotonic", lambda: clock.now)
    monkeypatch.setattr(provider, "sleep", advance)
    with patch("app.ai.provider.genai.Client") as factory:
        yield factory, clock


def generate(stage: provider.RequestStage = "tool_selection"):
    return provider.generate_content(
        stage=stage,
        contents="verified aggregate input",
        config=types.GenerateContentConfig(temperature=0),
    )


@pytest.mark.parametrize("stage", ["tool_selection", "insight_interpretation"])
def test_success_uses_primary_once_without_waiting(sdk, stage) -> None:
    factory, clock = sdk
    model = factory.return_value.__enter__.return_value.models.generate_content
    result = generate(stage)
    assert result is model.return_value
    model.assert_called_once()
    assert model.call_args.kwargs["model"] == "test-primary"
    assert clock.delays == []


@pytest.mark.parametrize(
    "failure",
    [
        errors.APIError(502, {}),
        errors.APIError(503, {}),
        errors.APIError(504, {}),
        httpx.ReadTimeout("synthetic timeout"),
    ],
)
def test_transient_failure_retries_primary_then_uses_configured_fallback(
    sdk, failure
) -> None:
    factory, clock = sdk
    model = factory.return_value.__enter__.return_value.models.generate_content
    expected = types.GenerateContentResponse(candidates=[])
    model.side_effect = [failure, failure, expected]
    assert generate() is expected
    assert [call.kwargs["model"] for call in model.call_args_list] == [
        "test-primary",
        "test-primary",
        "test-fallback",
    ]
    assert clock.delays == [1, 2]
    for call in factory.call_args_list:
        options = call.kwargs["http_options"]
        assert options.timeout == 20_000
        assert options.retry_options.attempts == 1
    assert all(
        call.kwargs["contents"] == "verified aggregate input"
        for call in model.call_args_list
    )


def test_primary_retry_success_does_not_use_fallback(sdk) -> None:
    factory, clock = sdk
    model = factory.return_value.__enter__.return_value.models.generate_content
    expected = types.GenerateContentResponse(candidates=[])
    model.side_effect = [errors.APIError(503, {}), expected]
    assert generate("insight_interpretation") is expected
    assert [call.kwargs["model"] for call in model.call_args_list] == [
        "test-primary",
        "test-primary",
    ]
    assert clock.delays == [1]


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429, 500])
def test_nonretryable_rejections_do_not_retry_or_switch_models(sdk, status) -> None:
    factory, clock = sdk
    model = factory.return_value.__enter__.return_value.models.generate_content
    failure = errors.APIError(status, {})
    model.side_effect = failure
    with pytest.raises(errors.APIError) as raised:
        generate()
    assert raised.value is failure
    model.assert_called_once()
    assert clock.delays == []


def test_missing_credentials_never_constructs_client(
    sdk, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, clock = sdk
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(provider.GeminiNotConfigured):
        generate()
    factory.assert_not_called()
    assert clock.delays == []


@pytest.mark.parametrize("fallback", ["", "test-fallback"])
def test_exhausted_attempts_propagate_failure_without_unbounded_retry(
    sdk, monkeypatch: pytest.MonkeyPatch, fallback: str
) -> None:
    factory, clock = sdk
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", fallback)
    model = factory.return_value.__enter__.return_value.models.generate_content
    failure = httpx.ReadTimeout("synthetic timeout")
    model.side_effect = failure
    with pytest.raises(httpx.ReadTimeout) as raised:
        generate()
    assert raised.value is failure
    assert [call.kwargs["model"] for call in model.call_args_list] == [
        "test-primary",
        "test-primary",
        *(["test-fallback"] if fallback else []),
    ]
    assert clock.delays == ([1, 2] if fallback else [1])


@pytest.mark.parametrize("retry_after", [5, 120])
def test_retry_after_is_respected_within_the_stage_budget(sdk, retry_after) -> None:
    factory, clock = sdk
    model = factory.return_value.__enter__.return_value.models.generate_content
    failure = errors.APIError(
        503, {}, httpx.Response(503, headers={"Retry-After": str(retry_after)})
    )
    expected = types.GenerateContentResponse(candidates=[])
    model.side_effect = [failure, expected]
    if retry_after < 60:
        assert generate() is expected
        assert clock.delays == [retry_after]
        assert model.call_count == 2
    else:
        with pytest.raises(errors.APIError) as raised:
            generate()
        assert raised.value is failure
        assert clock.delays == []
        model.assert_called_once()


def test_fallback_timeout_is_limited_to_remaining_stage_time(sdk) -> None:
    factory, clock = sdk
    model = factory.return_value.__enter__.return_value.models.generate_content

    def slow_failure(**_kwargs):
        clock.now += 20
        raise httpx.ReadTimeout("synthetic timeout")

    model.side_effect = slow_failure
    with pytest.raises(httpx.ReadTimeout):
        generate()
    assert [call.kwargs["http_options"].timeout for call in factory.call_args_list] == [
        20_000,
        20_000,
        17_000,
    ]
    assert model.call_count == 3
