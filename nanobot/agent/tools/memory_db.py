"""Tool for persistent memory storage."""

from __future__ import annotations

import json
from typing import Any

from nanobot.agent.tools.base import Tool
from nanobot.memory.db import MemoryDB


class MemoryDBTool(Tool):
    def __init__(self):
        self.db = MemoryDB()

    @property
    def name(self) -> str:
        return "memory"

    @property
    def description(self) -> str:
        return "Store and recall permanent information in a separate memory database."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["remember", "recall", "search", "forget", "list"],
                },
                "key": {"type": "string"},
                "value": {"type": "string"},
                "tags": {"type": "string"},
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200},
            },
            "required": ["action"],
        }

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
            return json.dumps(item or {})
        if action == "search":
            query = kwargs.get("query")
            if not query:
                return "Error: query is required"
            limit = kwargs.get("limit") or 10
            items = self.db.search(query, limit)
            return json.dumps({"items": items})
        if action == "forget":
            key = kwargs.get("key")
            if not key:
                return "Error: key is required"
            removed = self.db.forget(key)
            return json.dumps({"removed": removed})
        if action == "list":
            limit = kwargs.get("limit") or 50
            items = self.db.list_all(limit)
            return json.dumps({"items": items})
        return f"Error: Unsupported action '{action}'"
