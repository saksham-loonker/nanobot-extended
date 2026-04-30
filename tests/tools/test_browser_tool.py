import asyncio
import json

from nanobot.agent.tools.browser import BrowserTool


class _FakeLocator:
    async def scroll_into_view_if_needed(self, timeout=None):
        return None

    async def click(self, timeout=None):
        return None

    async def fill(self, text, timeout=None):
        self.text = text
        return None

    async def set_input_files(self, file_path, timeout=None):
        self.file_path = file_path
        return None


class _FakeKeyboard:
    async def press(self, key):
        self.key = key
        return None

    async def type(self, text):
        self.text = text
        return None


class _FakePage:
    def __init__(self):
        self.url = "https://example.com"
        self.keyboard = _FakeKeyboard()
        self._locator = _FakeLocator()

    async def title(self):
        return "Example"

    async def goto(self, url, wait_until=None, timeout=None):
        self.url = url
        return None

    async def evaluate(self, script):
        return [{"index": 0, "xpath": "/html/body/button[1]", "text": "Go"}]

    def locator(self, selector):
        return self._locator

    async def screenshot(self, path, full_page=True):
        return None


class _FakeContext:
    def __init__(self, page):
        self.pages = [page]


class _FakeRuntime:
    def __init__(self):
        self.page = _FakePage()
        self.context = _FakeContext(self.page)
        self.elements = []


class _FakeManager:
    def __init__(self):
        self.runtime = _FakeRuntime()
        self.closed = []

    async def ensure(self, key, **kwargs):
        self.key = key
        self.kwargs = kwargs
        return self.runtime

    async def close(self, key):
        self.closed.append(key)

    async def close_all(self):
        return None


def test_browser_tool_state_returns_elements(tmp_path) -> None:
    tool = BrowserTool(tmp_path)
    tool._manager = _FakeManager()
    tool.set_context("cli", "direct")

    payload = json.loads(asyncio.run(tool.execute(action="state")))
    assert payload["title"] == "Example"
    assert payload["elements"][0]["text"] == "Go"


def test_browser_tool_close_delegates_to_manager(tmp_path) -> None:
    tool = BrowserTool(tmp_path)
    fake = _FakeManager()
    tool._manager = fake
    tool.set_context("cli", "direct")

    payload = json.loads(asyncio.run(tool.execute(action="close")))
    assert payload["closed"] is True
    assert fake.closed == ["cli:direct"]


def test_browser_tool_rejects_upload_outside_allowed_dir(tmp_path) -> None:
    workspace = tmp_path / "workspace"
    outside = tmp_path / "outside.txt"
    workspace.mkdir()
    outside.write_text("secret", encoding="utf-8")

    tool = BrowserTool(workspace, allowed_dir=workspace)
    fake = _FakeManager()
    tool._manager = fake

    result = asyncio.run(tool.execute(action="type", index=0, file_path=str(outside)))

    assert result.startswith("Error:")
    assert "outside allowed directory" in result
    assert not hasattr(fake, "key")


def test_browser_tool_rejects_storage_state_outside_allowed_dir(tmp_path) -> None:
    workspace = tmp_path / "workspace"
    outside = tmp_path / "state.json"
    workspace.mkdir()
    outside.write_text("{}", encoding="utf-8")
    fake = _FakeManager()

    tool = BrowserTool(workspace, allowed_dir=workspace)
    tool._manager = fake

    result = asyncio.run(tool.execute(action="state", storage_state_path=str(outside)))

    assert result.startswith("Error:")
    assert "outside allowed directory" in result
    assert not hasattr(fake, "key")
