#!/usr/bin/env python3
"""Assemble a HYBRID narrated lecture: a mix of full-frame SLIDE scenes and RECORDING scenes
(a screen recording composited into a branded stage template, optionally with a presenter photo in
a camera box), bookended by intro/outro slides with fades, one global caption pass, narration muxed.

Each scene lists the 1-based narration segments it covers; scene durations are derived from the SRT,
so a re-synth (which shifts timings) reflows the video automatically. Reuses compose-stage.py helpers.

Usage:
  compose-hybrid.py --config <hybrid-compose.json>

hybrid-compose.json (paths relative to the config file; coords in each template's native pixels):
{
  "recording":  "screen_win.mp4",     // default recording source for "rec" scenes (per-scene override allowed)
  "narration":  "narration.mp3",
  "srt":        "narration.srt",
  "out":        "lecture.mp4",
  "out_width":  1920,                  // final width (height follows out_height)
  "out_height": 1080,
  "stage_pad":  5,                     // % inset of the recording inside a rec scene's stage (0-15)
  "caption":    { "size_px":34, "margin_px":150, "band_px":70, "color":"FFFFFF", "outline":2 },
  "intro":      { "image":"intro.png", "duration":2, "fade":0.5 },   // optional bookend, fades through black
  "outro":      { "image":"outro.png", "duration":2, "fade":0.5 },   // optional bookend, fades through black
  "scenes": [                          // ordered; every narration segment must be covered exactly once
    { "type":"slide", "image":"slides/s1.png", "segments":[1,2] },
    { "type":"rec",   "background":"stage-bg.png", "segments":[8],
      "overlays":[ /* compose-stage text overlays: fill ${TOKENS} */ ],
      "camera": { "box":[x0,y0,x1,y1], "path":"avatar.png", "pad":5 } },   // photo fit INSIDE (never cropped)
    { "type":"slide", "image":"slides/s5.png", "segments":[9,10] }
  ]
}
"""
import json, os, re, subprocess, sys, importlib.util
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("compose_stage", os.path.join(HERE, "compose-stage.py"))
cs = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(cs)
FFMPEG, FFPROBE = cs.FFMPEG, cs.FFPROBE


def parse_srt_starts(srt):
    starts, idx = {}, None
    for line in open(srt):
        line = line.strip()
        if re.fullmatch(r"\d+", line):
            idx = int(line)
        m = re.match(r"(\d\d):(\d\d):(\d\d),(\d\d\d)\s*-->", line)
        if m and idx is not None:
            h, mn, s, ms = map(int, m.groups())
            starts[idx] = h * 3600 + mn * 60 + s + ms / 1000.0
    return starts


def run(cmd): subprocess.check_call(cmd)


def main():
    if len(sys.argv) < 3 or sys.argv[1] != "--config":
        sys.exit(__doc__)
    cfg = json.load(open(sys.argv[2]))
    base = os.path.dirname(os.path.abspath(sys.argv[2]))
    rp = lambda p: p if os.path.isabs(p) else os.path.join(base, p)

    OW = cfg.get("out_width", 1920)
    OH = cfg.get("out_height", 1080)
    FPS = cfg.get("fps", 30)
    work = os.path.join(base, "_hybrid_work"); os.makedirs(work, exist_ok=True)
    scenes = cfg["scenes"]

    # scene durations from the SRT (each scene's first segment marks a cut)
    total = round(cs.dur(rp(cfg["narration"])), 2)
    starts = parse_srt_starts(rp(cfg["srt"]))
    firsts = [sc["segments"][0] for sc in scenes]
    bounds = [0.0] + [starts[f] for f in firsts[1:]] + [total]
    durs = [round(bounds[i + 1] - bounds[i], 3) for i in range(len(scenes))]
    main_dur = round(sum(durs), 2)

    def render_slide(img, d, out):
        run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-i", img, "-t", f"{d}",
             "-vf", f"scale={OW}:{OH}:force_original_aspect_ratio=increase,crop={OW}:{OH},fps={FPS},format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), out])

    def render_rec(sc, d, out):
        im = Image.open(rp(sc["background"])).convert("RGB")
        BW, BH = im.size
        overlays = [dict(o) for o in sc.get("overlays", [])]
        for o in overlays:
            if o.get("path"):
                o["path"] = rp(o["path"])
        cam = sc.get("camera")
        if cam:  # presenter photo -> fit INSIDE the camera box (never cropped), centered, padded
            overlays.append({"type": "image", "box": cam["box"], "path": rp(cam["path"]),
                             "fit": "inside", "pad": cam.get("pad", 5)})
        cs.bake_overlays(im, overlays)
        baked = os.path.join(work, "rec_bg.png"); im.save(baked)

        sx, sy, sw, sh = sc.get("stage") or cs.detect_stage(im)
        sf = OW / BW
        Sx, Sy = round(sx * sf), round(sy * sf)
        Sw = round(sw * sf / 2) * 2; Sh = round(sh * sf / 2) * 2
        pad = min(15, max(0, cfg.get("stage_pad", 5))) / 100.0
        px, py = round(Sw * pad), round(Sh * pad)
        Ix, Iy = Sx + px, Sy + py
        Iw = (Sw - 2 * px) // 2 * 2; Ih = (Sh - 2 * py) // 2 * 2
        ovx = f"({Ix}+({Iw}-overlay_w)/2)"; ovy = f"({Iy}+({Ih}-overlay_h)/2)"
        rec = rp(sc.get("recording", cfg["recording"]))
        fc = (f"[0:v]scale={OW}:{OH},fps={FPS}[bg];"
              f"[1:v]trim=0:{d},setpts=PTS-STARTPTS,scale={Iw}:{Ih}:force_original_aspect_ratio=decrease,fps={FPS}[scr];"
              f"[bg][scr]overlay={ovx}:{ovy}:format=auto,format=yuv420p[v]")
        run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-i", baked, "-i", rec,
             "-filter_complex", fc, "-map", "[v]", "-t", f"{d}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), out])

    def render_bookend(spec, out):
        d, fade = spec.get("duration", 2), spec.get("fade", 0.5)
        run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-i", rp(spec["image"]), "-t", f"{d}",
             "-vf", (f"scale={OW}:{OH}:force_original_aspect_ratio=increase,crop={OW}:{OH},fps={FPS},"
                     f"fade=t=in:st=0:d={fade},fade=t=out:st={d-fade}:d={fade},format=yuv420p"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), out])

    # 1) scene clips
    clips = []
    for i, sc in enumerate(scenes):
        out = os.path.join(work, f"scene_{i:02d}.mp4")
        if sc["type"] == "slide":
            render_slide(rp(sc["image"]), durs[i], out)
        else:
            render_rec(sc, durs[i], out)
        clips.append(out); print(f"scene {i} {sc['type']} {durs[i]}s")

    # 2) concat scenes
    ctxt = os.path.join(work, "scenes.txt")
    open(ctxt, "w").write("".join(f"file '{c}'\n" for c in clips))
    main_raw = os.path.join(work, "main_raw.mp4")
    run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", ctxt,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), main_raw])

    # 3) captions (libass SRT script space 384x288, not px) + fade main edges
    cap = cfg.get("caption", {})
    size_px = cap.get("size_px", 34); marg_px = cap.get("margin_px", 150); band_px = cap.get("band_px", 70)
    color = cap.get("color", "FFFFFF"); outline = cap.get("outline", 2)
    fs = round(size_px * 288 / OH); mLR = round(marg_px * 384 / OW); mV = round(band_px * 288 / OH)
    prim = f"&H00{color[4:6]}{color[2:4]}{color[0:2]}&"
    srt = rp(cfg["srt"]); esrt = srt.replace(":", r"\:")
    style = (f"Fontsize={fs},Bold=1,Alignment=2,MarginL={mLR},MarginR={mLR},MarginV={mV},"
             f"Outline={outline},Shadow=1,PrimaryColour={prim},OutlineColour=&H00202020&")
    main_cap = os.path.join(work, "main_cap.mp4")
    run([FFMPEG, "-y", "-loglevel", "error", "-i", main_raw, "-vf",
         (f"subtitles='{esrt}':force_style='{style}',"
          f"fade=t=in:st=0:d=0.4,fade=t=out:st={main_dur-0.4}:d=0.4,format=yuv420p"),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), main_cap])

    # 4) bookends + 5) concat + 6) mux narration (delayed past the intro)
    parts, lead = [], 0.0
    if cfg.get("intro"):
        intro = os.path.join(work, "intro.mp4"); render_bookend(cfg["intro"], intro)
        parts.append(intro); lead = cfg["intro"].get("duration", 2)
    parts.append(main_cap)
    if cfg.get("outro"):
        outro = os.path.join(work, "outro.mp4"); render_bookend(cfg["outro"], outro); parts.append(outro)
    ftxt = os.path.join(work, "full.txt")
    open(ftxt, "w").write("".join(f"file '{c}'\n" for c in parts))
    full_v = os.path.join(work, "full_v.mp4")
    run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", ftxt,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), full_v])

    out = rp(cfg["out"]); ms = int(round(lead * 1000))
    run([FFMPEG, "-y", "-loglevel", "error", "-i", full_v, "-i", rp(cfg["narration"]),
         "-filter_complex", f"[1:a]adelay={ms}|{ms},apad[a]",
         "-map", "0:v:0", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out])
    print(f"OUT={out} durs={durs} main={main_dur} total={round(lead + main_dur + (cfg.get('outro',{}).get('duration',0)),2)}")


if __name__ == "__main__":
    main()
