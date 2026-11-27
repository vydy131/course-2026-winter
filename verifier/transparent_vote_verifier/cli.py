import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from transparent_vote_verifier.core import verify_export, verify_receipt
from transparent_vote_verifier.errors import VerificationFailure


def load_json(path: Path) -> Any:
    def reject_constant(value: str) -> None:
        raise ValueError(f"Недопустимое число {value}")

    with path.open(encoding="utf-8") as source:
        return json.load(source, parse_constant=reject_constant)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Проверка Transparent Vote export v1")
    parser.add_argument("export", type=Path, help="Путь к JSON-экспорту")
    parser.add_argument("--trusted-fingerprint", help="Ожидаемый SHA-256 fingerprint ключа")
    parser.add_argument("--receipt", type=Path, help="Дополнительная JSON-квитанция")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        document = load_json(args.export)
        report = verify_export(document, args.trusted_fingerprint)
        if args.receipt:
            verify_receipt(load_json(args.receipt), document)
            report = replace(report, receipt_valid=True)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        if isinstance(error, VerificationFailure):
            code = error.code
            message = error.message
        else:
            code = "INPUT_ERROR"
            message = str(error)
        print(f"INVALID [{code}]: {message}", file=sys.stderr)
        return 1

    print("VALID")
    print(f"election_id: {report.election_id}")
    print(f"ballot_count: {report.ballot_count}")
    print(f"config_hash: {report.config_hash}")
    print(f"head_hash: {report.head_hash}")
    print(f"fingerprint: {report.fingerprint}")
    if report.receipt_valid is not None:
        print(f"receipt_valid: {str(report.receipt_valid).lower()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
