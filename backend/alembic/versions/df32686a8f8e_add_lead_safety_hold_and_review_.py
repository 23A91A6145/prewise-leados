"""add lead safety hold and review assigned_at

Revision ID: df32686a8f8e
Revises: 8be1b1216b9b
Create Date: 2026-12-06 10:47:48.829511

Note on reversibility:
    Upgrading a populated database conservatively backfills safety_hold = 1 only for
    genuine human-request, sensitive, or prompt-injection handovers (excluding generic
    low-confidence, borderline, or extraction-error reviews) and cancels any pending
    outbox actions on those held leads with lead_activities and audit_logs records.
"""

import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "df32686a8f8e"
down_revision: str | Sequence[str] | None = "8be1b1216b9b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _backfill_safety_hold_and_cancel_outbox(conn: sa.Connection) -> None:
    """Set safety_hold for genuine handover reasons and cancel pending outbox items."""
    # Match genuine safety/handover reasons across PENDING, ASSIGNED, REJECTED, and RESOLVED
    # reviews using specific positive phrases or GUARDRAIL_HANDOVER activity evidence,
    # without relying on fragile broad exclusions like NOT LIKE '%borderline%'.
    safety_lead_rows = conn.execute(
        sa.text(
            "SELECT DISTINCT l.id, l.status "
            "FROM leads l "
            "WHERE l.status != 'OPTED_OUT' "
            "AND l.safety_hold = 0 "
            "AND l.id IN ("
            "  SELECT hr.lead_id FROM human_reviews hr "
            "  WHERE ("
            "    hr.status IN ('PENDING', 'ASSIGNED', 'REJECTED') "
            "    OR ("
            "      hr.status = 'RESOLVED' AND ("
            "        lower(hr.reason) LIKE '%sensitive complaint%' "
            "        OR lower(hr.reason) LIKE '%legal/abusive%' "
            "        OR lower(hr.reason) LIKE '%prompt-injection%' "
            "        OR lower(hr.reason) LIKE '%prompt injection%' "
            "        OR l.status = 'HANDED_OVER'"
            "      )"
            "    )"
            "  ) "
            "  AND ("
            "    lower(hr.reason) LIKE '%explicitly requested a human%' "
            "    OR lower(hr.reason) LIKE '%immediate human handover%' "
            "    OR lower(hr.reason) LIKE '%sensitive complaint%' "
            "    OR lower(hr.reason) LIKE '%legal/abusive%' "
            "    OR lower(hr.reason) LIKE '%prompt-injection%' "
            "    OR lower(hr.reason) LIKE '%prompt injection%' "
            "    OR lower(hr.reason) LIKE '%safety guardrail triggered%' "
            "    OR ("
            "      hr.lead_id IN ("
            "        SELECT la.lead_id FROM lead_activities la "
            "        WHERE la.activity_type = 'GUARDRAIL_HANDOVER'"
            "      ) "
            "      AND lower(hr.reason) NOT LIKE 'borderline hot lead%' "
            "      AND lower(hr.reason) NOT LIKE '%low extraction confidence%' "
            "      AND lower(hr.reason) NOT LIKE '%extraction failed%' "
            "      AND lower(hr.reason) NOT LIKE '%ambiguous cross-channel%'"
            "    )"
            "  )"
            ")"
        )
    ).fetchall()

    now_iso = datetime.now(UTC).isoformat()
    for lead_id, prev_status in safety_lead_rows:
        conn.execute(
            sa.text(
                "UPDATE leads "
                "SET safety_hold = 1, "
                "    safety_hold_reason = COALESCE("
                "        safety_hold_reason, 'Backfilled safety/handover hold'"
                "    ), "
                "    safety_hold_at = COALESCE(safety_hold_at, updated_at), "
                "    status = 'HANDED_OVER' "
                "WHERE id = :lead_id"
            ),
            {"lead_id": lead_id},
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
                "activity_type": "MIGRATION_SAFETY_HOLD_BACKFILLED",
                "actor": f"migration:{revision}",
                "description": (
                    f"Backfilled persistent safety_hold during migration {revision} "
                    f"(previous lead status: {prev_status})."
                ),
                "details": json.dumps({"previous_status": prev_status}),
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
                "event_id": f"migration:{revision}:{lead_id}",
                "masked_input": "[MIGRATION_HOLD_REDACTION]",
                "decision": "SAFETY_HOLD_BACKFILLED",
                "action_taken": "MIGRATION_SET_SAFETY_HOLD",
                "actor": f"migration:{revision}",
                "created_at": now_iso,
            },
        )

    held_outbox_rows = conn.execute(
        sa.text(
            "SELECT fo.id, fo.lead_id, fo.action_type, fo.idempotency_key, fo.status "
            "FROM followup_outbox fo "
            "JOIN leads l ON l.id = fo.lead_id "
            "WHERE l.safety_hold = 1 "
            "AND fo.status IN ('PENDING', 'FAILED_RETRYABLE')"
        )
    ).fetchall()

    for outbox_id, lead_id, action_type, idempotency_key, prev_status in held_outbox_rows:
        cancel_reason = (
            f"Cancelled during migration {revision}: lead has active safety/handover hold."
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
                "activity_type": "MIGRATION_HOLD_OUTBOX_CANCELLED",
                "actor": f"migration:{revision}",
                "description": cancel_reason,
                "details": json.dumps(
                    {
                        "cancelled_outbox_id": outbox_id,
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
                "masked_input": "[MIGRATION_HOLD_REDACTION]",
                "decision": "SAFETY_HOLD_BACKFILL_OUTBOX_CANCELLED",
                "action_taken": "MIGRATION_CANCEL_OUTBOX",
                "actor": f"migration:{revision}",
                "created_at": now_iso,
            },
        )


def upgrade() -> None:
    """Apply migration safely across fresh and populated databases."""
    with op.batch_alter_table("human_reviews", schema=None) as batch_op:
        batch_op.add_column(sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("leads", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("safety_hold", sa.Boolean(), server_default="0", nullable=False)
        )
        batch_op.add_column(
            sa.Column("safety_hold_reason", sa.String(length=255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("safety_hold_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_index(batch_op.f("ix_leads_safety_hold"), ["safety_hold"], unique=False)

    _backfill_safety_hold_and_cancel_outbox(op.get_bind())


def downgrade() -> None:
    """Revert schema changes (cancelled outbox records remain audited)."""
    with op.batch_alter_table("leads", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_leads_safety_hold"))
        batch_op.drop_column("safety_hold_at")
        batch_op.drop_column("safety_hold_reason")
        batch_op.drop_column("safety_hold")

    with op.batch_alter_table("human_reviews", schema=None) as batch_op:
        batch_op.drop_column("assigned_at")
