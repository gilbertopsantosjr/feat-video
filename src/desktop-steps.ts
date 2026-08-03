import { readFileSync } from 'node:fs';

/**
 * A single desktop-app presentation step (macOS). `note` drives caption + narration.
 * Input is performed via macOS System Events (osascript); screen is captured via ffmpeg.
 */
export type DesktopStep =
  | { action: 'launch'; app: string; note: string } // activate/open an app by name
  | { action: 'keys'; text: string; note: string } // type text into the focused app, human-paced
  | { action: 'key'; key: string; modifiers?: string[]; note: string } // press a key / chord, e.g. key:"return", key:"t" modifiers:["command"]
  | { action: 'run'; command: string; note: string } // type a shell command then Enter (terminal convenience)
  | { action: 'click'; x: number; y: number; note: string } // click at absolute screen coords
  | { action: 'wait'; ms?: number; note: string };

export type DesktopStepsFile = { steps: DesktopStep[] };

const ACTIONS = new Set(['launch', 'keys', 'key', 'run', 'click', 'wait']);

/** Valid System Events modifier names for `key`. */
export const MODIFIERS = new Set(['command', 'option', 'control', 'shift']);

export function loadDesktopSteps(path: string): DesktopStepsFile {
  let parsed: unknown;
  try {
    parsed = JSON.parse(readFileSync(path, 'utf8'));
  } catch (err) {
    throw new Error(`Cannot read/parse desktop steps file at ${path}: ${(err as Error).message}`);
  }
  const steps = (parsed as { steps?: unknown })?.steps;
  if (!Array.isArray(steps) || steps.length === 0) {
    throw new Error('`steps` must be a non-empty array');
  }
  steps.forEach((s, i) => validate(s, i));
  return { steps: steps as DesktopStep[] };
}

function validate(s: unknown, i: number): void {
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
    case 'launch':
      if (typeof step.app !== 'string') throw new Error(`${at}.app is required for launch`);
      break;
    case 'keys':
      if (typeof step.text !== 'string') throw new Error(`${at}.text is required for keys`);
      break;
    case 'run':
      if (typeof step.command !== 'string') throw new Error(`${at}.command is required for run`);
      break;
    case 'key':
      if (typeof step.key !== 'string') throw new Error(`${at}.key is required for key`);
      if (step.modifiers !== undefined) {
        if (!Array.isArray(step.modifiers) || step.modifiers.some((m) => !MODIFIERS.has(m as string))) {
          throw new Error(`${at}.modifiers must be a subset of: ${[...MODIFIERS].join(', ')}`);
        }
      }
      break;
    case 'click':
      if (typeof step.x !== 'number' || typeof step.y !== 'number') {
        throw new Error(`${at}.x and ${at}.y (numbers) are required for click`);
      }
      break;
    case 'wait':
      break;
  }
}
