import { chromium, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { loadSteps, type Step } from './steps';
import type { RecordResult, TimelineEntry } from './timeline';

/**
 * Drives a real Chromium browser through an ordered list of steps against a URL,
 * recording the whole run as video with human-paced motion (easing pauses, realistic
 * typing, smooth scroll). Emits a RecordResult as JSON on stdout. Exits non-zero on
 * step failure — but the video is always produced, mirroring the old proof-runner contract.
 */

interface Options {
  url?: string;
  stepsPath: string;
  outDir: string;
  slowMo: number;
  /** Pause between steps so playback reads as deliberate, not instant. */
  stepPauseMs: number;
  typeDelayMs: number;
}

function parseArgs(argv: string[]): Options {
  const get = (flag: string): string | undefined => {
    const i = argv.indexOf(flag);
    return i >= 0 ? argv[i + 1] : undefined;
  };
  const stepsPath = get('--steps');
  if (!stepsPath) throw new Error('Usage: record-steps --steps <steps.json> [--url <url>] [--out <dir>] [--slowmo <ms>]');
  return {
    url: get('--url'),
    stepsPath: resolve(stepsPath),
    outDir: resolve(get('--out') ?? 'output/recordings'),
    slowMo: Number(get('--slowmo') ?? 350),
    stepPauseMs: Number(get('--pause') ?? 800),
    typeDelayMs: Number(get('--typedelay') ?? 90),
  };
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function runStep(page: Page, step: Step, opts: Options): Promise<void> {
  switch (step.action) {
    case 'goto':
      await page.goto(step.url, { waitUntil: 'load' });
      break;
    case 'click': {
      const el = page.locator(step.selector).first();
      await el.scrollIntoViewIfNeeded();
      await el.hover();
      await sleep(200); // let the hover state settle before the click reads as human
      await el.click();
      break;
    }
    case 'type': {
      const el = page.locator(step.selector).first();
      await el.scrollIntoViewIfNeeded();
      await el.click();
      await el.fill('');
      await el.pressSequentially(step.text, { delay: opts.typeDelayMs });
      break;
    }
    case 'wait':
      if (step.selector) await page.locator(step.selector).first().waitFor({ state: 'visible' });
      else await sleep(step.ms ?? 1000);
      break;
    case 'assert': {
      const el = page.locator(step.selector).first();
      await el.waitFor({ state: 'visible' });
      if (step.text !== undefined) {
        const actual = (await el.textContent()) ?? '';
        if (!actual.includes(step.text)) {
          throw new Error(`assert failed: "${step.selector}" text does not contain "${step.text}" (got: "${actual.trim().slice(0, 120)}")`);
        }
      }
      break;
    }
  }
}

async function main(): Promise<void> {
  const opts = parseArgs(process.argv.slice(2));
  const { steps, url: fileUrl } = loadSteps(opts.stepsPath);
  const startUrl = opts.url ?? fileUrl;
  mkdirSync(opts.outDir, { recursive: true });

  const browser = await chromium.launch({ headless: true, slowMo: opts.slowMo });
  const context = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    recordVideo: { dir: opts.outDir, size: { width: 1280, height: 720 } },
  });
  const page = await context.newPage();

  const timeline: TimelineEntry[] = [];
  let outcome: RecordResult['outcome'] = 'passed';
  let errorSummary: string | undefined;

  const t0 = Date.now();
  if (startUrl) {
    await page.goto(startUrl, { waitUntil: 'load' });
    await sleep(opts.stepPauseMs);
  }

  for (let i = 0; i < steps.length; i++) {
    const start = Date.now() - t0;
    try {
      await runStep(page, steps[i], opts);
      await sleep(opts.stepPauseMs);
    } catch (err) {
      outcome = 'failed';
      errorSummary = `step ${i} (${steps[i].note}): ${(err as Error).message}`;
      timeline.push({ index: i, note: steps[i].note, startMs: start, endMs: Date.now() - t0 });
      break;
    }
    timeline.push({ index: i, note: steps[i].note, startMs: start, endMs: Date.now() - t0 });
  }

  const durationMs = Date.now() - t0;
  // Video is finalized only after the context closes.
  const video = page.video();
  await context.close();
  await browser.close();
  const videoPath = video ? resolve(await video.path()) : '';

  const result: RecordResult = { outcome, videoPath, durationMs, timeline, errorSummary };
  process.stdout.write(JSON.stringify(result, null, 2) + '\n');
  process.exit(outcome === 'passed' ? 0 : 1);
}

main().catch((err) => {
  process.stderr.write(`record-steps failed: ${(err as Error).message}\n`);
  process.exit(2);
});
