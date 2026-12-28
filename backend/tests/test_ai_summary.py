from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.api.errors import DomainError
from app.modules.insights.service import fallback_summary, generate_summary, request_model_summary

DATA = {
    "title": "Тестовое голосование",
    "status": "PUBLISHED",
    "eligible_count": 10,
    "voted_count": 8,
    "ballot_count": 8,
    "turnout_percent": 80.0,
    "counts": [{"label": "А", "votes": 5}, {"label": "Б", "votes": 3}],
}


def test_fallback_contains_only_aggregates() -> None:
    result = fallback_summary(DATA)

    assert "8 из 10" in result
    assert "80.0%" in result
    assert "А: 5" in result
    assert "Б: 3" in result
    assert "email" not in result


def test_openai_compatible_provider(monkeypatch: Any) -> None:
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"choices": [{"message": {"content": "Краткий отчёт"}}]}

    monkeypatch.setattr(
        "app.modules.insights.service.get_settings",
        lambda: SimpleNamespace(
            ai_base_url="https://ai.example/v1",
            ai_api_key="test-key",
            ai_model="test-model",
            ai_timeout_seconds=1,
            ai_temperature=1.0,
            ai_max_tokens=1200,
        ),
    )
    monkeypatch.setattr(
        "app.modules.insights.service.httpx.post", lambda *args, **kwargs: Response()
    )

    summary, model = request_model_summary("Агрегированные данные")

    assert summary == "Краткий отчёт"
    assert model == "test-model"


def test_missing_api_key_is_reported(monkeypatch: Any) -> None:
    monkeypatch.setattr(
        "app.modules.insights.service.get_settings",
        lambda: SimpleNamespace(ai_enabled=True, ai_api_key=""),
    )
    monkeypatch.setattr(
        "app.modules.insights.service.aggregate_election", lambda db, election: DATA
    )

    with pytest.raises(DomainError) as error:
        generate_summary(None, None)  # type: ignore[arg-type]

    assert error.value.code == "AI_NOT_CONFIGURED"


def test_provider_authentication_error(monkeypatch: Any) -> None:
    response = httpx.Response(401, request=httpx.Request("POST", "https://ai.example/chat"))
    monkeypatch.setattr(
        "app.modules.insights.service.get_settings",
        lambda: SimpleNamespace(
            ai_base_url="https://ai.example/v1",
            ai_api_key="invalid-key",
            ai_model="test-model",
            ai_timeout_seconds=1,
            ai_temperature=1.0,
            ai_max_tokens=1200,
        ),
    )
    monkeypatch.setattr("app.modules.insights.service.httpx.post", lambda *args, **kwargs: response)

    with pytest.raises(DomainError) as error:
        request_model_summary("test")

    assert error.value.code == "AI_AUTH_ERROR"
