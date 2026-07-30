import { readFileSync } from 'node:fs';

/**
 * A single presentation step. `note` is the human-readable line that drives
 * both the burned-in caption and the narration script — every step must have one.
 */
export type Step =
  | { action: 'goto'; url: string; note: string }
  | { action: 'click'; selector: string; note: string }
  | { action: 'type'; selector: string; text: string; note: string }
  | { action: 'wait'; ms?: number; selector?: string; note: string }
  | { action: 'assert'; selector: string; text?: string; note: string };

export type StepsFile = {
  /** Optional; overridden by the CLI `--url` flag when present. */
  url?: string;
  steps: Step[];
};

const ACTIONS = new Set(['goto', 'click', 'type', 'wait', 'assert']);

/** Reads and validates a steps JSON file, throwing a clear error on any malformed entry. */
export function loadSteps(path: string): StepsFile {
  let parsed: unknown;
  try {
    parsed = JSON.parse(readFileSync(path, 'utf8'));
  } catch (err) {
    throw new Error(`Cannot read/parse steps file at ${path}: ${(err as Error).message}`);
  }
  if (!parsed || typeof parsed !== 'object') {
    throw new Error('Steps file must be a JSON object: { "url"?, "steps": [...] }');
  }
  const { url, steps } = parsed as { url?: unknown; steps?: unknown };
  if (url !== undefined && typeof url !== 'string') {
    throw new Error('`url` must be a string when present');
  }
  if (!Array.isArray(steps) || steps.length === 0) {
    throw new Error('`steps` must be a non-empty array');
  }
  steps.forEach((s, i) => validateStep(s, i));
  return { url, steps: steps as Step[] };
}

function validateStep(s: unknown, i: number): void {
  const at = `steps[${i}]`;
  if (!s || typeof s !== 'object') throw new Error(`${at} must be an object`);
  const step = s as Record<string, unknown>;
  if (typeof step.action !== 'string' || !ACTIONS.has(step.action)) {
    throw new Error(`${at}.action must be one of: ${[...ACTIONS].join(', ')}`);
  }
  if (typeof step.note !== 'string' || step.note.trim() === '') {
    throw new Error(`${at}.note is required (used for caption + narration)`);
  }
  switch (step.action) {
    case 'goto':
      if (typeof step.url !== 'string') throw new Error(`${at}.url is required for goto`);
      break;
    case 'click':
      if (typeof step.selector !== 'string') throw new Error(`${at}.selector is required for click`);
      break;
    case 'type':
      if (typeof step.selector !== 'string') throw new Error(`${at}.selector is required for type`);
      if (typeof step.text !== 'string') throw new Error(`${at}.text is required for type`);
      break;
    case 'assert':
      if (typeof step.selector !== 'string') throw new Error(`${at}.selector is required for assert`);
      break;
    case 'wait':
      // ms and selector both optional; a bare wait pauses for a default beat.
      break;
  }
}
