# Transparent Vote

Учебная платформа онлайн-голосования с обезличенным реестром, подписанными квитанциями и независимой проверкой результатов.

Проект выполняется по теме «Создание платформы для онлайн-голосования с обеспечением прозрачности и верификации».

## Реализовано

- регистрация, вход и роли `VOTER`, `ORGANIZER`, `ADMIN`;
- подготовка голосования, вариантов и списка допуска;
- жизненный цикл `DRAFT → SCHEDULED → ACTIVE → CLOSED → PUBLISHED`;
- одноразовые токены и атомарная защита от повторного голосования;
- JCS, SHA-256 хеш-цепочка и Ed25519-квитанции;
- закрытая контрольная точка и пересчёт результатов;
- публичные JSON/CSV после публикации;
- отдельный CLI для независимой проверки;
- React-интерфейс для основных сценариев;
- PostgreSQL append-only триггеры и Docker Compose.

Проект является учебным прототипом прикладного аудита, а не системой для государственных выборов. Ограничения описаны в [модели безопасности](docs/design/security-and-threats.md).

## Быстрый запуск

Требуются Docker и Docker Compose.

```bash
cp .env.example .env
cd backend
uv run python scripts/generate_key.py
cd ..
docker compose up --build
```

Если `uv` не установлен, ключ можно создать в любом Python-окружении с пакетом `cryptography`. Ключ создаётся один раз; повторная генерация с другим файлом может сделать старые квитанции непроверяемыми.

Адреса:

- интерфейс: http://localhost:8080;
- backend: http://localhost:8001;
- PostgreSQL на хосте: `localhost:55432` (нестандартный порт, чтобы не конфликтовать с локальной БД).

Создание первого администратора:

```bash
cd backend
uv run python scripts/seed_admin.py admin@example.org 'replace-with-strong-password'
```

Создание организатора:

```bash
uv run python scripts/seed_admin.py organizer@example.org 'replace-with-strong-password' \
  --name 'Организатор' --role ORGANIZER
```

Пользователь регистрируется через интерфейс, после чего организатор добавляет его UUID в список допуска. UUID виден администратору на странице пользователей.

## Проверка экспорта

После публикации скачайте JSON на странице результатов, затем выполните:

```bash
cd verifier
uv sync
uv run transparent-vote-verify ../path/to/export.json \
  --trusted-fingerprint FINGERPRINT_С_СТРАНИЦЫ_РЕЗУЛЬТАТОВ \
  --receipt ../path/to/receipt.json
```

`VALID` и код 0 означают успешную проверку конфигурации, всей цепочки, контрольной подписи, итоговых сумм и квитанции. Подробности: [публичный формат](docs/design/public-data-format.md).

## Локальные проверки

```bash
cd backend
uv sync
uv run pytest
uv run ruff check app tests scripts
uv run mypy app

cd ../frontend
npm ci
npm run lint
npm run typecheck
npm test
npm run build

cd ../verifier
uv sync
uv run pytest
uv run ruff check .
```

Backend-тесты используют PostgreSQL проекта. Перед ними должны быть запущены `docker compose up -d db` и применены миграции `cd backend && uv run alembic upgrade head`.

## Структура

```text
course-winter-2026/
├── ai/                 # План и правила работы для ИИ
├── attachments/        # Puml, PNG, макеты, скриншоты и примеры
├── backend/            # FastAPI, SQLAlchemy, Alembic и тесты
├── frontend/           # React, TypeScript, Vite и Nginx
├── verifier/           # Независимый Python CLI
├── docs/               # Анализ, проектирование и отчётность
├── compose.yaml
└── .env.example
```

## Документы

- [Актуальный план](ai/PROJECT_PLAN.md)
- [Правила работы](ai/WORKING_RULES.md)
- [Анализ предметной области](docs/analysis/domain-analysis.md)
- [Проектная документация](docs/design/README.md)
- [Протокол верификации](docs/design/verification-protocol.md)
- [План тестирования](docs/design/test-plan.md)

Секреты, `.env`, PEM-ключи, зависимости и локальные настройки IDE не добавляются в Git.
