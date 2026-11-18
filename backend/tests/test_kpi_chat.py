"""KPI navigation is an untrusted scope selection, never new access or evidence."""

from unittest.mock import patch

import pytest
from test_ai import (
    ask,
    login,
    model_call,
)
from test_ai import (
    client as client,
)
from test_ai import (
    database as database,
)
from test_ai import (
    gemini as gemini,
)

from app.services.kpis import KPI_REGISTRY

PERIOD = {"start_date": "2026-04-01", "end_date": "2026-06-30"}


@pytest.fixture(autouse=True)
def interpretation():
    with patch(
        "app.ai.insights.engine._request_interpretations",
        side_effect=ValueError("Deterministic test fallback"),
    ):
        yield


def scope(account, kpi_id="total_revenue", **filters):
    return {
        **PERIOD,
        "kpi_id": kpi_id,
        "session_binding": account["csrf_token"],
        "date_inclusivity": "inclusive",
        "comparison": "preceding_equal_length" if kpi_id == "revenue_growth" else None,
        **filters,
    }


def explain(client, account, context, question=None):
    prompt = next(
        item.explanation_prompt
        for item in KPI_REGISTRY
        if item.kpi_id == context["kpi_id"]
    )
    return client.post(
        "/api/ai/ask",
        json={"question": question or prompt, "kpi_context": context},
        headers={
            "Origin": "http://localhost:5173",
            "X-CSRF-Token": account["csrf_token"],
        },
    )


@pytest.mark.parametrize(
    "kpi_id,tool,arguments",
    [
        ("total_revenue", "get_sales_data", {}),
        ("revenue_growth", "calculate_metrics", {}),
        ("units_sold", "get_sales_data", {"group_by": "product"}),
        ("active_stores", "get_sales_data", {"group_by": "store"}),
        ("order_lines", "get_sales_data", {"group_by": "product"}),
        ("top_product", "compare_performance", {"dimension": "product"}),
        ("top_store", "compare_performance", {"dimension": "store"}),
    ],
)
def test_all_registry_kpis_use_existing_tools(client, gemini, kpi_id, tool, arguments):
    account = login(client, "U02")
    gemini.return_value = model_call({**PERIOD, **arguments}, tool)
    response = explain(client, account, scope(account, kpi_id, brand_id="B01"))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "answered"
    assert result["applied_scope"]["filters"] == {"brand_id": "B01"}
    assert result["applied_scope"]["date_inclusivity"] == "inclusive"
    assert 1 <= len(result["suggested_followups"]) <= 3
    assert gemini.call_count == 1  # Suggestions require no model call.
    if kpi_id == "active_stores":
        assert "Stores with recorded sales: 28" in result["answer"]
    if kpi_id == "revenue_growth":
        assert result["applied_scope"]["previous_start_date"] == "2025-12-31"
        assert result["applied_scope"]["previous_end_date"] == "2026-03-31"


def test_filters_and_nondefault_period_override_model_guesses(client, gemini):
    account = login(client, "U02")
    options = client.get("/api/dashboard/options?brand_id=B01").json()
    product = options["products"][0]["product_id"]
    store = options["stores"][0]
    context = scope(
        account,
        start_date="2026-05-01",
        end_date="2026-05-31",
        brand_id="B01",
        product_id=product,
        store_id=store["store_id"],
        region=store["region"],
    )
    gemini.return_value = model_call(PERIOD, "get_sales_data")
    response = explain(client, account, context)
    assert response.status_code == 200
    result = response.json()["analysis"]
    assert result["start_date"] == "2026-05-01"
    assert result["end_date"] == "2026-05-31"
    assert result["filters"] == {
        key: context[key] for key in ("brand_id", "product_id", "store_id", "region")
    }
    broadened = explain(
        client,
        account,
        context,
        "Analyze sales for all regions in this selected period.",
    )
    assert broadened.status_code == 200
    assert broadened.json()["analysis"]["filters"] == {
        "brand_id": "B01",
        "product_id": product,
    }


@pytest.mark.parametrize(
    "changes,status",
    [
        ({"brand_id": "B05"}, 404),
        ({"product_id": "P098"}, 404),
        ({"store_id": "S999"}, 404),
        ({"region": "Unrecognized"}, 422),
        ({"start_date": "2026-04-01,"}, 422),
        ({"start_date": "2026-07-01"}, 422),
        ({"start_date": 1775001600}, 422),
        ({"date_inclusivity": "exclusive"}, 422),
        ({"comparison": "preceding_equal_length"}, 422),
        ({"revenue_sek": "9999999"}, 422),
        ({"user_id": "U04"}, 422),
        ({"session_binding": "ogiltig-🙂"}, 422),
    ],
)
def test_manipulated_context_is_rejected_before_gemini(client, gemini, changes, status):
    account = login(client, "U01")
    response = explain(client, account, scope(account, **changes))
    assert response.status_code == status, response.text
    gemini.assert_not_called()


def test_edited_question_changes_scope_and_drops_incompatible_parent(client, gemini):
    account = login(client, "U02")
    context = scope(account, brand_id="B01", product_id="P001")
    gemini.return_value = model_call(
        {"start_date": "2026-01-01", "end_date": "2026-03-31"}, "get_sales_data"
    )
    response = explain(client, account, context, "Analyze B03 sales in Q1 2026")
    assert response.status_code == 200, response.text
    result = response.json()["analysis"]
    assert result["filters"] == {"brand_id": "B03"}
    assert result["start_date"] == "2026-01-01"
    denied = explain(client, account, context, "Analyze B05 in Q1 2026")
    assert denied.status_code == 403
    assert gemini.call_count == 1


@pytest.mark.parametrize("next_user", ["U01", "U02", "U03", "U04", "U05"])
def test_navigation_and_suggestions_cannot_replay_in_another_session(
    client, gemini, next_user
):
    original = login(client, "U02")
    context = scope(original, brand_id="B01")
    gemini.return_value = model_call(PERIOD, "get_sales_data")
    first = explain(client, original, context).json()
    following = first["suggested_followups"][0]
    current = login(client, next_user)
    gemini.reset_mock()
    assert explain(client, current, context).status_code == 422
    assert (
        ask(
            client, current["csrf_token"], following, first["context_token"]
        ).status_code
        == 422
    )
    gemini.assert_not_called()


def test_suggestion_uses_original_entity_set_and_scope(client, gemini):
    account = login(client, "U02")
    gemini.return_value = model_call(
        {**PERIOD, "dimension": "product"}, "compare_performance"
    )
    original = explain(
        client,
        account,
        scope(account, "top_product", brand_id="B01"),
        "Compare the top 5 products by revenue for this selected period.",
    ).json()
    suggestion = next(q for q in original["suggested_followups"] if "bar chart" in q)
    gemini.reset_mock()
    response = ask(client, account["csrf_token"], suggestion, original["context_token"])
    assert response.status_code == 200
    result = response.json()
    assert result["analysis"]["filters"] == {"brand_id": "B01"}
    expected_ids = [r["key"] for r in original["analysis"]["rows"][:5]]
    assert [p["key"] for p in result["analysis"]["points"]] == expected_ids
    gemini.assert_not_called()
    gemini.return_value = model_call(
        {**PERIOD, "dimension": "product"}, "compare_performance"
    )
    compared = ask(
        client,
        account["csrf_token"],
        "Compare those products over the same interval.",
        original["context_token"],
    )
    assert compared.status_code == 200
    assert {r["key"] for r in compared.json()["analysis"]["rows"]} == set(expected_ids)


def test_role_is_secondary_to_the_actual_analytical_topic(client, gemini):
    first_questions = []
    for user in ("U01", "U02"):
        account = login(client, user)
        gemini.return_value = model_call(PERIOD, "get_sales_data")
        result = explain(client, account, scope(account, brand_id="B01")).json()
        first_questions.append(result["suggested_followups"][0])
    assert "product" in first_questions[0]
    assert "store" in first_questions[1]
    gemini.return_value = model_call(
        {**PERIOD, "dimension": "store"}, "compare_performance"
    )
    result = ask(client, account["csrf_token"], "Compare stores in Q2 2026").json()
    assert not any(
        q.startswith("Compare store performance") for q in result["suggested_followups"]
    )


def test_edit_can_broaden_to_all_authorized_brands(client, gemini):
    account = login(client, "U02")
    gemini.return_value = model_call({**PERIOD, "brand_id": "B01"}, "get_sales_data")
    result = explain(
        client,
        account,
        scope(account, brand_id="B01", product_id="P001"),
        "Analyze sales for all my brands over this selected period.",
    )
    assert result.status_code == 200
    assert result.json()["analysis"]["filters"] == {}
    assert len(result.json()["analysis"]["brands"]) == 3


def test_named_product_set_never_silently_broadens_in_followups(client, gemini):
    account = login(client, "U02")
    gemini.return_value = model_call(
        {**PERIOD, "dimension": "product"}, "compare_performance"
    )
    original = ask(
        client, account["csrf_token"], "Compare P001 and P002 in Q2 2026"
    ).json()
    assert not any("Compare store" in q for q in original["suggested_followups"])
    gemini.return_value = model_call(
        {**PERIOD, "dimension": "store"}, "compare_performance"
    )
    unsupported = ask(
        client,
        account["csrf_token"],
        "What about stores over this same interval?",
        original["context_token"],
    )
    assert unsupported.json()["status"] == "unsupported"
    assert unsupported.json()["suggested_followups"] == []
    gemini.return_value = model_call(
        {"start_date": "2026-01-01", "end_date": "2026-03-31", "dimension": "product"},
        "compare_performance",
    )
    changed = ask(
        client,
        account["csrf_token"],
        "Compare those products in Q1 2026",
        original["context_token"],
    )
    assert changed.status_code == 200
    assert {r["key"] for r in changed.json()["analysis"]["rows"]} == {"P001", "P002"}


def test_no_suggestions_for_empty_or_unsupported(client, gemini):
    account = login(client, "U02")
    gemini.return_value = model_call(
        {"start_date": "2024-01-01", "end_date": "2024-03-31"}, "get_sales_data"
    )
    empty = ask(client, account["csrf_token"], "Sales in Q1 2024?").json()
    assert empty["status"] == "empty"
    assert empty["suggested_followups"] == []
    unsupported = ask(client, account["csrf_token"], "What is our profit?").json()
    assert unsupported["status"] == "unsupported"
    assert unsupported["suggested_followups"] == []
