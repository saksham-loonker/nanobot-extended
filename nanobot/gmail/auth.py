"""OAuth helpers for Gmail API."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

DEFAULT_SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.compose",
]


def _expand(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()


def _client_config(client_id: str, client_secret: str) -> dict:
    return {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }


def load_credentials(
    credentials_path: str | Path,
    token_path: str | Path,
    client_id: str = "",
    client_secret: str = "",
    scopes: Iterable[str] | None = None,
) -> object:
    """
    Load OAuth credentials for Gmail.

    If no valid token exists, starts the local OAuth flow (opens a browser),
    which supports 2FA as part of Google's login process.
    """
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    scope_list = list(scopes or DEFAULT_SCOPES)
    token_file = _expand(token_path)
    creds: object | None = None

    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), scope_list)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _save_credentials(creds, token_file)
        return creds

    if creds and creds.valid:
        return creds

    credentials_file = _expand(credentials_path)
    if credentials_file.exists():
        flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), scope_list)
    elif client_id and client_secret:
        flow = InstalledAppFlow.from_client_config(
            _client_config(client_id, client_secret), scope_list
        )
    else:
        raise RuntimeError(
            "Gmail OAuth credentials missing. Provide credentials_path or client_id/client_secret."
        )

    creds = flow.run_local_server(port=0)
    _save_credentials(creds, token_file)
    return creds


def _save_credentials(creds: Credentials, token_file: Path) -> None:
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(creds.to_json())
