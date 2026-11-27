import base64
import copy
import hashlib
from typing import Any

import pytest
import rfc8785
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ELECTION_ID = "3d6f2be1-77f4-4c4a-a65c-cfddfc6e28f5"
OPTION_A = "dc073c3c-639f-4c47-8902-835f8a43d20a"
OPTION_B = "63852f4e-4629-4e1a-a53f-2db65277c824"
BALLOT_A = "4a7b93c1-066e-4779-995f-f75c241294c6"
BALLOT_B = "dea1d43f-e80d-4b6f-90dc-55749a91b850"


def hash_payload(payload: dict[str, Any]) -> str:
    return hashlib.sha256(rfc8785.dumps(payload)).hexdigest()


def encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


@pytest.fixture
def signed_export() -> dict[str, Any]:
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    election = {
        "closes_at": "2026-12-31T18:00:00.000000Z",
        "description": "Тестовое голосование",
        "election_id": ELECTION_ID,
        "opens_at": "2026-12-30T09:00:00.000000Z",
        "options": [
            {"label": "Вариант А", "option_id": OPTION_A, "position": 1},
            {"label": "Вариант Б", "option_id": OPTION_B, "position": 2},
        ],
        "protocol": "transparent-vote-v1",
        "title": "Проверка",
    }
    config_hash = hash_payload(election)
    ballots = []
    previous_hash = config_hash
    for sequence, (ballot_id, option_id) in enumerate(
        ((BALLOT_A, OPTION_A), (BALLOT_B, OPTION_B)), 1
    ):
        payload = {
            "ballot_id": ballot_id,
            "election_id": ELECTION_ID,
            "option_id": option_id,
            "previous_hash": previous_hash,
            "sequence": sequence,
        }
        ballot_hash = hash_payload(payload)
        ballots.append({**payload, "ballot_hash": ballot_hash})
        previous_hash = ballot_hash
    checkpoint_payload = {
        "ballot_count": 2,
        "closed_at": election["closes_at"],
        "config_hash": config_hash,
        "election_id": ELECTION_ID,
        "format": "transparent-vote-checkpoint",
        "head_hash": previous_hash,
        "key_id": "test-key",
        "version": 1,
    }
    receipt_payload = {
        "ballot_hash": ballots[0]["ballot_hash"],
        "ballot_id": BALLOT_A,
        "config_hash": config_hash,
        "election_id": ELECTION_ID,
        "format": "transparent-vote-receipt",
        "key_id": "test-key",
        "sequence": 1,
        "version": 1,
    }
    export = {
        "format": "transparent-vote-export",
        "version": 1,
        "exported_at": "2027-01-01T10:00:00.000000Z",
        "election": election,
        "config_hash": config_hash,
        "ballots": ballots,
        "results": {
            "ballot_count": 2,
            "counts": [{"option_id": OPTION_A, "votes": 1}, {"option_id": OPTION_B, "votes": 1}],
            "leaders": [OPTION_A, OPTION_B],
        },
        "checkpoint": {
            "payload": checkpoint_payload,
            "signature": encode(private_key.sign(rfc8785.dumps(checkpoint_payload))),
        },
        "public_key": {
            "algorithm": "Ed25519",
            "fingerprint": hashlib.sha256(public_bytes).hexdigest(),
            "key_id": "test-key",
            "value": encode(public_bytes),
        },
    }
    return {
        "export": export,
        "receipt": {
            "payload": receipt_payload,
            "signature": encode(private_key.sign(rfc8785.dumps(receipt_payload))),
        },
    }


@pytest.fixture
def export_copy(signed_export: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(signed_export["export"])
