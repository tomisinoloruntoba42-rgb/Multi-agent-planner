from unittest.mock import patch

from fastapi.testclient import TestClient
from openai import OpenAIError

from app.main import app


def test_plan_is_created_when_optional_openai_review_fails():
    client = TestClient(app)
    with patch(
        "app.main.optional_llm_review",
        side_effect=OpenAIError("model unavailable"),
    ):
        response = client.post(
            "/plans",
            json={
                "week_start": "2026-12-21",
                "goals": [
                    {
                        "title": "Finish proposal",
                        "target": "Complete first draft",
                        "priority": 5,
                        "hours_needed": 2,
                    }
                ],
            },
        )

    assert response.status_code == 200
    plan = response.json()
    assert plan["events"]
    assert any("OpenAI review unavailable" in note for note in plan["resolution_notes"])
