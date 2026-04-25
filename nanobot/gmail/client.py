"""Gmail API client helpers."""

from __future__ import annotations

from typing import Iterable

from nanobot.config.loader import load_config
from nanobot.gmail.auth import DEFAULT_SCOPES, load_credentials
from nanobot.gmail.config import GmailConfig


def get_gmail_config() -> GmailConfig:
    config = load_config()
    section = getattr(config.channels, "gmail", None)
    if isinstance(section, GmailConfig):
        return section
    if isinstance(section, dict):
        return GmailConfig.model_validate(section)
    if section is None:
        return GmailConfig()
    return GmailConfig.model_validate(section.model_dump(by_alias=True))


def build_gmail_service(
    config: GmailConfig | None = None,
    scopes: Iterable[str] | None = None,
):
    from googleapiclient.discovery import build

    cfg = config or get_gmail_config()
    creds = load_credentials(
        credentials_path=cfg.credentials_path,
        token_path=cfg.token_path,
        client_id=cfg.client_id,
        client_secret=cfg.client_secret,
        scopes=scopes or DEFAULT_SCOPES,
    )
    return build("gmail", "v1", credentials=creds)
