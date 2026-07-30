#!/usr/bin/env python3
"""Concatenate ordered narration segment mp3s (with silence gaps) into one track,
and emit a caption SRT with cumulative timings.

Usage: build-narration.py <segments.json> <out_dir> [gap=0.6] [lead=0.5]

segments.json: [ { "file": "<abs or rel-to-out_dir mp3>", "caption": "line1\\nline2" }, ... ]
Writes <out_dir>/narration.mp3 and <out_dir>/narration.srt. Prints AUDIO=, SRT=, TOTAL=.
"""
import json, os, subprocess, sys, shutil


def ffbin(name):
    """Prefer the repo's ffmpeg-static binaries, else PATH."""
    here = os.path.dirname(os.path.abspath(__file__))
    # skill is under <repo>/.claude/skills/window-narrated-video/scripts
    repo = os.path.abspath(os.path.join(here, "..", "..", "..", ".."))
    cand = os.path.join(repo, "node_modules", "ffmpeg-static", name)
    if os.path.exists(cand):
        return cand
    found = shutil.which(name)
    if found:
        return found
    return name  # last resort; let it fail loud


FFMPEG = ffbin("ffmpeg")
FFPROBE = ffbin("ffprobe")


def dur(path):
    out = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path]).decode().strip()
    return float(out)


def ts(t):
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    seg_path, out_dir = sys.argv[1], sys.argv[2]
    gap = float(sys.argv[3]) if len(sys.argv) > 3 else 0.6
    lead = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5

    segs = json.load(open(seg_path))
    if not segs:
        sys.exit("segments.json is empty")

    def resolve(f):
        return f if os.path.isabs(f) else os.path.join(out_dir, f)

    files = [resolve(s["file"]) for s in segs]
    caps = [s.get("caption", "") for s in segs]
    for f in files:
        if not os.path.exists(f):
            sys.exit(f"missing segment file: {f}")
    durs = [dur(f) for f in files]
    n = len(files)

    inputs = []
    for f in files:
        inputs += ["-i", f]

    flt = [f"anullsrc=r=44100:cl=mono,atrim=0:{lead}[lead]"]
    for i in range(n - 1):
        flt.append(f"anullsrc=r=44100:cl=mono,atrim=0:{gap}[g{i}]")
    for i in range(n):
        flt.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=mono[s{i}]")

    order = ["[lead]"]
    for i in range(n):
        order.append(f"[s{i}]")
        if i < n - 1:
            order.append(f"[g{i}]")
    flt.append("".join(order) + f"concat=n={len(order)}:v=0:a=1[out]")

    out_audio = os.path.join(out_dir, "narration.mp3")
    subprocess.check_call(
        [FFMPEG, "-y", "-loglevel", "error"] + inputs +
        ["-filter_complex", ";".join(flt), "-map", "[out]",
         "-c:a", "libmp3lame", "-b:a", "192k", out_audio])

    t = lead
    lines = []
    for i in range(n):
        start, end = t, t + durs[i]
        lines.append(f"{i+1}\n{ts(start)} --> {ts(end)}\n{caps[i]}\n")
        t = end + (gap if i < n - 1 else 0)
    srt = os.path.join(out_dir, "narration.srt")
    open(srt, "w").write("\n".join(lines))

    print(f"AUDIO={out_audio}")
    print(f"SRT={srt}")
    print(f"TOTAL={t:.2f}")


if __name__ == "__main__":
    main()
