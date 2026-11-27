import base64
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from transparent_vote_verifier.errors import VerificationFailure

JsonObject = dict[str, Any]
HEX_256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class VerificationReport:
    valid: bool
    election_id: str
    ballot_count: int
    config_hash: str
    head_hash: str
    fingerprint: str
    receipt_valid: bool | None = None


def fail(code: str, message: str) -> None:
    raise VerificationFailure(code, message)


def require_object(value: Any, name: str, fields: set[str]) -> JsonObject:
    if not isinstance(value, dict):
        fail("SCHEMA_ERROR", f"{name} должен быть объектом")
    if set(value) != fields:
        fail("SCHEMA_ERROR", f"Некорректный набор полей {name}")
    return value


def require_uuid(value: Any, name: str) -> str:
    if not isinstance(value, str):
        fail("SCHEMA_ERROR", f"{name} должен быть UUID-строкой")
    try:
        parsed = UUID(value)
    except ValueError:
        fail("SCHEMA_ERROR", f"{name} не является UUID")
    if str(parsed) != value:
        fail("SCHEMA_ERROR", f"{name} должен использовать canonical lowercase UUID")
    return value


def require_hash(value: Any, name: str) -> str:
    if not isinstance(value, str) or not HEX_256.fullmatch(value):
        fail("SCHEMA_ERROR", f"{name} должен быть SHA-256 lowercase hex")
    return value


def require_integer(value: Any, name: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        fail("SCHEMA_ERROR", f"{name} должен быть целым числом >= {minimum}")
    return value


def require_text(value: Any, name: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        fail("SCHEMA_ERROR", f"{name} должен быть непустой строкой")
    return value


def require_timestamp(value: Any, name: str) -> str:
    text = require_text(value, name)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z", text):
        fail("SCHEMA_ERROR", f"{name} должен быть RFC 3339 UTC с микросекундами")
    try:
        datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError:
        fail("SCHEMA_ERROR", f"{name} содержит несуществующую дату")
    return text


def decode_base64url(value: Any, name: str, expected_length: int | None = None) -> bytes:
    text = require_text(value, name)
    if "=" in text or not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        fail("SCHEMA_ERROR", f"{name} должен быть base64url без padding")
    try:
        decoded = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except ValueError:
        fail("SCHEMA_ERROR", f"{name} содержит некорректный base64url")
    if expected_length is not None and len(decoded) != expected_length:
        fail("SCHEMA_ERROR", f"{name} имеет некорректную длину")
    return decoded


def digest(payload: JsonObject) -> str:
    try:
        canonical = rfc8785.dumps(payload)
    except (ValueError, TypeError) as error:
        fail("CANONICALIZATION_ERROR", f"JCS: {error}")
    return hashlib.sha256(canonical).hexdigest()


def verify_export(document: Any, trusted_fingerprint: str | None = None) -> VerificationReport:
    root = require_object(
        document,
        "export",
        {
            "format",
            "version",
            "exported_at",
            "election",
            "config_hash",
            "ballots",
            "results",
            "checkpoint",
            "public_key",
        },
    )
    if root["format"] != "transparent-vote-export" or root["version"] != 1:
        fail("UNSUPPORTED_VERSION", "Ожидается transparent-vote-export версии 1")
    require_timestamp(root["exported_at"], "exported_at")

    election = require_object(
        root["election"],
        "election",
        {
            "closes_at",
            "description",
            "election_id",
            "opens_at",
            "options",
            "protocol",
            "title",
        },
    )
    election_id = require_uuid(election["election_id"], "election.election_id")
    require_text(election["title"], "election.title")
    if election["description"] is not None:
        require_text(election["description"], "election.description", allow_empty=True)
    if election["protocol"] != "transparent-vote-v1":
        fail("UNSUPPORTED_VERSION", "Неподдерживаемый протокол голосования")
    opens_at = require_timestamp(election["opens_at"], "election.opens_at")
    closes_at = require_timestamp(election["closes_at"], "election.closes_at")
    if opens_at >= closes_at:
        fail("CONFIG_INVALID", "opens_at должен предшествовать closes_at")

    options = election["options"]
    if not isinstance(options, list) or len(options) < 2:
        fail("CONFIG_INVALID", "Требуются минимум два варианта")
    option_ids: list[str] = []
    for index, raw_option in enumerate(options, start=1):
        option = require_object(raw_option, f"options[{index}]", {"label", "option_id", "position"})
        option_id = require_uuid(option["option_id"], "option_id")
        require_text(option["label"], "option.label")
        if require_integer(option["position"], "option.position", 1) != index:
            fail("CONFIG_INVALID", "Позиции вариантов должны быть непрерывными")
        if option_id in option_ids:
            fail("CONFIG_INVALID", "Идентификаторы вариантов не уникальны")
        option_ids.append(option_id)

    config_hash = require_hash(root["config_hash"], "config_hash")
    if digest(election) != config_hash:
        fail("CONFIG_HASH_MISMATCH", "Хеш конфигурации не совпадает")

    ballots = root["ballots"]
    if not isinstance(ballots, list):
        fail("SCHEMA_ERROR", "ballots должен быть массивом")
    seen_ballots: set[str] = set()
    previous_hash = config_hash
    for index, raw_ballot in enumerate(ballots, start=1):
        ballot = require_object(
            raw_ballot,
            f"ballots[{index}]",
            {"ballot_id", "election_id", "option_id", "previous_hash", "sequence", "ballot_hash"},
        )
        ballot_id = require_uuid(ballot["ballot_id"], "ballot_id")
        if ballot_id in seen_ballots:
            fail("BALLOT_DUPLICATE", f"Повтор бюллетеня {ballot_id}")
        seen_ballots.add(ballot_id)
        if require_uuid(ballot["election_id"], "ballot.election_id") != election_id:
            fail("BALLOT_ELECTION_MISMATCH", "Бюллетень относится к другому голосованию")
        if require_uuid(ballot["option_id"], "ballot.option_id") not in option_ids:
            fail("BALLOT_OPTION_UNKNOWN", "Бюллетень содержит неизвестный вариант")
        if require_integer(ballot["sequence"], "ballot.sequence", 1) != index:
            fail("SEQUENCE_INVALID", "Нарушена непрерывная нумерация")
        if require_hash(ballot["previous_hash"], "previous_hash") != previous_hash:
            fail("CHAIN_BROKEN", f"Нарушена связь в позиции {index}")
        payload = {
            key: ballot[key]
            for key in ("ballot_id", "election_id", "option_id", "previous_hash", "sequence")
        }
        expected_hash = digest(payload)
        if require_hash(ballot["ballot_hash"], "ballot_hash") != expected_hash:
            fail("BALLOT_HASH_MISMATCH", f"Хеш не совпадает в позиции {index}")
        previous_hash = expected_hash
    head_hash = previous_hash

    checkpoint = require_object(root["checkpoint"], "checkpoint", {"payload", "signature"})
    payload = require_object(
        checkpoint["payload"],
        "checkpoint.payload",
        {
            "ballot_count",
            "closed_at",
            "config_hash",
            "election_id",
            "format",
            "head_hash",
            "key_id",
            "version",
        },
    )
    if payload["format"] != "transparent-vote-checkpoint" or payload["version"] != 1:
        fail("UNSUPPORTED_VERSION", "Неподдерживаемый формат checkpoint")
    if require_integer(payload["ballot_count"], "checkpoint.ballot_count") != len(ballots):
        fail("CHECKPOINT_COUNT_MISMATCH", "Число бюллетеней в checkpoint неверно")
    if require_timestamp(payload["closed_at"], "checkpoint.closed_at") != closes_at:
        fail("CHECKPOINT_DATE_MISMATCH", "Дата закрытия в checkpoint неверна")
    if require_hash(payload["config_hash"], "checkpoint.config_hash") != config_hash:
        fail("CHECKPOINT_CONFIG_MISMATCH", "Конфигурация checkpoint неверна")
    if require_uuid(payload["election_id"], "checkpoint.election_id") != election_id:
        fail("CHECKPOINT_ELECTION_MISMATCH", "Голосование checkpoint неверно")
    if require_hash(payload["head_hash"], "checkpoint.head_hash") != head_hash:
        fail("CHECKPOINT_HEAD_MISMATCH", "Head hash checkpoint неверен")
    key_id = require_text(payload["key_id"], "checkpoint.key_id")

    public_key = require_object(
        root["public_key"], "public_key", {"algorithm", "fingerprint", "key_id", "value"}
    )
    if public_key["algorithm"] != "Ed25519" or public_key["key_id"] != key_id:
        fail("KEY_MISMATCH", "Публичный ключ не соответствует checkpoint")
    key_bytes = decode_base64url(public_key["value"], "public_key.value", 32)
    fingerprint = hashlib.sha256(key_bytes).hexdigest()
    if require_hash(public_key["fingerprint"], "public_key.fingerprint") != fingerprint:
        fail("KEY_FINGERPRINT_MISMATCH", "Fingerprint публичного ключа неверен")
    if trusted_fingerprint is not None and fingerprint != trusted_fingerprint:
        fail("UNTRUSTED_KEY", "Публичный ключ не соответствует доверенному fingerprint")
    signature = decode_base64url(checkpoint["signature"], "checkpoint.signature", 64)
    try:
        Ed25519PublicKey.from_public_bytes(key_bytes).verify(signature, rfc8785.dumps(payload))
    except InvalidSignature:
        fail("CHECKPOINT_SIGNATURE_INVALID", "Подпись checkpoint недействительна")

    verify_results(root["results"], len(ballots), ballots, option_ids)
    return VerificationReport(
        valid=True,
        election_id=election_id,
        ballot_count=len(ballots),
        config_hash=config_hash,
        head_hash=head_hash,
        fingerprint=fingerprint,
    )


def verify_results(
    results_value: Any, ballot_count: int, ballots: list[Any], option_ids: list[str]
) -> None:
    results = require_object(results_value, "results", {"ballot_count", "counts", "leaders"})
    if require_integer(results["ballot_count"], "results.ballot_count") != ballot_count:
        fail("RESULTS_COUNT_MISMATCH", "Общее число результатов неверно")
    counts_value = results["counts"]
    if not isinstance(counts_value, list) or len(counts_value) != len(option_ids):
        fail("RESULTS_COUNTS_INVALID", "Список результатов не соответствует вариантам")
    actual_counts = {option_id: 0 for option_id in option_ids}
    for ballot in ballots:
        actual_counts[ballot["option_id"]] += 1
    for index, raw_count in enumerate(counts_value):
        count = require_object(raw_count, f"counts[{index}]", {"option_id", "votes"})
        if count["option_id"] != option_ids[index]:
            fail("RESULTS_COUNTS_INVALID", "Порядок или состав counts неверен")
        if require_integer(count["votes"], "count.votes") != actual_counts[count["option_id"]]:
            fail("RESULTS_VOTES_MISMATCH", "Число голосов по варианту неверно")
    leaders_value = results["leaders"]
    if not isinstance(leaders_value, list) or any(
        not isinstance(item, str) for item in leaders_value
    ):
        fail("RESULTS_LEADERS_INVALID", "leaders должен быть списком UUID")
    maximum = max(actual_counts.values(), default=0)
    expected_leaders = [
        item for item in option_ids if ballot_count > 0 and actual_counts[item] == maximum
    ]
    if leaders_value != expected_leaders:
        fail("RESULTS_LEADERS_MISMATCH", "Список лидеров неверен")


def verify_receipt(receipt_value: Any, export: Any) -> bool:
    receipt = require_object(receipt_value, "receipt", {"payload", "signature"})
    payload = require_object(
        receipt["payload"],
        "receipt.payload",
        {
            "ballot_hash",
            "ballot_id",
            "config_hash",
            "election_id",
            "format",
            "key_id",
            "sequence",
            "version",
        },
    )
    if payload["format"] != "transparent-vote-receipt" or payload["version"] != 1:
        fail("UNSUPPORTED_VERSION", "Неподдерживаемая квитанция")
    if payload["election_id"] != export["election"]["election_id"]:
        fail("RECEIPT_ELECTION_MISMATCH", "Квитанция относится к другому голосованию")
    if (
        payload["config_hash"] != export["config_hash"]
        or payload["key_id"] != export["public_key"]["key_id"]
    ):
        fail("RECEIPT_CONFIG_MISMATCH", "Квитанция не соответствует конфигурации")
    signature = decode_base64url(receipt["signature"], "receipt.signature", 64)
    key = decode_base64url(export["public_key"]["value"], "public_key.value", 32)
    try:
        Ed25519PublicKey.from_public_bytes(key).verify(signature, rfc8785.dumps(payload))
    except InvalidSignature:
        fail("RECEIPT_SIGNATURE_INVALID", "Подпись квитанции недействительна")
    matching = [item for item in export["ballots"] if item["ballot_id"] == payload["ballot_id"]]
    if len(matching) != 1:
        fail("RECEIPT_BALLOT_NOT_FOUND", "Бюллетень квитанции не найден")
    ballot = matching[0]
    if ballot["ballot_hash"] != payload["ballot_hash"] or ballot["sequence"] != payload["sequence"]:
        fail("RECEIPT_BALLOT_MISMATCH", "Данные квитанции не совпадают с реестром")
    return True
