# Merge Memory

## Current Branch Goal

- Merge the local Gmail and memory work onto the much newer upstream runtime and web UI.
- Preserve free/local-first defaults wherever possible.
- Add practical browser/computer-use capability without introducing paid-only dependencies.

## Important Decisions

- Upstream `origin/main` already contributes the large refactor, web UI, richer tool system, local model support, and many channels.
- Gmail is kept as an additional free OAuth channel and tool on top of the new plugin-style channel architecture.
- Durable memory is exposed as a separate SQLite-backed `memory` tool in addition to existing `MEMORY.md` and Dream consolidation.
- Browser automation is implemented locally with Playwright and a persistent session model inspired by Browser Use and NanoBrowser.

## User-Facing Capabilities Added On Top

- `gmail` tool for sync/search/read/draft/send with explicit send confirmation.
- `memory` tool for structured durable recall.
- `browser` tool for open/navigate/state/click/type/upload/press/wait/extract/screenshot/tabs/switch_tab/close.
- CLI helpers: `nanobot gmail ...` and `nanobot browser ...`.

## Research Notes

- Browser Use emphasizes a persistent browser session with element indexing, typed actions, and screenshots.
- NanoBrowser emphasizes local-first automation, natural-language control, and interactive browser-side workflows.
- The implementation here borrows the persistent-session and indexed-element ideas, but stays inside nanobot's existing tool architecture.
