# PRD: Feature Video Recorder

## Overview

A personal, local-only developer tool that turns a **URL plus a step-by-step instruction list** into a short **narrated feature-presentation video**. Given a starting URL and an ordered list of steps, the tool drives a real browser through those steps with smooth, human-paced motion, records the run, and produces a single mp4 with burned-in captions and spoken narration.

It exists to make "show this feature working" cheap: instead of manually screen-recording a walkthrough and re-recording every time the flow changes, a developer describes the steps once and regenerates the video on demand.

This is a personal developer utility, not a product feature — it lives outside all tracked repositories in this workspace and is not part of any CI pipeline.

> History: this tool began as a JIRA-ticket → BDD-scenario proof-runner. That scope is superseded; it now records arbitrary URL + step flows for feature presentations. See ADR-001..003 (Superseded).

## Goals

- Reduce producing a feature walkthrough video from a manual screen recording to a single command over a step list.
- Keep motion natural — the recording should look like a person clicking through, not instant jumps.
- Be reusable across any URL and any flow without code changes — a step-file shape, not a script per feature.
- Keep narration and on-screen captions in sync with the actual steps executed.

## User Stories

- As a developer, I want to describe a flow as steps and get a smooth narrated video, so I can share how a feature works without recording it by hand.
- As a developer, I want the video produced even if a step fails, so I can see exactly where the flow broke.
- As a developer reusing the tool later, I want to point it at a new URL + step file without reconfiguring anything.

## Core Features

1. **Human-paced browser recording** — runs the given steps against the URL via Playwright Chromium with easing pauses, realistic typing, hover-before-click, and smooth scrolling; records the whole run to video.
2. **Step-driven captions + narration** — each step carries a human-readable `note`; the tool emits a per-step timeline so captions (and the orchestrator's narration script) line up with what happens on screen.
3. **Narrated video assembly** — muxes the recording with a narration audio track (synthesized via ElevenLabs MCP by the orchestrating Claude session) and burned-in captions into one mp4.
4. **Failure-mode recording** — if a step fails, the video is still produced and the timeline marks where it stopped.
5. **Local output** — the final mp4 is written to a local `output/` folder; no upload or external delivery.

## User Experience

1. Developer writes a steps JSON file (URL + ordered steps, each with a `note`).
2. Runs `record-steps` → gets a recorded video + timeline JSON.
3. The orchestrating Claude session drafts narration from the notes, synthesizes audio via ElevenLabs MCP.
4. Runs `assemble-video` → final narrated, captioned mp4 in `output/`.

No UI beyond the command line.

## Technical Constraints

- Browser automation via Playwright (`@playwright/test`'s Chromium), launched directly — no test runner, no BDD.
- Narration audio via the **ElevenLabs MCP** `text_to_speech`, called by the orchestrating Claude Code session, not by this tool.
- Muxing via `fluent-ffmpeg` + `ffmpeg-static` (ADR-004).
- Credential-free: no API keys in this codebase.
- Lives entirely outside all git-tracked repositories in this workspace.

## Non-Goals

- Automatic step discovery / recording of user actions into a step file (steps are authored by the developer).
- Uploading or attaching the video anywhere.
- Advanced polish (zoom/pan transitions, multiple voices, background music) — captions + a single narration voice only.
- CI/pipeline integration — manually-triggered local tool.

## Phased Rollout

- **MVP (Phase 1):** record a URL + step list with human-paced motion; emit timeline; assemble one mp4 with synced captions + ElevenLabs narration, for both pass and fail outcomes.
- **Phase 2:** intro/outro cards, consistent styling, optional transitions.
- **Phase 3:** author steps by recording interactions instead of hand-writing JSON.

## Success Metrics

- Time from "flow described" to "video in hand" stays low enough that the developer reaches for the tool.
- Videos are an accurate, smooth representation of the real browser run.

## Architecture Decision Records

- ADR-001..003 — Superseded (JIRA/BDD/e2e-tests framing no longer applies).
- [ADR-004](adrs/adr-004.md) — own `package.json`; `fluent-ffmpeg` + `ffmpeg-static` for muxing (still in force).
