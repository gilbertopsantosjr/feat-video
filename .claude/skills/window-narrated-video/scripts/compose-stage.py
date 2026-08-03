#!/usr/bin/env python3
"""Compose a narrated screen-recording into a presentation TEMPLATE background:
bake text/photo overlays onto the template, auto-detect its white "stage" area, fit the
recording INSIDE the stage (no cropped edges), and burn narration captions below the stage.

Usage:
  compose-stage.py --config <compose.json>

compose.json (all coords in the TEMPLATE's native pixels):
{
  "background":  "<template.png>",
  "recording":   "<screen_win.mp4>",
  "narration":   "<narration.mp3>",
  "srt":         "<narration.srt>",
  "out":         "<final.mp4>",
  "out_width":   1920,                     // final width; height scales from template aspect
  "stage":       [x,y,w,h],                // optional; omit to auto-detect the white rectangle
  "fit":         "inside",                 // "inside" (letterbox, no crop) | "cover" (fill, crop edges)
  "caption":     { "place": "below",       // "below" the stage (in the band) | "stage-bottom" (over recording)
                   "size_px": 34, "color": "FFFFFF", "outline": 2 },
  "overlays": [
    { "type":"text", "cover":[x0,y0,x1,y1], "pos":[x,y], "text":"COURSE INTRODUCTION",
      "font":"arial_narrow_bold", "size":150, "color":[255,255,255] },
    { "type":"text", "cover":[x0,y0,x1,y1], "right":[x,y], "text":"LECTURE 0",
      "font":"menlo", "size":46, "color":[99,208,79], "track":8 },
    { "type":"image", "box":[x0,y0,x1,y1], "path":"<photo.png>", "fit":"cover" },
    { "type":"image", "box":[x0,y0,x1,y1], "path":"<avatar.png>", "fit":"inside", "pad":5 }
  ]
}
image overlay fit: "cover" fills the box and crops overflow; "inside" fits the WHOLE photo inside
the box (never cropped/stretched), centered, with a 0-15% edge "pad" so the template frame shows
around it — use "inside" for camera/avatar boxes so faces are never clipped.
Every overlay is optional — omit "overlays" to just fit the recording + captions.
"""
import json, os, subprocess, sys, shutil
from PIL import Image, ImageDraw, ImageFont

FONTS = {
    "arial_narrow_bold": "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
    "arial_bold": "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "menlo": "/System/Library/Fonts/Menlo.ttc",
    "helvetica": "/System/Library/Fonts/HelveticaNeue.ttc",
}


def ffbin(name):
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.abspath(os.path.join(here, "..", "..", "..", ".."))
    cand = os.path.join(repo, "node_modules", "ffmpeg-static", name)
    if os.path.exists(cand):
        return cand
    return shutil.which(name) or name


FFMPEG = ffbin("ffmpeg")
FFPROBE = ffbin("ffprobe")  # ffmpeg-static ships no ffprobe; falls back to PATH


def detect_stage(im):
    """Largest solid-white rectangle: rows whose longest white run is very wide."""
    W, H = im.size
    px = im.load()

    def longrun(y):
        best = cur = cs = bs = 0
        for x in range(W):
            r, g, b = px[x, y][:3]
            if r > 245 and g > 245 and b > 245:
                if cur == 0:
                    cs = x
                cur += 1
                if cur > best:
                    best, bs = cur, cs
            else:
                cur = 0
        return best, bs, bs + best - 1

    rows = []
    for y in range(0, H, 2):
        b, x0, x1 = longrun(y)
        if b > W * 0.4:
            rows.append((y, x0, x1))
    if not rows:
        raise SystemExit("could not auto-detect a white stage; pass 'stage':[x,y,w,h]")
    ys = [r[0] for r in rows]
    x0 = min(r[1] for r in rows)
    x1 = max(r[2] for r in rows)
    return [x0, min(ys), x1 - x0 + 1, max(ys) - min(ys) + 1]


def modal_bg(im):
    """Dominant flat background color, ignoring the white stage and green accents."""
    from collections import Counter
    W, H = im.size
    px = im.load()
    c = Counter()
    for y in range(0, H, 6):
        for x in range(0, W, 6):
            r, g, b = px[x, y][:3]
            if r > 225 and g > 225 and b > 225:      # skip white stage
                continue
            if g > r + 25 and g > b + 25:             # skip green accents
                continue
            c[(r, g, b)] += 1
    return c.most_common(1)[0][0]


def bake_overlays(im, overlays):
    d = ImageDraw.Draw(im)
    default_bg = modal_bg(im)

    def tracked_w(text, font, sp):
        w = 0
        for ch in text:
            bb = font.getbbox(ch)
            w += (bb[2] - bb[0]) + sp
        return w - sp if text else 0

    def draw_tracked(x, y, text, font, fill, sp):
        cx = x
        for ch in text:
            d.text((cx, y), ch, font=font, fill=fill)
            bb = font.getbbox(ch)
            cx += (bb[2] - bb[0]) + sp

    for ov in overlays:
        if ov.get("cover"):
            x0, y0, x1, y1 = ov["cover"]
            # fill with the template's dominant bg color (override per-overlay via "bg":[r,g,b])
            bg = tuple(ov["bg"]) if ov.get("bg") else default_bg
            d.rectangle([x0, y0, x1, y1], fill=bg)
        if ov["type"] == "text":
            font = ImageFont.truetype(FONTS.get(ov["font"], ov["font"]), ov["size"])
            fill = tuple(ov["color"])
            sp = ov.get("track", 0)
            if ov.get("right"):
                x, y = ov["right"]
                w = tracked_w(ov["text"], font, sp)
                draw_tracked(x - w, y, ov["text"], font, fill, sp)
            else:
                x, y = ov["pos"]
                draw_tracked(x, y, ov["text"], font, fill, sp)
        elif ov["type"] == "image":
            bx0, by0, bx1, by1 = ov["box"]
            bw, bh = bx1 - bx0, by1 - by0
            ph = Image.open(ov["path"]).convert("RGB")
            pw, phh = ph.size
            fit = ov.get("fit", "cover")
            if fit == "inside":
                # contain: fit the WHOLE photo inside the box (never cropped, never stretched),
                # centered, with a 0-15% edge pad; the template's box background shows around it
                # (same responsive rule as the stage window-fit). Use for camera/avatar boxes.
                pad = min(15, max(0, ov.get("pad", 5))) / 100.0
                ipx, ipy = round(bw * pad), round(bh * pad)
                iw, ih = bw - 2 * ipx, bh - 2 * ipy
                s = min(iw / pw, ih / phh)
                nw, nh = max(1, int(pw * s)), max(1, int(phh * s))
                ph = ph.resize((nw, nh))
                ox = bx0 + ipx + (iw - nw) // 2
                oy = by0 + ipy + (ih - nh) // 2
                im.paste(ph, (ox, oy))
            else:
                # cover: fill the box, cropping overflow (edges lost)
                s = max(bw / pw, bh / phh) if fit == "cover" else min(bw / pw, bh / phh)
                ph = ph.resize((int(pw * s), int(phh * s)))
                nw, nh = ph.size
                lft, top = (nw - bw) // 2, (nh - bh) // 2
                ph = ph.crop((lft, top, lft + bw, top + bh))
                im.paste(ph, (bx0, by0))


def dur(path):
    return float(subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).decode().strip())


def main():
    if len(sys.argv) < 3 or sys.argv[1] != "--config":
        sys.exit(__doc__)
    cfg = json.load(open(sys.argv[2]))
    base = os.path.dirname(os.path.abspath(sys.argv[2]))

    def rp(p):
        return p if os.path.isabs(p) else os.path.join(base, p)

    bg_path = rp(cfg["background"])
    im = Image.open(bg_path).convert("RGB")
    BW, BH = im.size

    ovs = cfg.get("overlays", [])
    for ov in ovs:
        if ov.get("path"):
            ov["path"] = rp(ov["path"])
    bake_overlays(im, ovs)

    baked = os.path.join(base, "bg_baked.png")
    im.save(baked)

    stage = cfg.get("stage") or detect_stage(im)
    sx, sy, sw, sh = stage

    ow = cfg.get("out_width", 1920)
    sf = ow / BW
    oh = round(BH * sf / 2) * 2
    # stage in output space (even)
    Sx = round(sx * sf); Sy = round(sy * sf)
    Sw = round(sw * sf / 2) * 2; Sh = round(sh * sf / 2) * 2

    # inset the recording inside the stage by stage_pad% on every edge, then center it
    # (responsive, never stretched — the recording keeps its aspect ratio)
    pad = min(15, max(1, cfg.get("stage_pad", 5))) / 100.0
    px = round(Sw * pad); py = round(Sh * pad)
    Ix, Iy = Sx + px, Sy + py
    Iw = (Sw - 2 * px) // 2 * 2; Ih = (Sh - 2 * py) // 2 * 2

    fit = cfg.get("fit", "inside")
    if fit == "inside":
        scr = f"scale={Iw}:{Ih}:force_original_aspect_ratio=decrease"
    else:
        scr = f"scale={Iw}:{Ih}:force_original_aspect_ratio=increase,crop={Iw}:{Ih}"
    ov_x = f"({Ix}+({Iw}-overlay_w)/2)"
    ov_y = f"({Iy}+({Ih}-overlay_h)/2)"

    cap = cfg.get("caption", {})
    size_px = cap.get("size_px", 34)
    color = cap.get("color", "FFFFFF")
    outline = cap.get("outline", 2)
    # libass script units: X uses PlayResX≈384, Y uses PlayResY≈288
    fs = max(1, round(size_px * 288 / oh))
    mL = round(Sx * 384 / ow)
    mR = round((ow - Sx - Sw) * 384 / ow)
    if cap.get("place", "below") == "below":
        band_bottom_px = 34  # text sits ~this many px above the frame bottom
        mV = round(band_bottom_px * 288 / oh)
    else:  # stage-bottom (over recording)
        mV = round((oh - (Sy + Sh) + 24) * 288 / oh)
    prim = f"&H00{color[4:6]}{color[2:4]}{color[0:2]}&"  # RGB hex -> &H00BBGGRR

    srt = rp(cfg["srt"])
    esrt = srt.replace(":", r"\:")
    style = (f"Fontsize={fs},Bold=1,Alignment=2,MarginL={mL},MarginR={mR},MarginV={mV},"
             f"Outline={outline},Shadow=0,PrimaryColour={prim},OutlineColour=&H00202020&")

    nar = rp(cfg["narration"])
    out = rp(cfg["out"])
    T = round(dur(nar) + 1.2, 2)

    fc = (f"[0:v]scale={ow}:{oh}[bg];[1:v]{scr}[scr];"
          f"[bg][scr]overlay={ov_x}:{ov_y}[v1];"
          f"[v1]subtitles='{esrt}':force_style='{style}'[v]")
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-i", baked, "-i", rp(cfg["recording"]),
           "-i", nar, "-filter_complex", fc, "-map", "[v]", "-map", "2:a:0",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", str(T), out]
    subprocess.check_call(cmd)
    print(f"OUT={out}\nstage={stage}\nout={ow}x{oh} fit={fit} caption_fs={fs} mV={mV}")


if __name__ == "__main__":
    main()
