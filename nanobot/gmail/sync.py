"""Sync Gmail messages into the local store."""

from __future__ import annotations

from nanobot.config.schema import GmailConfig
from nanobot.gmail.categorize import categorize
from nanobot.gmail.messages import get_message, list_message_ids, parse_message
from nanobot.gmail.store import EmailRecord, EmailStore


def sync_inbox(
    service,
    store: EmailStore,
    config: GmailConfig,
    max_results: int = 50,
) -> int:
    ids = list_message_ids(
        service,
        user_id=config.user_id,
        query=config.query,
        label_ids=config.label_ids,
        max_results=max_results,
    )
    count = 0
    for message_id in ids:
        msg = get_message(service, config.user_id, message_id, fmt="full")
        parsed = parse_message(msg)
        category = categorize(
            parsed.get("label_ids", []),
            parsed.get("from", ""),
            parsed.get("subject", ""),
            parsed.get("snippet", ""),
        )
        record = EmailRecord(
            id=parsed["id"],
            thread_id=parsed.get("thread_id", ""),
            subject=parsed.get("subject", ""),
            sender=parsed.get("from", ""),
            recipient=parsed.get("to", ""),
            date=parsed.get("date", ""),
            snippet=parsed.get("snippet", ""),
            body=parsed.get("body", ""),
            labels=parsed.get("label_ids", []),
            category=category,
            message_id_header=parsed.get("message_id_header", ""),
            references=parsed.get("references", ""),
            in_reply_to=parsed.get("in_reply_to", ""),
            internal_date=parsed.get("internal_date", ""),
            raw=parsed.get("raw", {}),
        )
        store.upsert_email(record)
        count += 1
    return count
