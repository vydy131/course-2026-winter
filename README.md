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

## Быстрый запуск

Требуются Docker, Docker Compose и curl. Запуск из любого каталога:

```bash
./scripts/start.sh
```

Скрипт запускает Docker Desktop при необходимости, создаёт `.env` и Ed25519-ключ при их отсутствии, собирает контейнеры и ждёт готовности всех сервисов. Повторный запуск не перезаписывает конфигурацию и ключ.

Корректная остановка с сохранением БД и ключей:

```bash
./scripts/stop.sh
```

Ручной эквивалент запуска: `cp .env.example .env`, затем `cd backend && uv run python scripts/generate_key.py`, после чего `docker compose up --build` из корня. Если `uv` не установлен, стартовый скрипт создаст ключ внутри временного Docker-контейнера. Не удаляйте ключ, пока нужно подписывать новые квитанции или проверять старые голосования этим ключом.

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

## Демонстрационные данные

После запуска сервисов выполните:

```bash
cd backend
uv run python scripts/seed_demo.py
```

Скрипт идемпотентно создаёт администратора, организатора, трёх избирателей, активное и опубликованное голосования. Доступы только для локальной демонстрации:

- `admin@demo.example` / `DemoAdmin123!`;
- `organizer@demo.example` / `DemoOrganizer123!`;
- `voter1@demo.example`, `voter2@demo.example`, `voter3@demo.example` / `DemoVoter123!`.

Опубликованное демонстрационное голосование имеет корректную подписанную цепочку и может быть проверено через веб-интерфейс и независимый CLI.

## AI-отчёт организатора

На карточке закрытого или опубликованного голосования доступна кнопка «Сформировать AI-отчёт». Backend отправляет только название, статус, явку и агрегированное распределение голосов; персональные данные и отдельные бюллетени не передаются.

По умолчанию включён локальный fallback (`AI_ENABLED=false`), который формирует детерминированное резюме и явно обозначает его в интерфейсе. Для OpenAI-совместимого провайдера укажите в `.env`:

```env
AI_ENABLED=true
AI_BASE_URL=https://api.openai.com/v1
AI_API_KEY=your-secret-key
AI_MODEL=gpt-4o-mini
AI_TIMEOUT_SECONDS=30
```

Поддерживаются и другие провайдеры с endpoint'ом `/chat/completions`, включая совместимые корпоративные и локальные серверы. Ключ не добавляется в Git. При ошибке провайдера возвращается управляемая ошибка `AI_PROVIDER_ERROR`, а при отклонённой аутентификации — `AI_AUTH_ERROR`.

Для **Kimi Code** используется отдельный endpoint:

```env
AI_ENABLED=true
AI_BASE_URL=https://api.kimi.com/coding/v1
AI_API_KEY=your-kimi-code-key
AI_MODEL=kimi-k3.1-pro
AI_TEMPERATURE=1.0
AI_MAX_TOKENS=2000
```

Kimi Code принимает только `temperature=1.0` для этой модели, а часть лимита расходуется на reasoning, поэтому увеличенный `AI_MAX_TOKENS` предотвращает обрыв итогового текста.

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

Браузерные E2E запускаются после `./scripts/start.sh` и заполнения демонстрационных данных:

```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

Тесты проверяют подачу голоса и квитанцию (либо повторное использование права), публичные результаты, экспорт без email и мобильный viewport 390 px. Фактические скриншоты сохраняются в `attachments/screenshots/`.

Нагрузочные тесты k6 создают новый набор из 1000 токенов, выполняют чтение при 20 VU и подачу 1000 бюллетеней, затем проверяют итоговую цепочку:

```bash
./scripts/load-test.sh
```

Фактические результаты приведены в `docs/testing/load-results.md`, k6 summaries — в `attachments/exports/`.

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
- [Пояснительная записка DOCX](docs/report/Transparent_Vote_Report.docx)
- [Пояснительная записка PDF](docs/report/Transparent_Vote_Report.pdf)
- [Проверка пояснительной записки](docs/report/VALIDATION.md)

Секреты, `.env`, PEM-ключи, зависимости и локальные настройки IDE не добавляются в Git.
