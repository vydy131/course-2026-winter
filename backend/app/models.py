import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class UserRole(StrEnum):
    VOTER = "VOTER"
    ORGANIZER = "ORGANIZER"
    ADMIN = "ADMIN"


class ElectionStatus(StrEnum):
    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"
    PUBLISHED = "PUBLISHED"
    CANCELLED = "CANCELLED"


class TokenStatus(StrEnum):
    ISSUED = "ISSUED"
    USED = "USED"
    REVOKED = "REVOKED"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(default=UserRole.VOTER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)


class VerificationKey(Base):
    __tablename__ = "verification_keys"

    key_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    algorithm: Mapped[str] = mapped_column(String(20))
    public_key: Mapped[bytes] = mapped_column(LargeBinary(32))
    fingerprint: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    retired_at: Mapped[datetime | None]


class Election(Base):
    __tablename__ = "elections"
    __table_args__ = (
        CheckConstraint("closes_at > opens_at", name="election_period_valid"),
        CheckConstraint("last_ballot_sequence >= 0", name="election_sequence_nonnegative"),
        Index("election_status_opens_idx", "status", "opens_at"),
        Index("election_status_closes_idx", "status", "closes_at"),
        Index("election_organizer_created_idx", "organizer_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organizer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ElectionStatus] = mapped_column(default=ElectionStatus.DRAFT)
    opens_at: Mapped[datetime]
    closes_at: Mapped[datetime]
    signing_key_id: Mapped[str | None] = mapped_column(
        ForeignKey("verification_keys.key_id", ondelete="RESTRICT")
    )
    config_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    head_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    last_ballot_sequence: Mapped[int] = mapped_column(BigInteger, default=0)
    published_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]
    cancellation_reason: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)


class ElectionOption(Base):
    __tablename__ = "election_options"
    __table_args__ = (
        UniqueConstraint("election_id", "position", name="uq_option_position"),
        UniqueConstraint("election_id", "label", name="uq_option_label"),
        UniqueConstraint("id", "election_id", name="uq_option_id_election"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(300))
    position: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Eligibility(Base):
    __tablename__ = "eligibilities"
    __table_args__ = (UniqueConstraint("election_id", "user_id", name="uq_eligibility_user"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    has_voted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class ParticipationToken(Base):
    __tablename__ = "participation_tokens"
    __table_args__ = (
        Index(
            "one_issued_token_per_eligibility",
            "eligibility_id",
            unique=True,
            postgresql_where="status = 'ISSUED'",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    eligibility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eligibilities.id", ondelete="RESTRICT")
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    status: Mapped[TokenStatus]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    revoked_at: Mapped[datetime | None]


class Ballot(Base):
    __tablename__ = "ballots"
    __table_args__ = (
        UniqueConstraint("election_id", "sequence", name="uq_ballot_sequence"),
        ForeignKeyConstraint(
            ["option_id", "election_id"],
            ["election_options.id", "election_options.election_id"],
            ondelete="RESTRICT",
        ),
        Index("ballot_option_count_idx", "election_id", "option_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    election_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("elections.id", ondelete="RESTRICT"))
    option_id: Mapped[uuid.UUID] = mapped_column()
    sequence: Mapped[int] = mapped_column(BigInteger)
    previous_hash: Mapped[bytes] = mapped_column(LargeBinary(32))
    ballot_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Receipt(Base):
    __tablename__ = "receipts"

    ballot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ballots.id", ondelete="RESTRICT"), primary_key=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    signature: Mapped[bytes] = mapped_column(LargeBinary(64))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class SignedCheckpoint(Base):
    __tablename__ = "signed_checkpoints"

    election_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("elections.id", ondelete="RESTRICT"), primary_key=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    signature: Mapped[bytes] = mapped_column(LargeBinary(64))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class ElectionResult(Base):
    __tablename__ = "election_results"

    election_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("elections.id", ondelete="RESTRICT"), primary_key=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("audit_created_idx", "created_at"),
        Index("audit_actor_created_idx", "actor_user_id", "created_at"),
        Index("audit_election_created_idx", "election_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    election_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("elections.id", ondelete="RESTRICT")
    )
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID | None]
    request_id: Mapped[uuid.UUID]
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
