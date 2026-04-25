"""Gmail API client helpers."""

from __future__ import annotations

from typing import Iterable

from googleapiclient.discovery import build

from nanobot.config.loader import load_config
from nanobot.config.schema import GmailConfig
from nanobot.gmail.auth import DEFAULT_SCOPES, load_credentials


def get_gmail_config() -> GmailConfig:
    return load_config().channels.gmail


def build_gmail_service(
    config: GmailConfig | None = None,
    scopes: Iterable[str] | None = None,
):
    cfg = config or get_gmail_config()
    creds = load_credentials(
        credentials_path=cfg.credentials_path,
        token_path=cfg.token_path,
        client_id=cfg.client_id,
        client_secret=cfg.client_secret,
        scopes=scopes or DEFAULT_SCOPES,
    )
    return build("gmail", "v1", credentials=creds)
