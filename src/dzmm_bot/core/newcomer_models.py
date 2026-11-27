"""Durable configuration, evidence and payment receipts for the newcomer program."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .schema import Base, BeijingDateTime


class NewcomerSettings(Base):
    __tablename__ = "newcomer_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, nullable=False)


class NewcomerPlayer(Base):
    __tablename__ = "newcomer_players"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False, index=True)
    deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    base_deadline: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    rules: Mapped[dict] = mapped_column(JSON, nullable=False)
    reminders: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    direction: Mapped[str | None] = mapped_column(String(16))
    choices: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class NewcomerTask(Base):
    __tablename__ = "newcomer_tasks"
    __table_args__ = (UniqueConstraint("user_id", "exclusive_key", name="uq_newcomer_single_game"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("newcomer_players.user_id"), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[str] = mapped_column(String(255), nullable=False)
    exclusive_key: Mapped[str | None] = mapped_column(String(255))


class NewcomerReward(Base):
    __tablename__ = "newcomer_rewards"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("newcomer_players.user_id"), primary_key=True)
    reward_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    paid_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    transaction_id: Mapped[UUID | None] = mapped_column(ForeignKey("balance_transactions.id"), unique=True)
    award_id: Mapped[UUID | None] = mapped_column(ForeignKey("honor_awards.id"))


class NewcomerOutage(Base):
    __tablename__ = "newcomer_outages"
    __table_args__ = (UniqueConstraint("start", "end", name="uq_newcomer_outage_period"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    start: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    end: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    actor: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class NewcomerExtension(Base):
    __tablename__ = "newcomer_extensions"

    outage_id: Mapped[UUID] = mapped_column(ForeignKey("newcomer_outages.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("newcomer_players.user_id"), primary_key=True)
    before: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)
    after: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class NewcomerWelcome(Base):
    __tablename__ = "newcomer_welcomes"

    platform_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    welcomed_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class NewcomerPendingWelcome(Base):
    __tablename__ = "newcomer_pending_welcomes"

    platform_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    group_id: Mapped[UUID] = mapped_column(ForeignKey("group_chats.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    seen_at: Mapped[datetime] = mapped_column(BeijingDateTime, nullable=False)


class NewcomerGameActor(Base):
    __tablename__ = "newcomer_game_actors"

    game_type: Mapped[str] = mapped_column(String(48), primary_key=True)
    game_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("newcomer_players.user_id"), primary_key=True)
    creator: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    played: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
