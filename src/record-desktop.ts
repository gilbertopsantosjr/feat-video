import { spawn, execFileSync } from 'node:child_process';
import ffmpegStatic from 'ffmpeg-static';
import { mkdirSync, statSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { loadDesktopSteps, type DesktopStep } from './desktop-steps';
import type { RecordResult, TimelineEntry } from './timeline';

/**
 * macOS-only: records a desktop-app presentation. Captures the screen via ffmpeg's
 * avfoundation input while driving apps (Terminal, VS Code, anything) through steps
 * with human-paced keystrokes/clicks via macOS System Events (osascript). Emits the
 * same RecordResult shape as record-steps, so `assemble-video` handles it unchanged.
 *
 * Requires macOS permissions for the host terminal/app: Screen Recording (capture)
 * and Accessibility (System Events input). Without them, capture is black / input is a no-op.
 */

interface Options {
  stepsPath: string;
  outDir: string;
  device: string; // avfoundation video device index (see `--list`); default 1 = "Capture screen 0"
  fps: number;
  warmupMs: number;
  stepPauseMs: number;
  typeDelayMs: number;
}

function parseArgs(argv: string[]): Options {
  const get = (flag: string): string | undefined => {
    const i = argv.indexOf(flag);
    return i >= 0 ? argv[i + 1] : undefined;
  };
  if (argv.includes('--list')) listDevices();
  const stepsPath = get('--steps');
  if (!stepsPath) {
    throw new Error('Usage: record-desktop --steps <steps.json> [--out <dir>] [--device <idx>] [--fps <n>] [--list]');
  }
  return {
    stepsPath: resolve(stepsPath),
    outDir: resolve(get('--out') ?? 'output/recordings'),
    device: get('--device') ?? '1',
    fps: Number(get('--fps') ?? 25),
    warmupMs: Number(get('--warmup') ?? 1200),
    stepPauseMs: Number(get('--pause') ?? 800),
    typeDelayMs: Number(get('--typedelay') ?? 45),
  };
}

const FFMPEG = ffmpegStatic ?? 'ffmpeg';
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function listDevices(): never {
  try {
    execFileSync(FFMPEG, ['-hide_banner', '-f', 'avfoundation', '-list_devices', 'true', '-i', ''], {
      stdio: 'inherit',
    });
  } catch {
    // ffmpeg exits non-zero after listing devices; that's expected.
  }
  process.exit(0);
}

/** Runs an AppleScript, passing dynamic values as argv to avoid quoting/escaping issues. */
function osa(script: string, args: string[] = []): void {
  execFileSync('osascript', ['-', ...args], { input: script });
}

// Special-key names → AppleScript `key code`. One-character keys use `keystroke` instead.
const KEY_CODES: Record<string, number> = {
  return: 36, enter: 36, tab: 48, space: 49, delete: 51, escape: 53, esc: 53,
  left: 123, right: 124, down: 125, up: 126,
};

function pressKey(key: string, modifiers: string[]): void {
  const using = modifiers.length ? ` using {${modifiers.map((m) => `${m} down`).join(', ')}}` : '';
  if (key.length === 1) {
    osa(`on run argv\ntell application "System Events" to keystroke (item 1 of argv)${using}\nend run`, [key]);
  } else {
    const code = KEY_CODES[key.toLowerCase()];
    if (code === undefined) throw new Error(`unknown key "${key}" (use a single char or one of: ${Object.keys(KEY_CODES).join(', ')})`);
    osa(`tell application "System Events" to key code ${code}${using}`);
  }
}

function typeHuman(text: string, delayMs: number): void {
  // Type char-by-char inside AppleScript so the whole string flows smoothly without per-char process spawns.
  osa(
    `on run argv\n` +
      `set t to item 1 of argv\n` +
      `tell application "System Events"\n` +
      `repeat with c in characters of t\n` +
      `keystroke (c as text)\n` +
      `delay ${(delayMs / 1000).toFixed(3)}\n` +
      `end repeat\n` +
      `end tell\n` +
      `end run`,
    [text],
  );
}

async function runStep(step: DesktopStep, opts: Options): Promise<void> {
  switch (step.action) {
    case 'launch':
      osa(`on run argv\ntell application (item 1 of argv) to activate\nend run`, [step.app]);
      await sleep(600); // give the app a beat to come forward
      break;
    case 'keys':
      typeHuman(step.text, opts.typeDelayMs);
      break;
    case 'run':
      typeHuman(step.command, opts.typeDelayMs);
      await sleep(200);
      pressKey('return', []);
      break;
    case 'key':
      pressKey(step.key, step.modifiers ?? []);
      break;
    case 'click':
      osa(`tell application "System Events" to click at {${step.x}, ${step.y}}`);
      break;
    case 'wait':
      await sleep(step.ms ?? 1000);
      break;
  }
}

async function main(): Promise<void> {
  const opts = parseArgs(process.argv.slice(2));
  const { steps } = loadDesktopSteps(opts.stepsPath);
  mkdirSync(opts.outDir, { recursive: true });
  const videoPath = join(opts.outDir, `desktop-${opts.fps}fps.mp4`);

  // Start screen capture. avfoundation video device index selects the screen (see --list).
  const ff = spawn(
    FFMPEG,
    [
      '-y', '-hide_banner',
      '-f', 'avfoundation',
      '-capture_cursor', '1',
      '-framerate', String(opts.fps),
      '-i', `${opts.device}:none`,
      // Downscale the (often Retina-huge) screen to 720p-ish, preserving aspect and keeping
      // dimensions even (required by yuv420p); also normalize to a constant output frame rate.
      '-vf', `scale=1280:-2,fps=${opts.fps}`,
      '-c:v', 'libx264',
      '-preset', 'ultrafast',
      '-pix_fmt', 'yuv420p', // output format for compatibility; avfoundation captures uyvy422 natively
      videoPath,
    ],
    { stdio: ['pipe', 'ignore', 'pipe'] },
  );

  // Detect ffmpeg dying early — the usual cause is a denied macOS Screen Recording permission.
  let ffExited = false;
  let ffErr = '';
  ff.on('exit', () => { ffExited = true; });
  ff.stderr?.on('data', (d) => { ffErr += d.toString(); });

  const videoStart = Date.now(); // timeline is relative to capture start (includes warmup)
  await sleep(opts.warmupMs);
  if (ffExited) {
    throw new Error(
      'screen capture did not start (ffmpeg exited during warmup). Grant Screen Recording permission to your ' +
        'terminal app in System Settings > Privacy & Security > Screen Recording, then retry.\n' + ffErr.slice(-500),
    );
  }

  const timeline: TimelineEntry[] = [];
  let outcome: RecordResult['outcome'] = 'passed';
  let errorSummary: string | undefined;

  for (let i = 0; i < steps.length; i++) {
    const start = Date.now() - videoStart;
    try {
      await runStep(steps[i], opts);
      await sleep(opts.stepPauseMs);
    } catch (err) {
      outcome = 'failed';
      errorSummary = `step ${i} (${steps[i].note}): ${(err as Error).message}`;
      timeline.push({ index: i, note: steps[i].note, startMs: start, endMs: Date.now() - videoStart });
      break;
    }
    timeline.push({ index: i, note: steps[i].note, startMs: start, endMs: Date.now() - videoStart });
  }

  // Stop ffmpeg gracefully so the mp4 is finalized (send "q" on stdin).
  const durationMs = Date.now() - videoStart;
  // Stop ffmpeg cleanly: writing "q" on stdin is ffmpeg's graceful quit — it flushes and writes
  // the mp4 moov atom (without which the file is unplayable). WAIT for the real 'close' so we
  // never exit mid-finalize; escalate to signals only if it genuinely refuses to stop.
  await new Promise<void>((done) => {
    if (ffExited) return done();
    let settled = false;
    const finish = () => { if (!settled) { settled = true; done(); } };
    ff.on('close', finish);
    try { ff.stdin.write('q'); ff.stdin.end(); } catch { /* stdin may already be closed */ }
    setTimeout(() => { if (!settled) ff.kill('SIGINT'); }, 8000); // nudge if "q" was ignored
    setTimeout(() => { if (!settled) ff.kill('SIGKILL'); }, 14000);
    setTimeout(finish, 15000); // absolute cap so we can never hang
  });

  // A finalized capture must exist and be non-trivial; otherwise the permission was denied.
  let bytes = 0;
  try { bytes = statSync(videoPath).size; } catch { /* missing */ }
  if (bytes < 1024) {
    const capMsg =
      `screen capture produced no video (${bytes} bytes). Grant Screen Recording permission to the host ` +
      `app in System Settings > Privacy & Security > Screen Recording (and Accessibility for input), then ` +
      `fully quit and reopen that app.`;
    outcome = 'failed';
    // Preserve any earlier step-failure message instead of clobbering it.
    errorSummary = errorSummary ? `${errorSummary}\nAlso: ${capMsg}` : capMsg + (ffErr ? `\nffmpeg: ${ffErr.slice(-400)}` : '');
  }

  const result: RecordResult = { outcome, videoPath: resolve(videoPath), durationMs, timeline, errorSummary };
  process.stdout.write(JSON.stringify(result, null, 2) + '\n');
  process.exit(outcome === 'passed' ? 0 : 1);
}

main().catch((err) => {
  process.stderr.write(`record-desktop failed: ${(err as Error).message}\n`);
  process.exit(2);
});
