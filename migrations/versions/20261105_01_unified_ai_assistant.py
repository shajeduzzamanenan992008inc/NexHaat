"""Create additive unified AI assistant tables.

Revision ID: 20261105_01
Revises: 20261104_01
Create Date: 2026-11-05

This migration is purely additive: it creates ``ai_conversations``,
``ai_conversation_messages``, ``ai_user_memory``, and ``ai_pending_actions``.
It never alters ``ai_request_windows``, ``ai_preferences``, ``users``, or any
other existing table.

Manual rollback sequence (documented, not executed automatically):
1. Back up rows if any users have saved AI history or memory:
   psql -c "COPY ai_conversations TO STDOUT" > ai_conversations_backup.sql
   psql -c "COPY ai_conversation_messages TO STDOUT" > ai_conversation_messages_backup.sql
   psql -c "COPY ai_user_memory TO STDOUT" > ai_user_memory_backup.sql
   psql -c "COPY ai_pending_actions TO STDOUT" > ai_pending_actions_backup.sql
2. Drop indexes and tables in reverse dependency order:
   - DROP INDEX IF EXISTS ix_ai_pending_actions_expires_at;
   - DROP INDEX IF EXISTS ix_ai_pending_actions_user_status;
   - DROP INDEX IF EXISTS ix_ai_pending_actions_user_id;
   - DROP TABLE IF EXISTS ai_pending_actions;
   - DROP INDEX IF EXISTS ix_ai_user_memory_user_updated;
   - DROP INDEX IF EXISTS ix_ai_user_memory_user_id;
   - DROP TABLE IF EXISTS ai_user_memory;
   - DROP INDEX IF EXISTS ix_ai_conv_messages_conv_created;
   - DROP INDEX IF EXISTS ix_ai_conversation_messages_conversation_id;
   - DROP TABLE IF EXISTS ai_conversation_messages;
   - DROP INDEX IF EXISTS ix_ai_conversations_user_archived;
   - DROP INDEX IF EXISTS ix_ai_conversations_user_updated;
   - DROP INDEX IF EXISTS ix_ai_conversations_user_id;
   - DROP TABLE IF EXISTS ai_conversations;
3. Re-run `alembic upgrade 20261104_01`.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "20261105_01"
down_revision = "20261104_01"
branch_labels = None
depends_on = None


def upgrade():
    inspector = inspect(op.get_bind())
    table_names = set(inspector.get_table_names())

    if "ai_conversations" not in table_names:
        op.create_table(
            "ai_conversations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("scope", sa.String(length=32), nullable=False),
            sa.Column("language", sa.String(length=16), nullable=False),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["users.id"],
                name="fk_ai_conversations_user_id",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_ai_conversations"),
        )
        op.create_index("ix_ai_conversations_user_id", "ai_conversations", ["user_id"])
        op.create_index(
            "ix_ai_conversations_user_updated", "ai_conversations", ["user_id", "updated_at"]
        )
        op.create_index(
            "ix_ai_conversations_user_archived", "ai_conversations", ["user_id", "is_archived"]
        )

    if "ai_conversation_messages" not in table_names:
        op.create_table(
            "ai_conversation_messages",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("conversation_id", sa.Integer(), nullable=False),
            sa.Column("role", sa.String(length=16), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("intent", sa.String(length=48), nullable=True),
            sa.Column("tools_used_json", sa.Text(), nullable=True),
            sa.Column("products_json", sa.Text(), nullable=True),
            sa.Column("follow_ups_json", sa.Text(), nullable=True),
            sa.Column("feedback", sa.String(length=16), nullable=True),
            sa.Column("provider", sa.String(length=40), nullable=True),
            sa.Column("model", sa.String(length=80), nullable=True),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "role IN ('user', 'assistant', 'system')",
                name="ck_ai_conv_messages_role_valid",
            ),
            sa.CheckConstraint(
                "feedback IS NULL OR feedback IN ('up', 'down')",
                name="ck_ai_conv_messages_feedback_valid",
            ),
            sa.ForeignKeyConstraint(
                ["conversation_id"],
                ["ai_conversations.id"],
                name="fk_ai_conversation_messages_conversation_id",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_ai_conversation_messages"),
        )
        op.create_index(
            "ix_ai_conversation_messages_conversation_id",
            "ai_conversation_messages",
            ["conversation_id"],
        )
        op.create_index(
            "ix_ai_conv_messages_conv_created",
            "ai_conversation_messages",
            ["conversation_id", "created_at"],
        )

    if "ai_user_memory" not in table_names:
        op.create_table(
            "ai_user_memory",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("memory_key", sa.String(length=64), nullable=False),
            sa.Column("memory_value", sa.String(length=400), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["users.id"],
                name="fk_ai_user_memory_user_id",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_ai_user_memory"),
            sa.UniqueConstraint("user_id", "memory_key", name="uq_ai_user_memory_user_key"),
        )
        op.create_index("ix_ai_user_memory_user_id", "ai_user_memory", ["user_id"])
        op.create_index(
            "ix_ai_user_memory_user_updated", "ai_user_memory", ["user_id", "updated_at"]
        )

    if "ai_pending_actions" not in table_names:
        op.create_table(
            "ai_pending_actions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("conversation_id", sa.Integer(), nullable=True),
            sa.Column("scope", sa.String(length=32), nullable=False),
            sa.Column("action_type", sa.String(length=48), nullable=False),
            sa.Column("summary", sa.String(length=280), nullable=False),
            sa.Column("payload_json", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "status IN ('pending', 'confirmed', 'cancelled', 'expired')",
                name="ck_ai_pending_actions_status_valid",
            ),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["users.id"],
                name="fk_ai_pending_actions_user_id",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["conversation_id"],
                ["ai_conversations.id"],
                name="fk_ai_pending_actions_conversation_id",
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_ai_pending_actions"),
            sa.UniqueConstraint("token_hash", name="uq_ai_pending_actions_token_hash"),
        )
        op.create_index("ix_ai_pending_actions_user_id", "ai_pending_actions", ["user_id"])
        op.create_index(
            "ix_ai_pending_actions_user_status", "ai_pending_actions", ["user_id", "status"]
        )
        op.create_index(
            "ix_ai_pending_actions_expires_at", "ai_pending_actions", ["expires_at"]
        )


def downgrade():
    raise RuntimeError(
        "Automatic downgrade of revision 20261105_01 is intentionally disabled "
        "so opt-in AI conversations, user memory, and pending action audit rows "
        "are never dropped silently.\n\n"
        "Back up the four tables first, verify the backups, drop indexes and tables "
        "in reverse dependency order (ai_pending_actions, ai_user_memory, "
        "ai_conversation_messages, ai_conversations), then run `alembic upgrade 20261104_01`."
    )
