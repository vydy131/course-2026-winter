#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

command -v docker >/dev/null 2>&1 || {
  printf '[stop] Ошибка: Docker не установлен.\n' >&2
  exit 1
}

if ! docker info >/dev/null 2>&1; then
  printf '[stop] Docker daemon недоступен: контейнеры уже остановлены или Docker не запущен.\n'
  exit 0
fi

cd "$ROOT_DIR"
printf '[stop] Остановка frontend, backend и PostgreSQL\n'
docker compose down --timeout 30 --remove-orphans
printf '[stop] Сервисы остановлены. База данных и ключи сохранены.\n'
