/** One entry per executed step, with timestamps relative to the recording start (ms). */
export interface TimelineEntry {
  index: number;
  note: string;
  startMs: number;
  endMs: number;
}

/** stdout contract of `record-steps`; consumed by `assemble-video` for caption sync. */
export interface RecordResult {
  outcome: 'passed' | 'failed';
  videoPath: string;
  durationMs: number;
  timeline: TimelineEntry[];
  errorSummary?: string;
}
