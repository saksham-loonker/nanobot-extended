"""Persistent browser automation tool inspired by Browser Use and NanoBrowser."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger

from nanobot.agent.tools.base import Tool, tool_parameters
from nanobot.agent.tools.filesystem import _resolve_path
from nanobot.agent.tools.schema import (
    BooleanSchema,
    IntegerSchema,
    StringSchema,
    tool_parameters_schema,
)
from nanobot.utils.helpers import ensure_dir, safe_filename, timestamp

_ELEMENTS_JS = r"""
() => {
  const isVisible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = window.getComputedStyle(el);
    return (
      rect.width > 0 &&
      rect.height > 0 &&
      style.visibility !== "hidden" &&
      style.display !== "none"
    );
  };
  const toXPath = (el) => {
    if (!el || el.nodeType !== 1) return "";
    if (el.id) return `//*[@id=${JSON.stringify(el.id)}]`;
    const parts = [];
    while (el && el.nodeType === 1) {
      let index = 1;
      let sibling = el.previousElementSibling;
      while (sibling) {
        if (sibling.nodeName === el.nodeName) index += 1;
        sibling = sibling.previousElementSibling;
      }
      parts.unshift(`${el.nodeName.toLowerCase()}[${index}]`);
      el = el.parentElement;
    }
    return "/" + parts.join("/");
  };
  const nodes = Array.from(
    document.querySelectorAll(
      'a[href], button, input:not([type="hidden"]), textarea, select, [role="button"], [role="link"], [contenteditable="true"], [onclick], [tabindex]'
    )
  );
  const seen = new Set();
  const items = [];
  for (const el of nodes) {
    if (!isVisible(el)) continue;
    const xpath = toXPath(el);
    if (!xpath || seen.has(xpath)) continue;
    seen.add(xpath);
    items.push({
      xpath,
      tag: (el.tagName || "").toLowerCase(),
      role: el.getAttribute("role") || "",
      text: ((el.innerText || el.value || el.getAttribute("aria-label") || "").trim()).replace(/\s+/g, " ").slice(0, 200),
      placeholder: (el.getAttribute("placeholder") || "").slice(0, 120),
      href: el.getAttribute("href") || "",
      inputType: el.getAttribute("type") || "",
      value: String(el.value || "").slice(0, 200),
      disabled: !!el.disabled,
    });
    if (items.length >= 200) break;
  }
  return items.map((item, index) => ({ index, ...item }));
}
"""


@dataclass
class BrowserRuntime:
    playwright: Any
    browser: Any
    context: Any
    page: Any
    elements: list[dict[str, Any]] = field(default_factory=list)


class BrowserSessionManager:
    """Keep one persistent browser session per chat/session key."""

    def __init__(self, workspace: Path):
        self.workspace = workspace
        self._sessions: dict[str, BrowserRuntime] = {}

    async def ensure(
        self,
        key: str,
        *,
        headless: bool = True,
        storage_state_path: str | None = None,
    ) -> BrowserRuntime:
        runtime = self._sessions.get(key)
        if runtime is not None:
            return runtime
        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            raise RuntimeError(
                "playwright is not installed. Run 'python -m playwright install chromium'."
            ) from e

        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(headless=headless)
        context_kwargs: dict[str, Any] = {"viewport": {"width": 1440, "height": 960}}
        if storage_state_path:
            state_path = Path(storage_state_path).expanduser()
            if state_path.exists():
                context_kwargs["storage_state"] = str(state_path)
        context = await browser.new_context(**context_kwargs)
        page = await context.new_page()
        runtime = BrowserRuntime(playwright=playwright, browser=browser, context=context, page=page)
        self._sessions[key] = runtime
        return runtime

    async def close(self, key: str) -> None:
        runtime = self._sessions.pop(key, None)
        if runtime is None:
            return
        await runtime.context.close()
        await runtime.browser.close()
        await runtime.playwright.stop()

    async def close_all(self) -> None:
        for key in list(self._sessions):
            try:
                await self.close(key)
            except Exception as e:
                logger.warning("browser session cleanup failed for {}: {}", key, e)


@tool_parameters(
    tool_parameters_schema(
        action=StringSchema(
            "Browser action",
            enum=(
                "open",
                "navigate",
                "state",
                "click",
                "type",
                "press",
                "wait",
                "extract",
                "screenshot",
                "tabs",
                "switch_tab",
                "close",
            ),
        ),
        url=StringSchema("URL to open or navigate to"),
        index=IntegerSchema(description="Element index from the latest state()", minimum=0),
        selector=StringSchema("Optional xpath selector override"),
        text=StringSchema("Text to type"),
        key=StringSchema("Keyboard key to press, e.g. Enter or Tab"),
        headless=BooleanSchema(description="Launch browser headless for this session", default=True),
        timeout_ms=IntegerSchema(description="Action timeout in milliseconds", minimum=100, maximum=120000),
        wait_ms=IntegerSchema(description="Sleep duration for wait action", minimum=0, maximum=120000),
        file_path=StringSchema("Local file path for upload or screenshot target"),
        storage_state_path=StringSchema("Optional Playwright storage state JSON path for authenticated sessions"),
        required=["action"],
    )
)
class BrowserTool(Tool):
    """Persistent browser automation for local computer-use style flows."""

    name = "browser"
    description = (
        "Drive a persistent Chromium session for web tasks: open pages, inspect clickable "
        "elements, click, type, upload files, take screenshots, and switch tabs. "
        "Runs locally with free Playwright."
    )

    @property
    def exclusive(self) -> bool:
        return True

    def __init__(
        self,
        workspace: Path,
        *,
        default_headless: bool = True,
        allowed_dir: Path | None = None,
    ):
        self.workspace = workspace
        self.default_headless = default_headless
        self.allowed_dir = allowed_dir
        self._manager = BrowserSessionManager(workspace)
        self._session_key = "cli:direct"

    def set_context(self, channel: str, chat_id: str, message_id: str | None = None) -> None:
        del message_id
        self._session_key = f"{channel}:{chat_id}"

    async def close_all_sessions(self) -> None:
        await self._manager.close_all()

    async def execute(self, action: str, **kwargs: Any) -> str:
        action = action.lower()
        timeout_ms = int(kwargs.get("timeout_ms") or 15000)
        if action == "close":
            await self._manager.close(self._session_key)
            return json.dumps({"closed": True}, ensure_ascii=False)

        upload_path: Path | None = None
        screenshot_path: Path | None = None
        if action == "type" and kwargs.get("file_path"):
            try:
                upload_path = self._resolve_file_path(kwargs["file_path"])
            except PermissionError as e:
                return f"Error: {e}"
            if not upload_path.is_file():
                return f"Error: file not found: {kwargs['file_path']}"
        if action == "screenshot" and kwargs.get("file_path"):
            try:
                screenshot_path = self._resolve_file_path(kwargs["file_path"])
            except PermissionError as e:
                return f"Error: {e}"

        storage_state_path = kwargs.get("storage_state_path")
        if storage_state_path:
            try:
                storage_state_path = str(self._resolve_file_path(storage_state_path))
            except PermissionError as e:
                return f"Error: {e}"

        runtime = await self._manager.ensure(
            self._session_key,
            headless=bool(kwargs.get("headless", self.default_headless)),
            storage_state_path=storage_state_path,
        )
        page = runtime.page

        if action in {"open", "navigate"}:
            url = kwargs.get("url")
            if not url:
                return "Error: url is required"
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            return await self._state_response(runtime)

        if action == "state":
            return await self._state_response(runtime)

        if action == "click":
            locator = await self._resolve_locator(runtime, kwargs)
            await locator.scroll_into_view_if_needed(timeout=timeout_ms)
            await locator.click(timeout=timeout_ms)
            return await self._state_response(runtime)

        if action == "type":
            locator = await self._resolve_locator(runtime, kwargs)
            file_path = kwargs.get("file_path")
            if file_path:
                await locator.set_input_files(str(upload_path), timeout=timeout_ms)
            else:
                text = kwargs.get("text")
                if text is None:
                    return "Error: text is required"
                await locator.scroll_into_view_if_needed(timeout=timeout_ms)
                try:
                    await locator.fill(text, timeout=timeout_ms)
                except Exception:
                    await locator.click(timeout=timeout_ms)
                    await page.keyboard.type(text)
            return await self._state_response(runtime)

        if action == "press":
            key = kwargs.get("key")
            if not key:
                return "Error: key is required"
            await page.keyboard.press(key)
            return await self._state_response(runtime)

        if action == "wait":
            wait_ms = int(kwargs.get("wait_ms") or 1000)
            await page.wait_for_timeout(wait_ms)
            return await self._state_response(runtime)

        if action == "extract":
            text = await page.locator("body").inner_text(timeout=timeout_ms)
            return json.dumps(
                {
                    "url": page.url,
                    "title": await page.title(),
                    "text": text[:10000],
                },
                ensure_ascii=False,
            )

        if action == "screenshot":
            out_dir = ensure_dir(self.workspace / ".nanobot" / "browser")
            target = kwargs.get("file_path")
            if target:
                path = screenshot_path
            else:
                title = safe_filename((await page.title()) or "page")
                path = out_dir / f"{timestamp().replace(':', '-')}-{title}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=str(path), full_page=True)
            return json.dumps({"path": str(path.resolve()), "url": page.url}, ensure_ascii=False)

        if action == "tabs":
            pages = list(runtime.context.pages)
            return json.dumps(
                {
                    "tabs": [
                        {
                            "index": index,
                            "url": tab.url,
                            "title": await tab.title(),
                            "active": tab == runtime.page,
                        }
                        for index, tab in enumerate(pages)
                    ]
                },
                ensure_ascii=False,
            )

        if action == "switch_tab":
            index = kwargs.get("index")
            if index is None:
                return "Error: index is required"
            pages = list(runtime.context.pages)
            if index < 0 or index >= len(pages):
                return f"Error: tab index {index} is out of range"
            runtime.page = pages[index]
            await runtime.page.bring_to_front()
            return await self._state_response(runtime)

        return f"Error: Unsupported action '{action}'"

    def _resolve_file_path(self, path: str) -> Path:
        return _resolve_path(path, self.workspace, self.allowed_dir)

    async def _state_response(self, runtime: BrowserRuntime) -> str:
        runtime.elements = await runtime.page.evaluate(_ELEMENTS_JS)
        return json.dumps(
            {
                "url": runtime.page.url,
                "title": await runtime.page.title(),
                "elements": runtime.elements,
            },
            ensure_ascii=False,
        )

    async def _resolve_locator(self, runtime: BrowserRuntime, kwargs: dict[str, Any]):
        selector = kwargs.get("selector")
        if selector:
            locator = runtime.page.locator(f"xpath={selector}")
            return getattr(locator, "first", locator)
        index = kwargs.get("index")
        if index is None:
            raise RuntimeError("index or selector is required")
        runtime.elements = await runtime.page.evaluate(_ELEMENTS_JS)
        if index < 0 or index >= len(runtime.elements):
            raise RuntimeError(f"element index {index} is out of range")
        xpath = runtime.elements[index]["xpath"]
        locator = runtime.page.locator(f"xpath={xpath}")
        return getattr(locator, "first", locator)
