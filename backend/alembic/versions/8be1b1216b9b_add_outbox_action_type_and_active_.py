"""add outbox action_type and active partial unique index

Revision ID: 8be1b1216b9b
Revises: 14b50ed1573a
Create Date: 2026-12-06 10:23:42.191936

Note on reversibility:
    Upgrading a populated database deterministically classifies legacy outbox rows
    from idempotency_key/approved message patterns and cancels redundant active
    rows (preserving them with CANCELLED status plus audit_logs and lead_activities
    entries). Downgrade removes the index and action_type column, but does not
    un-cancel superseded duplicate rows.
"""

import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8be1b1216b9b"
down_revision: str | Sequence[str] | None = "14b50ed1573a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVE_STATUSES = ("PENDING", "FAILED_RETRYABLE")


def _backfill_and_deduplicate_outbox(conn: sa.Connection) -> None:
    """Classify legacy followup_outbox rows and safely cancel active duplicates."""
    # 1. Backfill action_type unambiguously from Phase 4 idempotency_key format
    conn.execute(
        sa.text(
            "UPDATE followup_outbox "
            "SET action_type = 'PROPOSE_CONSULTATION' "
            "WHERE idempotency_key LIKE '%:PROPOSE_CONSULTATION:%'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE followup_outbox "
            "SET action_type = 'QUEUE_WARM_FOLLOWUP' "
            "WHERE idempotency_key LIKE '%:QUEUE_WARM_FOLLOWUP:%'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE followup_outbox "
            "SET action_type = 'REQUEST_CLARIFICATION' "
            "WHERE idempotency_key LIKE '%:REQUEST_CLARIFICATION:%'"
        )
    )

    # 2. Conservatively classify remaining GENERAL rows only on exact approved template phrases
    conn.execute(
        sa.text(
            "UPDATE followup_outbox "
            "SET action_type = 'PROPOSE_CONSULTATION' "
            "WHERE action_type = 'GENERAL' "
            "AND lower(message) LIKE '%propose a short discovery consultation%'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE followup_outbox "
            "SET action_type = 'QUEUE_WARM_FOLLOWUP' "
            "WHERE action_type = 'GENERAL' "
            "AND lower(message) LIKE '%happy to share relevant next steps%'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE followup_outbox "
            "SET action_type = 'REQUEST_CLARIFICATION' "
            "WHERE action_type = 'GENERAL' "
            "AND lower(message) LIKE '%could you share a quick reply on:%'"
        )
    )

    # 3. Deduplicate active rows per (lead_id, action_type) AND mixed GENERAL/specific,
    # always preferring verified specifically classified actions over legacy GENERAL rows.
    active_rows = conn.execute(
        sa.text(
            "SELECT id, lead_id, action_type, idempotency_key, status "
            "FROM followup_outbox "
            "WHERE status IN ('PENDING', 'FAILED_RETRYABLE') "
            "ORDER BY (CASE WHEN action_type = 'GENERAL' THEN 1 ELSE 0 END) ASC, "
            "created_at ASC, id ASC"
        )
    ).fetchall()

    seen_active: dict[tuple[str, str], str] = {}
    lead_first_active: dict[str, tuple[str, str]] = {}
    lead_has_general: dict[str, str] = {}
    now_iso = datetime.now(UTC).isoformat()

    for row in active_rows:
        outbox_id, lead_id, action_type, idempotency_key, prev_status = row
        key = (lead_id, action_type)
        kept_id: str | None = None

        if key in seen_active:
            kept_id = seen_active[key]
        elif action_type == "GENERAL" and lead_id in lead_first_active:
            kept_id = lead_first_active[lead_id][0]
        elif action_type != "GENERAL" and lead_id in lead_has_general:
            kept_id = lead_has_general[lead_id]

        if kept_id is None:
            seen_active[key] = outbox_id
            if lead_id not in lead_first_active:
                lead_first_active[lead_id] = (outbox_id, action_type)
            if action_type == "GENERAL":
                lead_has_general[lead_id] = outbox_id
            continue

        cancel_reason = (
            f"Cancelled during migration {revision}: duplicate active {action_type} "
            f"(kept {kept_id})."
        )
        conn.execute(
            sa.text(
                "UPDATE followup_outbox "
                "SET status = 'CANCELLED', last_error = :reason "
                "WHERE id = :outbox_id"
            ),
            {"reason": cancel_reason, "outbox_id": outbox_id},
        )
        conn.execute(
            sa.text(
                "INSERT INTO lead_activities "
                "(id, lead_id, activity_type, actor, description, details, created_at) "
                "VALUES (:id, :lead_id, :activity_type, :actor, :description, "
                ":details, :created_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "lead_id": lead_id,
                "activity_type": "MIGRATION_OUTBOX_DEDUP",
                "actor": f"migration:{revision}",
                "description": cancel_reason,
                "details": json.dumps(
                    {
                        "cancelled_outbox_id": outbox_id,
                        "kept_outbox_id": kept_id,
                        "action_type": action_type,
                        "previous_status": prev_status,
                    }
                ),
                "created_at": now_iso,
            },
        )
        conn.execute(
            sa.text(
                "INSERT INTO audit_logs "
                "(id, lead_id, event_id, masked_input, decision, action_taken, actor, created_at) "
                "VALUES (:id, :lead_id, :event_id, :masked_input, :decision, :action_taken, "
                ":actor, :created_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "lead_id": lead_id,
                "event_id": idempotency_key,
                "masked_input": "[MIGRATION_DEDUP_REDACTION]",
                "decision": "DUPLICATE_ACTIVE_OUTBOX_CANCELLED",
                "action_taken": "MIGRATION_CANCEL_DUPLICATE",
                "actor": f"migration:{revision}",
                "created_at": now_iso,
            },
        )


def upgrade() -> None:
    """Apply migration safely across fresh and populated databases."""
    with op.batch_alter_table("followup_outbox", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "action_type",
                sa.String(length=64),
                server_default="GENERAL",
                nullable=False,
            )
        )

    _backfill_and_deduplicate_outbox(op.get_bind())

    with op.batch_alter_table("followup_outbox", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_followup_outbox_action_type"), ["action_type"], unique=False
        )
        batch_op.create_index(
            "uq_followup_outbox_active_lead_action",
            ["lead_id", "action_type"],
            unique=True,
            sqlite_where=sa.text("status IN ('PENDING', 'FAILED_RETRYABLE')"),
            postgresql_where=sa.text("status IN ('PENDING', 'FAILED_RETRYABLE')"),
        )


def downgrade() -> None:
    """Revert schema changes (superseded duplicate cancellations remain audited)."""
    with op.batch_alter_table("followup_outbox", schema=None) as batch_op:
        batch_op.drop_index(
            "uq_followup_outbox_active_lead_action",
            sqlite_where=sa.text("status IN ('PENDING', 'FAILED_RETRYABLE')"),
            postgresql_where=sa.text("status IN ('PENDING', 'FAILED_RETRYABLE')"),
        )
        batch_op.drop_index(batch_op.f("ix_followup_outbox_action_type"))
        batch_op.drop_column("action_type")
