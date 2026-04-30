import asyncio
from types import SimpleNamespace

from nanobot.agent.tools.gmail import GmailTool


def test_gmail_tool_disabled_does_not_create_store(monkeypatch) -> None:
    tool = GmailTool()

    monkeypatch.setattr(
        "nanobot.agent.tools.gmail.get_gmail_config",
        lambda: SimpleNamespace(enabled=False),
    )

    result = asyncio.run(tool.execute(action="list"))

    assert result.startswith("Error: Gmail is not enabled")
    assert tool._store is None
