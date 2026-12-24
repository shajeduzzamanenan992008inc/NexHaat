"""Minimal persisted AI request limits and customer alert preferences."""

from datetime import UTC, datetime

from ..extensions import db


class AIRequestWindow(db.Model):
    __tablename__ = "ai_request_windows"

    principal_hash = db.Column(db.String(64), primary_key=True)
    window_started_at = db.Column(db.DateTime(timezone=True), nullable=False)
    request_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    updated_at = db.Column(
        db.DateTime(timezone=True), default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC), nullable=False,
    )
    __table_args__ = (
        db.CheckConstraint("request_count >= 0", name="ck_ai_request_window_count_nonnegative"),
        db.Index("ix_ai_request_windows_updated_at", "updated_at"),
    )


class AIPreferences(db.Model):
    __tablename__ = "ai_preferences"

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    smart_notifications_enabled = db.Column(
        db.Boolean, nullable=False, default=False, server_default=db.false()
    )
    last_smart_notification_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_cart_reminder_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_recommendation_notification_at = db.Column(db.DateTime(timezone=True), nullable=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC), nullable=False,
    )
    user = db.relationship("User", backref=db.backref("ai_preferences", uselist=False, cascade="all, delete-orphan"))


class AIConversation(db.Model):
    """Opt-in persisted chat session owned strictly by one user."""

    __tablename__ = "ai_conversations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(160), nullable=False, default="New conversation")
    scope = db.Column(db.String(32), nullable=False, default="customer_ai")
    language = db.Column(db.String(16), nullable=False, default="en")
    summary = db.Column(db.Text, nullable=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_at = db.Column(
        db.DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    messages = db.relationship(
        "AIConversationMessage",
        backref="conversation",
        order_by="AIConversationMessage.created_at.asc(), AIConversationMessage.id.asc()",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        db.Index("ix_ai_conversations_user_updated", "user_id", "updated_at"),
        db.Index("ix_ai_conversations_user_archived", "user_id", "is_archived"),
    )


class AIConversationMessage(db.Model):
    """Individual message belonging to an opt-in AI conversation."""

    __tablename__ = "ai_conversation_messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.Integer,
        db.ForeignKey("ai_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = db.Column(db.String(16), nullable=False)
    content = db.Column(db.Text, nullable=False)
    intent = db.Column(db.String(48), nullable=True)
    tools_used_json = db.Column(db.Text, nullable=True)
    products_json = db.Column(db.Text, nullable=True)
    follow_ups_json = db.Column(db.Text, nullable=True)
    feedback = db.Column(db.String(16), nullable=True)
    provider = db.Column(db.String(40), nullable=True)
    model = db.Column(db.String(80), nullable=True)
    latency_ms = db.Column(db.Integer, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "role IN ('user', 'assistant', 'system')",
            name="ck_ai_conv_messages_role_valid",
        ),
        db.CheckConstraint(
            "feedback IS NULL OR feedback IN ('up', 'down')",
            name="ck_ai_conv_messages_feedback_valid",
        ),
        db.Index("ix_ai_conv_messages_conv_created", "conversation_id", "created_at"),
    )


class AIUserMemory(db.Model):
    """User-controlled, opt-in non-sensitive preference memory for AI replies."""

    __tablename__ = "ai_user_memory"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    memory_key = db.Column(db.String(64), nullable=False)
    memory_value = db.Column(db.String(400), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    __table_args__ = (
        db.UniqueConstraint("user_id", "memory_key", name="uq_ai_user_memory_user_key"),
        db.Index("ix_ai_user_memory_user_updated", "user_id", "updated_at"),
    )


class AIPendingAction(db.Model):
    """Single-use, expiring server-side confirmation token for mutating AI proposals."""

    __tablename__ = "ai_pending_actions"

    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id = db.Column(
        db.Integer, db.ForeignKey("ai_conversations.id", ondelete="SET NULL"), nullable=True
    )
    scope = db.Column(db.String(32), nullable=False)
    action_type = db.Column(db.String(48), nullable=False)
    summary = db.Column(db.String(280), nullable=False)
    payload_json = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    consumed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'expired')",
            name="ck_ai_pending_actions_status_valid",
        ),
        db.Index("ix_ai_pending_actions_user_status", "user_id", "status"),
        db.Index("ix_ai_pending_actions_expires_at", "expires_at"),
    )

