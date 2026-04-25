"""Shared Gmail configuration model."""

from __future__ import annotations

from pydantic import Field

from nanobot.config.schema import Base


class GmailConfig(Base):
    """Gmail OAuth + polling configuration."""

    enabled: bool = False
    client_id: str = ""
    client_secret: str = ""
    credentials_path: str = "~/.nanobot/gmail/credentials.json"
    token_path: str = "~/.nanobot/gmail/token.json"
    user_id: str = "me"
    poll_interval_s: int = Field(default=60, ge=10, le=3600)
    query: str = ""
    label_ids: list[str] = Field(default_factory=lambda: ["INBOX"])
    allow_from: list[str] = Field(default_factory=list)
    ui_enabled: bool = False
    ui_host: str = "127.0.0.1"
    ui_port: int = Field(default=8501, ge=1, le=65535)
    ui_auto_open: bool = False
