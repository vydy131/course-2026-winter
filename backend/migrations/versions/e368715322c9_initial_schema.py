"""initial schema

Revision ID: e368715322c9
Revises:
Create Date: 2026-12-26 00:12:58.125996
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e368715322c9"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.Enum("VOTER", "ORGANIZER", "ADMIN", name="userrole"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_table(
        "verification_keys",
        sa.Column("key_id", sa.String(length=100), nullable=False),
        sa.Column("algorithm", sa.String(length=20), nullable=False),
        sa.Column("public_key", sa.LargeBinary(length=32), nullable=False),
        sa.Column("fingerprint", sa.LargeBinary(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("key_id"),
        sa.UniqueConstraint("fingerprint"),
    )
    op.create_table(
        "elections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organizer_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "SCHEDULED",
                "ACTIVE",
                "CLOSED",
                "PUBLISHED",
                "CANCELLED",
                name="electionstatus",
            ),
            nullable=False,
        ),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("signing_key_id", sa.String(length=100), nullable=True),
        sa.Column("config_hash", sa.LargeBinary(length=32), nullable=True),
        sa.Column("head_hash", sa.LargeBinary(length=32), nullable=True),
        sa.Column("last_ballot_sequence", sa.BigInteger(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("closes_at > opens_at", name="election_period_valid"),
        sa.CheckConstraint("last_ballot_sequence >= 0", name="election_sequence_nonnegative"),
        sa.ForeignKeyConstraint(["organizer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["signing_key_id"], ["verification_keys.key_id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "election_organizer_created_idx", "elections", ["organizer_id", "created_at"], unique=False
    )
    op.create_index(
        "election_status_closes_idx", "elections", ["status", "closes_at"], unique=False
    )
    op.create_index("election_status_opens_idx", "elections", ["status", "opens_at"], unique=False)
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("election_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["election_id"], ["elections.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "audit_actor_created_idx", "audit_events", ["actor_user_id", "created_at"], unique=False
    )
    op.create_index("audit_created_idx", "audit_events", ["created_at"], unique=False)
    op.create_index(
        "audit_election_created_idx", "audit_events", ["election_id", "created_at"], unique=False
    )
    op.create_table(
        "election_options",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=300), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["election_id"], ["elections.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("election_id", "label", name="uq_option_label"),
        sa.UniqueConstraint("election_id", "position", name="uq_option_position"),
        sa.UniqueConstraint("id", "election_id", name="uq_option_id_election"),
    )
    op.create_table(
        "election_results",
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["election_id"], ["elections.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("election_id"),
    )
    op.create_table(
        "eligibilities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("has_voted", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["election_id"], ["elections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("election_id", "user_id", name="uq_eligibility_user"),
    )
    op.create_table(
        "signed_checkpoints",
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("signature", sa.LargeBinary(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["election_id"], ["elections.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("election_id"),
    )
    op.create_table(
        "ballots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("election_id", sa.Uuid(), nullable=False),
        sa.Column("option_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("previous_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("ballot_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["election_id"], ["elections.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["option_id", "election_id"],
            ["election_options.id", "election_options.election_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ballot_hash"),
        sa.UniqueConstraint("election_id", "sequence", name="uq_ballot_sequence"),
    )
    op.create_index(
        "ballot_option_count_idx", "ballots", ["election_id", "option_id"], unique=False
    )
    op.create_table(
        "participation_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("eligibility_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column(
            "status", sa.Enum("ISSUED", "USED", "REVOKED", name="tokenstatus"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["eligibility_id"], ["eligibilities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "one_issued_token_per_eligibility",
        "participation_tokens",
        ["eligibility_id"],
        unique=True,
        postgresql_where="status = 'ISSUED'",
    )
    op.create_table(
        "receipts",
        sa.Column("ballot_id", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("signature", sa.LargeBinary(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["ballot_id"], ["ballots.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("ballot_id"),
    )
    op.execute("""
        CREATE FUNCTION prevent_update_delete() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER ballots_append_only BEFORE UPDATE OR DELETE ON ballots
            FOR EACH ROW EXECUTE FUNCTION prevent_update_delete();
        CREATE TRIGGER receipts_append_only BEFORE UPDATE OR DELETE ON receipts
            FOR EACH ROW EXECUTE FUNCTION prevent_update_delete();
        CREATE TRIGGER checkpoints_append_only BEFORE UPDATE OR DELETE ON signed_checkpoints
            FOR EACH ROW EXECUTE FUNCTION prevent_update_delete();
        CREATE TRIGGER results_append_only BEFORE UPDATE OR DELETE ON election_results
            FOR EACH ROW EXECUTE FUNCTION prevent_update_delete();
        CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE ON audit_events
            FOR EACH ROW EXECUTE FUNCTION prevent_update_delete();

        CREATE FUNCTION protect_election_config() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND OLD.status <> 'DRAFT' THEN
                RAISE EXCEPTION 'Only draft elections can be deleted';
            END IF;
            IF TG_OP = 'UPDATE' AND OLD.status <> 'DRAFT' AND (
                NEW.title IS DISTINCT FROM OLD.title OR
                NEW.description IS DISTINCT FROM OLD.description OR
                NEW.opens_at IS DISTINCT FROM OLD.opens_at OR
                NEW.closes_at IS DISTINCT FROM OLD.closes_at
            ) THEN
                RAISE EXCEPTION 'Scheduled election configuration is immutable';
            END IF;
            RETURN COALESCE(NEW, OLD);
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER election_config_guard BEFORE UPDATE OR DELETE ON elections
            FOR EACH ROW EXECUTE FUNCTION protect_election_config();

        CREATE FUNCTION protect_election_children() RETURNS trigger AS $$
        DECLARE election_uuid uuid;
        DECLARE current_status electionstatus;
        BEGIN
            election_uuid := CASE WHEN TG_OP = 'DELETE'
                THEN OLD.election_id ELSE NEW.election_id END;
            SELECT status INTO current_status FROM elections WHERE id = election_uuid;
            IF current_status <> 'DRAFT' THEN
                RAISE EXCEPTION 'Election children are immutable after scheduling';
            END IF;
            RETURN COALESCE(NEW, OLD);
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER options_guard BEFORE INSERT OR UPDATE OR DELETE ON election_options
            FOR EACH ROW EXECUTE FUNCTION protect_election_children();
        CREATE TRIGGER eligibility_write_guard BEFORE INSERT OR DELETE ON eligibilities
            FOR EACH ROW EXECUTE FUNCTION protect_election_children();

        CREATE FUNCTION protect_voting_progress() RETURNS trigger AS $$
        BEGIN
            IF NEW.election_id IS DISTINCT FROM OLD.election_id OR
               NEW.user_id IS DISTINCT FROM OLD.user_id OR
               (OLD.has_voted AND NOT NEW.has_voted) THEN
                RAISE EXCEPTION 'Invalid voting progress update';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER voting_progress_guard BEFORE UPDATE ON eligibilities
            FOR EACH ROW EXECUTE FUNCTION protect_voting_progress();

        CREATE FUNCTION protect_token_progress() RETURNS trigger AS $$
        BEGIN
            IF NEW.eligibility_id IS DISTINCT FROM OLD.eligibility_id OR
               NEW.token_hash IS DISTINCT FROM OLD.token_hash OR
               OLD.status <> 'ISSUED' OR NEW.status NOT IN ('USED', 'REVOKED') THEN
                RAISE EXCEPTION 'Invalid token state transition';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER token_progress_guard BEFORE UPDATE ON participation_tokens
            FOR EACH ROW EXECUTE FUNCTION protect_token_progress();
    """)


def downgrade() -> None:
    op.drop_table("receipts")
    op.drop_index(
        "one_issued_token_per_eligibility",
        table_name="participation_tokens",
        postgresql_where="status = 'ISSUED'",
    )
    op.drop_table("participation_tokens")
    op.drop_index("ballot_option_count_idx", table_name="ballots")
    op.drop_table("ballots")
    op.drop_table("signed_checkpoints")
    op.drop_table("eligibilities")
    op.drop_table("election_results")
    op.drop_table("election_options")
    op.drop_index("audit_election_created_idx", table_name="audit_events")
    op.drop_index("audit_created_idx", table_name="audit_events")
    op.drop_index("audit_actor_created_idx", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("election_status_opens_idx", table_name="elections")
    op.drop_index("election_status_closes_idx", table_name="elections")
    op.drop_index("election_organizer_created_idx", table_name="elections")
    op.drop_table("elections")
    op.drop_table("verification_keys")
    op.drop_table("users")
    op.execute("DROP FUNCTION IF EXISTS prevent_update_delete() CASCADE")
    op.execute("DROP FUNCTION IF EXISTS protect_election_config() CASCADE")
    op.execute("DROP FUNCTION IF EXISTS protect_election_children() CASCADE")
    op.execute("DROP FUNCTION IF EXISTS protect_voting_progress() CASCADE")
    op.execute("DROP FUNCTION IF EXISTS protect_token_progress() CASCADE")
    op.execute("DROP TYPE IF EXISTS tokenstatus")
    op.execute("DROP TYPE IF EXISTS electionstatus")
    op.execute("DROP TYPE IF EXISTS userrole")
