import base64
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.config import get_settings
from app.models import Ballot, Election, ElectionOption

PROTOCOL = "transparent-vote-v1"


def canonical_bytes(payload: dict[str, Any]) -> bytes:
    return rfc8785.dumps(payload)


def hash_bytes(payload: dict[str, Any]) -> bytes:
    return hashlib.sha256(canonical_bytes(payload)).digest()


def format_time(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def config_snapshot(election: Election, options: list[ElectionOption]) -> dict[str, Any]:
    return {
        "closes_at": format_time(election.closes_at),
        "description": election.description,
        "election_id": str(election.id),
        "opens_at": format_time(election.opens_at),
        "options": [
            {"label": option.label, "option_id": str(option.id), "position": option.position}
            for option in sorted(options, key=lambda item: item.position)
        ],
        "protocol": PROTOCOL,
        "title": election.title,
    }


def ballot_payload(ballot: Ballot) -> dict[str, Any]:
    return {
        "ballot_id": str(ballot.id),
        "election_id": str(ballot.election_id),
        "option_id": str(ballot.option_id),
        "previous_hash": ballot.previous_hash.hex(),
        "sequence": ballot.sequence,
    }


class KeyProvider:
    def __init__(self, path: str | None = None, key_id: str | None = None) -> None:
        settings = get_settings()
        self.path = Path(path or settings.signing_private_key_path)
        self.key_id = key_id or settings.signing_key_id
        self._private_key: Ed25519PrivateKey | None = None

    @property
    def private_key(self) -> Ed25519PrivateKey:
        if self._private_key is None:
            key = serialization.load_pem_private_key(self.path.read_bytes(), password=None)
            if not isinstance(key, Ed25519PrivateKey):
                raise TypeError("Expected Ed25519 private key")
            self._private_key = key
        return self._private_key

    def public_bytes(self) -> bytes:
        return self.private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def fingerprint(self) -> bytes:
        return hashlib.sha256(self.public_bytes()).digest()

    def sign(self, payload: dict[str, Any]) -> bytes:
        return self.private_key.sign(canonical_bytes(payload))

    def public_data(self) -> dict[str, str]:
        return {
            "algorithm": "Ed25519",
            "fingerprint": self.fingerprint().hex(),
            "key_id": self.key_id,
            "value": base64url(self.public_bytes()),
        }
