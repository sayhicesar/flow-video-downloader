#!/usr/bin/env bash
# Downloads $VIDEO_URL and leaves one Flow-ready MP4 (H.264 + AAC, yuv420p) in ./out
set -euo pipefail

case "${VIDEO_URL:-}" in
  http://*|https://*) ;;
  *) echo "::error::URL must start with http:// or https://"; exit 1 ;;
esac

mkdir -p work out
cookie_args=()
if [ -n "${YT_COOKIES:-}" ]; then
  printf '%s\n' "$YT_COOKIES" > cookies.txt
  cookie_args=(--cookies cookies.txt)
  echo "Using YT_COOKIES secret"
fi

# Prefer H.264 (avc1) so no re-encode is needed; fall back to anything.
yt-dlp --no-playlist --newline ${cookie_args[@]+"${cookie_args[@]}"} \
  -f "bv*[vcodec^=avc1][height<=1920]+ba[ext=m4a]/b[vcodec^=avc1]/bv*+ba/b" \
  --merge-output-format mp4 \
  -o "work/%(title).70B [%(id)s].%(ext)s" \
  -- "$VIDEO_URL"

src=$(find work -type f \( -name '*.mp4' -o -name '*.mkv' -o -name '*.webm' -o -name '*.mov' \) | head -1)
[ -n "$src" ] || { echo "::error::Nothing was downloaded"; exit 1; }

name=$(basename "${src%.*}" | tr -cd '[:alnum:] ._()[]-' | sed 's/  */ /g; s/^ //; s/ $//')
[ -n "$name" ] || name=video
dst="out/${name}.mp4"

vcodec=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$src")
pixfmt=$(ffprobe -v error -select_streams v:0 -show_entries stream=pix_fmt -of csv=p=0 "$src")
acodec=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "$src" || true)
echo "Source: video=$vcodec ($pixfmt) audio=${acodec:-none}"

if [ "$vcodec" = "h264" ] && [ "$pixfmt" = "yuv420p" ] && { [ -z "$acodec" ] || [ "$acodec" = "aac" ]; }; then
  ffmpeg -v error -y -i "$src" -c copy -movflags +faststart "$dst"
else
  ffmpeg -v error -y -i "$src" \
    -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1,fps='min(source_fps,60)'" \
    -c:v libx264 -profile:v high -pix_fmt yuv420p -crf 18 -preset medium \
    -c:a aac -b:a 192k -movflags +faststart "$dst"
fi

ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate -show_entries format=duration -of compact "$dst"
{
  echo "### Ready for Flow"
  echo "- File: \`$(basename "$dst")\`"
  echo "- Size: $(du -h "$dst" | cut -f1)"
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
