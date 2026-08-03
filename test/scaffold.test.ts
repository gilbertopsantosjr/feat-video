import { test } from 'node:test';
import assert from 'node:assert/strict';

test('toolchain smoke test: basic assertions run under ts-node + node:test', () => {
  assert.equal(1 + 1, 2);
});

test('ffmpeg-static resolves to a valid binary path on this environment', () => {
  // eslint-disable-next-line @typescript-eslint/no-var-requires
  const ffmpegPath = require('ffmpeg-static') as string;
  assert.ok(typeof ffmpegPath === 'string' && ffmpegPath.length > 0, 'ffmpeg-static must resolve to a non-empty path');
  assert.ok(
    require('fs').existsSync(ffmpegPath),
    `ffmpeg-static's resolved binary path must exist on disk: ${ffmpegPath}`,
  );
});
