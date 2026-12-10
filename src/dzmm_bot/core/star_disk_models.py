"""Persistent seats, draws and results for the group star disk."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Index, Integer, JSON, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .schema import Base, BeijingDateTime
from . import star_disk_content_models as _content_models  # register version tables on Base


class StarDiskGame(Base):
    __tablename__ = "star_disk_games"
    __table_args__ = (
        UniqueConstraint("group_chat_id", "active_key", name="uq_star_disk_active"),
        Index("ix_star_disk_deadlines", "state", "deadline"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    group_chat_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"))
    active_key: Mapped[str | None] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(32))
    content_version: Mapped[int] = mapped_column(ForeignKey("star_disk_versions.version"))
    turn_seconds: Mapped[int] = mapped_column(Integer)
    round_number: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime)
    started_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    finish_reason: Mapped[str | None] = mapped_column(String(32))
    statistics: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))


class StarDiskPlayer(Base):
    __tablename__ = "star_disk_players"
    __table_args__ = (UniqueConstraint("game_id", "seat", name="uq_star_disk_seat"),)

    game_id: Mapped[UUID] = mapped_column(ForeignKey("star_disk_games.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    seat: Mapped[int] = mapped_column(Integer)
    display_name: Mapped[str] = mapped_column(String(64))
    left_at: Mapped[datetime | None] = mapped_column(BeijingDateTime)


class StarDiskRound(Base):
    __tablename__ = "star_disk_rounds"

    game_id: Mapped[UUID] = mapped_column(ForeignKey("star_disk_games.id"), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_seat: Mapped[int] = mapped_column(Integer)
    circle: Mapped[int | None] = mapped_column(Integer)
    cancelled_reason: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(BeijingDateTime)
    aspect: Mapped[str | None] = mapped_column(String(16))
    star: Mapped[str | None] = mapped_column(String(8))
    light: Mapped[str | None] = mapped_column(String(16))
    selected: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    timeout_stage: Mapped[str | None] = mapped_column(String(32))
    reminded_deadline: Mapped[datetime | None] = mapped_column(BeijingDateTime)
    penalty_vote: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
