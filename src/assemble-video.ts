import ffmpeg from 'fluent-ffmpeg';
import ffmpegStatic from 'ffmpeg-static';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import type { RecordResult, TimelineEntry } from './timeline';

/**
 * Muxes a recorded video + a narration audio track into a final mp4 with burned-in
 * captions synced to the step timeline. Reuses ffmpeg via fluent-ffmpeg/ffmpeg-static.
 * Takes only file paths — it never records, fetches tickets, or synthesizes audio.
 */

if (ffmpegStatic) ffmpeg.setFfmpegPath(ffmpegStatic);

export interface AssembleVideoInput {
  videoPath: string;
  audioPath: string;
  timeline: TimelineEntry[];
  outputPath: string;
}

interface Options {
  videoPath: string;
  audioPath: string;
  timelinePath: string;
  outputPath: string;
}

function parseArgs(argv: string[]): Options {
  const get = (flag: string): string | undefined => {
    const i = argv.indexOf(flag);
    return i >= 0 ? argv[i + 1] : undefined;
  };
  const videoPath = get('--video');
  const audioPath = get('--audio');
  const timelinePath = get('--timeline') ?? get('--steps');
  const outputPath = get('--out');
  if (!videoPath || !audioPath || !timelinePath || !outputPath) {
    throw new Error('Usage: assemble-video --video <path> --audio <path> --timeline <record-result.json> --out <path>');
  }
  return {
    videoPath: resolve(videoPath),
    audioPath: resolve(audioPath),
    timelinePath: resolve(timelinePath),
    outputPath: resolve(outputPath),
  };
}

/** Reads a record-steps RecordResult JSON and returns its timeline. */
function loadTimeline(path: string): TimelineEntry[] {
  const parsed = JSON.parse(readFileSync(path, 'utf8')) as Partial<RecordResult>;
  if (!Array.isArray(parsed.timeline) || parsed.timeline.length === 0) {
    throw new Error(`No timeline entries found in ${path} (expected a record-steps RecordResult JSON)`);
  }
  return parsed.timeline;
}

function srtTime(ms: number): string {
  const clamped = Math.max(0, ms);
  const h = Math.floor(clamped / 3_600_000);
  const m = Math.floor((clamped % 3_600_000) / 60_000);
  const s = Math.floor((clamped % 60_000) / 1000);
  const millis = Math.floor(clamped % 1000);
  const pad = (n: number, w = 2) => String(n).padStart(w, '0');
  return `${pad(h)}:${pad(m)}:${pad(s)},${pad(millis, 3)}`;
}

/** Builds an SRT caption file from the timeline; returns its path. */
function writeSrt(timeline: TimelineEntry[], outputPath: string): string {
  const srtPath = outputPath.replace(/\.[^./]+$/, '') + '.captions.srt';
  const body = timeline
    .map((e, idx) => `${idx + 1}\n${srtTime(e.startMs)} --> ${srtTime(e.endMs)}\n${e.note}\n`)
    .join('\n');
  writeFileSync(srtPath, body, 'utf8');
  return srtPath;
}

// ffmpeg's subtitles filter treats ':' and '\' specially inside the filtergraph.
function escapeForFilter(path: string): string {
  return path.replace(/\\/g, '/').replace(/:/g, '\\:').replace(/'/g, "\\'");
}

export async function assembleVideo(input: AssembleVideoInput): Promise<{ outputPath: string }> {
  mkdirSync(dirname(input.outputPath), { recursive: true });
  const srtPath = writeSrt(input.timeline, input.outputPath);

  await new Promise<void>((resolvePromise, rejectPromise) => {
    ffmpeg()
      .input(input.videoPath)
      .input(input.audioPath)
      .videoFilters(`subtitles='${escapeForFilter(srtPath)}':force_style='Fontsize=22,Alignment=2,MarginV=30'`)
      .outputOptions([
        '-map', '0:v:0', // video from the recording
        '-map', '1:a:0', // audio from the narration track
        '-c:v', 'libx264',
        '-c:a', 'aac',
        '-pix_fmt', 'yuv420p',
        '-shortest', // stop at whichever of video/narration ends first
      ])
      .on('error', (err) => rejectPromise(new Error(`ffmpeg muxing failed: ${err.message}`)))
      .on('end', () => resolvePromise())
      .save(input.outputPath);
  });

  return { outputPath: input.outputPath };
}

async function main(): Promise<void> {
  const opts = parseArgs(process.argv.slice(2));
  const timeline = loadTimeline(opts.timelinePath);
  const { outputPath } = await assembleVideo({
    videoPath: opts.videoPath,
    audioPath: opts.audioPath,
    timeline,
    outputPath: opts.outputPath,
  });
  process.stdout.write(JSON.stringify({ outputPath }, null, 2) + '\n');
}

// Run only when invoked as a CLI, not when imported (e.g. by unit tests).
if (require.main === module) {
  main().catch((err) => {
    process.stderr.write(`assemble-video failed: ${(err as Error).message}\n`);
    process.exit(1);
  });
}
