# Спецификация REST API v1

## 1. Общие правила

- Base URL: `/api/v1`.
- Формат: JSON UTF-8; даты — RFC 3339 UTC.
- Аутентификация: `Authorization: Bearer <access_token>`, кроме публичных endpoint'ов и подачи бюллетеня по одноразовому токену.
- Роли: `VOTER`, `ORGANIZER`, `ADMIN`.
- Идентификаторы — UUID. Хеши — lowercase hex[64]. Подписи и ключи — base64url без padding.
- Успешное создание возвращает `201`, повтор уже принятого бюллетеня — `200` с той же квитанцией.
- Списки используют `offset` (по умолчанию 0) и `limit` (по умолчанию 50, максимум 200).
- Публичные экспорты неизменяемы и возвращают `ETag` на основе `head_hash`.
- В production требуется HTTPS. CORS разрешён только явно настроенным origin.

## 2. Формат ошибок

```json
{
  "error": {
    "code": "ELECTION_NOT_ACTIVE",
    "message": "Голосование сейчас не принимает бюллетени",
    "request_id": "8f8c1ec2-4a3b-46b6-916c-45859be63534",
    "details": null
  }
}
```

| HTTP | Применение |
|---|---|
| 400 | Некорректный формат запроса или нарушение бизнес-правила |
| 401 | Отсутствует/недействителен access token |
| 403 | Недостаточно роли или пользователь заблокирован |
| 404 | Объект не найден либо скрыт от текущего пользователя |
| 409 | Конфликт состояния, уникальности, повторного участия или UUID |
| 422 | Ошибка схемы Pydantic с массивом `details.fields` |
| 429 | Превышен лимит запросов |
| 500 | Внутренняя ошибка без раскрытия stack trace |
| 503 | БД или ключ недоступны |

Стабильные коды включают `VALIDATION_ERROR`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `EMAIL_EXISTS`, `ELECTION_INVALID_STATE`, `ELECTION_NOT_ACTIVE`, `NOT_ELIGIBLE`, `TOKEN_INVALID`, `TOKEN_ALREADY_USED`, `BALLOT_ID_CONFLICT`, `INTEGRITY_CHECK_FAILED`, `RECEIPT_NOT_FOUND`, `RECEIPT_HASH_MISMATCH`, `RECEIPT_SIGNATURE_INVALID`, `RATE_LIMITED`.

## 3. Аутентификация и пользователи

### `POST /auth/register`

Доступ: гость. Лимит: 5 запросов/минуту с IP.

```json
{
  "email": "user@example.org",
  "display_name": "Тестовый пользователь",
  "password": "not-a-real-password"
}
```

Пароль: 12–128 символов. Ответ `201`: публичный профиль без password hash. Повтор email — `409 EMAIL_EXISTS`.

### `POST /auth/login`

Доступ: гость. Лимит: 5 запросов/минуту с IP и email.

```json
{"email": "user@example.org", "password": "not-a-real-password"}
```

Ответ `200`:

```json
{
  "access_token": "JWT",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "UUID",
    "email": "user@example.org",
    "display_name": "Тестовый пользователь",
    "role": "VOTER"
  }
}
```

Неверный email/пароль и заблокированный пользователь получают неспецифичное сообщение об ошибке входа.

### `GET /users/me`

Доступ: любая активная роль. Возвращает текущий профиль.

### `GET /admin/users?offset=0&limit=50&query=&role=&is_active=`

Доступ: `ADMIN`. Возвращает `items`, `total`, `offset`, `limit`. Password hash отсутствует.

### `PATCH /admin/users/{user_id}`

Доступ: `ADMIN`. Тело может содержать `role` и/или `is_active`. Запрещено заблокировать или понизить последнего активного администратора. Ответ `200`; действие попадает в аудит.

## 4. Голосования

### `POST /elections`

Доступ: `ORGANIZER`.

```json
{
  "title": "Выбор направления",
  "description": "Описание",
  "opens_at": "2026-12-30T09:00:00.000000Z",
  "closes_at": "2026-12-31T18:00:00.000000Z"
}
```

Ответ `201`: объект в `DRAFT`.

### `GET /elections?scope=available&offset=0&limit=50`

Доступ: активный пользователь.

- `scope=available` — голосования, к которым пользователь допущен;
- `scope=organized` — собственные голосования организатора;
- `scope=all` — только `ADMIN`.

Возвращаются карточки без списка участников и без распределения голосов.

### `GET /elections/{election_id}`

Доступ: допущенный участник, владелец или admin. После публикации также гость. Возвращает параметры, options, состояние, сроки и собственное `participation_status` для авторизованного пользователя.

### `PATCH /elections/{election_id}`

Доступ: владелец. Только `DRAFT`; те же поля, что при создании. Возвращает `200`.

### `DELETE /elections/{election_id}`

Доступ: владелец. Только `DRAFT`, ответ `204`. После планирования используется отмена, а не удаление.

### `PUT /elections/{election_id}/options`

Доступ: владелец. Только `DRAFT`; атомарно заменяет список.

```json
{
  "options": [
    {"id": "UUID или null", "label": "Вариант А", "position": 1},
    {"id": "UUID или null", "label": "Вариант Б", "position": 2}
  ]
}
```

Минимум два варианта, непустые уникальные label, непрерывные позиции. Ответ `200`: полный список со стабильными UUID.

### `POST /elections/{election_id}/schedule`

Доступ: владелец. Проверяет период в будущем, options, допуск и ключ. Создаёт `config_hash`, назначает `signing_key_id`, переводит в `SCHEDULED`. Ответ `200`.

### `POST /elections/{election_id}/cancel`

Доступ: владелец. До `PUBLISHED`.

```json
{"reason": "Причина отмены"}
```

Ответ `200`. Операция необратима, бюллетени не публикуются.

### `POST /elections/{election_id}/publish`

Доступ: владелец. Только `CLOSED`; при необходимости сначала формирует checkpoint. Проверяет цепочку, создаёт result snapshot, переводит в `PUBLISHED`. Повтор уже опубликованного возвращает `200` с теми же результатами.

### `GET /elections/{election_id}/turnout`

Доступ: владелец.

```json
{
  "eligible_count": 20,
  "voted_count": 7,
  "turnout_percent": 35.0,
  "as_of": "2026-12-30T12:00:00.000000Z"
}
```

Распределение голосов и время участия конкретного лица отсутствуют.

## 5. Допуск и одноразовые токены

### `GET /elections/{election_id}/eligibilities?offset=0&limit=50`

Доступ: владелец. Возвращает пользователя и `has_voted`; endpoint не предоставляет бюллетень пользователя.

### `POST /elections/{election_id}/eligibilities`

Доступ: владелец, только `DRAFT`.

```json
{"user_ids": ["UUID", "UUID"]}
```

Ответ `200`: число добавленных и уже существующих записей. Неизвестные UUID отклоняют всю операцию.

### `DELETE /elections/{election_id}/eligibilities/{user_id}`

Доступ: владелец, только `DRAFT`. Ответ `204`.

### `POST /elections/{election_id}/participation-token`

Доступ: допущенный активный пользователь, состояние `ACTIVE`, `has_voted=false`. Лимит: 10 запросов/минуту.

Ответ `201`:

```json
{
  "token": "base64url raw token",
  "election_id": "UUID",
  "expires_at": "closes_at"
}
```

При повторном запросе до голосования прежний токен отзывается и создаётся новый. После участия — `409 TOKEN_ALREADY_USED`. Тело и ответ не журналируются.

## 6. Бюллетени и квитанции

### `POST /elections/{election_id}/ballots`

Доступ: по одноразовому токену, Bearer не требуется. Лимит по IP не должен блокировать общий NAT при штатной нагрузке; основная защита — токен.

```json
{
  "ballot_id": "UUID, один раз созданный клиентом",
  "option_id": "UUID",
  "token": "base64url raw token"
}
```

Ответ `201` для нового и `200` для идемпотентного повтора:

```json
{
  "payload": {
    "ballot_hash": "hex[64]",
    "ballot_id": "UUID",
    "config_hash": "hex[64]",
    "election_id": "UUID",
    "format": "transparent-vote-receipt",
    "key_id": "local-2026-01",
    "sequence": 1,
    "version": 1
  },
  "signature": "base64url"
}
```

Ошибки: неактивное голосование, неверный вариант/токен, использованное право, конфликт UUID. Для невалидного токена не раскрывается, какой именно компонент не найден.

### `POST /receipts/verify`

Доступ: гость. Тело — полный объект квитанции. Проверяет подпись, наличие бюллетеня и совпадение hash.

```json
{
  "valid": true,
  "status": "VALID",
  "ballot_id": "UUID",
  "sequence": 1,
  "registry_published": false,
  "checks": {
    "signature": true,
    "ballot_found": true,
    "hash_matches": true,
    "chain_valid": null
  }
}
```

После публикации дополнительно проверяется полная цепочка (`chain_valid=true/false`). Некорректная квитанция возвращает `200` с `valid=false` и машинным `status`; неизвестный election может вернуть `404`.

## 7. Публичные результаты и проверка

Все endpoint'ы этого раздела до `PUBLISHED` возвращают `404 RESULTS_NOT_PUBLISHED` и не раскрывают реестр.

### `GET /public/elections/{election_id}/results`

Доступ: гость. Возвращает election metadata, `ballot_count`, `counts` с labels, `leaders`, checkpoint payload/signature и fingerprint.

### `GET /public/elections/{election_id}/registry?offset=0&limit=50`

Доступ: гость. Возвращает обезличенные ballot-записи и общий `total`. Персональные и сетевые данные отсутствуют.

### `GET /public/elections/{election_id}/export.json`

Доступ: гость. `Content-Disposition: attachment`; полный формат описан в `public-data-format.md`.

### `GET /public/elections/{election_id}/export.csv`

Доступ: гость. CSV-бюллетени для ручного анализа; не заменяет JSON.

### `GET /public/elections/{election_id}/verification-key`

Доступ: гость. Возвращает key ID, algorithm, value и fingerprint.

### `POST /public/elections/{election_id}/verify`

Доступ: гость. Запускает серверную проверку опубликованного снимка и возвращает массив проверок, fingerprint, `head_hash`, `valid`. Независимый CLI остаётся основным способом проверки без доверия серверу.

## 8. Аудит

### `GET /admin/audit?offset=0&limit=50&actor_id=&election_id=&action=&from=&to=`

Доступ: `ADMIN`. Возвращает управляющие события в обратном хронологическом порядке. Содержимое бюллетеней, токены и подписи не включаются.

## 9. Служебные endpoint'ы

- `GET /health/live` — процесс запущен, `200`.
- `GET /health/ready` — доступны БД и ключевая конфигурация, `200` или `503`.
- `GET /docs`, `GET /openapi.json` — Swagger/OpenAPI только при включённой настройке документации.

## 10. Ограничение частоты

Для локального прототипа используется in-memory limiter с учётом trusted proxy только при явной настройке. Вход — 5/минуту, регистрация — 5/минуту, выдача токена — 10/минуту, остальные mutating API — 60/минуту. Ответ `429` содержит `Retry-After`. Для нескольких экземпляров требуется внешнее хранилище лимитов.
