import asyncio
import json

from nanobot.agent.tools.memory_db import MemoryDBTool
from nanobot.memory.db import MemoryDB


def test_memory_tool_remember_and_recall(tmp_path) -> None:
    tool = MemoryDBTool()
    assert tool._db is None
    tool.db = MemoryDB(tmp_path / "memory.db")

    assert asyncio.run(tool.execute(action="remember", key="project", value="nanobot")) == "OK"

    payload = json.loads(asyncio.run(tool.execute(action="recall", key="project")))
    assert payload["value"] == "nanobot"


def test_memory_tool_search_returns_rows(tmp_path) -> None:
    tool = MemoryDBTool()
    tool.db = MemoryDB(tmp_path / "memory.db")
    asyncio.run(tool.execute(action="remember", key="browser", value="playwright", tags="web"))

    payload = json.loads(asyncio.run(tool.execute(action="search", query="play")))
    assert payload["items"][0]["key"] == "browser"
