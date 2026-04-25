"""Gmail channel implementation using Gmail API."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from email.utils import parseaddr
from pathlib import Path
from typing import Any

from loguru import logger

from nanobot.bus.events import OutboundMessage
from nanobot.bus.queue import MessageBus
from nanobot.channels.base import BaseChannel
from nanobot.gmail.auth import load_credentials
from nanobot.gmail.categorize import categorize
from nanobot.gmail.config import GmailConfig
from nanobot.gmail.client import build_gmail_service
from nanobot.gmail.compose import build_mime_message
from nanobot.gmail.messages import get_message, list_message_ids, parse_message
from nanobot.gmail.store import EmailRecord, EmailStore


class GmailChannel(BaseChannel):
    """Gmail channel that polls for new emails and drafts replies."""

    name = "gmail"
    display_name = "Gmail"

    @classmethod
    def default_config(cls) -> dict[str, Any]:
        return GmailConfig().model_dump(by_alias=True)

    def __init__(self, config: GmailConfig | dict[str, Any] | None, bus: MessageBus | None):
        parsed = (
            config
            if isinstance(config, GmailConfig)
            else GmailConfig.model_validate(config or {})
        )
        super().__init__(parsed, bus)
        self.config: GmailConfig = parsed
        self._service = None
        self._ui_process = None
        self.store = EmailStore()

    async def login(self, force: bool = False) -> bool:
        """Run the interactive Gmail OAuth flow."""
        try:
            if force:
                token_path = Path(self.config.token_path).expanduser()
                if token_path.exists():
                    token_path.unlink()
            await asyncio.to_thread(
                load_credentials,
                self.config.credentials_path,
                self.config.token_path,
                self.config.client_id,
                self.config.client_secret,
            )
            logger.info("Gmail OAuth completed")
            return True
        except Exception as e:
            logger.error("Gmail login failed: {}", e)
            return False

    async def start(self) -> None:
        """Start polling Gmail and optionally the UI."""
        self._running = True
        self._service = build_gmail_service(self.config)

        if self.config.ui_enabled:
            self._start_ui()

        logger.info("Gmail channel started")

        while self._running:
            try:
                await self._poll_once()
            except Exception as e:
                logger.error(f"Gmail poll error: {e}")
            await asyncio.sleep(self.config.poll_interval_s)

    async def stop(self) -> None:
        self._running = False
        if self._ui_process and self._ui_process.poll() is None:
            self._ui_process.terminate()
        self._ui_process = None

    async def send(self, msg: OutboundMessage) -> None:
        """Send or draft a Gmail message depending on metadata."""
        if not self._service:
            self._service = build_gmail_service(self.config)

        metadata = msg.metadata or {}
        action = metadata.get("action", "draft")
        if metadata.get("send"):
            action = "send"

        await asyncio.to_thread(self._send_or_draft, msg, action)

    async def _poll_once(self) -> None:
        if not self._service:
            return
        ids = await asyncio.to_thread(
            list_message_ids,
            self._service,
            self.config.user_id,
            self.config.query,
            self.config.label_ids,
            20,
        )
        for message_id in ids:
            if self.store.has_message(message_id):
                continue
            msg = await asyncio.to_thread(
                get_message,
                self._service,
                self.config.user_id,
                message_id,
                "full",
            )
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

            sender = parsed.get("from", "")
            sender_email = parseaddr(sender)[1] or sender
            subject = parsed.get("subject", "")
            body = parsed.get("body") or parsed.get("snippet", "")
            content = f"New email from {sender}\nSubject: {subject}\n\n{body}"
            await self._handle_message(
                sender_id=sender_email,
                chat_id=sender_email,
                content=content,
                metadata={
                    "message_id": parsed.get("id"),
                    "thread_id": parsed.get("thread_id"),
                    "subject": subject,
                    "from": sender,
                    "from_email": sender_email,
                    "category": category,
                },
            )

    def _send_or_draft(self, msg: OutboundMessage, action: str) -> None:
        metadata = msg.metadata or {}
        to_addr = msg.chat_id
        subject = metadata.get("subject", "No subject")
        thread_id = metadata.get("thread_id")
        in_reply_to = metadata.get("in_reply_to")
        references = metadata.get("references")

        mime = build_mime_message(
            to_addr=to_addr,
            subject=subject,
            body=msg.content,
            in_reply_to=in_reply_to,
            references=references,
        )

        if action == "send" and metadata.get("confirm"):
            body = {"raw": mime["raw"]}
            if thread_id:
                body["threadId"] = thread_id
            self._service.users().messages().send(userId=self.config.user_id, body=body).execute()
            logger.info(f"Sent Gmail message to {to_addr}")
        else:
            body = {"message": {**mime}}
            if thread_id:
                body["message"]["threadId"] = thread_id
            draft = (
                self._service.users().drafts().create(userId=self.config.user_id, body=body).execute()
            )
            self.store.save_draft(
                draft_id=draft.get("id", ""),
                message_id=metadata.get("message_id", ""),
                thread_id=thread_id or "",
                to_addr=to_addr,
                subject=subject,
                body=msg.content,
            )
            logger.info(f"Drafted Gmail message to {to_addr}")

    def _start_ui(self) -> None:
        ui_path = Path(__file__).resolve().parent.parent / "gmail" / "ui_app.py"
        cmd = [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(ui_path),
            "--server.address",
            self.config.ui_host,
            "--server.port",
            str(self.config.ui_port),
        ]
        try:
            self._ui_process = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            url = f"http://{self.config.ui_host}:{self.config.ui_port}"
            logger.info(f"Gmail UI started on {url}")
            if self.config.ui_auto_open:
                try:
                    import webbrowser

                    webbrowser.open(url)
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"Failed to start Gmail UI: {e}")
