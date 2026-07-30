# TechSpec: Feature Video Recorder

## Executive Summary

`feature-video-recorder` is a standalone Node/TypeScript CLI, git-untracked, with two responsibilities: drive a browser through a URL + step list with human-paced motion while recording video, and mux a caller-supplied narration audio track plus step-synced captions onto that recording into a final mp4.

It has no AI or credential logic of its own. The orchestrating Claude Code session writes the narration script (from each step's `note`) and synthesizes the voice track via the **ElevenLabs MCP**; the tool only records and assembles. This keeps the tool credential-free and simple.

> Supersedes the original JIRA/BDD proof-runner spec. ADR-001..003 are Superseded; ADR-004 still applies.

## System Architecture

- **`record-steps` (Phase 1, `src/record-steps.ts`)** — launches Chromium via `@playwright/test`'s `chromium` (no test runner, no `playwright-bdd`), navigates to `--url`, executes each step from the steps JSON, recording video with `recordVideo`. Human pacing: `slowMo`, hover-then-click, `pressSequentially` typing delay, `scrollIntoViewIfNeeded`, and an inter-step pause. Emits `RecordResult` JSON on stdout. Exit 0 on all-steps-pass, non-zero on a failed step (video still produced).
- **`assemble-video` (Phase 2, `src/assemble-video.ts`)** — given video + audio + timeline JSON, writes an SRT from the timeline, burns it in via ffmpeg's `subtitles` filter and mixes the audio (`fluent-ffmpeg`/`ffmpeg-static`), writing the final mp4. Independent of Phase 1 internals — file paths only.
- **`src/steps.ts`** — step schema + validating loader. **`src/timeline.ts`** — shared `RecordResult` / `TimelineEntry` types.
- **Orchestrator (Claude Code session, not in this codebase)** — invokes `record-steps`, reads the actual `outcome` + `note`s, drafts narration, calls ElevenLabs MCP `text_to_speech`, invokes `assemble-video`.

Data flows one direction: steps → recording + timeline → narration text → audio file → final mux. The two phases communicate only through file paths, the JSON timeline, and exit codes.

## Implementation Design

### Core Interfaces

```ts
// steps.ts
export type Step =
  | { action: 'goto'; url: string; note: string }
  | { action: 'click'; selector: string; note: string }
  | { action: 'type'; selector: string; text: string; note: string }
  | { action: 'wait'; ms?: number; selector?: string; note: string }
  | { action: 'assert'; selector: string; text?: string; note: string };
```

```ts
// timeline.ts
export interface TimelineEntry { index: number; note: string; startMs: number; endMs: number; }
export interface RecordResult {
  outcome: 'passed' | 'failed';
  videoPath: string;
  durationMs: number;
  timeline: TimelineEntry[];
  errorSummary?: string;
}
```

```ts
// assemble-video.ts
export interface AssembleVideoInput { videoPath: string; audioPath: string; timeline: TimelineEntry[]; outputPath: string; }
export function assembleVideo(input: AssembleVideoInput): Promise<{ outputPath: string }>;
```

### CLI Interface

| Command | Arguments | Output |
|---|---|---|
| `npm run record-steps -- --url <url> --steps <file> [--out <dir>] [--slowmo <ms>] [--pause <ms>] [--typedelay <ms>]` | Start URL (overrides steps-file `url`), steps JSON path, optional pacing knobs | `RecordResult` JSON on stdout; exit 0 on pass, non-zero on a failed step (video produced either way) |
| `npm run assemble-video -- --video <path> --audio <path> --timeline <record-result.json> --out <path>` | Recording, narration audio, timeline JSON, output path | `{ outputPath }` JSON on stdout; non-zero exit on muxing failure |

## Testing Approach

- **Unit / smoke:** `test/scaffold.test.ts` asserts the toolchain runs and `ffmpeg-static` resolves to a real binary.
- **Manual end-to-end (verified during build):** `record-steps` against a self-contained page produced a non-empty `.webm` + correct timeline; `assemble-video` with a stand-in audio track produced a non-empty mp4 with burned-in, timeline-synced captions. No CI wiring — this is a manually-triggered local tool.

## Known Risks

- **ffmpeg-static binary compatibility** — verified resolving on this environment via the scaffold test.
- **Selector brittleness** — steps reference live-DOM selectors; a changed UI breaks a step (fails loudly with `errorSummary`, video still produced).
- **Caption/outcome mismatch** — the orchestrator must read the actual `outcome` before drafting narration, so a "success" narration is never laid over a failed run.

## Architecture Decision Records

- ADR-001..003 — Superseded.
- [ADR-004](adrs/adr-004.md) — own `package.json`; `fluent-ffmpeg` + `ffmpeg-static` for muxing (in force).
