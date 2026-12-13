#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

./scripts/start.sh
(cd backend && uv run python scripts/seed_load.py)

mkdir -p test-results
K6_IMAGE="grafana/k6:latest"
docker pull "$K6_IMAGE"

docker run --rm \
  -v "$ROOT_DIR:/work" \
  -w /work \
  "$K6_IMAGE" run \
  --summary-export /work/test-results/read-summary.json \
  tests/load/read.js

docker run --rm \
  -v "$ROOT_DIR:/work" \
  -w /work \
  "$K6_IMAGE" run \
  --summary-export /work/test-results/cast-summary.json \
  tests/load/cast.js

printf '\n[load] Проверка итогового реестра\n'
(cd backend && uv run python - <<'PY'
import json
from pathlib import Path
from app.core.database import SessionLocal
from app.models import Election
from app.modules.verification.service import verify_chain

election_id = json.loads(Path("../test-results/load-tokens.json").read_text())["election_id"]
with SessionLocal() as db:
    election = db.get(Election, election_id)
    verify_chain(db, election)
    print(f"VALID: {election.last_ballot_sequence} ballots, head={election.head_hash.hex()}")
PY
)
printf '\n[load] Отчёты: test-results/read-summary.json и test-results/cast-summary.json\n'
