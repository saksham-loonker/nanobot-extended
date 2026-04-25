import asyncio

import pytest

from nanobot.agent.tools.message import MessageTool


def test_message_tool_returns_error_when_no_target_context() -> None:
    tool = MessageTool()
    result = asyncio.run(tool.execute(content="test"))
    assert result == "Error: No target channel/chat specified"


@pytest.mark.parametrize(
    "bad",
    [
        "not a list",
        [["ok"], "row-not-a-list"],
        [["ok", 42]],
        [[None]],
    ],
)
def test_message_tool_rejects_malformed_buttons(bad) -> None:
    """``buttons`` must be ``list[list[str]]``; the tool validates the shape
    up front so a malformed LLM payload errors visibly instead of slipping
    into the channel layer where Telegram would silently reject the frame."""
    tool = MessageTool()
    result = asyncio.run(tool.execute(
        content="hi", channel="telegram", chat_id="1", buttons=bad,
    ))
    assert result == "Error: buttons must be a list of list of strings"


def test_message_tool_merges_metadata_with_message_id() -> None:
    sent = {}

    async def _send(msg):
        sent["msg"] = msg

    tool = MessageTool(send_callback=_send)
    tool.set_context("email", "user@example.com", "msg-1")

    result = asyncio.run(tool.execute(
        content="hi",
        metadata={"subject": "Test"},
    ))

    assert result == "Message sent to email:user@example.com"
    assert sent["msg"].metadata["message_id"] == "msg-1"
    assert sent["msg"].metadata["subject"] == "Test"
