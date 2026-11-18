"""Focused tests for role-aware interpretation of verified analytics."""

import json
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.ai.insights.engine import (
    GeminiInsightSet,
    GeneratedInsightSet,
    GeneratedInterpretation,
    generate_business_insights,
    generate_business_insights_with_status,
)
from app.ai.insights.roles import role_profile
from app.db.models import User
from app.schemas.ai import ComparisonResult, PerformanceRow


def user(role: str) -> User:
    return User(
        user_id="U99",
        full_name="Test User",
        email="test@example.invalid",
        company="Example Company",
        role=role,
    )


def store_comparison() -> ComparisonResult:
    return ComparisonResult(
        dimension="store",
        rank_by="revenue",
        start_date="2026-04-01",
        end_date="2026-06-30",
        previous_start_date="2025-12-31",
        previous_end_date="2026-03-31",
        brands=["Fjällkraft"],
        rows=[
            PerformanceRow(
                key="S001",
                label="Nord Store",
                revenue_sek="125000.00",
                units_sold=1400,
                transaction_count=42,
                previous_revenue_sek="100000.00",
                previous_transaction_count=38,
                revenue_change_sek="25000.00",
                revenue_change_percent="25.0",
                difference_from_leader_sek="0.00",
                difference_from_leader_percent="0.0",
                change_contribution_percent="40.0",
                rank=1,
            )
        ],
    )


def generated(impact: str) -> GeneratedInsightSet:
    return GeneratedInsightSet(
        insights=[
            GeneratedInterpretation(
                evidence_index=0,
                business_impact=impact,
                recommended_action=(
                    "Compare the store breakdown with another period and review "
                    "the mix."
                ),
            )
        ]
    )


@pytest.mark.parametrize(
    ("source_role", "normalized"),
    [
        ("Produktchef", "product_manager"),
        ("Key Account Manager", "key_account_manager"),
        ("Brand Manager", "brand_manager"),
        ("Försäljningschef", "sales_manager"),
        ("Unknown", "generic"),
        (None, "generic"),
    ],
)
def test_source_roles_are_normalized(source_role: str | None, normalized: str) -> None:
    assert role_profile(source_role).role == normalized


def test_explicit_store_question_precedes_product_role_and_keeps_verified_metrics() -> (
    None
):
    analysis = store_comparison()
    with patch("app.ai.insights.engine._request_interpretations") as request:
        request.return_value = generated(
            "This store result deserves attention despite the product-oriented role."
        )
        insights = generate_business_insights(
            "Which stores are performing best?", user("Produktchef"), [analysis]
        )

    assert request.call_args.args[0] == "Which stores are performing best?"
    assert request.call_args.args[3].role == "product_manager"
    assert len(insights) == 1
    insight = insights[0]
    assert insight.insight_type == "store_performance_gap"
    assert "Nord Store" in insight.observation
    assert "125000.00" in insight.observation
    assert [metric.value for metric in insight.supporting_metrics] == [
        "125000.00",
        "25000.00",
        "25.0",
    ]
    assert "25000.00" in insight.business_impact
    assert "Hypothesis only" in insight.possible_explanation
    assert "cannot establish the underlying cause" in insight.possible_explanation


def test_roles_change_interpretation_but_never_verified_observation() -> None:
    analysis = store_comparison()

    def interpret(_question, _user, _evidence, profile):
        return generated(
            "Store performance is relevant for recorded sales review."
            if profile.role == "key_account_manager"
            else "The wider sales result warrants management review."
        )

    with patch(
        "app.ai.insights.engine._request_interpretations", side_effect=interpret
    ):
        account = generate_business_insights(
            "How are sales performing?", user("Key Account Manager"), [analysis]
        )[0]
        sales = generate_business_insights(
            "How are sales performing?", user("Försäljningschef"), [analysis]
        )[0]

    assert account.business_impact != sales.business_impact
    assert account.observation == sales.observation
    assert account.supporting_metrics == sales.supporting_metrics


@pytest.mark.parametrize(
    "impact", ["Revenue may improve by 25 percent.", "Revenue may double."]
)
def test_generated_interpretation_cannot_introduce_numbers(impact: str) -> None:
    with pytest.raises(ValidationError):
        generated(impact)


def test_period_word_is_not_treated_as_an_invented_number() -> None:
    assert generated("Review this recorded movement in the next quarter.").insights


@pytest.mark.parametrize(
    "impact",
    [
        "The decline was caused by weaker demand in this market.",
        "The change proves that inventory has constrained sales.",
        "The result was due to a new pricing strategy.",
    ],
)
def test_generated_interpretation_rejects_unsupported_causes(impact: str) -> None:
    with pytest.raises(ValidationError):
        generated(impact)


def test_generated_impact_cannot_turn_revenue_change_into_volume_change() -> None:
    with pytest.raises(ValidationError):
        generated("Sales volume contracted across the recorded stores.")


def test_insight_title_and_type_come_from_verified_evidence() -> None:
    analysis = store_comparison()
    hallucinated = GeneratedInsightSet(
        insights=[
            GeneratedInterpretation(
                evidence_index=0,
                business_impact="This store result deserves closer review.",
                recommended_action="Compare the store breakdown with the prior period.",
            )
        ]
    )
    with patch(
        "app.ai.insights.engine._request_interpretations", return_value=hallucinated
    ):
        insight = generate_business_insights(
            "How are stores performing?", user("Unknown"), [analysis]
        )[0]
    assert insight.title == "Leading store performance"
    assert insight.insight_type == "store_performance_gap"


def test_invalid_interpretation_uses_explicit_verified_fallback() -> None:
    analysis = store_comparison()
    with patch(
        "app.ai.insights.engine._request_interpretations",
        side_effect=ValueError("invalid provider payload"),
    ):
        insights, degraded = generate_business_insights_with_status(
            "How are stores performing?", user("Unknown"), [analysis]
        )
    assert degraded
    assert len(insights) == 1
    assert insights[0].observation.startswith("Nord Store")
    assert "invalid provider payload" not in insights[0].business_impact


def test_fallback_actions_remain_role_relevant() -> None:
    analysis = store_comparison()
    with patch(
        "app.ai.insights.engine._request_interpretations",
        side_effect=ValueError("provider unavailable"),
    ):
        product, _ = generate_business_insights_with_status(
            "How are stores performing?", user("Produktchef"), [analysis]
        )
        account, _ = generate_business_insights_with_status(
            "How are stores performing?", user("Key Account Manager"), [analysis]
        )
    assert product[0].observation == account[0].observation
    assert product[0].recommended_action != account[0].recommended_action


def test_provider_schema_is_compatible_and_raw_reply_is_strictly_validated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "mock-never-sent")
    payload = {
        "insights": [
            {
                "evidence_index": 0,
                "business_impact": "This store result deserves closer review.",
                "recommended_action": "Compare store results with the prior period.",
            }
        ]
    }
    assert "additionalProperties" not in json.dumps(
        GeminiInsightSet.model_json_schema()
    )
    with patch("app.ai.insights.engine.genai.Client") as factory:
        generate = factory.return_value.__enter__.return_value.models.generate_content
        generate.return_value.text = json.dumps(payload)
        insights, degraded = generate_business_insights_with_status(
            "How are stores performing?", user("Unknown"), [store_comparison()]
        )
        assert generate.call_args.kwargs["config"].response_schema is GeminiInsightSet
        assert not degraded
        assert insights[0].title == "Leading store performance"
        payload["insights"][0]["business_impact"] = "Revenue grew by 25 percent."
        generate.return_value.text = json.dumps(payload)
        _, degraded = generate_business_insights_with_status(
            "How are stores performing?", user("Unknown"), [store_comparison()]
        )
        assert degraded


@pytest.mark.parametrize(
    "question",
    [
        "What should we investigate next?",
        "What should we do?",
        "What do we do about this?",
        "What are the next steps?",
    ],
)
def test_recommendation_followups_produce_insights_from_existing_evidence(
    question: str,
) -> None:
    with patch("app.ai.insights.engine._request_interpretations") as request:
        request.return_value = generated("The recorded result warrants further review.")
        insights = generate_business_insights(
            question, user("Key Account Manager"), [store_comparison()]
        )
    assert insights
    request.assert_called_once()
