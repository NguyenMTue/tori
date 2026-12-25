"""Let account deletion clear staff's words in handover and frame serial history."""

from alembic import op

revision = "f_deletion_notes"
down_revision = "f_trade_in_rules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Everything else in both tables stays as unchangeable as before.
    op.execute("""
        CREATE OR REPLACE FUNCTION protect_handover() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND OLD.facts ? 'consent_reference'
                AND NEW.facts = OLD.facts || '{"consent_reference": "[deleted]"}'
                AND to_jsonb(NEW) - 'facts' = to_jsonb(OLD) - 'facts' THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Handover history is append-only';
        END;
        $$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION keep_frame_serials() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND OLD.holds AND NOT NEW.holds
                AND to_jsonb(NEW) - 'holds' = to_jsonb(OLD) - 'holds' THEN
                RETURN NEW;
            END IF;
            IF TG_OP = 'UPDATE' AND OLD.reason IS NOT NULL AND NEW.reason = '[deleted]'
                AND to_jsonb(NEW) - 'reason' = to_jsonb(OLD) - 'reason' THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Frame serial history is immutable';
        END;
        $$
    """)


def downgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION protect_handover() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Handover history is append-only'; END $$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION keep_frame_serials() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND OLD.holds AND NOT NEW.holds
                AND to_jsonb(NEW) - 'holds' = to_jsonb(OLD) - 'holds' THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Frame serial history is immutable';
        END;
        $$
    """)
