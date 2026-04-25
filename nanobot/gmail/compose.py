"""Compose Gmail MIME messages."""

from __future__ import annotations

import base64
from email.message import EmailMessage


def build_mime_message(
    to_addr: str,
    subject: str,
    body: str,
    from_addr: str | None = None,
    in_reply_to: str | None = None,
    references: str | None = None,
) -> dict[str, str]:
    msg = EmailMessage()
    msg["To"] = to_addr
    msg["Subject"] = subject
    if from_addr:
        msg["From"] = from_addr
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references
    msg.set_content(body or "")

    raw_bytes = msg.as_bytes()
    raw = base64.urlsafe_b64encode(raw_bytes).decode("utf-8")
    return {"raw": raw}
