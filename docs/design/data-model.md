# Модель данных PostgreSQL

## 1. Принципы

- UUID генерируются приложением.
- Все метки времени имеют тип `TIMESTAMPTZ` и отображаются в UTC.
- Хеши и ключи хранятся как `BYTEA` фиксированной длины; в API преобразуются в hex/base64url.
- JSONB используется для подписанных snapshot-объектов, но не заменяет реляционные сущности бюллетеней и вариантов.
- Статусы представлены PostgreSQL ENUM.
- Пользовательские записи не удаляются физически; применяется блокировка.
- Удаление голосования допускается только в `DRAFT`; принятые бюллетени и исторические события сохраняются.

## 2. `users`

| Поле | Тип | Ограничения |
|---|---|---|
| `id` | UUID | PK |
| `email` | CITEXT | NOT NULL, UNIQUE |
| `display_name` | VARCHAR(100) | NOT NULL |
| `password_hash` | VARCHAR(255) | NOT NULL |
| `role` | user_role | NOT NULL, default `VOTER` |
| `is_active` | BOOLEAN | NOT NULL, default true |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `updated_at` | TIMESTAMPTZ | NOT NULL |

`user_role`: `VOTER`, `ORGANIZER`, `ADMIN`. Email нормализуется trim+lowercase до сохранения. Расширение `citext` создаётся миграцией.

## 3. `verification_keys`

| Поле | Тип | Ограничения |
|---|---|---|
| `key_id` | VARCHAR(100) | PK |
| `algorithm` | VARCHAR(20) | NOT NULL, только `Ed25519` |
| `public_key` | BYTEA | NOT NULL, 32 bytes |
| `fingerprint` | BYTEA | NOT NULL, UNIQUE, 32 bytes |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `retired_at` | TIMESTAMPTZ | NULL |

Закрытый ключ в таблице отсутствует. Публичные ключи не удаляются, если связаны с голосованием.

## 4. `elections`

| Поле | Тип | Ограничения |
|---|---|---|
| `id` | UUID | PK |
| `organizer_id` | UUID | FK `users`, RESTRICT |
| `title` | VARCHAR(200) | NOT NULL |
| `description` | TEXT | NULL |
| `status` | election_status | NOT NULL, default `DRAFT` |
| `opens_at` | TIMESTAMPTZ | NOT NULL |
| `closes_at` | TIMESTAMPTZ | NOT NULL, `closes_at > opens_at` |
| `signing_key_id` | VARCHAR(100) | NULL, FK `verification_keys`, RESTRICT |
| `config_hash` | BYTEA | NULL, 32 bytes при наличии |
| `head_hash` | BYTEA | NULL, 32 bytes при наличии |
| `last_ballot_sequence` | BIGINT | NOT NULL, default 0, >= 0 |
| `published_at` | TIMESTAMPTZ | NULL |
| `cancelled_at` | TIMESTAMPTZ | NULL |
| `cancellation_reason` | VARCHAR(1000) | NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `updated_at` | TIMESTAMPTZ | NOT NULL |

`election_status`: `DRAFT`, `SCHEDULED`, `ACTIVE`, `CLOSED`, `PUBLISHED`, `CANCELLED`.

До планирования `signing_key_id`, `config_hash` и `head_hash` пусты. При планировании все три заполняются; начальный `head_hash = config_hash`. После закрытия `last_ballot_sequence` и `head_hash` не изменяются.

Индексы: `(status, opens_at)`, `(status, closes_at)`, `(organizer_id, created_at DESC)`.

## 5. `election_options`

| Поле | Тип | Ограничения |
|---|---|---|
| `id` | UUID | PK |
| `election_id` | UUID | FK `elections`, CASCADE только для удаления черновика |
| `label` | VARCHAR(300) | NOT NULL |
| `position` | INTEGER | NOT NULL, > 0 |
| `created_at` | TIMESTAMPTZ | NOT NULL |

Ограничения:

- UNIQUE `(election_id, position)`;
- UNIQUE `(id, election_id)` для составного FK бюллетеня;
- UNIQUE `(election_id, label)` после trim в сервисе.

Позиции `1..N` и совпадение снимка проверяются сервисом. После планирования INSERT/UPDATE/DELETE вариантов запрещены триггером по статусу родителя.

## 6. `eligibilities`

| Поле | Тип | Ограничения |
|---|---|---|
| `id` | UUID | PK |
| `election_id` | UUID | FK `elections`, CASCADE только для черновика |
| `user_id` | UUID | FK `users`, RESTRICT |
| `has_voted` | BOOLEAN | NOT NULL, default false |
| `created_at` | TIMESTAMPTZ | NOT NULL |

UNIQUE `(election_id, user_id)`. Флаг нужен для явки и блокировки повторной выдачи, но не связан с `ballots`. Время голосования пользователя не хранится.

После планирования добавление и удаление допусков запрещено. `has_voted` может изменяться только `false → true`; обратный переход запрещён триггером.

## 7. `participation_tokens`

| Поле | Тип | Ограничения |
|---|---|---|
| `id` | UUID | PK |
| `eligibility_id` | UUID | FK `eligibilities`, RESTRICT |
| `token_hash` | BYTEA | NOT NULL, UNIQUE, 32 bytes |
| `status` | token_status | NOT NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL |
| `revoked_at` | TIMESTAMPTZ | NULL |

`token_status`: `ISSUED`, `USED`, `REVOKED`. Несколько записей на допуск возможны из-за ротации, но частичный уникальный индекс гарантирует не более одного `ISSUED`:

```sql
CREATE UNIQUE INDEX one_issued_token_per_eligibility
ON participation_tokens(eligibility_id)
WHERE status = 'ISSUED';
```

Открытый токен, `used_at`, `ballot_id` и `receipt_id` не хранятся. Разрешённые переходы: `ISSUED → USED` и `ISSUED → REVOKED`; остальные запрещены.

## 8. `ballots`

| Поле | Тип | Ограничения |
|---|---|---|
| `id` | UUID | PK, создаётся клиентом |
| `election_id` | UUID | FK `elections`, RESTRICT |
| `option_id` | UUID | NOT NULL |
| `sequence` | BIGINT | NOT NULL, > 0 |
| `previous_hash` | BYTEA | NOT NULL, 32 bytes |
| `ballot_hash` | BYTEA | NOT NULL, UNIQUE, 32 bytes |
| `created_at` | TIMESTAMPTZ | NOT NULL, только внутреннее поле |

Ограничения:

- UNIQUE `(election_id, sequence)`;
- FK `(option_id, election_id)` → `election_options(id, election_id)`;
- UPDATE и DELETE запрещены триггером для всех состояний.

`created_at` не экспортируется и не входит в хеш. В таблице отсутствуют `user_id`, `eligibility_id`, `token_id`, IP и user-agent.

Индекс `(election_id, option_id)` используется для подсчёта; `(election_id, sequence)` уже обеспечивает упорядоченное чтение.

## 9. `receipts`

| Поле | Тип | Ограничения |
|---|---|---|
| `ballot_id` | UUID | PK, FK `ballots`, RESTRICT |
| `payload` | JSONB | NOT NULL |
| `signature` | BYTEA | NOT NULL, 64 bytes |
| `created_at` | TIMESTAMPTZ | NOT NULL |

Payload соответствует `verification-protocol.md`. Отдельный `user_id` отсутствует. UPDATE и DELETE запрещены триггером.

## 10. `signed_checkpoints`

| Поле | Тип | Ограничения |
|---|---|---|
| `election_id` | UUID | PK, FK `elections`, RESTRICT |
| `payload` | JSONB | NOT NULL |
| `signature` | BYTEA | NOT NULL, 64 bytes |
| `created_at` | TIMESTAMPTZ | NOT NULL |

Одна контрольная точка на голосование. UPDATE и DELETE запрещены триггером.

## 11. `election_results`

| Поле | Тип | Ограничения |
|---|---|---|
| `election_id` | UUID | PK, FK `elections`, RESTRICT |
| `payload` | JSONB | NOT NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL |

Payload содержит `ballot_count`, `counts` и `leaders`. Создаётся при публикации после пересчёта. UPDATE и DELETE запрещены; исправление требует новой версии протокола и явной процедуры, а не перезаписи.

## 12. `audit_events`

| Поле | Тип | Ограничения |
|---|---|---|
| `id` | UUID | PK |
| `actor_user_id` | UUID | NULL, FK `users`, RESTRICT |
| `election_id` | UUID | NULL, FK `elections`, RESTRICT |
| `action` | VARCHAR(100) | NOT NULL |
| `entity_type` | VARCHAR(50) | NOT NULL |
| `entity_id` | UUID | NULL |
| `request_id` | UUID | NOT NULL |
| `details` | JSONB | NOT NULL, default `{}` |
| `created_at` | TIMESTAMPTZ | NOT NULL |

UPDATE и DELETE запрещены триггером. Индексы `(created_at DESC)`, `(actor_user_id, created_at DESC)`, `(election_id, created_at DESC)`. Details формируется по allowlist и не содержит пароли, токены, подписи, бюллетени или персональные данные участников.

## 13. Связи и отсутствие деанонимизирующего FK

```text
users ──< eligibilities >── elections ──< ballots >── election_options
             │                    │          │
             └──< participation_tokens        └── receipts

elections ── signed_checkpoints
elections ── election_results
users ──< audit_events
verification_keys ──< elections
```

Путь `users → eligibilities → elections → ballots` показывает только принадлежность к одному голосованию. Он не определяет, какой именно бюллетень принадлежит пользователю. `participation_tokens` не имеет связи с `ballots`.

## 14. Триггеры и правила БД

Миграции создают функции для:

1. запрета UPDATE/DELETE `ballots`, `receipts`, `signed_checkpoints`, `election_results`, `audit_events`;
2. запрета изменения конфигурационных полей election, если `OLD.status <> 'DRAFT'`, кроме разрешённых служебных полей;
3. запрета изменения options/eligibility после планирования;
4. проверки допустимых переходов статуса election и token;
5. запрета обратного изменения `has_voted`;
6. запрета DELETE election, если `OLD.status <> 'DRAFT'`.

Сервисные проверки дают понятные ошибки API, а триггеры являются последним рубежом, а не основным источником пользовательских сообщений.

## 15. Пример жизненного цикла данных

До планирования существуют election, options и eligibilities. При планировании появляются config/head hash и key ID. При выдаче создаётся hashed token. При голосовании в одной транзакции меняются token/eligibility/election и появляются ballot+receipt. При закрытии добавляется checkpoint. При публикации добавляется result snapshot, а status меняется на `PUBLISHED`.

## 16. Диаграмма

[ER-диаграмма](../../attachments/diagrams/puml/er-model.puml)
