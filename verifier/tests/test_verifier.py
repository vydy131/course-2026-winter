from collections.abc import Callable
from typing import Any

import pytest

from transparent_vote_verifier import verify_export, verify_receipt
from transparent_vote_verifier.errors import VerificationFailure


def test_valid_export_and_receipt(signed_export: dict[str, Any]) -> None:
    report = verify_export(signed_export["export"])

    assert report.valid is True
    assert report.ballot_count == 2
    assert verify_receipt(signed_export["receipt"], signed_export["export"]) is True


def test_trusted_fingerprint(signed_export: dict[str, Any]) -> None:
    document = signed_export["export"]
    fingerprint = document["public_key"]["fingerprint"]

    assert verify_export(document, fingerprint).valid


@pytest.mark.parametrize(
    ("mutation", "code"),
    [
        (lambda doc: doc["election"].update(title="Подмена"), "CONFIG_HASH_MISMATCH"),
        (
            lambda doc: doc["ballots"][0].update(option_id="63852f4e-4629-4e1a-a53f-2db65277c824"),
            "BALLOT_HASH_MISMATCH",
        ),
        (lambda doc: doc["ballots"][1].update(previous_hash="0" * 64), "CHAIN_BROKEN"),
        (lambda doc: doc["ballots"][0].update(sequence=2), "SEQUENCE_INVALID"),
        (lambda doc: doc["results"]["counts"][0].update(votes=2), "RESULTS_VOTES_MISMATCH"),
        (lambda doc: doc["results"].update(leaders=[]), "RESULTS_LEADERS_MISMATCH"),
        (
            lambda doc: doc["checkpoint"]["payload"].update(ballot_count=1),
            "CHECKPOINT_COUNT_MISMATCH",
        ),
        (lambda doc: doc["public_key"].update(fingerprint="0" * 64), "KEY_FINGERPRINT_MISMATCH"),
        (lambda doc: doc.update(version=2), "UNSUPPORTED_VERSION"),
    ],
)
def test_rejects_modified_export(
    export_copy: dict[str, Any], mutation: Callable[[dict[str, Any]], None], code: str
) -> None:
    mutation(export_copy)

    with pytest.raises(VerificationFailure) as error:
        verify_export(export_copy)

    assert error.value.code == code


def test_rejects_deleted_ballot(export_copy: dict[str, Any]) -> None:
    del export_copy["ballots"][0]

    with pytest.raises(VerificationFailure) as error:
        verify_export(export_copy)

    assert error.value.code == "SEQUENCE_INVALID"


def test_rejects_reordered_ballots(export_copy: dict[str, Any]) -> None:
    export_copy["ballots"].reverse()

    with pytest.raises(VerificationFailure) as error:
        verify_export(export_copy)

    assert error.value.code == "SEQUENCE_INVALID"


def test_rejects_checkpoint_signature(export_copy: dict[str, Any]) -> None:
    export_copy["checkpoint"]["payload"]["key_id"] = "other-key"
    export_copy["public_key"]["key_id"] = "other-key"

    with pytest.raises(VerificationFailure) as error:
        verify_export(export_copy)

    assert error.value.code == "CHECKPOINT_SIGNATURE_INVALID"


def test_rejects_untrusted_key(export_copy: dict[str, Any]) -> None:
    with pytest.raises(VerificationFailure) as error:
        verify_export(export_copy, "0" * 64)

    assert error.value.code == "UNTRUSTED_KEY"


def test_rejects_receipt_tampering(signed_export: dict[str, Any]) -> None:
    signed_export["receipt"]["payload"]["sequence"] = 2

    with pytest.raises(VerificationFailure) as error:
        verify_receipt(signed_export["receipt"], signed_export["export"])

    assert error.value.code == "RECEIPT_SIGNATURE_INVALID"
