"""Focused tests for role-aware interpretation of verified analytics."""

from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.ai.insights.engine import (
    GeneratedInsightSet,
    GeneratedInterpretation,
    generate_business_insights,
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
                title="Leading store performance",
                insight_type="store_performance_gap",
                business_impact=impact,
                possible_explanation=(
                    "The pattern may reflect factors not represented in the sales data."
                ),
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
    ],
)
def test_source_roles_are_normalized(source_role: str, normalized: str) -> None:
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
