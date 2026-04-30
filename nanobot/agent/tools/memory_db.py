"""Tool for persistent memory storage."""

from __future__ import annotations

import json
from typing import Any

from nanobot.agent.tools.base import Tool, tool_parameters
from nanobot.agent.tools.schema import IntegerSchema, StringSchema, tool_parameters_schema
from nanobot.memory.db import MemoryDB


@tool_parameters(
    tool_parameters_schema(
        action=StringSchema(
            "Memory action to perform",
            enum=("remember", "recall", "search", "forget", "list"),
        ),
        key=StringSchema("Memory key"),
        value=StringSchema("Memory value"),
        tags=StringSchema("Optional comma-separated tags"),
        query=StringSchema("Search text"),
        limit=IntegerSchema(description="Result limit", minimum=1, maximum=200),
        required=["action"],
    )
)
class MemoryDBTool(Tool):
    name = "memory"
    description = (
        "Store and recall durable facts in a local SQLite database. "
        "Useful for explicit long-term memory outside MEMORY.md."
    )

    def __init__(self):
        self._db: MemoryDB | None = None

    @property
    def db(self) -> MemoryDB:
        if self._db is None:
            self._db = MemoryDB()
        return self._db

    @db.setter
    def db(self, value: MemoryDB) -> None:
        self._db = value

    async def execute(self, **kwargs: Any) -> str:
        action = (kwargs.get("action") or "").lower()
        if action == "remember":
            key = kwargs.get("key")
            value = kwargs.get("value")
            if not key or value is None:
                return "Error: key and value are required"
            tags = kwargs.get("tags", "")
            self.db.remember(key, value, tags)
            return "OK"
        if action == "recall":
            key = kwargs.get("key")
            if not key:
                return "Error: key is required"
            item = self.db.recall(key)
            return json.dumps(item or {}, ensure_ascii=False)
        if action == "search":
            query = kwargs.get("query")
            if not query:
                return "Error: query is required"
            limit = kwargs.get("limit") or 10
            items = self.db.search(query, limit)
            return json.dumps({"items": items}, ensure_ascii=False)
        if action == "forget":
            key = kwargs.get("key")
            if not key:
                return "Error: key is required"
            removed = self.db.forget(key)
            return json.dumps({"removed": removed}, ensure_ascii=False)
        if action == "list":
            limit = kwargs.get("limit") or 50
            items = self.db.list_all(limit)
            return json.dumps({"items": items}, ensure_ascii=False)
        return f"Error: Unsupported action '{action}'"
