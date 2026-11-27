"""Versioned configuration and import previews for the group star disk."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .schema import Base, BeijingDateTime, beijing_now
from .star_disk_notices import DEFAULT_PENALTY_NOTICE


class StarDiskVersion(Base):
    __tablename__ = "star_disk_versions"

    version: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    rows: Mapped[list] = mapped_column(JSON)
    actor: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(BeijingDateTime, default=beijing_now)


class StarDiskSettings(Base):
    __tablename__ = "star_disk_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    turn_timeout_seconds: Mapped[int] = mapped_column(Integer, default=300)
    settings_version: Mapped[int] = mapped_column(Integer, default=1)
    content_version: Mapped[int] = mapped_column(ForeignKey("star_disk_versions.version"))
    penalty_notice: Mapped[str] = mapped_column(String(24), default=DEFAULT_PENALTY_NOTICE,
                                                server_default=DEFAULT_PENALTY_NOTICE)
    penalty_notice_template: Mapped[str | None] = mapped_column(Text)


class StarDiskPreview(Base):
    __tablename__ = "star_disk_previews"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor: Mapped[str] = mapped_column(String(128))
    base_version: Mapped[int] = mapped_column(ForeignKey("star_disk_versions.version"))
    rows: Mapped[list] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(BeijingDateTime)
    result_version: Mapped[int | None] = mapped_column(ForeignKey("star_disk_versions.version"))
