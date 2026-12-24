#!/usr/bin/env bash
# Open Mira Studio on a virtual screen, run ui_tour.py, and save screenshots.
#   mira/tests/run_ui_tour.sh <path-to-mira-binary> <scene.blend> <out_dir>
set -u
BIN=$1; SCENE=$2; OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"; rm -f "$OUT"/ready_* "$OUT"/*.png
Xvfb :77 -screen 0 1600x900x24 >/dev/null 2>&1 &
XVFB=$!
sleep 2
export DISPLAY=:77 LIBGL_ALWAYS_SOFTWARE=1
"$BIN" --factory-startup --gpu-backend opengl "$SCENE" --python "$HERE/ui_tour.py" -- "$OUT" > "$OUT/mira_stdout.txt" 2>&1 &
APP=$!
for i in $(seq 1 600); do
  for f in "$OUT"/ready_*; do
    [ -e "$f" ] || continue
    name=$(basename "$f"); name=${name#ready_}
    if [ "$name" = "quit" ]; then rm -f "$f"; break 2; fi
    case "$name" in
      key_*) xdotool key "${name#key_}"; rm -f "$f"; continue;;
      move_*) xy="${name#move_}"; xdotool mousemove "${xy%_*}" "${xy#*_}"; rm -f "$f"; continue;;
    esac
    sleep 0.6
    import -window root "$OUT/$name.png"
    xdotool search --name "Mira Studio" getwindowname >> "$OUT/window_titles.txt" 2>/dev/null
    rm -f "$f"
  done
  sleep 0.2
done
sleep 2
kill $APP 2>/dev/null; kill $XVFB 2>/dev/null
ls "$OUT"
