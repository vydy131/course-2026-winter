from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import DomainError
from app.core.config import get_settings
from app.models import Ballot, Election, ElectionOption, ElectionResult, ElectionStatus, Eligibility


def aggregate_election(db: Session, election: Election) -> dict[str, Any]:
    eligible_count = (
        db.scalar(
            select(func.count())
            .select_from(Eligibility)
            .where(Eligibility.election_id == election.id)
        )
        or 0
    )
    voted_count = (
        db.scalar(
            select(func.count())
            .select_from(Eligibility)
            .where(Eligibility.election_id == election.id, Eligibility.has_voted)
        )
        or 0
    )
    options = db.scalars(
        select(ElectionOption)
        .where(ElectionOption.election_id == election.id)
        .order_by(ElectionOption.position)
    ).all()
    published_result = db.get(ElectionResult, election.id)
    counts = []
    for option in options:
        if election.status == ElectionStatus.PUBLISHED and published_result is not None:
            votes = next(
                (
                    item["votes"]
                    for item in published_result.payload["counts"]
                    if item["option_id"] == str(option.id)
                ),
                0,
            )
        else:
            votes = (
                db.scalar(
                    select(func.count())
                    .select_from(Ballot)
                    .where(Ballot.election_id == election.id, Ballot.option_id == option.id)
                )
                or 0
            )
        counts.append({"label": option.label, "votes": votes})
    return {
        "title": election.title,
        "status": election.status.value,
        "eligible_count": eligible_count,
        "voted_count": voted_count,
        "ballot_count": election.last_ballot_sequence,
        "turnout_percent": round(voted_count * 100 / eligible_count, 2) if eligible_count else 0,
        "counts": counts,
    }


def fallback_summary(data: dict[str, Any]) -> str:
    counts_text = ", ".join(f"{item['label']}: {item['votes']}" for item in data["counts"])
    maximum = max((item["votes"] for item in data["counts"]), default=0)
    leaders = [
        item["label"]
        for item in data["counts"]
        if data["ballot_count"] and item["votes"] == maximum
    ]
    leader_text = ", ".join(leaders) if leaders else "не определён"
    return (
        f"По голосованию «{data['title']}» подано {data['voted_count']} из "
        f"{data['eligible_count']} допущенных участников ({data['turnout_percent']}%). "
        f"Лидер или лидеры: {leader_text}. Распределение голосов: {counts_text}. "
        "Резюме сформировано локально по агрегированным данным без привлечения внешней AI-модели."
    )


def request_model_summary(prompt: str) -> tuple[str, str]:
    settings = get_settings()
    try:
        response = httpx.post(
            f"{settings.ai_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.ai_api_key}"},
            json={
                "model": settings.ai_model,
                "temperature": settings.ai_temperature,
                "max_tokens": settings.ai_max_tokens,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Ты аналитик голосований. Пиши кратко, точно и по-русски, "
                            "только по данным пользователя."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=settings.ai_timeout_seconds,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"].strip()
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        if status in (401, 403):
            raise DomainError(
                502,
                "AI_AUTH_ERROR",
                "AI-провайдер отклонил API-ключ. Проверьте ключ и регион endpoint.",
            ) from error
        if status == 429:
            raise DomainError(
                502, "AI_RATE_LIMITED", "Превышен лимит запросов AI-провайдера"
            ) from error
        raise DomainError(502, "AI_PROVIDER_ERROR", "AI-провайдер отклонил запрос") from error
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
        raise DomainError(
            502, "AI_PROVIDER_ERROR", "Не удалось получить ответ AI-модели"
        ) from error
    if not content:
        raise DomainError(502, "AI_PROVIDER_ERROR", "AI-модель вернула пустой ответ")
    return content, settings.ai_model


def generate_summary(db: Session, election: Election) -> dict[str, Any]:
    data = aggregate_election(db, election)
    settings = get_settings()
    if not settings.ai_enabled:
        return {
            "summary": fallback_summary(data),
            "source": "local_fallback",
            "model": "deterministic",
            "generated_at": datetime.now(UTC).isoformat(),
        }
    if not settings.ai_api_key:
        raise DomainError(503, "AI_NOT_CONFIGURED", "Не задан AI_API_KEY")
    prompt = (
        "Сформируй итоговый отчёт для организатора на 2–3 абзаца: "
        "явка, лидеры, распределение голосов "
        "и нейтральный вывод. Не придумывай причины и не оценивай личностей. Данные: "
        f"название={data['title']}; статус={data['status']}; допущено={data['eligible_count']}; "
        f"проголосовало={data['voted_count']}; явка={data['turnout_percent']}%; "
        f"варианты={data['counts']}."
    )
    summary, model = request_model_summary(prompt)
    return {
        "summary": summary,
        "source": "openai_compatible",
        "model": model,
        "generated_at": datetime.now(UTC).isoformat(),
    }
