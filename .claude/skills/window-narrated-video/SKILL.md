---
name: window-narrated-video
description: Turn a narration file into a narrated screen-recording of a single macOS app window (e.g. iTerm2, VS Code, a browser), with burned-in captions synced to the narration, optionally composited into a branded slide TEMPLATE (fits the recording inside a white "stage" with a centered pad, fills ${...} text tokens + a camera/avatar photo) and with the background ALTERNATING across the video length via smooth crossfades. Use when the user asks to "record a window", "make a narrated video of this terminal/app", "screen-record just this window with voiceover", "put the recording into a slide/lecture background", "alternate/change backgrounds during the video", "add transitions between backgrounds", "add an intro/outro title slide with fade in/out", or references narrating a lecture/demo over a live app window. Records ONE window region (not the whole screen) by cropping the display capture to the window's bounds. macOS only.
license: MIT
---

# window-narrated-video

Narration text + one on-screen app window → a captioned, narrated `.mp4` of just that window.

**Pipeline (3 mechanical steps + you as orchestrator):**
1. Narration audio — you call the ElevenLabs MCP once per segment (credential-free tool ethos: TTS lives in the session, not in a script).
2. `build-narration.py` — concatenates the segment mp3s with gaps and writes a synced `narration.srt`.
3. `record-window.sh` — reads the target window's bounds, screen-records **only that window** for the narration's length, then muxes narration + burns captions, and opens the result.
4. `compose-stage.py` *(optional)* — instead of a plain window, drop the recording into a branded slide template (fits it inside a white "stage", fills `${...}` text tokens + a camera photo, captions below the stage). See Step 4.
5. `compose-multi-stage.py` *(optional)* — alternate the template background across the video's length (≤4 changes; avatar background only at start + end). See Step 5.

macOS only. Host terminal needs **Screen Recording** permission (System Settings → Privacy & Security → Screen Recording). Without it, capture is 0 frames.

## Inputs to collect

- **Narration**: a file or list of ordered segments. Each segment = one caption line = one TTS call. Break a narrative at clause/scene boundaries; keep each segment one idea. ElevenLabs `<break time="x.xs" />` tags are allowed inside a segment for pacing.
- **Target window**: the app to record (default `iTerm`). The user focuses/arranges that window before recording. Recording captures the window region as it sat at record start — a fixed crop, so the window must not move mid-take.
- **Voice**: `ELEVENLABS_VOICE_ID` env var. If unset, run `mcp__elevenlabs__search_voices` and ask which voice — never fall back to a random default.

## Step 1 — Synthesize each segment (ElevenLabs MCP)

For every segment call `mcp__elevenlabs__text_to_speech` with:
`voice_id`=<resolved>, `model_id: eleven_v3`, `stability: 0.45`, `similarity_boost: 0.85`,
`style: 0.3`, `use_speaker_boost: true`, `speed: 1.0`, `output_format: mp3_44100_128`,
`output_directory: <OUT>/narration`.

`mkdir -p <OUT>/narration` first. Capture each returned file path in segment order.
If TTS returns `401 invalid_api_key`, stop — the MCP reads `ELEVENLABS_API_KEY` from the env, not `.env`; tell the user to export a valid key.

## Step 2 — Assemble audio + captions

Write `<OUT>/segments.json` — an ordered array of `{ "file": "<abs or rel-to-OUT mp3>", "caption": "<on-screen text; use \n for line breaks>" }`. Caption text is what the viewer reads; it need not equal the TTS text verbatim (shorten long segments for the caption).

```
python3 <SKILL>/scripts/build-narration.py <OUT>/segments.json <OUT> [gap=0.6] [lead=0.5]
```
Writes `<OUT>/narration.mp3` (segments + silence gaps) and `<OUT>/narration.srt` (cumulative timings). Prints TOTAL seconds.

## Step 3 — Record window + mux

```
<SKILL>/scripts/record-window.sh \
  --app "iTerm" \
  --narration <OUT>/narration.mp3 \
  --srt <OUT>/narration.srt \
  --out <OUT>/<name>.mp4 \
  [--device 2] [--fontsize 13] [--tail 2]
```
- `--app` — app name for AppleScript `get bounds of front window` (e.g. `iTerm`, `Code`, `Google Chrome`). Or pass `--bounds x,y,w,h` (points) to skip the lookup.
- `--device` — avfoundation screen index (default `2`; run `record-window.sh --list` to see indices — usually "Capture screen 0").
- `--fontsize` — caption font (default `13`). Halve/double to taste.
- `--tail` — extra seconds recorded past narration end (default `2`) so the video isn't cut mid-frame.

The script computes the window crop (rounded to even dimensions for h264), captures `duration(narration)+tail` seconds, muxes the narration audio and burns the SRT with `Alignment=2` (bottom-center), then `open`s the mp4.

## Step 4 — Compose into a presentation template (optional)

To place the recording inside a branded slide template (header, sidebar, camera box, a white
"stage" for the recording) instead of a plain window, use `compose-stage.py`. It bakes text/photo
overlays onto the template PNG, auto-detects the white stage rectangle, **fits the recording INSIDE
the stage with no cropped edges**, and burns captions in the dark band **below** the stage.

```
python3 <SKILL>/scripts/compose-stage.py --config <OUT>/compose.json
```

`compose.json` (all coords in the TEMPLATE's native pixels — read them off the PNG once):
```jsonc
{
  "background": "template.png",           // the slide template with a white stage area
  "recording":  "screen_win.mp4",
  "narration":  "narration.mp3",
  "srt":        "narration.srt",
  "out":        "final.mp4",
  "out_width":  1920,                      // final width; height follows the template aspect
  "fit":        "inside",                  // "inside" = letterbox, never crops; "cover" = fills, crops edges
  "stage_pad":  5,                         // % inset on every stage edge (1-15, default 5); centers the recording
  "caption":    { "place": "below", "size_px": 34, "color": "FFFFFF", "outline": 2 },
  "overlays": [                            // optional: fill ${...} template tokens + drop a photo in
    { "type":"text",  "cover":[x0,y0,x1,y1], "pos":[x,y],   "text":"COURSE INTRODUCTION",
      "font":"arial_narrow_bold", "size":150, "color":[255,255,255] },
    { "type":"text",  "cover":[x0,y0,x1,y1], "right":[x,y], "text":"LECTURE 0",
      "font":"menlo", "size":46, "color":[99,208,79], "track":8 },
    { "type":"image", "box":[x0,y0,x1,y1], "path":"photo.png", "fit":"cover" }
  ]
}
```
- **Stage auto-detect**: the widest solid-white rectangle. Override with `"stage":[x,y,w,h]` if needed.
- **`stage_pad`** insets the recording by that % on every stage edge (1-15, default 5) and centers it,
  so the recording keeps its aspect ratio (never stretched) with even breathing room inside the stage.
- **`cover`** on a text overlay first paints over the old `${TOKEN}` with the template's dominant
  background color (whites/greens excluded from that estimate), then draws the new text. Override the
  fill per-overlay with `"bg":[r,g,b]`. `right:[x,y]` right-aligns to x; `track` adds letter-spacing.
- **image** overlay cover-fits a photo into a box (e.g. a webcam/camera box) inside its border.
- **Fonts**: `arial_narrow_bold`, `arial_bold`, `menlo`, `helvetica` (or pass a full font path).
- **Caption placement**: `"below"` sits in the band under the stage (clear of the recording);
  `"stage-bottom"` overlays the recording near the stage bottom. libass margins are converted from
  pixels internally (PlayResX≈384 / PlayResY≈288), so give sizes in real pixels via `size_px`.
- Worked example configs live in `examples/` (`segments.json`, `compose.json`) — copy one next to
  your own recording/narration and adjust the relative paths.

## Step 5 — Alternate backgrounds across the video (optional)

To make the **background change over the video's length** (while the same recording stays
composited in each stage and captions stay continuous), use `compose-multi-stage.py`. It reuses
`compose-stage.py`'s helpers and renders one per-segment clip per background, then concatenates.

```
python3 <SKILL>/scripts/compose-multi-stage.py --config <OUT>/multi-compose.json
```

**Three hard rules — enforced in code (violations exit non-zero with a clear message):**
1. **At most 4 background changes** (≤ 5 segments total).
2. The **first AND last** segment MUST use the **avatar background**; every **middle** segment MUST NOT.
3. (consequence of 2) the avatar — the photo in the camera box — is only visible at the **start and end**.

`multi-compose.json` reuses the shared fields (`recording`, `narration`, `srt`, `out`, `out_width`,
`fit`, `stage_pad`, `caption`) plus:
```jsonc
{
  "avatar_background": "../../docs/backgrounds/stage-bg.png",  // the ONLY background with the avatar box
  "boundaries": [30.6, 61.2],          // optional: N-1 cut times (s); omit => even split of narration
  "intro": { "image":"intro-slide.png", "duration":2, "fade":0.5 },   // optional bookend, fades through black
  "outro": { "image":"outro-slide.png", "duration":2, "fade":0.5 },   // optional bookend, fades through black
  "segments": [                        // ordered; each = { background, overlays[] } (same overlay spec as Step 4)
    { "background": "../../docs/backgrounds/stage-bg.png",   "overlays": [ /* avatar overlays */ ] },
    { "background": "../../docs/backgrounds/stage-bg-3.png", "overlays": [] },
    { "background": "../../docs/backgrounds/stage-bg.png",   "overlays": [ /* avatar overlays */ ] }
  ]
}
```
- Only backgrounds that HAVE a white stage can hold the recording. In `docs/backgrounds/`,
  `stage-bg.png` (avatar), `stage-bg-3/4/5/7.png` have stages; `stage-bg-2.png` / `stage-bg-6.png`
  are title/section cards (no stage) — don't use them as recording segments.
- **`intro` / `outro`** (optional): a 2s title/closing slide (any styled PNG) fading in/out through
  black; the main video's edges are also faded to black so every seam is a clean dissolve. Generate
  the slides in your template style (e.g. via an image model) — see `docs/backgrounds/intro-slide.png`.
- Worked example: `examples/multi-compose.json` → intro + `[avatar, stage-bg-3, avatar]` + outro.
  Intermediate clips land in `<OUT>/_multi_work/`.

## Notes / gotchas

- **Fixed crop**: the window is captured where it sat at record start. Moving/resizing it mid-take breaks the framing.
- **Retina/scale**: the script derives the pixel/point scale from the display; on 1:1 displays crop == points, on 2x Retina it multiplies. Verify the first output; adjust `--bounds` if a menubar/titlebar offset is off.
- **Whole screen leaks**: this skill deliberately crops to one window so the rest of the desktop is never in frame — do not fall back to full-screen capture unless the user asks.
- **No-driving**: this records the window *as-is*; it does not type into or click the app. For a driven walkthrough use feat-video's `record-desktop` instead.
- Reuse across runs: narration + srt are independent of the capture, so re-record (moved window, wrong content) without re-synthesizing — just rerun Step 3.
