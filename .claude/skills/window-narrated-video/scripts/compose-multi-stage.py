#!/usr/bin/env python3
"""Compose a narrated screen-recording into a video whose TEMPLATE BACKGROUND alternates over
its length. The same recording stays composited into each background's white "stage", and the
captions stay continuous — only the surrounding frame changes at segment boundaries.

Reuses compose-stage.py's helpers (detect_stage, bake_overlays, ffbin, dur) — no duplicated
stage logic.

Usage:  compose-multi-stage.py --config <multi-compose.json>

Three hard rules (violations => non-zero exit):
  1. At most 4 background changes (<= 5 segments total).
  2. First AND last segment MUST use the avatar background; every middle segment MUST NOT.
  3. (consequence of 2) the avatar background appears only in the first and last segments.

multi-compose.json:
{
  "recording":  "screen_win.mp4",
  "narration":  "narration.mp3",
  "srt":        "narration.srt",
  "out":        "final.mp4",
  "out_width":  1920,
  "fit":        "inside",
  "caption":    { "place":"below", "size_px":34, "color":"FFFFFF", "outline":2 },
  "avatar_background": "../../docs/backgrounds/stage-bg.png",
  "boundaries": [30, 60],                 // optional: N-1 cut times (s); omit => even split
  "segments": [
    { "background":"../../docs/backgrounds/stage-bg.png",   "overlays":[ ... avatar overlays ... ] },
    { "background":"../../docs/backgrounds/stage-bg-3.png", "overlays":[ ... ] },
    { "background":"../../docs/backgrounds/stage-bg.png",   "overlays":[ ... avatar overlays ... ] }
  ]
}
Each segment's "overlays" uses the same overlay spec as compose-stage.py (text tokens + camera photo).
"""
import importlib.util
import json
import os
import subprocess
import sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))


def _load_compose_stage():
    path = os.path.join(HERE, "compose-stage.py")
    spec = importlib.util.spec_from_file_location("compose_stage", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CS = _load_compose_stage()
FFMPEG = CS.ffbin("ffmpeg")
FFPROBE = CS.ffbin("ffprobe")


def srt_ts(t):
    if t < 0:
        t = 0
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def parse_srt(path):
    blocks = []
    raw = open(path, encoding="utf-8").read().strip().split("\n\n")
    for b in raw:
        lines = [l for l in b.splitlines() if l.strip() != ""]
        if len(lines) < 2:
            continue
        idx = 0 if "-->" in lines[0] else 1
        a, bb = lines[idx].split("-->")

        def to_s(x):
            x = x.strip().replace(",", ".")
            hh, mm, ss = x.split(":")
            return int(hh) * 3600 + int(mm) * 60 + float(ss)

        text = "\n".join(lines[idx + 1:])
        blocks.append((to_s(a), to_s(bb), text))
    return blocks


def write_window_srt(blocks, t0, t1, out_path):
    """Emit an SRT shifted to segment-local time for cues overlapping [t0, t1)."""
    out = []
    n = 0
    for a, b, text in blocks:
        if b <= t0 or a >= t1:
            continue
        na = max(a, t0) - t0
        nb = min(b, t1) - t0
        n += 1
        out.append(f"{n}\n{srt_ts(na)} --> {srt_ts(nb)}\n{text}\n")
    open(out_path, "w", encoding="utf-8").write("\n".join(out))
    return out_path


def caption_style(cap, ow, oh, Sx, Sy, Sw, Sh):
    size_px = cap.get("size_px", 34)
    color = cap.get("color", "FFFFFF")
    outline = cap.get("outline", 2)
    fs = max(1, round(size_px * 288 / oh))
    mL = round(Sx * 384 / ow)
    mR = round((ow - Sx - Sw) * 384 / ow)
    if cap.get("place", "below") == "below":
        mV = round(34 * 288 / oh)
    else:
        mV = round((oh - (Sy + Sh) + 24) * 288 / oh)
    prim = f"&H00{color[4:6]}{color[2:4]}{color[0:2]}&"
    return (f"Fontsize={fs},Bold=1,Alignment=2,MarginL={mL},MarginR={mR},MarginV={mV},"
            f"Outline={outline},Shadow=0,PrimaryColour={prim},OutlineColour=&H00202020&")


def main():
    if len(sys.argv) < 3 or sys.argv[1] != "--config":
        sys.exit(__doc__)
    cfg = json.load(open(sys.argv[2]))
    base = os.path.dirname(os.path.abspath(sys.argv[2]))

    def rp(p):
        return p if os.path.isabs(p) else os.path.join(base, p)

    segments = cfg.get("segments", [])
    n = len(segments)
    if n < 1:
        sys.exit("config error: 'segments' must have at least 1 entry")

    # --- RULE 1: at most 4 changes (<=5 segments) ---
    if n - 1 > 4:
        sys.exit(f"RULE 1 violated: {n-1} background changes requested; max is 4 (<=5 segments).")

    # --- RULES 2 & 3: avatar background only at first and last ---
    avatar_path = os.path.realpath(rp(cfg["avatar_background"]))

    def is_avatar(seg):
        return os.path.realpath(rp(seg["background"])) == avatar_path

    if n == 1:
        if not is_avatar(segments[0]):
            sys.exit("RULE 2 violated: the single segment must use the avatar background.")
    else:
        if not is_avatar(segments[0]) or not is_avatar(segments[-1]):
            sys.exit("RULE 2 violated: first AND last segment must use the avatar background "
                     f"({cfg['avatar_background']}).")
        for i, seg in enumerate(segments[1:-1], start=1):
            if is_avatar(seg):
                sys.exit(f"RULE 2/3 violated: segment {i} (a middle segment) uses the avatar "
                         "background; the avatar may appear only in the first and last segments.")

    recording = rp(cfg["recording"])
    narration = rp(cfg["narration"])
    srt = rp(cfg["srt"])
    out = rp(cfg["out"])
    ow = cfg.get("out_width", 1920)
    fit = cfg.get("fit", "inside")
    cap = cfg.get("caption", {})

    total = CS.dur(narration)

    # --- segment boundaries ---
    if cfg.get("boundaries"):
        bnds = list(cfg["boundaries"])
        if len(bnds) != n - 1:
            sys.exit(f"config error: 'boundaries' needs {n-1} cut times for {n} segments.")
        times = [0.0] + bnds + [total]
    else:
        times = [round(total * k / n, 3) for k in range(n + 1)]

    # crossfade duration between backgrounds (0 = hard cuts). Each non-final clip is rendered
    # with an extra `xf`-second tail that the crossfade overlaps, so the total length stays
    # exactly the narration length T and audio never drifts.
    xf = float(cfg.get("transition", 0.5))
    if xf < 0:
        xf = 0.0

    blocks = parse_srt(srt)
    work = os.path.join(base, "_multi_work")
    os.makedirs(work, exist_ok=True)
    clips = []       # rendered per-segment VIDEO-ONLY clips (bg + recording + captions)
    seg_durs = []    # nominal segment durations (audio timeline), transition excluded

    for i, seg in enumerate(segments):
        t0, t1 = times[i], times[i + 1]
        segd = round(t1 - t0, 3)
        if segd <= 0:
            sys.exit(f"config error: segment {i} has non-positive duration ({segd}s).")
        tail = xf if (xf > 0 and i < n - 1) else 0.0
        rdur = round(segd + tail, 3)

        # bake this segment's background
        bg_im = Image.open(rp(seg["background"])).convert("RGB")
        BW, BH = bg_im.size
        ovs = [dict(o) for o in seg.get("overlays", [])]
        for o in ovs:
            if o.get("path"):
                o["path"] = rp(o["path"])
        CS.bake_overlays(bg_im, ovs)
        baked = os.path.join(work, f"bg_{i}.png")
        bg_im.save(baked)

        stage = seg.get("stage") or CS.detect_stage(bg_im)
        sx, sy, sw, sh = stage
        sf = ow / BW
        oh = round(BH * sf / 2) * 2
        Sx = round(sx * sf); Sy = round(sy * sf)
        Sw = round(sw * sf / 2) * 2; Sh = round(sh * sf / 2) * 2

        # inset the recording inside the stage by stage_pad% on every edge, then center it
        pad = min(15, max(1, cfg.get("stage_pad", 5))) / 100.0
        px = round(Sw * pad); py = round(Sh * pad)
        Ix, Iy = Sx + px, Sy + py
        Iw = (Sw - 2 * px) // 2 * 2; Ih = (Sh - 2 * py) // 2 * 2
        if fit == "inside":
            scr = f"scale={Iw}:{Ih}:force_original_aspect_ratio=decrease"
        else:
            scr = f"scale={Iw}:{Ih}:force_original_aspect_ratio=increase,crop={Iw}:{Ih}"
        ov_x = f"({Ix}+({Iw}-overlay_w)/2)"
        ov_y = f"({Iy}+({Ih}-overlay_h)/2)"

        seg_srt = write_window_srt(blocks, t0, t0 + rdur, os.path.join(work, f"cap_{i}.srt"))
        esrt = seg_srt.replace(":", r"\:")
        style = caption_style(cap, ow, oh, Sx, Sy, Sw, Sh)

        clip = os.path.join(work, f"clip_{i}.mp4")
        fc = (f"[0:v]scale={ow}:{oh}[bg];[1:v]{scr}[scr];"
              f"[bg][scr]overlay={ov_x}:{ov_y}[v1];"
              f"[v1]subtitles='{esrt}':force_style='{style}',fps=30,format=yuv420p,setsar=1[v]")
        cmd = [FFMPEG, "-y", "-loglevel", "error",
               "-loop", "1", "-i", baked,
               "-ss", str(t0), "-t", str(rdur), "-i", recording,
               "-filter_complex", fc, "-map", "[v]", "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-r", "30", "-t", str(rdur), clip]
        subprocess.check_call(cmd)
        clips.append(clip)
        seg_durs.append(segd)
        print(f"✅ segment {i}: [{t0:.1f}-{t1:.1f}]s  bg={os.path.basename(rp(seg['background']))}"
              f"  {'(avatar)' if is_avatar(seg) else ''}")

    # assemble video (xfade chain or hard-cut concat), then mux the continuous narration once
    assembled = os.path.join(work, "assembled.mp4")
    if xf > 0 and n > 1:
        inputs = []
        for c in clips:
            inputs += ["-i", c]
        graph = []
        inlabel = "[0:v]"
        off = 0.0
        for i in range(1, n):
            off = round(off + seg_durs[i - 1], 3)
            out_lbl = f"[x{i}]"
            graph.append(f"{inlabel}[{i}:v]xfade=transition=fade:duration={xf}:offset={off}{out_lbl}")
            inlabel = out_lbl
        subprocess.check_call(
            [FFMPEG, "-y", "-loglevel", "error"] + inputs +
            ["-filter_complex", ";".join(graph), "-map", inlabel,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-r", "30", assembled])
    else:
        listf = os.path.join(work, "concat.txt")
        with open(listf, "w") as f:
            for c in clips:
                f.write(f"file '{c}'\n")
        subprocess.check_call([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                               "-i", listf, "-c", "copy", assembled])

    intro, outro = cfg.get("intro"), cfg.get("outro")
    core = out if not (intro or outro) else os.path.join(work, "core.mp4")
    subprocess.check_call([FFMPEG, "-y", "-loglevel", "error", "-i", assembled, "-i", narration,
                           "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                           "-b:a", "192k", "-shortest", core])

    # optional bookends: fade-in/out title & closing slides through black, main edges faded too
    if intro or outro:
        cdur = CS.dur(core)
        fo = round(cdur - 0.4, 3)
        mfaded = os.path.join(work, "main_faded.mp4")
        subprocess.check_call(
            [FFMPEG, "-y", "-loglevel", "error", "-i", core,
             "-vf", f"fade=t=in:st=0:d=0.4,fade=t=out:st={fo}:d=0.4,format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30",
             "-c:a", "aac", "-b:a", "192k", mfaded])

        def make_slide(spec, name):
            img = rp(spec["image"])
            d = float(spec.get("duration", 2))
            fd = float(spec.get("fade", 0.5))
            fout = round(d - fd, 3)
            p = os.path.join(work, f"{name}.mp4")
            vf = (f"scale={ow}:{oh},fps=30,format=yuv420p,setsar=1,"
                  f"fade=t=in:st=0:d={fd},fade=t=out:st={fout}:d={fd}")
            subprocess.check_call(
                [FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-i", img,
                 "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(d),
                 "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30",
                 "-c:a", "aac", "-b:a", "192k", p])
            return p

        seq = []
        if intro:
            seq.append(make_slide(intro, "intro"))
        seq.append(mfaded)
        if outro:
            seq.append(make_slide(outro, "outro"))
        listf = os.path.join(work, "bookend.txt")
        with open(listf, "w") as f:
            for p in seq:
                f.write(f"file '{p}'\n")
        subprocess.check_call([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                               "-i", listf, "-c", "copy", out])
        print(f"✅ bookends: intro={'yes' if intro else 'no'} outro={'yes' if outro else 'no'}")

    print(f"OUT={out}\nsegments={n} changes={n-1} transition={xf}s "
          f"boundaries={[round(t,1) for t in times]}")


if __name__ == "__main__":
    main()
