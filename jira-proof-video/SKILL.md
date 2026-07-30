---
name: jira-proof-video
description: Given a JIRA ticket ID, run its BDD scenario against the live local stack and produce a short narrated proof video. Use when the user asks to "create/generate a video" or "prove" a ticket/feature works, or references the bdd-proof-runner tool.
---

# JIRA Proof Video

Turns a JIRA ticket into a short narrated video that proves the feature works, by running
its BDD scenario for real (not mocked) against the local stack, then assembling a video from
the actual Playwright recording plus TTS narration and a caption.

This wraps `apps/e2e-tests/proof-runner/` (an untracked, local-only tool — see `ai-artifacts.md`).
Requires the local stack to actually be running; this skill does not mock anything, by design —
the video's whole value is that it's real proof.

## When a scenario doesn't exist yet

If the ticket has no corresponding BDD scenario (check `apps/e2e-tests/tests/bdd/*.feature` for an
existing `@<topic>` tag), you must implement the feature and write the scenario first — do not
fabricate a demo. This has real implications:
1. Read the ticket's TDD/description for the exact behavior to implement and prove.
2. Check whether a Confluence TDD or ADR governs the feature; follow it.
3. Implement, test, and locally verify the feature (see root `CLAUDE.md`'s
   "Local-first verification" rule for anything touching backend/kong/keycloak).
4. Only then proceed to the steps below.

If real implementation work is required, this stops being a quick video-generation task —
confirm scope with the user before doing a large amount of unplanned engineering work.

## Steps

1. **Fetch the ticket.** `mcp__jira__get_issue` with the ticket key. Use its summary/description
   to ground the narration in the ticket's actual stated goal — don't paraphrase generically.

2. **Locate or write the BDD scenario.**
   - Feature files: `apps/e2e-tests/tests/bdd/*.feature`. Step defs: `apps/e2e-tests/tests/steps/*.steps.ts`.
     Fixtures (provisioning test users/data via the API, not the UI): `apps/e2e-tests/tests/fixtures/*.fixture.ts`.
   - Reuse existing Given/When/Then steps where the wording matches exactly — playwright-bdd
     shares step definitions across all feature files; redefining the same text is a conflict.
   - When a scenario needs a specific data precondition (e.g. "a user flagged to force a password
     change"), add a fixture that provisions it via the backend API directly (see `flaggedUser` /
     `nonAdminUser` in `auth.fixture.ts` for the pattern: provision, `use()`, then clean up in a
     `finally`-equivalent after `use`). Driving admin UI forms just to seed data is slower and
     more brittle than an API-level fixture.
   - **The final step matters for the video, not just the assertion.** If the flow ends in a hard
     navigation (`window.location.href`, not client-side routing), the URL changing is not the
     same moment as the page finishing rendering — add `page.waitForLoadState('networkidle')`
     plus a visible-content assertion after the URL check, or the recording's last frame (which
     gets frozen/held for the rest of the narration) will be a blank transition frame instead of
     the real end state. This is not a bug in the video assembler — it faithfully freezes whatever
     the last captured frame actually was.
   - **Always fill forms and navigate at human pace, never instantly.** An instant `locator.fill()`
     or a bare `locator.click()` looks like a script blitzing through the page on video. Import
     `humanFill(locator, text)` / `humanClick(locator)` from `tests/fixtures/human-pace.ts` and use
     them for every field fill and button click in a step file that a proof video will exercise —
     do not call `.fill()`/`.click()` directly in those steps. The helpers type character-by-character
     and add a small hover/settle beat before clicking, but **only when `playwright.config.proof.ts`
     is active** (gated on the `PROOF_RUN` env var it sets) — they fall back to instant `fill()`/
     `click()` otherwise, so the regular fast `test:bdd` suite is untouched. `playwright.config.proof.ts`
     also sets `launchOptions.slowMo` so every action (not just fills) gets a human-scale pause
     automatically — this needs no per-step code and applies to every present and future scenario
     run through that config. If a step file reused by a proof video still uses raw `.fill()`/
     `.click()`, convert it to the helpers before recording.

3. **Bring up the real local stack** per root `CLAUDE.md`'s startup order (native backend/frontend/
   proxy, or the containerized `docker-compose.yml` stack). If a Podman container already occupies
   a port you need natively (e.g. `app-launcher-security-api` on `:4000`), stop only the specific
   container(s) in conflict — confirm with the user first, since this affects their existing dev
   environment — and leave shared infra (Postgres, Keycloak, Kong) running. If Kong already owns
   `:9000` and you need the plain proxy shim behavior instead, run a scratch copy of
   `tools/local-security-proxy.js` on a free port (e.g. `:9001`) rather than touching Kong's config.

4. **Run the scenario through the proof-runner.**
   ```
   cd apps/e2e-tests
   node node_modules/ts-node/dist/bin.js proof-runner/run-scenario.ts --feature <name>.feature --scenario "<exact scenario title>"
   ```
   - On Windows, prefer this direct-JS-entrypoint invocation over letting the script's internal
     `spawnSync('npx.cmd', ...)` run — it can fail with `'C:\Program' is not recognized` when a
     resolved path contains spaces. If that happens, reproduce its two steps manually instead:
     `node node_modules/playwright-bdd/dist/cli/index.js --config=playwright.config.proof.ts`
     then `node node_modules/@playwright/test/cli.js test --config=playwright.config.proof.ts --grep "<title>"`.
   - This produces `proof-runner/.proof-results/report.json` plus a real `video.webm` per scenario
     (config: `playwright.config.proof.ts`, separate from the regular `playwright.config.bdd.ts`
     so a proof run never clobbers normal test output).
   - If it fails, fix the actual defect (fixture data, selector, timing) and re-run — never edit
     the report or fabricate a passing result.

5. **Write narration and synthesize audio.** Base the script on the ticket's real description and
   the scenario's actual steps/outcome — state what the video is about to show, then what happens.
   Keep it factual; this is proof, not marketing copy. Use `mcp__claude_ai_higgsfield__generate_audio`
   (model `seed_audio`, a `voice_id` from `mcp__claude_ai_higgsfield__list_voices`), poll
   `job_status` with `sync: true`, then download the resulting URL to a local file (the workspace
   is behind corporate TLS inspection — see the `project-corp-ca-npm` memory — download with
   `NODE_OPTIONS=--use-system-ca`, and pass the destination path as an argv value, not embedded in
   a template string, to avoid backslash-escaping corruption on Windows).

6. **Assemble the video, writing straight to `apps/e2e-tests/output/`.** This is the standing
   output location for every proof video — never assemble into a scratchpad/temp directory and
   deliver from there; the scratchpad is session-scoped and gets cleaned up, `output/` persists.
   `output/` is gitignored (regenerable, never committed), so create it if it doesn't exist yet.
   Name the file after the ticket, kebab-case (e.g. `al-491-force-password-change-proof.mp4`).
   ```
   node node_modules/ts-node/dist/bin.js proof-runner/assemble-video.ts --video <video.webm> --audio <narration> --captions <text-or-file> --out apps/e2e-tests/output/<ticket-kebab>-proof.mp4
   ```
   Handles whichever stream is longer (silence-pads short audio and caps at the video's natural
   end; holds the video's last frame for the gap when audio is longer) and burns in the caption.

7. **Verify by extracting real frames — never claim success from exit codes alone.** Use
   `ffmpeg-static` (bundled here) to pull frames at a few timestamps spanning the whole clip
   (early/mid/near-end and the held tail), and actually look at them:
   ```
   node -e "const f=require('ffmpeg-static');const {spawnSync}=require('child_process');spawnSync(f,['-y','-ss','<seconds>','-i','<video>','-update','1','-frames:v','1','<out.png>'])"
   ```
   Confirm the expected UI states appear (the actual feature screen, not a blank/transition frame)
   before delivering. If the held/tail frame is blank, that is real signal that the *scenario's
   last step* ends mid-navigation (see step 2's note) — fix the step, not the assembler.

8. **Deliver the video** via the file-send mechanism available in the host environment (e.g.
   `SendUserFile` in Claude Code), with a caption describing what it proves.

## What this skill does not do

- Does not mock the backend, Keycloak, or Kong — the scenario runs for real. A scenario that only
  passes against mocks does not belong in this pipeline.
- Does not silently substitute a "close enough" scenario when the ticket has no BDD coverage —
  see "When a scenario doesn't exist yet" above.
- Does not commit anything under `apps/e2e-tests/proof-runner/.proof-results/` or
  `apps/e2e-tests/output/` — both are gitignored, regenerable output, not deliverables to
  version control.
- Does not write the final video anywhere other than `apps/e2e-tests/output/` (see step 6) —
  not a scratchpad, not a system temp directory.
