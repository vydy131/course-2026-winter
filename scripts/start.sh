#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEY_PATH="$ROOT_DIR/backend/keys/ed25519-private.pem"

log() {
  printf '\n[%s] %s\n' "start" "$1"
}

fail() {
  printf '\n[start] Ошибка: %s\n' "$1" >&2
  exit 1
}

command -v docker >/dev/null 2>&1 || fail "Docker не установлен."
command -v curl >/dev/null 2>&1 || fail "curl не установлен."
docker compose version >/dev/null 2>&1 || fail "Плагин Docker Compose недоступен."

if ! docker info >/dev/null 2>&1; then
  if [[ "$(uname -s)" == "Darwin" ]] && command -v open >/dev/null 2>&1; then
    log "Запуск Docker Desktop"
    open -a Docker || true
  fi
  log "Ожидание Docker daemon"
  for _ in {1..45}; do
    if docker info >/dev/null 2>&1; then
      break
    fi
    sleep 2
  done
fi
docker info >/dev/null 2>&1 || fail "Docker daemon не запустился. Запустите Docker и повторите команду."

cd "$ROOT_DIR"
if [[ ! -f .env ]]; then
  log "Создание .env из .env.example"
  cp .env.example .env
fi

mkdir -p "$ROOT_DIR/backend/keys"
if [[ ! -f "$KEY_PATH" ]]; then
  log "Генерация Ed25519-ключа"
  if command -v uv >/dev/null 2>&1; then
    (cd "$ROOT_DIR/backend" && uv run python scripts/generate_key.py)
  else
    docker run --rm -i \
      -v "$ROOT_DIR/backend/keys:/keys" \
      python:3.13-slim \
      sh -c 'pip install --quiet cryptography && python -' <<'PY'
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

path = Path("/keys/ed25519-private.pem")
key = Ed25519PrivateKey.generate()
path.write_bytes(
    key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
)
path.chmod(0o600)
PY
  fi
fi

log "Сборка и последовательный запуск PostgreSQL, backend и frontend"
docker compose up -d --build --remove-orphans

log "Ожидание готовности сервисов"
ready=false
for _ in {1..60}; do
  if curl -fsS http://localhost:8001/health/ready >/dev/null 2>&1 \
    && curl -fsS http://localhost:8080/health/ready >/dev/null 2>&1 \
    && curl -fsS http://localhost:8080/ >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 2
done

if [[ "$ready" != true ]]; then
  docker compose ps || true
  docker compose logs --tail=100 || true
  fail "Сервисы не перешли в состояние готовности."
fi

log "Все сервисы запущены"
printf 'Frontend: http://localhost:8080\n'
printf 'Backend:  http://localhost:8001\n'
printf 'Health:   http://localhost:8080/health/ready\n'
printf 'Останов:  %s/scripts/stop.sh\n' "$ROOT_DIR"
