"""Gmail message helpers."""

from __future__ import annotations

import base64
from typing import Any


def list_message_ids(
    service: Any,
    user_id: str,
    query: str | None = None,
    label_ids: list[str] | None = None,
    max_results: int = 50,
) -> list[str]:
    params: dict[str, Any] = {"userId": user_id, "maxResults": max_results}
    if query:
        params["q"] = query
    if label_ids:
        params["labelIds"] = label_ids
    result = service.users().messages().list(**params).execute()
    return [m["id"] for m in result.get("messages", [])]


def get_message(service: Any, user_id: str, message_id: str, fmt: str = "full") -> dict:
    return (
        service.users()
        .messages()
        .get(userId=user_id, id=message_id, format=fmt)
        .execute()
    )


def parse_message(msg: dict) -> dict:
    payload = msg.get("payload", {})
    headers_list = payload.get("headers", [])
    headers = {h.get("name", ""): h.get("value", "") for h in headers_list}

    body = _extract_body(payload)
    return {
        "id": msg.get("id"),
        "thread_id": msg.get("threadId"),
        "label_ids": msg.get("labelIds", []),
        "snippet": msg.get("snippet", ""),
        "internal_date": msg.get("internalDate", ""),
        "headers": headers,
        "subject": headers.get("Subject", ""),
        "from": headers.get("From", ""),
        "to": headers.get("To", ""),
        "date": headers.get("Date", ""),
        "message_id_header": headers.get("Message-ID", ""),
        "references": headers.get("References", ""),
        "in_reply_to": headers.get("In-Reply-To", ""),
        "body": body,
        "raw": msg,
    }


def _extract_body(payload: dict) -> str:
    if payload.get("body", {}).get("data"):
        return _decode_base64url(payload["body"]["data"])

    parts = payload.get("parts", []) or []
    text_plain = _find_part(parts, "text/plain")
    if text_plain:
        return _decode_base64url(text_plain)
    text_html = _find_part(parts, "text/html")
    if text_html:
        return _decode_base64url(text_html)
    return ""


def _find_part(parts: list[dict], mime_type: str) -> str | None:
    for part in parts:
        if part.get("mimeType") == mime_type and part.get("body", {}).get("data"):
            return part["body"]["data"]
        nested = part.get("parts") or []
        if nested:
            found = _find_part(nested, mime_type)
            if found:
                return found
    return None


def _decode_base64url(data: str) -> str:
    padding = "=" * (-len(data) % 4)
    raw = base64.urlsafe_b64decode(data + padding)
    try:
        return raw.decode("utf-8", errors="replace")
    except Exception:
        return raw.decode(errors="replace")
