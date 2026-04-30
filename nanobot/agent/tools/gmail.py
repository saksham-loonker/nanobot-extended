"""Gmail tool for reading, drafting, and sending emails."""

from __future__ import annotations

import asyncio
import json
from email.utils import parseaddr
from typing import Any

from nanobot.agent.tools.base import Tool, tool_parameters
from nanobot.agent.tools.schema import IntegerSchema, StringSchema, tool_parameters_schema
from nanobot.gmail.categorize import categorize
from nanobot.gmail.client import build_gmail_service, get_gmail_config
from nanobot.gmail.compose import build_mime_message
from nanobot.gmail.messages import get_message, parse_message
from nanobot.gmail.store import EmailRecord, EmailStore
from nanobot.gmail.sync import sync_inbox


@tool_parameters(
    tool_parameters_schema(
        action=StringSchema(
            "Gmail action to perform",
            enum=(
                "sync",
                "list",
                "get",
                "draft_reply",
                "send",
                "list_drafts",
                "search",
            ),
        ),
        message_id=StringSchema("Gmail message id"),
        category=StringSchema("Optional local category filter"),
        query=StringSchema("Search string for local mailbox search"),
        limit=IntegerSchema(description="Maximum rows to return", minimum=1, maximum=200),
        offset=IntegerSchema(description="Pagination offset", minimum=0),
        draft_body=StringSchema("Draft body when creating a reply draft"),
        to=StringSchema("Recipient email address for direct sends"),
        subject=StringSchema("Subject line for direct sends"),
        body=StringSchema("Body for direct sends"),
        confirm=StringSchema(
            "Explicit user confirmation text required before sending email",
        ),
        required=["action"],
    )
)
class GmailTool(Tool):
    """Tool to sync, read, draft, and send Gmail messages."""

    name = "gmail"
    description = (
        "Manage Gmail with free local OAuth credentials. "
        "Supports syncing, mailbox search, reading messages, drafting replies, "
        "and direct send with explicit user confirmation."
    )

    def __init__(self):
        self._store: EmailStore | None = None

    @property
    def store(self) -> EmailStore:
        if self._store is None:
            self._store = EmailStore()
        return self._store

    @store.setter
    def store(self, value: EmailStore) -> None:
        self._store = value

    async def execute(self, **kwargs: Any) -> str:
        action = (kwargs.get("action") or "").lower()
        cfg = get_gmail_config()
        if not cfg.enabled:
            return (
                "Error: Gmail is not enabled in config. "
                "Run 'nanobot channels login gmail' after enabling channels.gmail."
            )

        if action == "sync":
            limit = kwargs.get("limit") or 200
            count = await asyncio.to_thread(self._sync, limit)
            return json.dumps({"synced": count}, ensure_ascii=False)

        if action in ("list", "search"):
            category = kwargs.get("category")
            query = kwargs.get("query")
            limit = kwargs.get("limit") or 50
            offset = kwargs.get("offset") or 0
            rows = await asyncio.to_thread(
                self.store.list_emails, category, limit, offset, query
            )
            return json.dumps({"emails": rows}, ensure_ascii=False)

        if action == "get":
            message_id = kwargs.get("message_id")
            if not message_id:
                return "Error: message_id is required"
            email = await asyncio.to_thread(self._get_or_fetch_email, message_id)
            return json.dumps({"email": email}, ensure_ascii=False)

        if action == "draft_reply":
            message_id = kwargs.get("message_id")
            draft_body = kwargs.get("draft_body")
            if not message_id or not draft_body:
                return "Error: message_id and draft_body are required"
            result = await asyncio.to_thread(self._draft_reply, message_id, draft_body)
            return json.dumps(result, ensure_ascii=False)

        if action == "send":
            to_addr = kwargs.get("to")
            subject = kwargs.get("subject") or ""
            body = kwargs.get("body") or ""
            confirm = kwargs.get("confirm")
            if not confirm:
                return "Error: confirm is required before sending"
            if not to_addr:
                return "Error: to is required"
            result = await asyncio.to_thread(self._send_message, to_addr, subject, body)
            return json.dumps(result, ensure_ascii=False)

        if action == "list_drafts":
            drafts = await asyncio.to_thread(self.store.list_drafts)
            return json.dumps({"drafts": drafts}, ensure_ascii=False)

        return f"Error: Unsupported action '{action}'"

    def _sync(self, limit: int) -> int:
        config = get_gmail_config()
        service = build_gmail_service(config)
        return sync_inbox(service, self.store, config, max_results=limit)

    def _get_or_fetch_email(self, message_id: str) -> dict[str, Any] | None:
        email = self.store.get_email(message_id)
        if email:
            return email
        config = get_gmail_config()
        service = build_gmail_service(config)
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
        self.store.upsert_email(record)
        return self.store.get_email(message_id)

    def _draft_reply(self, message_id: str, body: str) -> dict[str, Any]:
        email = self._get_or_fetch_email(message_id)
        if not email:
            return {"error": "message not found"}

        cfg = get_gmail_config()
        service = build_gmail_service(cfg)

        subject = email.get("subject") or ""
        if not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"

        to_addr = parseaddr(email.get("sender") or "")[1] or email.get("sender") or ""
        mime = build_mime_message(
            to_addr=to_addr,
            subject=subject,
            body=body,
            in_reply_to=email.get("message_id_header") or None,
            references=email.get("references") or None,
        )
        draft_body = {"message": {**mime, "threadId": email.get("thread_id")}}
        draft = service.users().drafts().create(userId=cfg.user_id, body=draft_body).execute()
        self.store.save_draft(
            draft_id=draft.get("id", ""),
            message_id=email.get("id", ""),
            thread_id=email.get("thread_id", ""),
            to_addr=to_addr,
            subject=subject,
            body=body,
        )
        return {"draft_id": draft.get("id"), "message_id": email.get("id")}

    def _send_message(self, to_addr: str, subject: str, body: str) -> dict[str, Any]:
        cfg = get_gmail_config()
        service = build_gmail_service(cfg)
        mime = build_mime_message(to_addr=to_addr, subject=subject, body=body)
        response = (
            service.users()
            .messages()
            .send(userId=cfg.user_id, body={"raw": mime["raw"]})
            .execute()
        )
        return {"sent": True, "id": response.get("id")}
