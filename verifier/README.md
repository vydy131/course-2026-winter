# Независимый проверщик Transparent Vote

Проверяет `transparent-vote-export` версии 1 без подключения к PostgreSQL и без импорта backend.

## Установка

```bash
cd verifier
uv sync
```

## Проверка

```bash
uv run transparent-vote-verify path/to/export.json \
  --trusted-fingerprint SHA256_FINGERPRINT \
  --receipt path/to/receipt.json
```

Код `0` выводится только после успешной проверки конфигурации, всей хеш-цепочки, Ed25519-подписи, итоговых сумм и, при наличии аргумента, квитанции. Любая ошибка возвращает код `1` и стабильный код причины.

Для доверия к подписи необходимо получить fingerprint из независимого канала. Проверка без `--trusted-fingerprint` подтверждает внутреннюю согласованность файла, но не подлинность ключа.

## Тесты

```bash
uv run pytest
uv run ruff check .
```
