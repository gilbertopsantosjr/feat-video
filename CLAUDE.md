# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`feature-video-recorder` — a personal, git-untracked developer CLI that turns **a step list into a short narrated feature-presentation video**, with two capture backends:

- **Browser** (`record-steps`) — drives a real Chromium browser through a URL + steps with human-paced motion. Cross-platform.
- **Desktop app** (`record-desktop`, macOS only) — screen-records via ffmpeg avfoundation while driving any native app (Terminal, VS Code, …) through steps with human-paced keystrokes/clicks via macOS System Events (`osascript`).

Both emit the same `RecordResult` (video path + per-step timeline), then `assemble-video` muxes a narration audio track + burned-in captions (synced to the steps) into one mp4.

The tool is credential-free and makes no AI/TTS calls of its own. Narration audio is synthesized by the **orchestrating Claude Code session** via the **ElevenLabs MCP** (`elevenlabs` server in `.mcp.json`, `text_to_speech`); the tool only records and assembles.

## Commands

```bash
npm run typecheck              # tsc -p tsconfig.json (noEmit, strict)
npm test                       # node:test suite via ts-node (test/**/*.test.ts)

# Phase 1a — record a browser run (cross-platform)
npm run record-steps -- --url <url> --steps <steps.json> [--out <dir>] [--slowmo <ms>] [--pause <ms>] [--typedelay <ms>]

# Phase 1b — record a desktop-app run (macOS only)
npm run record-desktop -- --steps <desktop-steps.json> [--out <dir>] [--device <idx>] [--fps <n>] [--list]

# Phase 2 — mux narration audio + synced captions into the final mp4 (both backends)
npm run assemble-video -- --video <path> --audio <path> --timeline <record-result.json> --out output/<name>.mp4
```

`record-desktop --list` prints avfoundation device indices; `--device 1` is usually "Capture screen 0".

Run a single test: `node --require ts-node/register --test test/scaffold.test.ts`

`record-steps` prints a `RecordResult` JSON on stdout (video path + per-step timeline) and exits non-zero on a failed step — **but the video is always produced** either way. Feed that same JSON to `assemble-video --timeline` so captions line up with what happened on screen.

## Architecture

Two mechanical phases + an external orchestrator. **All narration intelligence lives in the driving Claude Code session, not this codebase.**

- **`src/record-steps.ts` (Phase 1)** — launches Chromium (`@playwright/test`'s `chromium`, no test runner, no BDD), navigates to `--url`, runs each step. Motion is deliberately human: `slowMo`, hover-before-click, `pressSequentially` typing delay, scroll-into-view, and a pause between steps. Records video via `recordVideo`; emits `RecordResult` (video path, duration, per-step timeline) as JSON.
- **`src/assemble-video.ts` (Phase 2)** — takes video + audio + the timeline JSON, writes an SRT from the timeline, burns captions in via ffmpeg's `subtitles` filter and mixes the audio track (`fluent-ffmpeg` / `ffmpeg-static`), writing the final mp4. Independent of Phase 1 — it consumes file paths only.
- **`src/record-desktop.ts` (Phase 1b, macOS)** — spawns ffmpeg avfoundation screen capture, drives the app via `osascript` System Events (human-paced typing char-by-char with `delay`, key chords, clicks at coords), then stops ffmpeg **cleanly** (writes `q` on stdin and waits for the real `close`) so the mp4 moov atom is finalized — a killed/truncated capture has no moov and is unplayable. Capture is downscaled to ~720p and normalized to a constant fps (raw Retina frames have broken timing). Emits the same `RecordResult`, so `assemble-video` handles it unchanged.
- **`src/steps.ts` / `src/desktop-steps.ts`** — the browser and desktop step schemas + validating loaders. **`src/timeline.ts`** — the `RecordResult` / `TimelineEntry` shapes shared across phases.
- **Orchestrator (the Claude Code session — NOT in this repo)** — writes the narration script from each step's `note`, calls ElevenLabs MCP to synthesize audio, then invokes `assemble-video` with the audio path.

The two phases never share in-process state — they communicate only through **file paths, a JSON timeline, and exit codes**.

## Step schema

Steps come from a JSON file: `{ "url"?, "steps": [ ... ] }` (CLI `--url` overrides the file's `url`). Each step has an `action` and a **required `note`** (the human-readable line used for both caption and narration):

- `goto` (`url`), `click` (`selector`), `type` (`selector`, `text`), `wait` (`ms?` or `selector?`), `assert` (`selector`, `text?`).

See `examples/steps.example.json`. The same tool works for any URL + steps with no code change.

## Constraints / conventions

- Credential-free: no API keys or TTS calls in this codebase (ElevenLabs is called by the orchestrating session).
- Own standalone `package.json` + `fluent-ffmpeg`/`ffmpeg-static` for muxing (ADR-004, still in force).
- `playwright.config.proof.ts` is retained only as optional standalone `playwright test` defaults; the `record-steps` CLI is the real entry point and does not use it.
- Strict TS, `noEmit`; keep `npm run typecheck` green and the file-paths-only boundary between phases.

## Environment notes

- Chromium is provided by Playwright's browser cache; `ffmpeg-static` supplies the ffmpeg binary (the scaffold test asserts it resolves).
- If steps target a local app, bring that app up first; `--url` (or the steps file `url`) points at it.
- **`record-desktop` needs macOS permissions** granted to the host terminal app: **Screen Recording** (System Settings → Privacy & Security → Screen Recording) for capture, and **Accessibility** for System Events input. Without Screen Recording, ffmpeg captures zero frames and the recorder fails loud with a 0-byte-video error — this is an OS gate, not a code bug.
- **ElevenLabs key**: the `elevenlabs` MCP server reads `ELEVENLABS_API_KEY` from the environment (`.mcp.json` expands `${ELEVENLABS_API_KEY}`), NOT from `.env`. If TTS returns 401 `invalid_api_key`, export a valid key into the session/MCP environment. macOS `say` is a usable local stand-in for narration when ElevenLabs is unavailable.
- History: this project began as a JIRA→BDD proof-runner. That framing is superseded — see `adrs/` (ADR-001..003 marked Superseded; ADR-004 still applies) and `PRD.md` / `TECHSPEC.md`.
