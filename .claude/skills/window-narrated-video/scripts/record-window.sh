#!/usr/bin/env bash
# Screen-record ONE macOS app window (cropped from the display capture) for the length of a
# narration track, then mux the narration + burn synced captions. macOS only.
#
# Usage:
#   record-window.sh --app "iTerm" --narration <mp3> --srt <srt> --out <mp4> \
#                    [--bounds x,y,w,h] [--device 2] [--fontsize 13] [--tail 2] [--no-open]
#   record-window.sh --list          # list avfoundation capture devices
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$(cd "$SKILL_DIR/../../.." && pwd)"
FFMPEG="$REPO/node_modules/ffmpeg-static/ffmpeg";  [ -x "$FFMPEG" ]  || FFMPEG="$(command -v ffmpeg)"
FFPROBE="$REPO/node_modules/ffmpeg-static/ffprobe"; [ -x "$FFPROBE" ] || FFPROBE="$(command -v ffprobe)"

APP="iTerm"; NARR=""; SRT=""; OUT=""; BOUNDS=""; BOUNDS_EXPLICIT=0; DEVICE="2"; FONTSIZE="13"; TAIL="2"; OPEN=1
while [ $# -gt 0 ]; do
  case "$1" in
    --list) "$FFMPEG" -f avfoundation -list_devices true -i "" 2>&1 | grep -iE "screen|capture|\[[0-9]\]"; exit 0 ;;
    --app) APP="$2"; shift 2 ;;
    --narration) NARR="$2"; shift 2 ;;
    --srt) SRT="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --bounds) BOUNDS="$2"; BOUNDS_EXPLICIT=1; shift 2 ;;
    --device) DEVICE="$2"; shift 2 ;;
    --fontsize) FONTSIZE="$2"; shift 2 ;;
    --tail) TAIL="$2"; shift 2 ;;
    --no-open) OPEN=0; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done
[ -n "$NARR" ] && [ -n "$SRT" ] && [ -n "$OUT" ] || { echo "need --narration --srt --out" >&2; exit 2; }
[ -f "$NARR" ] || { echo "narration not found: $NARR" >&2; exit 2; }

# --- window bounds (points) ---
if [ -z "$BOUNDS" ]; then
  osascript -e "tell application \"$APP\" to activate" 2>/dev/null || true
  BOUNDS="$(osascript -e "tell application \"$APP\" to get bounds of front window" 2>/dev/null || true)"
  [ -n "$BOUNDS" ] || { echo "could not read front window bounds of '$APP'; pass --bounds x,y,w,h" >&2; exit 3; }
fi
# AppleScript 'bounds' returns x1,y1,x2,y2 (corners). Explicit --bounds is x,y,w,h.
read -r B1 B2 B3 B4 <<<"$(echo "$BOUNDS" | tr ',' ' ')"
X="$B1"; Y="$B2"; W="$B3"; H="$B4"
if [ "$BOUNDS_EXPLICIT" -eq 0 ]; then
  # from AppleScript: convert far corner -> width/height
  W=$(( B3 - B1 )); H=$(( B4 - B2 ))
fi

# --- display point/pixel scale (Retina aware) ---
PTW="$(osascript -e 'tell application "Finder" to get bounds of window of desktop' 2>/dev/null | tr ',' ' ' | awk '{print $3}')"
PXW="$("$FFMPEG" -y -loglevel error -f avfoundation -i "${DEVICE}:none" -frames:v 1 -f null - 2>&1 | grep -oE '[0-9]+x[0-9]+' | head -1 | cut -dx -f1 || true)"
SCALE=1
if [ -n "${PTW:-}" ] && [ -n "${PXW:-}" ] && [ "$PTW" -gt 0 ]; then
  # integer scale (1 or 2); round
  SCALE=$(( (PXW + PTW/2) / PTW )); [ "$SCALE" -lt 1 ] && SCALE=1
fi

# --- crop rect in pixels, rounded to even ---
CX=$(( X * SCALE )); CY=$(( Y * SCALE )); CW=$(( W * SCALE )); CH=$(( H * SCALE ))
CX=$(( CX - CX % 2 )); CY=$(( CY - CY % 2 )); CW=$(( CW - CW % 2 )); CH=$(( CH - CH % 2 ))

DUR="$("$FFPROBE" -v error -show_entries format=duration -of csv=p=0 "$NARR")"
REC=$(python3 -c "import math;print(int(math.ceil(${DUR}+${TAIL})))")

echo "app='$APP' bounds=${X},${Y},${W},${H}pts scale=${SCALE}x crop=${CW}x${CH}+${CX}+${CY} rec=${REC}s"

RAW="${OUT%.*}.window_raw.mp4"
osascript -e "tell application \"$APP\" to activate" 2>/dev/null || true
"$FFMPEG" -y -loglevel error -f avfoundation -capture_cursor 1 -framerate 30 -i "${DEVICE}:none" -t "$REC" \
  -vf "crop=${CW}:${CH}:${CX}:${CY},fps=30,format=yuv420p" -c:v libx264 -preset veryfast -crf 21 "$RAW"

# escape srt path for the subtitles filter
ESRT="$(printf '%s' "$SRT" | sed -e 's/\\/\\\\/g' -e "s/'/\\\\'/g" -e 's/:/\\:/g')"
"$FFMPEG" -y -loglevel error -i "$RAW" -i "$NARR" \
  -vf "subtitles='${ESRT}':force_style='Fontsize=${FONTSIZE},Alignment=2,MarginV=24,Outline=1,Shadow=1,BorderStyle=1'" \
  -map 0:v:0 -map 1:a:0 -c:v libx264 -preset veryfast -crf 21 -c:a aac -b:a 192k -shortest "$OUT"

echo "OUT=$OUT"
"$FFPROBE" -v error -show_entries format=duration:stream=codec_type,width,height -of default=nw=1 "$OUT"
[ "$OPEN" -eq 1 ] && open "$OUT" || true
