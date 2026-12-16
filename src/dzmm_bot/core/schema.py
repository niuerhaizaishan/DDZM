from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from .group_games import GROUP_GAME_TYPES


BEIJING = ZoneInfo("Asia/Shanghai")
PRIMARY_GROUP_CHAT_ID = UUID("00000000-0000-0000-0000-000000000001")


def beijing_now() -> datetime:
    return datetime.now(BEIJING)


class BeijingDateTime(TypeDecorator[datetime]):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("timestamps must include a timezone")
        return value.astimezone(BEIJING)

    def process_result_value(
        self, value: datetime | None, dialect: Any
    ) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=BEIJING)
        return value.astimezone(BEIJING)


class Base(DeclarativeBase):
    pass


class GroupChatRecord(Base):
    __tablename__ = "group_chats"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    chat_url: Mapped[str | None] = mapped_column(Text, unique=True)
    chatroom_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    listening_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    games_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    enabled_game_types: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=lambda: list(GROUP_GAME_TYPES)
    )
    ban_operator_platform_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    random_events_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    announcements_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    adult_shop_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    performances_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    birthdays_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class GroupChatRuntimeStateRecord(Base):
    __tablename__ = "group_chat_runtime_states"

    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), primary_key=True
    )
    connection_state: Mapped[str] = mapped_column(String(16), nullable=False)
    last_connected_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    last_inbound_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    last_outbound_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    last_error_summary: Mapped[str | None] = mapped_column(String(512))
    worker_id: Mapped[str | None] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class GroupBanRequestRecord(Base):
    __tablename__ = "group_ban_requests"
    __table_args__ = (
        Index("ix_group_ban_requests_pending", "group_chat_id", "actor_platform_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    actor_platform_id: Mapped[str] = mapped_column(String(255), nullable=False)
    target_platform_id: Mapped[str] = mapped_column(String(255), nullable=False)
    target_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_inbound_message_id: Mapped[UUID] = mapped_column(ForeignKey("inbound_messages.id"), nullable=False)
    confirmation_inbound_message_id: Mapped[UUID | None] = mapped_column(ForeignKey("inbound_messages.id"))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    message_excerpt: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    detail: Mapped[str | None] = mapped_column(Text)


class InboundRecord(Base):
    __tablename__ = "inbound_messages"
    __table_args__ = (
        Index(
            "ux_inbound_messages_group_platform_message_id",
            "group_chat_id",
            "platform_message_id",
            unique=True,
            sqlite_where=text("source_type = 'group'"),
            postgresql_where=text("source_type = 'group'"),
        ),
        Index(
            "ux_inbound_messages_direct_platform_message_id",
            "chatroom_id",
            "platform_message_id",
            unique=True,
            sqlite_where=text("source_type = 'direct'"),
            postgresql_where=text("source_type = 'direct'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    platform_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    sender_platform_id: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(16), default="text", server_default="text", nullable=False
    )
    image_url: Mapped[str | None] = mapped_column(Text)
    image_alt: Mapped[str | None] = mapped_column(String(512))
    image_width: Mapped[int | None] = mapped_column(Integer)
    image_height: Mapped[int | None] = mapped_column(Integer)
    received_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="accepted", nullable=False)
    ai_memory_eligible: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    source_type: Mapped[str] = mapped_column(
        String(16), default="group", nullable=False
    )
    chatroom_id: Mapped[str | None] = mapped_column(String(255))
    group_chat_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class CommandDefinitionRecord(Base):
    __tablename__ = "command_definitions"

    command: Mapped[str] = mapped_column(String(32), primary_key=True)
    syntax: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reply_type: Mapped[str | None] = mapped_column(String(32))
    reply_value: Mapped[str | None] = mapped_column(Text)
    push_group_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class CustomCommandImageUploadRecord(Base):
    __tablename__ = "custom_command_image_uploads"
    __table_args__ = (
        Index("ix_custom_command_image_uploads_claim", "status", "lease_expires_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    temp_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result_url: Mapped[str | None] = mapped_column(Text)
    failure_summary: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class CommandReplyTemplateRecord(Base):
    __tablename__ = "command_reply_templates"
    __table_args__ = (UniqueConstraint("command", "scenario"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    command: Mapped[str] = mapped_column(String(32), nullable=False)
    scenario: Mapped[str] = mapped_column(String(64), nullable=False)
    template: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, onupdate=beijing_now, nullable=False
    )


class GameSettingsRecord(Base):
    __tablename__ = "game_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    currency_name: Mapped[str] = mapped_column(String(12), nullable=False)
    onboarding_bonus: Mapped[int] = mapped_column(Integer, nullable=False)
    checkin_reward: Mapped[int] = mapped_column(Integer, nullable=False)
    weekly_attendance_reward: Mapped[int] = mapped_column(Integer, nullable=False)
    season_title_minimum_rank_order: Mapped[int] = mapped_column(
        Integer, default=8, server_default="8", nullable=False
    )
    season_title_daily_reward: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    company_story_novel_url: Mapped[str | None] = mapped_column(String(4096))


class ProfileSettingsRecord(Base):
    __tablename__ = "profile_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    edit_cost: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    shared_labor: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ActivityLevelRuleRecord(Base):
    __tablename__ = "activity_level_rules"

    level: Mapped[int] = mapped_column(Integer, primary_key=True)
    character_threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)


class IncomeReportScheduleRecord(Base):
    __tablename__ = "income_report_schedules"

    report_time: Mapped[str] = mapped_column(String(5), primary_key=True)


class RandomEventSettingsRecord(Base):
    __tablename__ = "random_event_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    start_time: Mapped[str] = mapped_column(String(5), nullable=False)
    end_time: Mapped[str] = mapped_column(String(5), nullable=False)
    events_per_day: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    schedule_times: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    signup_notice_template: Mapped[str] = mapped_column(Text, nullable=False)
    signup_notice_group_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    signup_invite_urls: Mapped[dict[str, str]] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )
    signup_timeout_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    reminder_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    signup_allowed_commands: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    in_progress_allowed_commands: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    blocked_message: Mapped[str] = mapped_column(Text, nullable=False)
    submission_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    submission_draft_timeout_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, server_default="30"
    )
    submission_max_participants: Mapped[int] = mapped_column(
        Integer, nullable=False, default=99, server_default="99"
    )
    submission_default_target_rounds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=15, server_default="15"
    )
    submission_default_event_reward: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default="50"
    )
    global_completion_reward: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default="50"
    )
    submission_approval_reward: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10, server_default="10"
    )
    tipping_duration_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=120, server_default="120"
    )
    vote_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    vote_close_offset_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10, server_default="10"
    )
    vote_broadcast_interval_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, server_default="30"
    )
    vote_random_candidates: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default="3"
    )
    vote_ad_slot_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    vote_fallback_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, server_default="30"
    )
    vote_allow_change: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )


class HideAndSeekSettingsRecord(Base):
    __tablename__ = "hide_and_seek_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    entry_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    win_reward: Mapped[int] = mapped_column(Integer, nullable=False)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    selection_timeout_minutes: Mapped[int] = mapped_column(Integer, nullable=False)


class HideAndSeekSceneRecord(Base):
    __tablename__ = "hide_and_seek_scenes"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class UndercoverWordSetRecord(Base):
    __tablename__ = "undercover_word_sets"
    __table_args__ = (UniqueConstraint("civilian_word", "undercover_word"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    civilian_word: Mapped[str] = mapped_column(String(64), nullable=False)
    undercover_word: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class UndercoverSettingsRecord(Base):
    __tablename__ = "undercover_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    vote_seconds: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    whiteboard_win_remaining: Mapped[int] = mapped_column(
        Integer, default=3, nullable=False
    )
    signup_timeout_minutes: Mapped[int] = mapped_column(
        Integer, default=2, nullable=False
    )


class UndercoverRoleRuleRecord(Base):
    __tablename__ = "undercover_role_rules"

    player_count: Mapped[int] = mapped_column(Integer, primary_key=True)
    civilian_count: Mapped[int] = mapped_column(Integer, nullable=False)
    undercover_count: Mapped[int] = mapped_column(Integer, nullable=False)
    whiteboard_count: Mapped[int] = mapped_column(Integer, nullable=False)


class DirectChatRecord(Base):
    __tablename__ = "direct_chats"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    platform_user_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    chatroom_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class UndercoverSessionRecord(Base):
    __tablename__ = "undercover_sessions"
    __table_args__ = (
        Index(
            "ux_undercover_one_active_session",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    active_key: Mapped[str | None] = mapped_column(String(32))
    target_player_count: Mapped[int] = mapped_column(Integer, nullable=False)
    signup_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    await_continue_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, onupdate=beijing_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class UndercoverSessionMemberRecord(Base):
    __tablename__ = "undercover_session_members"
    __table_args__ = (UniqueConstraint("session_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("undercover_sessions.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    is_original: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    queued_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    left_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    leave_after_round: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )


class UndercoverGameRecord(Base):
    __tablename__ = "undercover_games"
    __table_args__ = (UniqueConstraint("session_id", "round_number"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("undercover_sessions.id"), nullable=False
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    current_vote_round: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    civilian_word: Mapped[str] = mapped_column(String(64), nullable=False)
    undercover_word: Mapped[str] = mapped_column(String(64), nullable=False)
    vote_seconds_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    whiteboard_win_remaining_snapshot: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    vote_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class UndercoverGamePlayerRecord(Base):
    __tablename__ = "undercover_game_players"
    __table_args__ = (
        UniqueConstraint("game_id", "user_id"),
        UniqueConstraint("game_id", "seat_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("undercover_games.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    seat_number: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    card_delivery_state: Mapped[str] = mapped_column(String(32), nullable=False)
    card_outbound_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("outbound_messages.id"), unique=True
    )


class UndercoverVoteRecord(Base):
    __tablename__ = "undercover_votes"
    __table_args__ = (UniqueConstraint("game_id", "round_number", "voter_user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("undercover_games.id"), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    voter_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    target_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class UndercoverAbstentionRecord(Base):
    __tablename__ = "undercover_abstentions"
    __table_args__ = (
        UniqueConstraint("game_id", "round_number", "player_user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("undercover_games.id"), nullable=False
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    player_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(24), nullable=False)
    requested_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id")
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BlameGameSettingsRecord(Base):
    __tablename__ = "blame_game_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    signup_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    turn_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class BlameGameDurationRuleRecord(Base):
    __tablename__ = "blame_game_duration_rules"

    player_count: Mapped[int] = mapped_column(Integer, primary_key=True)
    minimum_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    maximum_seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class BlameIncidentCardRecord(Base):
    __tablename__ = "blame_incident_cards"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class BlameGameRecord(Base):
    __tablename__ = "blame_games"
    __table_args__ = (
        Index(
            "ux_blame_game_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    active_key: Mapped[str | None] = mapped_column(String(32))
    creator_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    target_player_count: Mapped[int] = mapped_column(Integer, nullable=False)
    signup_deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    incident_card_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("blame_incident_cards.id", ondelete="SET NULL")
    )
    incident_name: Mapped[str | None] = mapped_column(String(128))
    incident_description: Mapped[str | None] = mapped_column(Text)
    keywords_snapshot: Mapped[list[str] | None] = mapped_column(JSON)
    total_duration_seconds: Mapped[int | None] = mapped_column(Integer)
    explosion_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    turn_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    current_holder_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    previous_holder_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    last_announced_temperature: Mapped[str | None] = mapped_column(String(32))
    loser_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    settlement_reason: Mapped[str | None] = mapped_column(String(32))
    settlement_complete: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class BlameGamePlayerRecord(Base):
    __tablename__ = "blame_game_players"
    __table_args__ = (
        UniqueConstraint("game_id", "user_id"),
        UniqueConstraint("game_id", "seat_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("blame_games.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    signup_order: Mapped[int] = mapped_column(Integer, nullable=False)
    seat_number: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    guarantee_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    guarantee_state: Mapped[str] = mapped_column(String(16), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class BlameGameTransferRecord(Base):
    __tablename__ = "blame_game_transfers"
    __table_args__ = (UniqueConstraint("game_id", "normalized_reason"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("blame_games.id"), nullable=False)
    from_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    to_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BlameGameDailyStartRecord(Base):
    __tablename__ = "blame_game_daily_starts"
    __table_args__ = (UniqueConstraint("user_id", "play_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class RedPacketSettingsRecord(Base):
    __tablename__ = "red_packet_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    expiry_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    empty_probability_percent: Mapped[int] = mapped_column(
        Integer, default=5, nullable=False
    )


class RedPacketRecord(Base):
    __tablename__ = "red_packets"
    __table_args__ = (
        Index(
            "ux_red_packet_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    active_key: Mapped[str | None] = mapped_column(String(32))
    issuer_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    target_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    has_empty: Mapped[bool] = mapped_column(Boolean, nullable=False)
    announce_expiry_in_dz: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    refunded_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class RedPacketShareRecord(Base):
    __tablename__ = "red_packet_shares"
    __table_args__ = (
        UniqueConstraint("packet_id", "display_order"),
        UniqueConstraint("packet_id", "claimant_user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    packet_id: Mapped[UUID] = mapped_column(
        ForeignKey("red_packets.id"), nullable=False
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    claimant_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    claimed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class RedPacketDailyStartRecord(Base):
    __tablename__ = "red_packet_daily_starts"
    __table_args__ = (UniqueConstraint("user_id", "play_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class NumberBombSettingsRecord(Base):
    __tablename__ = "number_bomb_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    inactivity_timeout_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    signup_timeout_minutes: Mapped[int] = mapped_column(
        Integer, default=2, nullable=False
    )
    reminder_interval_seconds: Mapped[int] = mapped_column(
        Integer, default=15, nullable=False
    )


class NumberBombGameRecord(Base):
    __tablename__ = "number_bomb_games"
    __table_args__ = (
        Index(
            "ux_number_bomb_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
        CheckConstraint(
            "mode IN ('standard', 'points_tournament')",
            name="ck_number_bomb_game_mode",
        ),
        CheckConstraint(
            "maximum_rounds IN (0, 12)",
            name="ck_number_bomb_game_maximum_rounds",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    active_key: Mapped[str | None] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    mode: Mapped[str] = mapped_column(
        String(32), default="standard", server_default="standard", nullable=False
    )
    maximum_rounds: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    target_player_count: Mapped[int] = mapped_column(Integer, nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    signup_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    next_reminder_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    skip_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finish_reason: Mapped[str | None] = mapped_column(String(64))


class NumberBombMemberRecord(Base):
    __tablename__ = "number_bomb_members"
    __table_args__ = (UniqueConstraint("game_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("number_bomb_games.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    roster_order: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    queued_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    total_points: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    retired_at_round: Mapped[int | None] = mapped_column(Integer)


class NumberBombRoundRecord(Base):
    __tablename__ = "number_bomb_rounds"
    __table_args__ = (
        UniqueConstraint("game_id", "round_number", "attempt_number"),
        CheckConstraint(
            "multiplier_tenths IN (8, 9, 10, 11, 12)",
            name="ck_number_bomb_round_multiplier_tenths",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("number_bomb_games.id"), nullable=False
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    punishment_type: Mapped[str] = mapped_column(String(16), nullable=False)
    multiplier_tenths: Mapped[int] = mapped_column(
        Integer, default=8, nullable=False
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    total: Mapped[int | None] = mapped_column(Integer)
    player_count: Mapped[int] = mapped_column(Integer, nullable=False)
    target_numerator: Mapped[int | None] = mapped_column(Integer)
    target_denominator: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class NumberBombRoundPlayerRecord(Base):
    __tablename__ = "number_bomb_round_players"
    __table_args__ = (
        UniqueConstraint("round_id", "user_id"),
        CheckConstraint(
            "result_reason IS NULL OR result_reason IN ('reported', 'skipped', 'retired')",
            name="ck_number_bomb_round_player_result_reason",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    round_id: Mapped[UUID] = mapped_column(
        ForeignKey("number_bomb_rounds.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)
    submitted_number: Mapped[int | None] = mapped_column(Integer)
    deviation_numerator: Mapped[int | None] = mapped_column(Integer)
    result: Mapped[str | None] = mapped_column(String(16))
    skipped_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    competition_rank: Mapped[int | None] = mapped_column(Integer)
    round_points: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    result_reason: Mapped[str | None] = mapped_column(String(32))


class NeverHaveIEverSettingsRecord(Base):
    __tablename__ = "never_have_i_ever_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    signup_timeout_minutes: Mapped[int] = mapped_column(
        Integer, default=10, nullable=False
    )
    statement_timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=60, nullable=False
    )
    response_timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=60, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class NeverHaveIEverGameRecord(Base):
    __tablename__ = "never_have_i_ever_games"
    __table_args__ = (
        Index(
            "ux_never_have_i_ever_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
        CheckConstraint(
            "state IN ('signup', 'awaiting_statement', 'awaiting_responses', "
            "'free_punishment', 'completed', 'cancelled', 'expired', "
            "'forced_ended')",
            name="ck_never_have_i_ever_game_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    host_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    active_key: Mapped[str | None] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    initial_player_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    current_speaker_order: Mapped[int | None] = mapped_column(Integer)
    round_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    signup_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    statement_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    response_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    free_punishment_started_at: Mapped[datetime | None] = mapped_column(
        BeijingDateTime
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finish_reason: Mapped[str | None] = mapped_column(String(64))


class NeverHaveIEverPlayerRecord(Base):
    __tablename__ = "never_have_i_ever_players"
    __table_args__ = (
        UniqueConstraint("game_id", "user_id"),
        UniqueConstraint("game_id", "roster_order"),
        CheckConstraint("hearts >= 0", name="ck_never_have_i_ever_hearts"),
        CheckConstraint(
            "state IN ('signup', 'active', 'eliminated', 'withdrawn')",
            name="ck_never_have_i_ever_player_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("never_have_i_ever_games.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    roster_order: Mapped[int] = mapped_column(Integer, nullable=False)
    hearts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    eliminated_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    elimination_reason: Mapped[str | None] = mapped_column(String(64))


class NeverHaveIEverRoundRecord(Base):
    __tablename__ = "never_have_i_ever_rounds"
    __table_args__ = (
        UniqueConstraint("game_id", "sequence"),
        CheckConstraint(
            "state IN ('awaiting_statement', 'awaiting_responses', 'settled', "
            "'statement_timeout')",
            name="ck_never_have_i_ever_round_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("never_have_i_ever_games.id"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    statement: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    statement_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    response_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    settled_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    statement_timed_out: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )


class NeverHaveIEverResponseRecord(Base):
    __tablename__ = "never_have_i_ever_responses"
    __table_args__ = (
        UniqueConstraint("round_id", "user_id"),
        CheckConstraint(
            "choice IN ('deduct', 'keep', 'timeout_deduct')",
            name="ck_never_have_i_ever_response_choice",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    round_id: Mapped[UUID] = mapped_column(
        ForeignKey("never_have_i_ever_rounds.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    choice: Mapped[str] = mapped_column(String(32), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class KingGameSettingsRecord(Base):
    __tablename__ = "king_game_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    king_phase_timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=500, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class KingGameRecord(Base):
    __tablename__ = "king_games"
    __table_args__ = (
        Index(
            "ux_king_game_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
        CheckConstraint(
            "state IN ('signup', 'awaiting_reveal', 'revealed', 'completed', "
            "'cancelled', 'expired', 'forced_ended')",
            name="ck_king_game_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    host_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    active_key: Mapped[str | None] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_king_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    signup_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    king_phase_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    end_after_round: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finish_reason: Mapped[str | None] = mapped_column(String(64))


class KingGamePlayerRecord(Base):
    __tablename__ = "king_game_players"
    __table_args__ = (
        UniqueConstraint("game_id", "user_id"),
        UniqueConstraint("game_id", "roster_order"),
        CheckConstraint(
            "state IN ('signup', 'active', 'withdrawn')",
            name="ck_king_game_player_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("king_games.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    roster_order: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class KingGameRoundRecord(Base):
    __tablename__ = "king_game_rounds"
    __table_args__ = (
        UniqueConstraint("game_id", "sequence"),
        CheckConstraint(
            "state IN ('awaiting_reveal', 'revealed', 'timed_out')",
            name="ck_king_game_round_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("king_games.id"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    king_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    number_map: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)
    revealed_numbers: Mapped[list[int] | None] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    revealed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class LiarDiceSettingsRecord(Base):
    __tablename__ = "liar_dice_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"),
        default=PRIMARY_GROUP_CHAT_ID,
        unique=True,
        nullable=False,
    )
    turn_seconds: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_players: Mapped[int] = mapped_column(Integer, default=2, nullable=False)


class LiarDiceGameRecord(Base):
    __tablename__ = "liar_dice_games"
    __table_args__ = (
        Index(
            "ux_liar_dice_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
        CheckConstraint(
            "state IN ('signup', 'dealing', 'calling', 'round_end', "
            "'completed', 'cancelled', 'forced_ended')",
            name="ck_liar_dice_game_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    host_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    active_key: Mapped[str | None] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_call: Mapped[dict[str, int] | None] = mapped_column(JSON)
    last_caller_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    current_seat: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    turn_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    timeout_streak: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    signup_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    dealing_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finish_reason: Mapped[str | None] = mapped_column(String(64))


class LiarDicePlayerRecord(Base):
    __tablename__ = "liar_dice_players"
    __table_args__ = (
        UniqueConstraint("game_id", "user_id"),
        UniqueConstraint("game_id", "seat_number"),
        CheckConstraint(
            "state IN ('signup', 'active', 'left')",
            name="ck_liar_dice_player_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("liar_dice_games.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    seat_number: Mapped[int | None] = mapped_column(Integer)
    dice: Mapped[list[int] | None] = mapped_column(JSON)
    hand_delivery_state: Mapped[str | None] = mapped_column(String(16))
    hand_outbound_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("outbound_messages.id")
    )
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class LiarDiceRoundRecord(Base):
    __tablename__ = "liar_dice_rounds"
    __table_args__ = (
        UniqueConstraint("game_id", "sequence"),
        CheckConstraint(
            "state IN ('active', 'resolved', 'voided')",
            name="ck_liar_dice_round_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("liar_dice_games.id"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    wild_face: Mapped[int] = mapped_column(Integer, nullable=False)
    wild_invalidated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    calls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    opener_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    last_caller_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    call_count: Mapped[int | None] = mapped_column(Integer)
    call_face: Mapped[int | None] = mapped_column(Integer)
    actual_count: Mapped[int | None] = mapped_column(Integer)
    winner_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    loser_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    dice_snapshot: Mapped[dict[str, list[int]] | None] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class TruthTradeSettingsRecord(Base):
    __tablename__ = "truth_trade_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"),
        default=PRIMARY_GROUP_CHAT_ID,
        unique=True,
        nullable=False,
    )
    question_timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=300, nullable=False
    )
    answer_timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=600, nullable=False
    )
    min_players: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TruthTradeGameRecord(Base):
    __tablename__ = "truth_trade_games"
    __table_args__ = (
        Index(
            "ux_truth_trade_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
        CheckConstraint(
            "state IN ('signup', 'asking', 'answering', 'round_complete', "
            "'finished', 'cancelled')",
            name="ck_truth_trade_game_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    host_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    active_key: Mapped[str | None] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    settled_rounds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_position: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    phase_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    signup_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finish_reason: Mapped[str | None] = mapped_column(String(64))


class TruthTradePlayerRecord(Base):
    __tablename__ = "truth_trade_players"
    __table_args__ = (
        UniqueConstraint("game_id", "user_id"),
        UniqueConstraint("game_id", "position"),
        CheckConstraint(
            "state IN ('active', 'withdrawn')",
            name="ck_truth_trade_player_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("truth_trade_games.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    withdrawn_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class TruthTradeQuestionRecord(Base):
    __tablename__ = "truth_trade_questions"
    __table_args__ = (
        UniqueConstraint("game_id", "round_number", "position"),
        CheckConstraint(
            "state IN ('open', 'collected', 'skipped')",
            name="ck_truth_trade_question_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("truth_trade_games.id"), nullable=False
    )
    asker_player_id: Mapped[UUID] = mapped_column(
        ForeignKey("truth_trade_players.id"), nullable=False
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    required_player_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    asked_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    collected_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class TruthTradeAnswerRecord(Base):
    __tablename__ = "truth_trade_answers"
    __table_args__ = (
        UniqueConstraint("question_id", "user_id"),
        CheckConstraint(
            "state IN ('answered', 'declined', 'timed_out', 'left')",
            name="ck_truth_trade_answer_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    question_id: Mapped[UUID] = mapped_column(
        ForeignKey("truth_trade_questions.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    answered_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)



class BlackjackGameRecord(Base):
    __tablename__ = "blackjack_games"
    __table_args__ = (
        Index(
            "ux_blackjack_active_group", "group_chat_id", unique=True,
            sqlite_where=text("state IN ('signup', 'betting', 'playing')"),
            postgresql_where=text("state IN ('signup', 'betting', 'playing')"),
        ),
        CheckConstraint("stake > 0 AND guarantee >= stake", name="ck_blackjack_guarantee"),
        CheckConstraint(
            "state IN ('signup', 'betting', 'playing', 'finished', 'cancelled')",
            name="ck_blackjack_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    dealer_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    stake: Mapped[int] = mapped_column(Integer, nullable=False)
    guarantee: Mapped[int] = mapped_column(Integer, nullable=False)
    rake_percent_snapshot: Mapped[int] = mapped_column(Integer, default=13, server_default="13", nullable=False)
    rake_amount: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    current_seat: Mapped[int | None] = mapped_column(Integer)
    deck: Mapped[list[list]] = mapped_column(JSON, default=list, nullable=False)
    dealer_cards: Mapped[list[list]] = mapped_column(JSON, default=list, nullable=False)
    dealer_payout: Mapped[int | None] = mapped_column(Integer)
    deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


    rules_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    runtime: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)


class BlackjackSettingsRecord(Base):
    __tablename__ = "blackjack_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rules: Mapped[dict] = mapped_column(JSON, nullable=False)


class BlackjackHandRecord(Base):
    __tablename__ = "blackjack_hands"
    game_id: Mapped[UUID] = mapped_column(ForeignKey("blackjack_games.id"), primary_key=True)
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    private_outbound_id: Mapped[UUID | None] = mapped_column(ForeignKey("outbound_messages.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class BlackjackWagerRecord(Base):
    __tablename__ = "blackjack_wagers"
    __table_args__ = (
        CheckConstraint("seat BETWEEN 1 AND 5 AND amount > 0", name="ck_blackjack_wager"),
    )

    game_id: Mapped[UUID] = mapped_column(ForeignKey("blackjack_games.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    seat: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    is_side: Mapped[bool] = mapped_column(Boolean, nullable=False)
    cards: Mapped[list[list]] = mapped_column(JSON, default=list, nullable=False)
    outcome: Mapped[str | None] = mapped_column(String(8))
    payout: Mapped[int | None] = mapped_column(Integer)


class TexasHoldemSettingsRecord(Base):
    __tablename__ = "texas_holdem_settings"
    __table_args__ = (
        CheckConstraint("deathmatch_maximum_buy_in BETWEEN 1 AND 99999", name="ck_texas_deathmatch_buy_in"),
        CheckConstraint("deathmatch_blind_increase_hands BETWEEN 1 AND 100", name="ck_texas_deathmatch_blind_hands"),
        CheckConstraint("deathmatch_daily_start_limit BETWEEN 1 AND 100", name="ck_texas_holdem_settings_deathmatch_daily_start_limit"),
        CheckConstraint("brawl_max_hands BETWEEN 0 AND 100", name="ck_texas_holdem_settings_brawl_max_hands"),
        CheckConstraint("brawl_small_blind_percent BETWEEN 1 AND 99", name="ck_texas_holdem_settings_brawl_small_blind_percent"),
        CheckConstraint("brawl_big_blind_percent > brawl_small_blind_percent AND brawl_big_blind_percent <= 100", name="ck_texas_holdem_settings_brawl_big_blind_percent"),
        CheckConstraint("brawl_action_timeout_seconds BETWEEN 10 AND 3600", name="ck_texas_holdem_settings_brawl_action_timeout_seconds"),
        CheckConstraint("brawl_timeout_kick_threshold BETWEEN 0 AND 10", name="ck_texas_holdem_settings_brawl_timeout_kick_threshold"),
        CheckConstraint("brawl_exit_penalty_percent BETWEEN 0 AND 100", name="ck_texas_holdem_settings_brawl_exit_penalty_percent"),

        CheckConstraint("brawl_minimum_buy_in >= 1", name="ck_texas_holdem_settings_brawl_minimum_buy_in"),
        CheckConstraint("brawl_maximum_buy_in >= brawl_minimum_buy_in AND brawl_maximum_buy_in <= 99999", name="ck_texas_holdem_settings_brawl_maximum_buy_in"),
        CheckConstraint('brawl_daily_start_limit BETWEEN 1 AND 100', name="ck_texas_holdem_settings_brawl_daily_start_limit"),
        CheckConstraint('brawl_blind_increase_hands BETWEEN 1 AND 100', name="ck_texas_holdem_settings_brawl_blind_increase_hands"),
    )

    brawl_minimum_buy_in: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    brawl_maximum_buy_in: Mapped[int] = mapped_column(Integer, default=100, server_default="100", nullable=False)
    brawl_daily_start_limit: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    brawl_blind_increase_hands: Mapped[int] = mapped_column(Integer, default=3, server_default="3", nullable=False)

    deathmatch_maximum_buy_in: Mapped[int] = mapped_column(Integer, default=100, server_default="100", nullable=False)
    deathmatch_blind_increase_hands: Mapped[int] = mapped_column(Integer, default=3, server_default="3", nullable=False)
    deathmatch_daily_start_limit: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    brawl_max_hands: Mapped[int] = mapped_column(Integer, default=20, server_default="20", nullable=False)
    brawl_small_blind_percent: Mapped[int] = mapped_column(Integer, default=5, server_default="5", nullable=False)
    brawl_big_blind_percent: Mapped[int] = mapped_column(Integer, default=10, server_default="10", nullable=False)
    brawl_action_timeout_seconds: Mapped[int] = mapped_column(Integer, default=60, server_default="60", nullable=False)
    brawl_timeout_kick_threshold: Mapped[int] = mapped_column(Integer, default=3, server_default="3", nullable=False)
    brawl_exit_penalty_percent: Mapped[int] = mapped_column(Integer, default=50, server_default="50", nullable=False)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    minimum_players: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    maximum_players: Mapped[int] = mapped_column(Integer, default=9, nullable=False)
    minimum_buy_in: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    maximum_buy_in: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    daily_start_limit: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    signup_timeout_seconds: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    action_timeout_seconds: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    small_blind_percent: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    big_blind_percent: Mapped[int] = mapped_column(Integer, default=10, nullable=False)


class ClubGameEconomySettingRecord(Base):
    __tablename__ = "club_game_economy_settings"
    __table_args__ = (
        CheckConstraint(
            "game IN ('mahjong', 'chess', 'doudizhu', 'drawguess', "
            "'texas', 'zhajinhua', 'blackjack', 'niuniu')",
            name="ck_club_game_economy_settings_game",
        ),
        CheckConstraint(
            "rake_percent >= 0 AND rake_percent <= 100",
            name="ck_club_game_economy_settings_rake_percent",
        ),
    )

    game: Mapped[str] = mapped_column(String(16), primary_key=True)
    coin_stakes: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    rake_percent: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )


class TexasHoldemGameRecord(Base):
    __tablename__ = "texas_holdem_games"
    __table_args__ = (
        CheckConstraint("brawl_max_hands_snapshot BETWEEN 0 AND 100", name="ck_texas_holdem_games_brawl_max_hands_snapshot"),
        CheckConstraint("brawl_small_blind_percent_snapshot BETWEEN 1 AND 99", name="ck_texas_holdem_games_brawl_small_blind_percent_snapshot"),
        CheckConstraint("brawl_big_blind_percent_snapshot > brawl_small_blind_percent_snapshot AND brawl_big_blind_percent_snapshot <= 100", name="ck_texas_holdem_games_brawl_big_blind_percent_snapshot"),
        CheckConstraint("brawl_action_timeout_seconds_snapshot BETWEEN 10 AND 3600", name="ck_texas_holdem_games_brawl_action_timeout_seconds_snapshot"),
        CheckConstraint("brawl_timeout_kick_threshold_snapshot BETWEEN 0 AND 10", name="ck_texas_holdem_games_brawl_timeout_kick_threshold_snapshot"),
        CheckConstraint("brawl_exit_penalty_percent_snapshot BETWEEN 0 AND 100", name="ck_texas_holdem_games_brawl_exit_penalty_percent_snapshot"),

        CheckConstraint("mode IN ('cash', 'brawl', 'deathmatch')", name="ck_texas_holdem_games_mode"),
        CheckConstraint('hand_number >= 1', name="ck_texas_holdem_games_hand_number"),
        CheckConstraint('forfeit_pool >= 0', name="ck_texas_holdem_games_forfeit_pool"),
        CheckConstraint('brawl_blind_increase_hands_snapshot BETWEEN 1 AND 100', name="ck_texas_holdem_games_brawl_blind_increase_hands_snapshot"),

        Index(
            "ux_texas_holdem_one_active",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
        CheckConstraint(
            "rake_percent_snapshot >= 0 AND rake_percent_snapshot <= 100",
            name="ck_texas_holdem_games_rake_percent_snapshot",
        ),
        CheckConstraint(
            "rake_amount >= 0", name="ck_texas_holdem_games_rake_amount"
        ),
    )

    mode: Mapped[str] = mapped_column(String(16), default='cash', server_default="cash", nullable=False)
    hand_number: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    forfeit_pool: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    brawl_blind_increase_hands_snapshot: Mapped[int] = mapped_column(Integer, default=2, server_default="2", nullable=False)
    hand_seats: Mapped[list[int] | None] = mapped_column(JSON)

    brawl_max_hands_snapshot: Mapped[int] = mapped_column(Integer, default=20, server_default="20", nullable=False)
    brawl_rules_version: Mapped[int] = mapped_column(Integer, default=2, server_default="0", nullable=False)
    brawl_small_blind_percent_snapshot: Mapped[int] = mapped_column(Integer, default=5, server_default="5", nullable=False)
    brawl_big_blind_percent_snapshot: Mapped[int] = mapped_column(Integer, default=10, server_default="10", nullable=False)
    brawl_action_timeout_seconds_snapshot: Mapped[int] = mapped_column(Integer, default=60, server_default="60", nullable=False)
    brawl_timeout_kick_threshold_snapshot: Mapped[int] = mapped_column(Integer, default=3, server_default="3", nullable=False)
    brawl_exit_penalty_percent_snapshot: Mapped[int] = mapped_column(Integer, default=50, server_default="50", nullable=False)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    creator_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    street: Mapped[str | None] = mapped_column(String(16))
    active_key: Mapped[str | None] = mapped_column(String(32))
    buy_in: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_players_snapshot: Mapped[int] = mapped_column(
        Integer, default=2, nullable=False
    )
    maximum_players_snapshot: Mapped[int] = mapped_column(
        Integer, default=9, nullable=False
    )
    daily_start_limit_snapshot: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False
    )
    start_quota_source: Mapped[str | None] = mapped_column(String(16))
    action_timeout_seconds_snapshot: Mapped[int] = mapped_column(
        Integer, default=120, nullable=False
    )
    small_blind_percent_snapshot: Mapped[int] = mapped_column(
        Integer, default=5, nullable=False
    )
    big_blind_percent_snapshot: Mapped[int] = mapped_column(
        Integer, default=10, nullable=False
    )
    rake_percent_snapshot: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    rake_amount: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    deck: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    board: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    button_seat: Mapped[int | None] = mapped_column(Integer)
    small_blind_seat: Mapped[int | None] = mapped_column(Integer)
    big_blind_seat: Mapped[int | None] = mapped_column(Integer)
    current_seat: Mapped[int | None] = mapped_column(Integer)
    small_blind_amount: Mapped[int | None] = mapped_column(Integer)
    big_blind_amount: Mapped[int | None] = mapped_column(Integer)
    current_bet: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_full_raise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    signup_deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    action_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    settlement_complete: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    finish_reason: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class TexasHoldemPlayerRecord(Base):
    __tablename__ = "texas_holdem_players"
    __table_args__ = (
        CheckConstraint("consecutive_timeouts >= 0", name="ck_texas_holdem_players_consecutive_timeouts"),
        CheckConstraint("exit_extra_charge_amount >= 0", name="ck_texas_holdem_players_exit_extra_charge_amount"),

        CheckConstraint('exit_refund_amount >= 0', name="ck_texas_holdem_players_exit_refund_amount"),
        CheckConstraint('exit_penalty_amount >= 0', name="ck_texas_holdem_players_exit_penalty_amount"),
        CheckConstraint('eliminated_hand IS NULL OR eliminated_hand >= 1', name="ck_texas_holdem_players_eliminated_hand"),
        CheckConstraint('finish_rank IS NULL OR finish_rank >= 1', name="ck_texas_holdem_players_finish_rank"),

        UniqueConstraint("game_id", "user_id"),
        UniqueConstraint("game_id", "seat_number"),
    )

    exit_refund_amount: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    exit_penalty_amount: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    eliminated_hand: Mapped[int | None] = mapped_column(Integer)
    finish_rank: Mapped[int | None] = mapped_column(Integer)

    consecutive_timeouts: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    exit_extra_charge_amount: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("texas_holdem_games.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    seat_number: Mapped[int | None] = mapped_column(Integer)
    hole_cards: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    original_buy_in: Mapped[int] = mapped_column(Integer, nullable=False)
    stack: Mapped[int] = mapped_column(Integer, nullable=False)
    street_contribution: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_contribution: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    acted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    raise_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    private_outbound_id: Mapped[UUID | None] = mapped_column(ForeignKey("outbound_messages.id"))
    private_delivery_state: Mapped[str | None] = mapped_column(String(16))
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class TexasHoldemActionRecord(Base):
    __tablename__ = "texas_holdem_actions"
    __table_args__ = (
        CheckConstraint('hand_number >= 1', name="ck_texas_holdem_actions_hand_number"),
        UniqueConstraint("inbound_message_id"),
    )

    hand_number: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("texas_holdem_games.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    inbound_message_id: Mapped[UUID | None] = mapped_column(ForeignKey("inbound_messages.id"))
    street: Mapped[str] = mapped_column(String(16), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    requested_amount: Mapped[int | None] = mapped_column(Integer)
    committed_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class TexasHoldemPotRecord(Base):
    __tablename__ = "texas_holdem_pots"
    __table_args__ = (
        CheckConstraint('hand_number >= 1', name="ck_texas_holdem_pots_hand_number"),
        UniqueConstraint("game_id", "hand_number", "pot_number", name="uq_texas_pots_hand"),
    )

    hand_number: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("texas_holdem_games.id"), nullable=False)
    pot_number: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    eligible_seats: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    winner_seats: Mapped[list[int] | None] = mapped_column(JSON)


class TexasHoldemDailyStartRecord(Base):
    __tablename__ = "texas_holdem_daily_starts"
    __table_args__ = (
        CheckConstraint("mode IN ('cash', 'brawl', 'deathmatch')", name="ck_texas_holdem_daily_starts_mode"),
        UniqueConstraint("user_id", "play_date", "mode", name="uq_texas_daily_mode"),
    )

    mode: Mapped[str] = mapped_column(String(16), default='cash', server_default="cash", nullable=False)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class DarkMarketSettingsRecord(Base):
    __tablename__ = "dark_market_settings"
    __table_args__ = (
        CheckConstraint(
            "duration_hours BETWEEN 1 AND 24", name="ck_dark_market_duration_hours"
        ),
        CheckConstraint(
            "fee_percent BETWEEN 1 AND 100", name="ck_dark_market_fee_percent"
        ),
        CheckConstraint(
            "disclosure_duration_unit IN ('minute', 'hour', 'day')",
            name="ck_dark_market_disclosure_duration_unit",
        ),
        CheckConstraint(
            "(disclosure_duration_unit = 'minute' AND "
            "disclosure_duration_value BETWEEN 1 AND 43200) OR "
            "(disclosure_duration_unit = 'hour' AND "
            "disclosure_duration_value BETWEEN 1 AND 720) OR "
            "(disclosure_duration_unit = 'day' AND "
            "disclosure_duration_value BETWEEN 1 AND 30)",
            name="ck_dark_market_disclosure_duration_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    push_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    push_times: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    last_push_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    announcement_group_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("group_chats.id")
    )
    duration_hours: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    fee_percent: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    disclosure_duration_value: Mapped[int] = mapped_column(
        Integer, default=10, nullable=False
    )
    disclosure_duration_unit: Mapped[str] = mapped_column(
        String(16), default="minute", nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class DarkMarketRankLimitRecord(Base):
    __tablename__ = "dark_market_rank_limits"
    __table_args__ = (
        CheckConstraint("daily_limit >= -1", name="ck_dark_market_rank_daily_limit"),
    )

    rank_id: Mapped[UUID] = mapped_column(ForeignKey("ranks.id"), primary_key=True)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False)


class DarkMarketDraftRecord(Base):
    __tablename__ = "dark_market_drafts"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_dark_market_drafts_user_id"),
        CheckConstraint(
            "step IN ('name', 'purpose', 'details', 'gender', 'starting_price', 'preview')",
            name="ck_dark_market_draft_step",
        ),
        CheckConstraint(
            "gender IS NULL OR gender IN ('male', 'female', 'private')",
            name="ck_dark_market_draft_gender",
        ),
        CheckConstraint(
            "starting_price IS NULL OR starting_price BETWEEN 1 AND 99999",
            name="ck_dark_market_draft_starting_price",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    step: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str | None] = mapped_column(String(30))
    purpose: Mapped[str | None] = mapped_column(String(100))
    details: Mapped[str | None] = mapped_column(String(500))
    gender: Mapped[str | None] = mapped_column(String(16))
    starting_price: Mapped[int | None] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DarkMarketListingRecord(Base):
    __tablename__ = "dark_market_listings"
    __table_args__ = (
        UniqueConstraint(
            "public_number", name="uq_dark_market_listings_public_number"
        ),
        Index("ix_dark_market_listings_due", "state", "ends_at"),
        Index(
            "ix_dark_market_listings_receipt_due", "state", "receipt_deadline"
        ),
        CheckConstraint(
            "state IN ('active', 'awaiting_receipt', 'complaint_pending', "
            "'sold', 'complained', "
            "'unsold', 'force_delisted')",
            name="ck_dark_market_listing_state",
        ),
        CheckConstraint(
            "gender IN ('male', 'female', 'private')",
            name="ck_dark_market_listing_gender",
        ),
        CheckConstraint(
            "starting_price BETWEEN 1 AND 99999",
            name="ck_dark_market_listing_starting_price",
        ),
        CheckConstraint(
            "complaint_decision IS NULL OR complaint_decision IN ('approved', 'rejected')",
            name="ck_dark_market_listing_complaint_decision",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    public_number: Mapped[int] = mapped_column(Integer, nullable=False)
    seller_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    announcement_group_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(30), nullable=False)
    purpose: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[str] = mapped_column(String(500), nullable=False)
    gender: Mapped[str] = mapped_column(String(16), nullable=False)
    starting_price: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_hours_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    fee_percent_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    buyer_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    final_amount: Mapped[int | None] = mapped_column(Integer)
    fee_amount: Mapped[int | None] = mapped_column(Integer)
    receipt_started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    receipt_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    receipt_resolved_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    complaint_requested_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    complaint_reviewed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    complaint_reviewed_by: Mapped[str | None] = mapped_column(String(100))
    complaint_decision: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class DarkMarketBidRecord(Base):
    __tablename__ = "dark_market_bids"
    __table_args__ = (
        UniqueConstraint(
            "inbound_message_id", name="uq_dark_market_bid_inbound"
        ),
        Index("ix_dark_market_bids_listing_created", "listing_id", "created_at"),
        Index(
            "ux_dark_market_one_current_bid",
            "listing_id",
            unique=True,
            sqlite_where=text("state = 'current'"),
            postgresql_where=text("state = 'current'"),
        ),
        CheckConstraint(
            "amount BETWEEN 1 AND 99999", name="ck_dark_market_bid_amount"
        ),
        CheckConstraint(
            "state IN ('current', 'refunded', 'settled')",
            name="ck_dark_market_bid_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    listing_id: Mapped[UUID] = mapped_column(
        ForeignKey("dark_market_listings.id"), nullable=False
    )
    bidder_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    refunded_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    settled_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class DarkMarketDisclosureRecord(Base):
    __tablename__ = "dark_market_disclosures"
    __table_args__ = (
        UniqueConstraint(
            "listing_id", name="uq_dark_market_disclosure_listing"
        ),
        CheckConstraint(
            "state IN ('pending', 'revealed', 'anonymous')",
            name="ck_dark_market_disclosure_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    listing_id: Mapped[UUID] = mapped_column(
        ForeignKey("dark_market_listings.id"), nullable=False
    )
    seller_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    buyer_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    seller_choice: Mapped[bool | None] = mapped_column(Boolean)
    buyer_choice: Mapped[bool | None] = mapped_column(Boolean)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class DarkMarketDeferredNoticeRecord(Base):
    __tablename__ = "dark_market_deferred_notices"

    listing_id: Mapped[UUID] = mapped_column(
        ForeignKey("dark_market_listings.id"), primary_key=True
    )
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DarkMarketDailyListingRecord(Base):
    __tablename__ = "dark_market_daily_listings"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "usage_date", name="uq_dark_market_daily_listing_user_date"
        ),
        CheckConstraint("count >= 0", name="ck_dark_market_daily_listing_count"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class DarkMarketNumberCounterRecord(Base):
    __tablename__ = "dark_market_number_counters"
    __table_args__ = (
        CheckConstraint("next_number > 0", name="ck_dark_market_next_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    next_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class HideAndSeekDailyPlayRecord(Base):
    __tablename__ = "hide_and_seek_daily_plays"
    __table_args__ = (UniqueConstraint("user_id", "play_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class HideAndSeekGameRecord(Base):
    __tablename__ = "hide_and_seek_games"
    __table_args__ = (
        Index(
            "ux_hide_and_seek_one_selecting_user",
            "group_chat_id",
            "user_id",
            unique=True,
            sqlite_where=text("state = 'selecting'"),
            postgresql_where=text("state = 'selecting'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    candidates: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    selected_number: Mapped[int | None] = mapped_column(Integer)
    patrol_numbers: Mapped[list[int] | None] = mapped_column(JSON)
    entry_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    win_reward: Mapped[int] = mapped_column(Integer, nullable=False)
    choice_deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MemoryAssessmentSettingsRecord(Base):
    __tablename__ = "memory_assessment_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    single_daily_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    single_recall_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    single_answer_timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=15, nullable=False
    )
    single_decision_timeout_seconds: Mapped[int] = mapped_column(
        Integer, default=15, nullable=False
    )
    duel_recall_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    duel_difficulty_level: Mapped[int] = mapped_column(Integer, nullable=False)
    duel_base_pool: Mapped[int] = mapped_column(Integer, nullable=False)
    duel_wrong_freeze: Mapped[int] = mapped_column(Integer, nullable=False)
    duel_wrong_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    duel_answer_timeout_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    duel_signup_timeout_minutes: Mapped[int] = mapped_column(
        Integer, default=2, nullable=False
    )
    character_set: Mapped[str] = mapped_column(Text, nullable=False)


class MemoryAssessmentLevelRuleRecord(Base):
    __tablename__ = "memory_assessment_level_rules"

    level: Mapped[int] = mapped_column(Integer, primary_key=True)
    answer_length: Mapped[int] = mapped_column(Integer, nullable=False)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)


class MemoryAssessmentDailyPlayRecord(Base):
    __tablename__ = "memory_assessment_daily_plays"
    __table_args__ = (UniqueConstraint("user_id", "play_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MemoryAssessmentGameRecord(Base):
    __tablename__ = "memory_assessment_games"
    __table_args__ = (
        Index(
            "ux_memory_assessment_one_active_game",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    active_key: Mapped[str | None] = mapped_column(String(32))
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    level: Mapped[int | None] = mapped_column(Integer)
    reward: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    base_pool: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    answer_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    signup_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    winner_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MemoryAssessmentParticipantRecord(Base):
    __tablename__ = "memory_assessment_participants"
    __table_args__ = (UniqueConstraint("game_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_assessment_games.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    wrong_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    frozen_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MemoryAssessmentRoundRecord(Base):
    __tablename__ = "memory_assessment_rounds"
    __table_args__ = (UniqueConstraint("game_id", "sequence"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_assessment_games.id"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    display_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    outbound_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("outbound_messages.id"), unique=True
    )


class MemoryGuildMatchRecord(Base):
    __tablename__ = "memory_guild_matches"
    __table_args__ = (
        CheckConstraint(
            "planned_series_count BETWEEN 1 AND 20",
            name="ck_memory_guild_planned_series_count",
        ),
        Index(
            "ux_memory_guild_one_active_per_group",
            "group_chat_id",
            unique=True,
            sqlite_where=text("active_key IS NOT NULL"),
            postgresql_where=text("active_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    host_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    active_key: Mapped[str | None] = mapped_column(String(32))
    planned_series_count: Mapped[int] = mapped_column(Integer, nullable=False)
    current_series_number: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    champion_team_id: Mapped[UUID | None] = mapped_column(Uuid)
    finish_reason: Mapped[str | None] = mapped_column(String(64))
    forced_by_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MemoryGuildTeamRecord(Base):
    __tablename__ = "memory_guild_teams"
    __table_args__ = (
        CheckConstraint("slot IN (1, 2)", name="ck_memory_guild_team_slot"),
        UniqueConstraint("match_id", "slot", name="ux_memory_guild_team_match_slot"),
        UniqueConstraint("match_id", "name", name="ux_memory_guild_team_match_name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_guild_matches.id"), nullable=False
    )
    slot: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(String(64))
    series_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class MemoryGuildMemberRecord(Base):
    __tablename__ = "memory_guild_members"
    __table_args__ = (
        Index(
            "ux_memory_guild_member_match_user",
            "match_id",
            "user_id",
            unique=True,
        ),
        UniqueConstraint(
            "team_id", "roster_order", name="ux_memory_guild_member_team_order"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_guild_matches.id"), nullable=False
    )
    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_guild_teams.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    display_name_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    roster_order: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class MemoryGuildSeriesRecord(Base):
    __tablename__ = "memory_guild_series"
    __table_args__ = (
        UniqueConstraint(
            "match_id", "sequence", name="ux_memory_guild_series_match_sequence"
        ),
        CheckConstraint("sequence >= 1", name="ck_memory_guild_series_sequence"),
        CheckConstraint("win_target >= 1", name="ck_memory_guild_series_win_target"),
        CheckConstraint(
            "maximum_decisive_rounds >= 1",
            name="ck_memory_guild_series_maximum_rounds",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_guild_matches.id"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    win_target: Mapped[int] = mapped_column(Integer, nullable=False)
    maximum_decisive_rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    is_tiebreaker: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    team1_member_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("memory_guild_members.id")
    )
    team2_member_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("memory_guild_members.id")
    )
    team1_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    team2_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    winner_team_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("memory_guild_teams.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MemoryGuildRoundRecord(Base):
    __tablename__ = "memory_guild_rounds"
    __table_args__ = (
        UniqueConstraint(
            "series_id", "sequence", name="ux_memory_guild_round_series_sequence"
        ),
        CheckConstraint("sequence >= 1", name="ck_memory_guild_round_sequence"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_guild_matches.id"), nullable=False
    )
    series_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_guild_series.id"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    display_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    answer_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    outbound_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("outbound_messages.id"), unique=True
    )
    winner_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    result: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MemoryGuildAnswerRecord(Base):
    __tablename__ = "memory_guild_answers"
    __table_args__ = (
        Index(
            "ux_memory_guild_answer_platform_message",
            "platform_message_id",
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    round_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_guild_rounds.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    platform_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class RandomEventSceneRecord(Base):
    __tablename__ = "random_event_scenes"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    signup_text: Mapped[str] = mapped_column(Text, nullable=False)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)
    target_rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class RandomEventSceneSeatRecord(Base):
    __tablename__ = "random_event_scene_seats"
    __table_args__ = (UniqueConstraint("scene_id", "role"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    scene_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_scenes.id"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)


class RandomEventSceneOpeningRecord(Base):
    __tablename__ = "random_event_scene_openings"
    __table_args__ = (UniqueConstraint("scene_id", "position"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    scene_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_scenes.id"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False, default="未命名事件")
    content: Mapped[str] = mapped_column(Text, nullable=False)


class RandomEventSubmissionCounterRecord(Base):
    __tablename__ = "random_event_submission_counters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    next_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class RandomEventSubmissionRecord(Base):
    __tablename__ = "random_event_submissions"
    __table_args__ = (
        Index(
            "ux_random_event_submissions_one_draft",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'draft'"),
            sqlite_where=text("status = 'draft'"),
        ),
        Index(
            "ux_random_event_submissions_one_pending",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
        Index("ix_random_event_submissions_status_number", "status", "number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    current_step: Mapped[str] = mapped_column(
        String(64), nullable=False, default="scene_name"
    )
    content: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    target_rounds: Mapped[int | None] = mapped_column(Integer)
    event_reward: Mapped[int | None] = mapped_column(Integer)
    approval_reward: Mapped[int | None] = mapped_column(Integer)
    reviewer: Mapped[str | None] = mapped_column(String(255))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    scene_id: Mapped[UUID | None] = mapped_column(ForeignKey("random_event_scenes.id"))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, onupdate=beijing_now, nullable=False
    )
    last_activity_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    submitted_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    withdrawn_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    reviewed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    reward_granted_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class RandomEventScheduleRecord(Base):
    __tablename__ = "random_event_schedules"
    __table_args__ = (
        UniqueConstraint("group_chat_id", "event_date", "scheduled_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    scene_name: Mapped[str | None] = mapped_column(String(64))
    event_name: Mapped[str | None] = mapped_column(String(64))
    signup_text: Mapped[str | None] = mapped_column(Text)
    signup_notice_template: Mapped[str | None] = mapped_column(Text)
    formal_opening_text: Mapped[str | None] = mapped_column(Text)
    reward: Mapped[int | None] = mapped_column(Integer)
    target_rounds: Mapped[int | None] = mapped_column(Integer)
    seats: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    pre_notice_sent_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class RandomEventRecord(Base):
    __tablename__ = "random_events"
    __table_args__ = (
        UniqueConstraint("schedule_id"),
        Index(
            "ux_random_events_one_active_group",
            "group_chat_id",
            unique=True,
            sqlite_where=text("state IN ('signup', 'in_progress', 'tipping')"),
            postgresql_where=text("state IN ('signup', 'in_progress', 'tipping')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    schedule_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_schedules.id"), nullable=False
    )
    signup_notice_outbound_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("outbound_messages.id"), index=True
    )
    group_key: Mapped[str] = mapped_column(String(255), default="default", nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    scene_name: Mapped[str] = mapped_column(String(64), nullable=False)
    event_name: Mapped[str | None] = mapped_column(String(64))
    signup_text: Mapped[str] = mapped_column(Text, nullable=False)
    formal_opening_text: Mapped[str] = mapped_column(Text, nullable=False)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)
    target_rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    signup_deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    next_reminder_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    started_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    tipping_started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    tipping_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    ended_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class RandomEventSeatRecord(Base):
    __tablename__ = "random_event_seats"
    __table_args__ = (UniqueConstraint("event_id", "role"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("random_events.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)


class RandomEventParticipantRecord(Base):
    __tablename__ = "random_event_participants"
    __table_args__ = (UniqueConstraint("event_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("random_events.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    rounds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    rewarded_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class RandomEventDetailRecord(Base):
    __tablename__ = "random_event_details"
    __table_args__ = (UniqueConstraint("event_id", "position"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("random_events.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class RandomEventTipRecord(Base):
    __tablename__ = "random_event_tips"
    __table_args__ = (
        Index("ix_random_event_tips_event_id", "event_id"),
        UniqueConstraint("inbound_message_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_events.id"), nullable=False
    )
    sender_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    recipient_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class RandomEventPollRecord(Base):
    """全公司唯一一份投票：为某个"待开始"场次决定演哪个场景。"""

    __tablename__ = "random_event_polls"
    __table_args__ = (
        UniqueConstraint("target_schedule_id"),
        Index("ix_random_event_polls_status_close", "status", "closes_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    target_schedule_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_schedules.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    opened_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    closes_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    # 赢家候选：不设外键，避免 polls ↔ candidates 循环依赖
    winner_candidate_id: Mapped[UUID | None] = mapped_column(Uuid)
    announced_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    last_tally_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    fallback_reason: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class RandomEventPollCandidateRecord(Base):
    """每期 4 位：1–3 是随机候选，第 4 位是事件广告卡位（未被买下时 vacant）。"""

    __tablename__ = "random_event_poll_candidates"
    __table_args__ = (
        UniqueConstraint("poll_id", "position"),
        UniqueConstraint("poll_id", "scene_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    poll_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_polls.id"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    scene_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("random_event_scenes.id")
    )
    template_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("random_event_scene_openings.id")
    )
    scene_name: Mapped[str | None] = mapped_column(String(64))
    event_name: Mapped[str | None] = mapped_column(String(64))
    seat_summary: Mapped[str | None] = mapped_column(String(255))
    author_name: Mapped[str | None] = mapped_column(String(64))
    reward: Mapped[int | None] = mapped_column(Integer)
    target_rounds: Mapped[int | None] = mapped_column(Integer)
    vacant: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class RandomEventPollVoteRecord(Base):
    """每人一票，可改票：unique(poll_id, user_id)。"""

    __tablename__ = "random_event_poll_votes"
    __table_args__ = (UniqueConstraint("poll_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    poll_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_polls.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_poll_candidates.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class RandomEventAdSlotRecord(Base):
    """事件广告卡的使用记录：某位作者把某个作品送进了某期投票的广告位。"""

    __tablename__ = "random_event_ad_slots"
    __table_args__ = (
        UniqueConstraint("poll_id", "user_id"),
        Index("ix_random_event_ad_slots_poll", "poll_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    scene_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_scenes.id"), nullable=False
    )
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), nullable=False)
    schedule_id: Mapped[UUID] = mapped_column(
        ForeignKey("random_event_schedules.id"), nullable=False
    )
    poll_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("random_event_polls.id")
    )
    candidate_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("random_event_poll_candidates.id")
    )
    status: Mapped[str] = mapped_column(
        String(16), default="consumed", server_default="consumed", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class RandomEventAdSlotDraftRecord(Base):
    """广告卡向导草稿：一人一份，15 分钟没动作就作废（卡还在库存里）。"""

    __tablename__ = "random_event_ad_slot_drafts"
    __table_args__ = (UniqueConstraint("user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    schedule_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("random_event_schedules.id")
    )
    poll_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("random_event_polls.id")
    )
    current_step: Mapped[str] = mapped_column(
        String(32), default="pick_event", nullable=False
    )
    scene_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("random_event_scenes.id")
    )
    work_page: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class PerformanceSettingsRecord(Base):
    __tablename__ = "performance_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    maximum_duration_minutes: Mapped[int] = mapped_column(
        Integer, default=360, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class PerformanceReservationRecord(Base):
    __tablename__ = "performance_reservations"
    __table_args__ = (
        Index(
            "ux_performance_reservations_live_date",
            "event_date",
            unique=True,
            sqlite_where=text(
                "state IN ('pending_review', 'approved', 'previewed', 'waiting', "
                "'performing', 'tipping')"
            ),
            postgresql_where=text(
                "state IN ('pending_review', 'approved', 'previewed', 'waiting', "
                "'performing', 'tipping')"
            ),
        ),
        Index(
            "ux_performance_reservations_live_owner",
            "owner_user_id",
            unique=True,
            sqlite_where=text(
                "state IN ('pending_review', 'approved', 'previewed', 'waiting', "
                "'performing', 'tipping')"
            ),
            postgresql_where=text(
                "state IN ('pending_review', 'approved', 'previewed', 'waiting', "
                "'performing', 'tipping')"
            ),
        ),
        Index(
            "ux_performance_reservations_stage_group",
            "group_chat_id",
            unique=True,
            sqlite_where=text("state IN ('performing', 'tipping')"),
            postgresql_where=text("state IN ('performing', 'tipping')"),
        ),
        Index("ix_performance_reservations_state_scheduled", "state", "scheduled_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(50), nullable=False)
    introduction: Mapped[str] = mapped_column(String(500), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    cover_url: Mapped[str | None] = mapped_column(Text)
    cover_alt: Mapped[str | None] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    pre_notice_sent_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    tipping_started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    tipping_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    ended_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    maximum_duration_minutes_snapshot: Mapped[int | None] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(255))
    reviewed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))
    cancelled_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class PerformanceParticipantRecord(Base):
    __tablename__ = "performance_participants"
    __table_args__ = (
        UniqueConstraint("reservation_id", "user_id"),
        UniqueConstraint("reservation_id", "display_order"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    reservation_id: Mapped[UUID] = mapped_column(
        ForeignKey("performance_reservations.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)


class PerformanceDraftRecord(Base):
    __tablename__ = "performance_drafts"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), unique=True, nullable=False
    )
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    current_step: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False
    )
    last_activity_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class PerformanceExtensionRequestRecord(Base):
    __tablename__ = "performance_extension_requests"
    __table_args__ = (
        Index(
            "ux_performance_extension_requests_pending",
            "reservation_id",
            unique=True,
            sqlite_where=text("state = 'pending'"),
            postgresql_where=text("state = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    reservation_id: Mapped[UUID] = mapped_column(
        ForeignKey("performance_reservations.id"), nullable=False
    )
    requester_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    original_scheduled_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, nullable=False
    )
    proposed_scheduled_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, nullable=False
    )
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    reviewer: Mapped[str | None] = mapped_column(String(255))
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    requested_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class PerformanceMessageRecord(Base):
    __tablename__ = "performance_messages"
    __table_args__ = (
        Index(
            "ix_performance_messages_reservation_created",
            "reservation_id",
            "created_at",
            "id",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    reservation_id: Mapped[UUID] = mapped_column(
        ForeignKey("performance_reservations.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), unique=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class PerformanceTipRecord(Base):
    __tablename__ = "performance_tips"
    __table_args__ = (Index("ix_performance_tips_reservation", "reservation_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    reservation_id: Mapped[UUID] = mapped_column(
        ForeignKey("performance_reservations.id"), nullable=False
    )
    sender_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    recipient_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), unique=True, nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class HonorStateRecord(Base):
    __tablename__ = "honor_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_week: Mapped[date] = mapped_column(Date, nullable=False)


class HonorConfigRecord(Base):
    __tablename__ = "honor_configs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    version: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    effective_week: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class HonorPeriodRecord(Base):
    __tablename__ = "honor_periods"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    week_start: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    config_version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    settled_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    announced_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    scheduled_announced_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class HonorSeasonRecord(Base):
    __tablename__ = "honor_seasons"

    code: Mapped[str] = mapped_column(String(8), primary_key=True)
    issued_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    issued_by: Mapped[str] = mapped_column(String(128), nullable=False)
    preview_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    issued_count: Mapped[int] = mapped_column(Integer, nullable=False)


class CompanySeasonTitleRecord(Base):
    __tablename__ = "company_season_titles"
    __table_args__ = (
        UniqueConstraint(
            "season_code", "user_id", name="uq_company_season_title_user"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    # The database migration owns the foreign key to company_seasons.  That
    # existing audit table intentionally is not part of Base.metadata.
    season_code: Mapped[str] = mapped_column(String(16), nullable=False)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    title_name: Mapped[str] = mapped_column(String(64), nullable=False)
    defined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class HonorAwardRecord(Base):
    __tablename__ = "honor_awards"
    __table_args__ = (
        UniqueConstraint("period_id", "title_key", "user_id", name="uq_honor_awards_period_title_user"),
        UniqueConstraint("season_code", "user_id", name="uq_honor_awards_season_user"),
        CheckConstraint(
            "(source = 'weekly' AND period_id IS NOT NULL AND expires_at IS NOT NULL "
            "AND season_code IS NULL AND revoked_at IS NULL) OR "
            "(source IN ('season', 'manual') AND period_id IS NULL AND expires_at IS NULL "
            "AND user_id IS NOT NULL AND ((source = 'season' AND season_code IS NOT NULL) "
            "OR (source = 'manual' AND season_code IS NULL))) OR "
            "(source = 'newcomer' AND period_id IS NULL AND season_code IS NULL "
            "AND user_id IS NOT NULL AND expires_at IS NOT NULL AND expires_at > valid_from)",
            name="ck_honor_award_source",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    period_id: Mapped[UUID | None] = mapped_column(ForeignKey("honor_periods.id"))
    title_key: Mapped[str] = mapped_column(String(64), nullable=False)
    title_name: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    winner_name: Mapped[str | None] = mapped_column(String(64))
    score: Mapped[int | None] = mapped_column(Integer)
    valid_from: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    public_score: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source: Mapped[str] = mapped_column(String(12), default="weekly", server_default="weekly", nullable=False)
    season_code: Mapped[str | None] = mapped_column(ForeignKey("honor_seasons.code", name="fk_honor_awards_season"))
    source_details: Mapped[dict | None] = mapped_column(JSON)
    revoked_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class HonorWearRecord(Base):
    __tablename__ = "honor_wear"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    award_id: Mapped[UUID] = mapped_column(ForeignKey("honor_awards.id"), nullable=False)


class UserRecord(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    platform_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    platform_nickname: Mapped[str | None] = mapped_column(String(64))
    referral_nickname: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    gender: Mapped[str] = mapped_column(
        String(16), default="unknown", server_default="unknown", nullable=False
    )
    last_department_changed_at: Mapped[datetime | None] = mapped_column(
        BeijingDateTime
    )
    platform_nickname_synced_at: Mapped[datetime | None] = mapped_column(
        BeijingDateTime
    )
    platform_nickname_attempted_at: Mapped[datetime | None] = mapped_column(
        BeijingDateTime
    )
    employee_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    balance: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    profile_text: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    profile_image_url: Mapped[str | None] = mapped_column(Text)
    profile_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    rank_id: Mapped[UUID | None] = mapped_column(ForeignKey("ranks.id"))
    department_id: Mapped[UUID | None] = mapped_column(ForeignKey("departments.id"))
    joined_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ClubPlayerRecord(Base):
    __tablename__ = "club_players"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    platform_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, nullable=False, index=True
    )


class ClubPublicMessageRecord(Base):
    __tablename__ = "club_public_messages"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    player_id: Mapped[UUID] = mapped_column(
        ForeignKey("club_players.id"), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, nullable=False, index=True
    )


class ClubFriendshipRecord(Base):
    __tablename__ = "club_friendships"
    __table_args__ = (
        UniqueConstraint("requester_id", "recipient_id"),
        CheckConstraint("requester_id <> recipient_id", name="ck_club_friend_distinct"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    requester_id: Mapped[UUID] = mapped_column(
        ForeignKey("club_players.id"), nullable=False, index=True
    )
    recipient_id: Mapped[UUID] = mapped_column(
        ForeignKey("club_players.id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ClubDirectMessageRecord(Base):
    __tablename__ = "club_direct_messages"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    sender_id: Mapped[UUID] = mapped_column(
        ForeignKey("club_players.id"), nullable=False, index=True
    )
    recipient_id: Mapped[UUID] = mapped_column(
        ForeignKey("club_players.id"), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, nullable=False, index=True
    )


class ClubTaskClaimRecord(Base):
    __tablename__ = "club_task_claims"
    __table_args__ = (
        CheckConstraint(
            "(task_key = 'employment' AND claim_date IS NULL) OR "
            "(task_key <> 'employment' AND claim_date IS NOT NULL)",
            name="ck_club_task_claim_cycle",
        ),
        Index(
            "ux_club_task_claim_once",
            "user_id", "task_key",
            unique=True,
            sqlite_where=text("task_key = 'employment'"),
            postgresql_where=text("task_key = 'employment'"),
        ),
        Index(
            "ux_club_task_claim_daily",
            "user_id", "task_key", "claim_date",
            unique=True,
            sqlite_where=text("task_key <> 'employment'"),
            postgresql_where=text("task_key <> 'employment'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    task_key: Mapped[str] = mapped_column(String(32), nullable=False)
    claim_date: Mapped[date | None] = mapped_column(Date)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)
    claimed_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ClubCardRoomRecord(Base):
    """Shared room envelope for the Club card-table modules."""

    __tablename__ = "club_card_rooms"
    __table_args__ = (
        UniqueConstraint("creator_id", "create_request_id", name="uq_club_card_room_create"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    create_request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    seats: Mapped[list] = mapped_column(JSON, nullable=False)
    ready: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    room_type: Mapped[str] = mapped_column(String(16), nullable=False)
    stake: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    state: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    escrowed: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    hand_settled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    phase: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    hand_number: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False, index=True)


class ClubCardRequestRecord(Base):
    __tablename__ = "club_card_requests"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("club_card_rooms.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)


class ClubCardMessageRecord(Base):
    __tablename__ = "club_card_messages"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("club_card_rooms.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ClubCardHandRecord(Base):
    __tablename__ = "club_card_hands"
    __table_args__ = (
        UniqueConstraint("room_id", "hand_number"),
        CheckConstraint(
            "rake_percent >= 0 AND rake_percent <= 100",
            name="ck_club_card_hands_rake_percent",
        ),
        CheckConstraint("rake_amount >= 0", name="ck_club_card_hands_rake_amount"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("club_card_rooms.id"), nullable=False)
    game: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    hand_number: Mapped[int] = mapped_column(Integer, nullable=False)
    players: Mapped[list] = mapped_column(JSON, nullable=False)
    outcomes: Mapped[dict] = mapped_column(JSON, nullable=False)
    payouts: Mapped[dict] = mapped_column(JSON, nullable=False)
    rake_percent: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    rake_amount: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DoudizhuRoomRecord(Base):
    __tablename__ = "doudizhu_rooms"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID | None] = mapped_column(ForeignKey("group_chats.id"))
    inbound_id: Mapped[UUID | None] = mapped_column(ForeignKey("inbound_messages.id"), unique=True)
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    short_id: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(4), nullable=False)
    seats: Mapped[list] = mapped_column(JSON, nullable=False)
    ready: Mapped[list] = mapped_column(JSON, nullable=False)
    room_type: Mapped[str] = mapped_column(
        String(16), default="casual", server_default="casual", nullable=False
    )
    stake: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    escrowed: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    settled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    settlement: Mapped[dict | None] = mapped_column(JSON)
    presence: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    phase: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    round_id: Mapped[UUID | None] = mapped_column(Uuid)
    round_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    redeals: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)


class DoudizhuRoundRecord(Base):
    __tablename__ = "doudizhu_rounds"
    __table_args__ = (UniqueConstraint("room_id", "number"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("doudizhu_rooms.id"), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[dict] = mapped_column(JSON, nullable=False)
    notice_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DoudizhuRequestRecord(Base):
    __tablename__ = "doudizhu_requests"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("doudizhu_rooms.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)


class DoudizhuMessageRecord(Base):
    __tablename__ = "doudizhu_messages"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("doudizhu_rooms.id"), nullable=False)
    round_id: Mapped[UUID | None] = mapped_column(Uuid)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DrawguessRoomRecord(Base):
    __tablename__ = "drawguess_rooms"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID | None] = mapped_column(ForeignKey("group_chats.id"))
    inbound_id: Mapped[UUID | None] = mapped_column(ForeignKey("inbound_messages.id"), unique=True)
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    short_id: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    active_code: Mapped[str | None] = mapped_column(String(4), unique=True)
    room_type: Mapped[str] = mapped_column(
        String(16), default="casual", server_default="casual", nullable=False
    )
    stake: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    escrowed: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    settled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    settlement: Mapped[dict | None] = mapped_column(JSON)
    state: Mapped[dict] = mapped_column(JSON, nullable=False)
    cursor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    phase: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)


class DrawguessEventRecord(Base):
    __tablename__ = "drawguess_events"
    __table_args__ = (UniqueConstraint("room_id", "seq"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("drawguess_rooms.id"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    turn_id: Mapped[int] = mapped_column(Integer, nullable=False)
    operation: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DrawguessRequestRecord(Base):
    __tablename__ = "drawguess_requests"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("drawguess_rooms.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    turn_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DrawguessMessageRecord(Base):
    __tablename__ = "drawguess_messages"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("drawguess_rooms.id"), nullable=False)
    turn_id: Mapped[int | None] = mapped_column(Integer)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    content: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class MahjongRoomRecord(Base):
    __tablename__ = "mahjong_rooms"
    __table_args__ = (
        UniqueConstraint("creator_id", "create_request_id", name="uq_mahjong_room_create_request"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID | None] = mapped_column(ForeignKey("group_chats.id"))
    inbound_id: Mapped[UUID | None] = mapped_column(ForeignKey("inbound_messages.id"), unique=True)
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    create_request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    short_id: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(4), nullable=False, index=True)
    room_type: Mapped[str] = mapped_column(String(16), nullable=False)
    stake: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    match_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    seats: Mapped[list] = mapped_column(JSON, nullable=False)
    ready: Mapped[list] = mapped_column(JSON, nullable=False)
    escrowed: Mapped[list] = mapped_column(JSON, nullable=False)
    presence: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    state: Mapped[dict | None] = mapped_column(JSON)
    phase: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    settled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    settlement: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)


class MahjongRequestRecord(Base):
    __tablename__ = "mahjong_requests"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("mahjong_rooms.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class MahjongMessageRecord(Base):
    __tablename__ = "mahjong_messages"
    __table_args__ = (UniqueConstraint("room_id", "user_id", "request_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("mahjong_rooms.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ChessGameRecord(Base):
    __tablename__ = "chess_games"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID | None] = mapped_column(ForeignKey("group_chats.id"))
    inbound_message_id: Mapped[UUID | None] = mapped_column(ForeignKey("inbound_messages.id"))
    creator_user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    opponent_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("club_players.id"))
    red_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("club_players.id"))
    black_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("club_players.id"))
    code: Mapped[str] = mapped_column(String(4), nullable=False)
    room_type: Mapped[str] = mapped_column(
        String(16), default="casual", server_default="casual", nullable=False
    )
    stake: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    escrowed: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    settled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    settlement: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    claim_deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    position: Mapped[dict | None] = mapped_column(JSON)
    red_remaining_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=900000)
    black_remaining_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=900000)
    turn_started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    result: Mapped[str | None] = mapped_column(String(64))
    pending_offer: Mapped[str | None] = mapped_column(String(16))
    offer_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("club_players.id"))
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    events: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)


class ChessMoveRecord(Base):
    __tablename__ = "chess_moves"
    __table_args__ = (UniqueConstraint("game_id", "ply"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("chess_games.id"), nullable=False)
    ply: Mapped[int] = mapped_column(Integer, nullable=False)
    from_x: Mapped[int] = mapped_column(Integer, nullable=False)
    from_y: Mapped[int] = mapped_column(Integer, nullable=False)
    to_x: Mapped[int] = mapped_column(Integer, nullable=False)
    to_y: Mapped[int] = mapped_column(Integer, nullable=False)
    position_before: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ChessMessageRecord(Base):
    __tablename__ = "chess_messages"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(ForeignKey("chess_games.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("club_players.id"), nullable=False)
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BlackHistoryEntryRecord(Base):
    __tablename__ = "black_history_entries"
    __table_args__ = (
        UniqueConstraint("group_chat_id", "source_platform_message_id"),
        Index("ix_black_history_entries_subject_id", "subject_user_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    recorder_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    source_platform_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(16), nullable=False)
    text_content: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    image_alt: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BlackHistoryDeleteDraftRecord(Base):
    __tablename__ = "black_history_delete_drafts"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    page: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ProfileImageUploadRecord(Base):
    __tablename__ = "profile_image_uploads"
    __table_args__ = (
        Index(
            "ix_profile_image_uploads_claim",
            "status",
            "lease_expires_at",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    temp_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result_url: Mapped[str | None] = mapped_column(Text)
    failure_summary: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class EmployeeNumberCounterRecord(Base):
    __tablename__ = "employee_number_counters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    next_number: Mapped[int] = mapped_column(Integer, nullable=False)


class RankRecord(Base):
    __tablename__ = "ranks"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    sort_order: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    level_label: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    promotion_price: Mapped[int] = mapped_column(Integer, nullable=False)
    checkin_reward: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    vote_weight: Mapped[int] = mapped_column(Integer, nullable=False)
    multiplayer_game_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    has_group_management: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_board: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AIAssistantSettingsRecord(Base):
    __tablename__ = "ai_assistant_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    trigger_prefixes: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=lambda: ["@总监事"]
    )
    persona: Mapped[str] = mapped_column(Text, nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    over_limit_reply: Mapped[str] = mapped_column(Text, nullable=False)
    failure_reply: Mapped[str] = mapped_column(Text, nullable=False)
    max_response_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class AIRankQuotaRecord(Base):
    __tablename__ = "ai_rank_quotas"

    rank_id: Mapped[UUID] = mapped_column(
        ForeignKey("ranks.id"), primary_key=True
    )
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False)


class DailyAIUsageRecord(Base):
    __tablename__ = "daily_ai_usage"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), primary_key=True
    )
    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)
    used_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AIRequestRecord(Base):
    __tablename__ = "ai_requests"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), unique=True, nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    result_text: Mapped[str | None] = mapped_column(Text)
    failure_summary: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class AIMemorySettingsRecord(Base):
    __tablename__ = "ai_memory_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    gameplay_guide: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    history_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    max_memory_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=1200)
    batch_message_threshold: Mapped[int] = mapped_column(
        Integer, nullable=False, default=20
    )
    max_entries_per_category: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3
    )
    candidate_expiry_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30
    )


class AIPlayerMemoryRecord(Base):
    __tablename__ = "ai_player_memories"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), primary_key=True
    )
    memory_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    last_scanned_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("inbound_messages.id")
    )
    pending_message_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AIMemoryJobRecord(Base):
    __tablename__ = "ai_memory_jobs"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), primary_key=True
    )
    target_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), nullable=False
    )
    target_message_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failure_summary: Mapped[str | None] = mapped_column(String(128))
    available_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AIPlayerImpressionRecord(Base):
    __tablename__ = "ai_player_impressions"
    __table_args__ = (Index("ix_ai_player_impressions_user_category", "user_id", "category"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(String(240), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    contradiction_batches: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    last_supported_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AIKnowledgeCardRecord(Base):
    __tablename__ = "ai_knowledge_cards"
    __table_args__ = (Index("ix_ai_knowledge_cards_topic_enabled_priority", "topic", "enabled", "priority"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    topic: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    keywords: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AIImpressionCandidateRecord(Base):
    __tablename__ = "ai_impression_candidates"
    __table_args__ = (
        UniqueConstraint("user_id", "category", "content", "conflict_entry_id"),
        Index("ix_ai_impression_candidates_user_category", "user_id", "category"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(String(240), nullable=False)
    support_batches: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    conflict_entry_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("ai_player_impressions.id")
    )
    last_supported_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AIActivityFactRecord(Base):
    __tablename__ = "ai_activity_facts"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), primary_key=True
    )
    activity_type: Mapped[str] = mapped_column(String(48), primary_key=True)
    participation_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    win_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    loss_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_result: Mapped[str] = mapped_column(String(32), nullable=False)
    last_result_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class AIActivityEventRecord(Base):
    __tablename__ = "ai_activity_events"

    event_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DepartmentRecord(Base):
    __tablename__ = "departments"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allowance_kind: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class DepartmentAllowanceSettingsRecord(Base):
    __tablename__ = "department_allowance_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    checkin_amount: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    event_amount: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    game_host_amount: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    game_play_amount: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    game_play_step: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    submission_amount: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    chat_drop_percent: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    chat_drop_amount: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    chat_drop_cooldown_seconds: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    referral_amount: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    daily_cap: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )


class EstrusStateRecord(Base):
    __tablename__ = "estrus_states"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    heat: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chopped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_climaxes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    today_climaxes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_active_date: Mapped[date | None] = mapped_column(Date)
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    __table_args__ = (
        # 凿状态跨群共享；group_chat_id 只保留历史来源，不参与隔离。
        UniqueConstraint("user_id", name="ux_estrus_state_user"),
    )


class EstrusChopRecord(Base):
    __tablename__ = "estrus_chops"
    __table_args__ = (
        Index(
            "ix_estrus_chops_group_target_created",
            "group_chat_id",
            "target_user_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    chopper_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    target_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    heat_gain: Mapped[int] = mapped_column(Integer, nullable=False)
    coins: Mapped[int] = mapped_column(Integer, nullable=False)
    coins_deducted: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    potion_used: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    intimacy_gain: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    climax_triggered: Mapped[bool] = mapped_column(Boolean, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class EstrusSettingsRecord(Base):
    __tablename__ = "estrus_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    climax_threshold: Mapped[int] = mapped_column(
        Integer, default=100, server_default="100", nullable=False
    )
    heat_p0: Mapped[int] = mapped_column(
        Integer, default=50, server_default="50", nullable=False
    )
    heat_p1: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False
    )
    heat_p2: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )
    coin_p0: Mapped[int] = mapped_column(
        Integer, default=50, server_default="50", nullable=False
    )
    coin_p1: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False
    )
    coin_p2: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )
    chopper_coin_p0: Mapped[int] = mapped_column(
        Integer, default=50, server_default="50", nullable=False
    )
    chopper_coin_p1: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False
    )
    chopper_coin_p2: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )
    coins_linked: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    chop_cooldown_seconds: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    combo_chop_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    g_spot_percent: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    g_spot_heat_bonus: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )
    heat_value_0: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    heat_value_1: Mapped[int] = mapped_column(Integer, default=5, server_default="5", nullable=False)
    heat_value_2: Mapped[int] = mapped_column(Integer, default=10, server_default="10", nullable=False)
    chopper_rank_quotas: Mapped[dict | None] = mapped_column(JSON)
    target_daily_limit: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    chopper_fixed_coins: Mapped[int | None] = mapped_column(Integer)
    target_fixed_coins: Mapped[int | None] = mapped_column(Integer)


class DepartmentAllowanceRecord(Base):
    __tablename__ = "department_allowances"
    __table_args__ = (
        Index("ix_department_allowances_user_date", "user_id", "allow_date"),
        CheckConstraint(
            "kind IN ('dept_checkin', 'dept_event', 'dept_dark_market', 'dept_game_host', "
            "'dept_game_play', 'dept_submission', 'dept_chat', 'dept_referral', "
            "'dept_fine')",
            name="ck_department_allowance_kind",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    allow_date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class GameParticipationRecord(Base):
    __tablename__ = "game_participations"
    __table_args__ = (
        UniqueConstraint("game_type", "game_id", "user_id"),
        Index("ix_game_participations_group_completed", "group_chat_id", "completed_at"),
        Index("ix_game_participations_user_completed", "user_id", "completed_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_type: Mapped[str] = mapped_column(String(32), nullable=False)
    game_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DepartmentGamePlayRecord(Base):
    __tablename__ = "department_game_plays"
    __table_args__ = (UniqueConstraint("user_id", "play_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ReferralRecord(Base):
    """拉新归因：平台入群系统消息解析出的「新人 ← 邀请人」绑定。

    同一平台消息只处理一次（platform_message_id 唯一）；同一新人只归因一次
    （newcomer_platform_id 唯一，NULL 不占约束——解析失败的行允许后续补）。
    """

    __tablename__ = "referral_records"
    __table_args__ = (
        UniqueConstraint("platform_message_id", name="uq_referral_message"),
        UniqueConstraint("newcomer_platform_id", name="uq_referral_newcomer"),
        Index("ix_referral_records_inviter", "inviter_user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    chatroom_id: Mapped[str] = mapped_column(String(64), nullable=False)
    platform_message_id: Mapped[str] = mapped_column(String(64), nullable=False)
    newcomer_platform_id: Mapped[str | None] = mapped_column(String(64))
    newcomer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    inviter_platform_id: Mapped[str | None] = mapped_column(String(64))
    inviter_name: Mapped[str | None] = mapped_column(String(128))
    inviter_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class PromotionRequestRecord(Base):
    __tablename__ = "promotion_requests"
    __table_args__ = (
        Index(
            "ux_promotion_requests_pending_employee",
            "applicant_id",
            unique=True,
            sqlite_where=text("state = 'pending'"),
            postgresql_where=text("state = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, unique=True, default=uuid4, nullable=False)
    number: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    applicant_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    source_rank_id: Mapped[UUID] = mapped_column(ForeignKey("ranks.id"), nullable=False)
    target_rank_id: Mapped[UUID] = mapped_column(ForeignKey("ranks.id"), nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class PromotionApprovalRecord(Base):
    __tablename__ = "promotion_approvals"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("promotion_requests.id"), unique=True, nullable=False
    )
    approver_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DepartmentRequestRecord(Base):
    __tablename__ = "department_requests"
    __table_args__ = (
        Index(
            "ux_department_requests_pending_employee",
            "applicant_id",
            unique=True,
            sqlite_where=text("state = 'pending'"),
            postgresql_where=text("state = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, unique=True, default=uuid4, nullable=False)
    number: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    applicant_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    source_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id"), nullable=False
    )
    target_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id"), nullable=False
    )
    state: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class DepartmentApprovalRecord(Base):
    __tablename__ = "department_approvals"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("department_requests.id"), unique=True, nullable=False
    )
    approver_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DailyCheckinRecord(Base):
    __tablename__ = "daily_checkins"
    __table_args__ = (UniqueConstraint("user_id", "checkin_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    checkin_date: Mapped[date] = mapped_column(Date, nullable=False)
    checked_in_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class WeeklyAttendanceSettlementRecord(Base):
    __tablename__ = "weekly_attendance_settlements"
    __table_args__ = (UniqueConstraint("user_id", "week_start"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)
    settled_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class DailyActivityRecord(Base):
    __tablename__ = "daily_activities"
    __table_args__ = (UniqueConstraint("user_id", "activity_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    activity_date: Mapped[date] = mapped_column(Date, nullable=False)
    character_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ActivityRewardSettlementRecord(Base):
    __tablename__ = "activity_reward_settlements"
    __table_args__ = (UniqueConstraint("user_id", "activity_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    activity_date: Mapped[date] = mapped_column(Date, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    reward: Mapped[int] = mapped_column(Integer, nullable=False)
    settled_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class WorkstationRulesRecord(Base):
    __tablename__ = 'workstation_rules'
    __table_args__ = (CheckConstraint('id = 1', name='ck_workstation_rules_singleton'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    data: Mapped[dict] = mapped_column(JSON, nullable=False)


class WorkstationAdminOperationRecord(Base):
    __tablename__ = 'workstation_admin_operations'
    __table_args__ = (UniqueConstraint('actor', 'request_id', name='uq_workstation_admin_request'),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey('users.id'))
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    before: Mapped[dict] = mapped_column(JSON, nullable=False)
    after: Mapped[dict] = mapped_column(JSON, nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class WorkstationIncomeSettingsRecord(Base):
    __tablename__ = "workstation_income_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_workstation_income_settings_singleton"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    first_settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    last_settled_on: Mapped[date | None] = mapped_column(Date)


class WorkstationIncomeRecord(Base):
    __tablename__ = "workstation_income_settlements"
    __table_args__ = (CheckConstraint("amount >= 0", name="ck_workstation_income_amount"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    settlement_date: Mapped[date] = mapped_column(Date, primary_key=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    components: Mapped[list] = mapped_column(JSON, nullable=False)
    settled_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BalanceTransactionRecord(Base):
    __tablename__ = "balance_transactions"
    __table_args__ = (
        Index("ix_balance_transactions_user_occurred", "user_id", "occurred_at"),
        Index(
            "ix_balance_transactions_dark_market_listing_occurred",
            "dark_market_listing_id",
            "occurred_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    memo: Mapped[str | None] = mapped_column(String(200))
    occurred_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    dark_market_listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("dark_market_listings.id")
    )


class IntegrationIdempotencyRecord(Base):
    """集成接口幂等记录：同一 key 重放返回首次响应（TTL 由写入方清理）。"""

    __tablename__ = "integration_idempotencies"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class IntegrationGameRoundRecord(Base):
    __tablename__ = "integration_game_rounds"

    game_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    round_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    allowance_amount: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    completed_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class QQBridgeConfigRecord(Base):
    __tablename__ = "qq_bridge_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    relay_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    qq_group: Mapped[str] = mapped_column(String(128), nullable=False)
    relay_scope: Mapped[UUID] = mapped_column(Uuid, default=uuid4, nullable=False)
    batch_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, nullable=False)
    minute_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    minute_reserve: Mapped[int] = mapped_column(Integer, nullable=False)
    daily_reserve: Mapped[int] = mapped_column(Integer, nullable=False)


class QQBindingRecord(Base):
    __tablename__ = "qq_bindings"

    app_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    openid: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)


class QQBindingRequestRecord(Base):
    __tablename__ = "qq_binding_requests"
    __table_args__ = (Index("ix_qq_binding_requests_openid_created", "app_id", "openid", "created_at"),)

    app_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    openid: Mapped[str] = mapped_column(String(128), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class QQRelayBatchRecord(Base):
    __tablename__ = "qq_relay_batches"
    __table_args__ = (Index("ix_qq_relay_batches_group_created", "qq_group", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    qq_group: Mapped[str] = mapped_column(String(128), nullable=False)
    destination: Mapped[str] = mapped_column(String(2), default="qq", server_default="qq", nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)


class QQRelayLineRecord(Base):
    __tablename__ = "qq_relay_lines"
    __table_args__ = (Index("ix_qq_relay_lines_scope_batch", "relay_scope", "batch_id", "created_at"),)

    ordering: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(Uuid, unique=True, nullable=False)
    relay_scope: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    destination: Mapped[str] = mapped_column(String(2), default="qq", server_default="qq", nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    batch_id: Mapped[UUID | None] = mapped_column(ForeignKey("qq_relay_batches.id"))


class EquipmentItemRecord(Base):
    __tablename__ = "equipment_items"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_equipment_price"),
        CheckConstraint("daily_income >= 0", name="ck_equipment_income"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    public_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    asset_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    daily_income: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EquipmentOwnershipRecord(Base):
    __tablename__ = "equipment_ownerships"
    __table_args__ = (UniqueConstraint("user_id", "item_id", name="uq_equipment_owner"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("equipment_items.id"), nullable=False)
    equipped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class EquipmentPurchaseRecord(Base):
    __tablename__ = "equipment_purchases"
    __table_args__ = (CheckConstraint("price >= 0", name="ck_equipment_purchase_price"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    inbound_message_id: Mapped[UUID] = mapped_column(ForeignKey("inbound_messages.id"), unique=True, nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("equipment_items.id"), nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class WorkstationComponentRecord(Base):
    __tablename__ = "workstation_components"
    __table_args__ = (
        CheckConstraint("category_number BETWEEN 1 AND 9", name="ck_workstation_category"),
        CheckConstraint("highest_level BETWEEN 1 AND 10", name="ck_workstation_level"),
        CheckConstraint("active_level BETWEEN 1 AND highest_level", name="ck_workstation_active"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    category_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    highest_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    active_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    equipped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class WorkstationUpgradeRecord(Base):
    __tablename__ = "workstation_upgrades"
    __table_args__ = (
        CheckConstraint("category_number BETWEEN 1 AND 9", name="ck_workstation_upgrade_category"),
        CheckConstraint("from_level BETWEEN 1 AND 9 AND to_level = from_level + 1", name="ck_workstation_upgrade_step"),
        CheckConstraint("price >= 0 AND credit_used >= 0 AND cash_paid >= 0 AND price = credit_used + cash_paid", name="ck_workstation_upgrade_payment"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    inbound_message_id: Mapped[UUID] = mapped_column(ForeignKey("inbound_messages.id"), unique=True, nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    category_number: Mapped[int] = mapped_column(Integer, nullable=False)
    from_level: Mapped[int] = mapped_column(Integer, nullable=False)
    to_level: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    credit_used: Mapped[int] = mapped_column(Integer, nullable=False)
    cash_paid: Mapped[int] = mapped_column(Integer, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class WorkstationAccessoryRecord(Base):
    __tablename__ = "workstation_accessories"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    accessory_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class WorkstationAccessoryPurchaseRecord(Base):
    __tablename__ = "workstation_accessory_purchases"
    __table_args__ = (CheckConstraint("price >= 0", name="ck_workstation_accessory_price"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    inbound_message_id: Mapped[UUID] = mapped_column(ForeignKey("inbound_messages.id"), nullable=False, unique=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    accessory_number: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class WorkstationActionRecord(Base):
    """Account-scoped receipts for game actions and grouped chat actions."""
    __tablename__ = "workstation_actions"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    inbound_message_id: Mapped[UUID | None] = mapped_column(ForeignKey("inbound_messages.id"), unique=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ItemRecord(Base):
    __tablename__ = "items"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    public_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False)
    unlimited_stock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    system_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    effect_type: Mapped[str | None] = mapped_column(String(32))
    scratch_reward_min: Mapped[int | None] = mapped_column(Integer)
    scratch_reward_max: Mapped[int | None] = mapped_column(Integer)
    effect_config: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    configuration_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    minimum_rank_order: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str | None] = mapped_column(String(32))
    daily_purchase_limit: Mapped[int | None] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class ShopCatalogStateRecord(Base):
    __tablename__ = "shop_catalog_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)


class ShopChangeBatchRecord(Base):
    __tablename__ = "shop_change_batches"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    plan: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class UserItemRecord(Base):
    __tablename__ = "user_items"
    __table_args__ = (UniqueConstraint("user_id", "item_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class ShopPurchaseRecord(Base):
    __tablename__ = "shop_purchases"

    item_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), unique=True, nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class ShopPurchaseDailyUsageRecord(Base):
    __tablename__ = "shop_purchase_daily_usage"
    __table_args__ = (UniqueConstraint("user_id", "usage_date", "category"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ShopDailyBonusRecord(Base):
    __tablename__ = "shop_daily_bonuses"
    __table_args__ = (UniqueConstraint("user_id", "usage_date"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False)
    ai_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    multiplayer_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    multiplayer_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ShopMultiplayerDailyStartRecord(Base):
    __tablename__ = "shop_multiplayer_daily_starts"
    __table_args__ = (UniqueConstraint("user_id", "play_date", "game_type"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    play_date: Mapped[date] = mapped_column(Date, nullable=False)
    game_type: Mapped[str] = mapped_column(String(32), nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ShopItemUseRecord(Base):
    __tablename__ = "shop_item_uses"

    item_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), unique=True, nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), nullable=False)
    target_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class AdultCardSessionRecord(Base):
    __tablename__ = "adult_card_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    public_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    item_use_id: Mapped[UUID] = mapped_column(
        ForeignKey("shop_item_uses.id"), unique=True, nullable=False
    )
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    source_inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), nullable=False
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    scene: Mapped[str | None] = mapped_column(String(200))
    desired_participant_count: Mapped[int | None] = mapped_column(Integer)
    expected_recipient_count: Mapped[int] = mapped_column(Integer, nullable=False)
    stage_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    consent_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class AdultCardParticipantRecord(Base):
    __tablename__ = "adult_card_participants"
    __table_args__ = (UniqueConstraint("session_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("adult_card_sessions.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    invitation_order: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str | None] = mapped_column(String(16))
    authorization_outbound_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("outbound_messages.id")
    )
    decided_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class ShopSceneJobRecord(Base):
    __tablename__ = "shop_scene_jobs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("adult_card_sessions.id"), unique=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result_text: Mapped[str | None] = mapped_column(Text)
    failure_summary: Mapped[str | None] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class ShopCommonSenseStateRecord(Base):
    __tablename__ = "shop_common_sense_states"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("adult_card_sessions.id"), unique=True, nullable=False
    )
    target_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), nullable=False
    )
    content: Mapped[str] = mapped_column(String(200), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class ShopSessionNumberCounterRecord(Base):
    __tablename__ = "shop_session_number_counters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    next_number: Mapped[int] = mapped_column(Integer, nullable=False)


class OutboundRecord(Base):
    __tablename__ = "outbound_messages"
    __table_args__ = (
        Index(
            "ix_outbound_messages_claim",
            "status",
            "lease_expires_at",
            "created_at",
            "reply_index",
            postgresql_where=text("status IN ('pending', 'leased')"),
        ),
        Index(
            "ix_outbound_messages_delivery_order",
            "delivery_key",
            "status",
            "created_at",
            "reply_index",
            "id",
        ),
        Index(
            "ux_outbound_messages_held_performance_key",
            "deferred_by_performance_id",
            "performance_defer_key",
            unique=True,
            sqlite_where=text(
                "status = 'held_performance' AND performance_defer_key IS NOT NULL"
            ),
            postgresql_where=text(
                "status = 'held_performance' AND performance_defer_key IS NOT NULL"
            ),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID
    )
    inbound_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("inbound_messages.id")
    )
    destination_chatroom_id: Mapped[str | None] = mapped_column(String(255))
    delivery_key: Mapped[str] = mapped_column(
        String(255), default="__group__", server_default="__group__", nullable=False
    )
    delivery_kind: Mapped[str] = mapped_column(
        String(32), default="group", nullable=False
    )
    reference_message_id: Mapped[str | None] = mapped_column(String(255))
    reference_sender_platform_id: Mapped[str | None] = mapped_column(String(255))
    reference_content_type: Mapped[str | None] = mapped_column(String(32))
    reference_text: Mapped[str | None] = mapped_column(Text)
    reply_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(16), default="text", server_default="text", nullable=False
    )
    image_url: Mapped[str | None] = mapped_column(Text)
    image_alt: Mapped[str | None] = mapped_column(String(512))
    deferred_by_performance_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("performance_reservations.id")
    )
    performance_defer_key: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    attempt_count: Mapped[int] = mapped_column(default=0, nullable=False)
    platform_sent_id: Mapped[str | None] = mapped_column(String(255))
    recall_after_seconds: Mapped[int | None] = mapped_column(Integer)
    recall_due_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    recall_status: Mapped[str | None] = mapped_column(String(32))
    recall_lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    recall_lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    recall_lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    recall_attempt_count: Mapped[int] = mapped_column(default=0, nullable=False)
    recalled_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, onupdate=beijing_now, nullable=False
    )


class IncomeReportDeliveryRecord(Base):
    __tablename__ = "income_report_deliveries"
    __table_args__ = (
        UniqueConstraint("group_chat_id", "report_date", "report_time"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("group_chats.id"), default=PRIMARY_GROUP_CHAT_ID, nullable=False
    )
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    report_time: Mapped[str] = mapped_column(String(5), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    outbound_message_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("outbound_messages.id"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class WorkerInstanceRecord(Base):
    __tablename__ = "worker_instances"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    worker_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    login_state: Mapped[str] = mapped_column(String(32), nullable=False)
    listening: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    listening_desired: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    account_display_name: Mapped[str | None] = mapped_column(String(255))
    bot_delivery_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unknown", server_default="unknown"
    )
    bot_delivery_error: Mapped[str | None] = mapped_column(String(255))
    recorded_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    version: Mapped[str | None] = mapped_column(String(64))
    browser_state: Mapped[str | None] = mapped_column(String(64))
    last_error: Mapped[str | None] = mapped_column(Text)


class WorkerCommandRecord(Base):
    __tablename__ = "worker_commands"
    __table_args__ = (
        Index(
            "ix_worker_commands_claim",
            "status",
            "lease_expires_at",
            "created_at",
            postgresql_where=text("status IN ('pending', 'leased')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    command: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    lease_worker_id: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    result: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class LoginSessionRecord(Base):
    __tablename__ = "login_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    last_error: Mapped[str | None] = mapped_column(Text)


class ManualLoginLeaseRecord(Base):
    __tablename__ = "manual_login_leases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    operator_id: Mapped[str] = mapped_column(String(64), nullable=False)
    operator_name: Mapped[str] = mapped_column(String(32), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class AuditEventRecord(Base):
    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str | None] = mapped_column(String(255))
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AdminAccountRecord(Base):
    __tablename__ = "admin_accounts"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AdminSessionRecord(Base):
    __tablename__ = "admin_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("admin_accounts.id"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AdminIdempotencyRecord(Base):
    __tablename__ = "admin_idempotency_records"
    __table_args__ = (UniqueConstraint("actor_key", "key_hash"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor_key: Mapped[str] = mapped_column(String(160), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer)
    response_body: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql")
    )
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )


class AdminConfigRevisionRecord(Base):
    __tablename__ = "admin_config_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class CompanyLotterySettingsRecord(Base):
    __tablename__ = "company_lottery_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    red_pool: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    red_count: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    blue_pool: Mapped[int] = mapped_column(Integer, default=6, nullable=False)

    ticket_price: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    head_prize: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    second_prize: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    third_prize: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    fourth_prize: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    fifth_prize: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    pool_ceiling: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)
    pool_seed: Mapped[int] = mapped_column(
        Integer, default=100, server_default="100", nullable=False
    )
    per_person_cap: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    max_tickets_per_day: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    max_tickets_per_round: Mapped[int] = mapped_column(
        Integer, default=2000, server_default="2000", nullable=False
    )

    draw_hour: Mapped[int] = mapped_column(Integer, default=22, nullable=False)
    draw_minute: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    close_offset_minutes: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False
    )
    notify_offset_minutes: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    draft_timeout_minutes: Mapped[int] = mapped_column(
        Integer, default=15, server_default="15", nullable=False
    )

    welfare_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    welfare_per_person: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    welfare_min_tenure_hours: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        BeijingDateTime, default=beijing_now, onupdate=beijing_now, nullable=False
    )


class CompanyLotteryRoundRecord(Base):
    """全公司共用一期：期号、号码、奖池与调节金都不按群拆分。"""

    __tablename__ = "company_lottery_rounds"
    __table_args__ = (
        UniqueConstraint("round_number"),
        # 部分唯一索引建在 state 上：只约束 state='open' 的行，而它们的 state 恒等，
        # 因此全局同一时间最多只有一个开放期次。
        Index(
            "ux_company_lottery_one_open",
            "state",
            unique=True,
            sqlite_where=text("state = 'open'"),
            postgresql_where=text("state = 'open'"),
        ),
        Index("ix_company_lottery_rounds_state_draw", "state", "draw_at"),
        CheckConstraint(
            "state IN ('open', 'closed', 'drawn', 'cancelled')",
            name="ck_company_lottery_round_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)

    open_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    close_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    draw_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    # 停售提醒本期只发一次；Worker 每秒跑一次任务，靠这一列去重
    reminded_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)

    commit_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    red_1: Mapped[int | None] = mapped_column(Integer)
    red_2: Mapped[int | None] = mapped_column(Integer)
    red_3: Mapped[int | None] = mapped_column(Integer)
    red_4: Mapped[int | None] = mapped_column(Integer)
    blue: Mapped[int | None] = mapped_column(Integer)
    salt: Mapped[str | None] = mapped_column(String(64))
    rules_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    tickets_sold: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    gross_amount: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    pool_opening: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    pool_overflow: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    pool_available: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    pool_closing: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    payable: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    paid_total: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    haircut_ratio: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    capped_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    winner_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    drawn_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class CompanyLotteryBetRecord(Base):
    __tablename__ = "company_lottery_bets"
    __table_args__ = (
        UniqueConstraint("round_id", "user_id", "ticket_key"),
        Index("ix_company_lottery_bets_round_user", "round_id", "user_id"),
        Index("ix_company_lottery_bets_created_at", "created_at"),
        Index("ix_company_lottery_bets_inbound", "inbound_message_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    round_id: Mapped[UUID] = mapped_column(
        ForeignKey("company_lottery_rounds.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)

    red_1: Mapped[int] = mapped_column(Integer, nullable=False)
    red_2: Mapped[int] = mapped_column(Integer, nullable=False)
    red_3: Mapped[int] = mapped_column(Integer, nullable=False)
    red_4: Mapped[int] = mapped_column(Integer, nullable=False)
    blue: Mapped[int] = mapped_column(Integer, nullable=False)
    ticket_key: Mapped[str] = mapped_column(String(24), nullable=False)

    cost: Mapped[int] = mapped_column(Integer, nullable=False)
    is_quick_pick: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    prize_tier: Mapped[str | None] = mapped_column(String(12))
    prize_amount: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    merited_amount: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class CompanyLotteryDraftRecord(Base):
    __tablename__ = "company_lottery_drafts"
    __table_args__ = (UniqueConstraint("user_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    round_id: Mapped[UUID] = mapped_column(
        ForeignKey("company_lottery_rounds.id"), nullable=False
    )
    target_count: Mapped[int] = mapped_column(Integer, nullable=False)
    tickets: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    last_activity_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class CompanyLotteryPoolLedgerRecord(Base):
    __tablename__ = "company_lottery_pool_ledger"
    __table_args__ = (
        Index(
            "ix_company_lottery_ledger_account",
            "account",
            "created_at",
        ),
        CheckConstraint(
            "account IN ('pool', 'adjustment')",
            name="ck_company_lottery_ledger_account",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    round_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("company_lottery_rounds.id")
    )
    account: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class CompanyLotteryWelfareRecord(Base):
    __tablename__ = "company_lottery_welfare"
    __table_args__ = (
        Index("ix_company_lottery_welfare_created", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    round_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("company_lottery_rounds.id")
    )
    employee_count: Mapped[int] = mapped_column(Integer, nullable=False)
    per_person: Mapped[int] = mapped_column(Integer, nullable=False)
    paid_total: Mapped[int] = mapped_column(Integer, nullable=False)
    fund_before: Mapped[int] = mapped_column(Integer, nullable=False)
    fund_after: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class CompanyLotteryWelfarePayoutRecord(Base):
    __tablename__ = "company_lottery_welfare_payouts"
    __table_args__ = (
        UniqueConstraint("welfare_id", "user_id"),
        Index("ix_company_lottery_welfare_payouts_user", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    welfare_id: Mapped[UUID] = mapped_column(
        ForeignKey("company_lottery_welfare.id"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class EmployeeBirthdayRecord(Base):
    __tablename__ = "employee_birthdays"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), unique=True, nullable=False
    )
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    day: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int | None] = mapped_column(Integer)
    visibility: Mapped[str] = mapped_column(
        String(16), default="public", nullable=False
    )
    last_edited_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    edit_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    edit_count_year: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BirthdayGreetingRecord(Base):
    __tablename__ = "birthday_greetings"
    __table_args__ = (
        UniqueConstraint("user_id", "greet_year"),
        Index("ix_birthday_greetings_pending_tips", "tips_closed_at", "greeted_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    greet_year: Mapped[int] = mapped_column(Integer, nullable=False)
    greeted_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    gift_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lottery_tickets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tips_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tips_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tips_closed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    status: Mapped[str] = mapped_column(
        String(16), default="greeted", nullable=False
    )


class BirthdayPreviewRecord(Base):
    __tablename__ = "birthday_previews"
    __table_args__ = (UniqueConstraint("user_id", "preview_year"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    preview_year: Mapped[int] = mapped_column(Integer, nullable=False)
    previewed_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BirthdayGreetAnnouncementRecord(Base):
    """当天祝福公告的幂等记录：每个日期 × 每个公告时刻只广播一次。"""

    __tablename__ = "birthday_greet_announcements"
    __table_args__ = (UniqueConstraint("announce_date", "slot"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    announce_date: Mapped[date] = mapped_column(Date, nullable=False)
    slot: Mapped[str] = mapped_column(String(5), nullable=False)
    announced_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BirthdayTipRecord(Base):
    __tablename__ = "birthday_tips"
    __table_args__ = (
        UniqueConstraint("greeting_id", "from_user_id"),
        Index("ix_birthday_tips_inbound", "inbound_message_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    greeting_id: Mapped[UUID] = mapped_column(
        ForeignKey("birthday_greetings.id"), nullable=False
    )
    from_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    inbound_message_id: Mapped[UUID] = mapped_column(
        ForeignKey("inbound_messages.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class BirthdaySettingsRecord(Base):
    __tablename__ = "birthday_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    greet_times: Mapped[list[str]] = mapped_column(
        JSON,
        default=lambda: ["09:00", "12:00", "17:00"],
        server_default='["09:00", "12:00", "17:00"]',
        nullable=False,
    )
    preview_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    preview_time: Mapped[str] = mapped_column(
        String(5), default="20:00", server_default="20:00", nullable=False
    )
    gift_amount: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )
    same_day_backfill: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    edit_limit_per_year: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    checkin_multiplier: Mapped[int] = mapped_column(
        Integer, default=2, server_default="2", nullable=False
    )
    shop_discount_percent: Mapped[int] = mapped_column(
        Integer, default=80, server_default="80", nullable=False
    )
    lottery_free_tickets: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    event_reward_bonus_percent: Mapped[int] = mapped_column(
        Integer, default=50, server_default="50", nullable=False
    )
    tips_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    tip_max_amount: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )
    tip_window_minutes: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    anniversary_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    greet_template: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    preview_template: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    tips_summary_template: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )


class DisciplineFineSettingsRecord(Base):
    __tablename__ = "discipline_fine_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    department_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("departments.id")
    )
    amount: Mapped[int] = mapped_column(Integer, default=5, server_default="5", nullable=False)
    kickback_percent: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20", nullable=False
    )
    rank_quotas: Mapped[dict[str, int]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    cooldown_minutes: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    target_daily_limit: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )


class DisciplineFineRecord(Base):
    __tablename__ = "discipline_fine_records"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("group_chats.id"), nullable=False
    )
    issuer_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False
    )
    target_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    kickback: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    via_reply: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    revoked_by: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))


class MistrealmPlayerRecord(Base):
    __tablename__ = "mistrealm_players"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    platform_uid: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    avatar: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    rate_limits: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    queue_ticket: Mapped[UUID | None] = mapped_column(Uuid)
    queued_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    queue_expires_at: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)
    queue_rules_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    queue_snapshot: Mapped[dict | None] = mapped_column(JSON)
    channel_muted_until: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)
    online_seen_at: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)
    queue_mode: Mapped[str] = mapped_column(String(12), nullable=False, default="casual", server_default="casual")
    ranked_reward_season: Mapped[int | None] = mapped_column(Integer)
    selected_v3_deck_id: Mapped[UUID | None] = mapped_column(Uuid)
    preferences: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")


class MistrealmDeckRecord(Base):
    __tablename__ = "mistrealm_decks"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    player_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    faction: Mapped[str] = mapped_column(String(20), nullable=False)
    leader: Mapped[str] = mapped_column(String(4), nullable=False)
    rules_version: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="2")
    counts: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)




class MistrealmRoomRecord(Base):
    __tablename__ = "mistrealm_rooms"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    host_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False)
    active_code: Mapped[str | None] = mapped_column(String(6), unique=True)
    phase: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    match_id: Mapped[UUID | None] = mapped_column(Uuid)
    state: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)


class MistrealmSeatRecord(Base):
    __tablename__ = "mistrealm_seats"
    room_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_rooms.id"), primary_key=True)
    seat_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    player_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), unique=True, nullable=False)


class MistrealmSeasonRecord(Base):
    __tablename__ = "mistrealm_seasons"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    starts_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False, index=True)
    finalized_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MistrealmRatingRecord(Base):
    __tablename__ = "mistrealm_ratings"
    season_id: Mapped[int] = mapped_column(ForeignKey("mistrealm_seasons.id"), primary_key=True)
    player_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), primary_key=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    peak: Mapped[int] = mapped_column(Integer, nullable=False)
    wins: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    losses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    draws: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    played_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    reward_tier: Mapped[str | None] = mapped_column(String(16))
    __table_args__ = (Index("ix_mistrealm_ratings_standing", "season_id", "rating", "wins"),)


class MistrealmRankedMatchRecord(Base):
    __tablename__ = "mistrealm_ranked_matches"
    match_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_rooms.id"), unique=True, nullable=False)
    season_id: Mapped[int] = mapped_column(ForeignKey("mistrealm_seasons.id"), nullable=False, index=True)
    player_a: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False)
    player_b: Mapped[UUID | None] = mapped_column(ForeignKey("mistrealm_players.id"))
    rating_a: Mapped[int] = mapped_column(Integer, nullable=False)
    rating_b: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime, index=True)
    result: Mapped[dict | None] = mapped_column(JSON)


class MistrealmRequestRecord(Base):
    __tablename__ = "mistrealm_requests"
    player_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_rooms.id"), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class MistrealmExpeditionRecord(Base):
    __tablename__ = "mistrealm_expeditions"
    player_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), primary_key=True)
    state: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class MistrealmStoryProgressRecord(Base):
    __tablename__ = "mistrealm_story_progress"
    player_id: Mapped[UUID] = mapped_column(
        ForeignKey("mistrealm_players.id"), primary_key=True
    )
    completed_chapters: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class MistrealmChannelMessageRecord(Base):
    __tablename__ = "mistrealm_channel_messages"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    player_id: Mapped[UUID] = mapped_column(
        ForeignKey("mistrealm_players.id"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str | None] = mapped_column(String(200))
    room_id: Mapped[UUID | None] = mapped_column(ForeignKey("mistrealm_rooms.id"))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MistrealmFriendRecord(Base):
    __tablename__ = "mistrealm_friends"
    low_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), primary_key=True)
    high_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), primary_key=True)
    requester_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class MistrealmInviteRecord(Base):
    __tablename__ = "mistrealm_invites"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False, index=True)
    receiver_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    deck_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    room_id: Mapped[UUID | None] = mapped_column(ForeignKey("mistrealm_rooms.id"))


class MistrealmDirectMessageRecord(Base):
    __tablename__ = "mistrealm_direct_messages"
    __table_args__ = (
        UniqueConstraint('sender_id','request_id',name='uq_mistrealm_dm_request'),
        Index('ix_mistrealm_dm_pair','sender_id','receiver_id','id'),
        Index('ix_mistrealm_dm_unread','receiver_id','read_at','id'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False)
    receiver_id: Mapped[UUID] = mapped_column(ForeignKey("mistrealm_players.id"), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    text: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class MistrealmSocialRevisionRecord(Base):
    __tablename__ = 'mistrealm_social_revisions'
    scope: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger, nullable=False)


class MistrealmBalanceMatchRecord(Base):
    __tablename__ = 'mistrealm_balance_matches'
    match_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    finished_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False, index=True)
    rules_revision: Mapped[str] = mapped_column(String(40), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    population: Mapped[str] = mapped_column(String(16), nullable=False)
    first_seat: Mapped[int | None] = mapped_column(Integer)
    winner: Mapped[int | None] = mapped_column(Integer)
    end_reason: Mapped[str] = mapped_column(String(16), nullable=False)
    rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    participants: Mapped[list] = mapped_column(JSON, nullable=False)


class MistrealmHistoryRecord(Base):
    __tablename__ = 'mistrealm_history'
    match_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    player_id: Mapped[UUID] = mapped_column(ForeignKey('mistrealm_players.id'), primary_key=True)
    finished_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    seat: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[dict] = mapped_column(JSON, nullable=False)
    actions: Mapped[list] = mapped_column(JSON, nullable=False)
    __table_args__ = (Index('ix_mistrealm_history_player_time','player_id','finished_at'),)


class StockExchangeRecord(Base):
    __tablename__ = "stock_exchange"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    settings: Mapped[dict] = mapped_column(JSON, nullable=False)
    state: Mapped[dict] = mapped_column(JSON, nullable=False)


class RelationshipControlRecord(Base):
    __tablename__ = "relationship_control"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    settings: Mapped[dict] = mapped_column(JSON, nullable=False)


class IntimacyRecord(Base):
    __tablename__ = "relationship_intimacy"
    pair: Mapped[str] = mapped_column(String(73), primary_key=True)
    user_a: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    user_b: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_growth_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class RelationshipIntimacyEventRecord(Base):
    """Idempotent intimacy changes from gameplay events."""
    __tablename__ = "relationship_intimacy_events"
    __table_args__ = (
        UniqueConstraint("source", "source_key", "pair"),
        Index("ix_relationship_intimacy_events_pair_created", "pair", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    pair: Mapped[str] = mapped_column(String(73), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    source_key: Mapped[str] = mapped_column(String(128), nullable=False)
    gain: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class RelationshipRecord(Base):
    __tablename__ = "relationships"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_a: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    user_b: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    personal_number_a: Mapped[int] = mapped_column(Integer, nullable=False)
    personal_number_b: Mapped[int] = mapped_column(Integer, nullable=False)
    title_a: Mapped[str] = mapped_column(String(12), nullable=False)
    title_b: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    reason: Mapped[str | None] = mapped_column(Text)


class RelationshipApplicationRecord(Base):
    __tablename__ = "relationship_applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    target_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    relationship_id: Mapped[int | None] = mapped_column(ForeignKey("relationships.id"))
    title_sender: Mapped[str] = mapped_column(String(12), nullable=False)
    title_target: Mapped[str] = mapped_column(String(12), nullable=False)
    fee: Mapped[int] = mapped_column(Integer, nullable=False)
    threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class RelationshipAuditRecord(Base):
    __tablename__ = "relationship_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    detail: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class RelationshipConfirmationRecord(Base):
    __tablename__ = "relationship_confirmations"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    relationship_id: Mapped[int] = mapped_column(ForeignKey("relationships.id"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


# Register the newcomer tables for both Alembic and Base.metadata.create_all.
from . import newcomer_models as _newcomer_models  # noqa: E402,F401
from . import star_disk_models as _star_disk_models  # noqa: E402,F401
