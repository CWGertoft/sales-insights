"""Optional isolated UI verification with real SQL and deterministic Gemini replies.

Not an application entry point. Requires SALES_INSIGHTS_VERIFY_POSTGRES=1 and binds only
inside the disposable Compose network. Never use with the developer's database.
"""

import json
import os
from unittest.mock import patch

import uvicorn
from google.genai import types

from app.main import app


def generate(*, contents, config, **kwargs):
    if config.response_schema:
        raise ValueError("Synthetic provider failure exercises verified fallback")
    question = json.loads(contents)["question"].lower()
    arguments = {"start_date": "2026-04-01", "end_date": "2026-06-30"}
    if "chart" in question or "table" in question:
        name = "prepare_visualization"
        arguments.update(
            chart_type="pie"
            if "pie" in question
            else "line"
            if "line" in question
            else "bar",
            group_by="month"
            if "line" in question
            else "product"
            if "product" in question
            else "brand",
        )
    elif "contributed" in question or "compare " in question:
        name = "compare_performance"
        arguments.update(
            dimension="store" if "store" in question else "product",
            rank_by="decline" if "decline" in question else "revenue",
        )
    else:
        name = "calculate_metrics"
    if "q1 2026" in question:
        arguments.update(start_date="2026-01-01", end_date="2026-03-31")
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    role="model",
                    parts=[types.Part.from_function_call(name=name, args=arguments)],
                )
            )
        ]
    )


if __name__ == "__main__":
    if os.getenv("SALES_INSIGHTS_VERIFY_POSTGRES") != "1":
        raise SystemExit("This server requires the isolated verification environment")
    os.environ["GEMINI_API_KEY"] = "mock-not-a-real-key"
    with patch("app.ai.gemini.genai.Client") as client:
        model = client.return_value.__enter__.return_value.models.generate_content
        model.side_effect = generate
        uvicorn.run(app, host="0.0.0.0", port=8001, log_level="warning")
