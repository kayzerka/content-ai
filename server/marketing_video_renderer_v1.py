"""Local editorial video rendering. No external publication."""
import json
import os
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

def binary(name):
    value = os.getenv(name.upper() + "_BIN") or shutil.which(name)
    if not value:
        raise RuntimeError(name + "_not_available")
    return value

def render_reel(source, destination, duration=8):
    source = Path(source)
    destination = Path(destination)

    if not source.is_file():
        raise ValueError("source_image_missing")
    if destination.exists():
        raise ValueError("immutable_video_exists")
    if not 3 <= duration <= 60:
        raise ValueError("invalid_video_duration")

    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.parent / (uuid4().hex + ".mp4")

    try:
        subprocess.run([
            binary("ffmpeg"),
            "-hide_banner", "-loglevel", "error", "-nostdin",
            "-loop", "1", "-framerate", "30",
            "-i", str(source),
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", str(duration),
            "-vf",
            "scale=1080:1920:force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,"
            "setsar=1,format=yuv420p",
            "-c:v", "libx264",
            "-preset", "fast", "-crf", "21",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            "-shortest", str(tmp)
        ], check=True, timeout=180, capture_output=True)

        result = subprocess.run([
            binary("ffprobe"),
            "-v", "error",
            "-show_streams", "-show_format",
            "-of", "json", str(tmp)
        ], check=True, timeout=30, capture_output=True, text=True)

        info = json.loads(result.stdout)
        streams = info.get("streams", [])
        video = next(
            (s for s in streams if s.get("codec_type") == "video"),
            None
        )

        if not video or (
            video.get("width"),
            video.get("height"),
            video.get("codec_name")
        ) != (1080, 1920, "h264"):
            raise ValueError("invalid_rendered_video")

        actual_duration = float(info["format"]["duration"])
        if abs(actual_duration - duration) > 0.5:
            raise ValueError("invalid_rendered_duration")

        os.link(tmp, destination)

        return {
            "path": str(destination),
            "width": 1080,
            "height": 1920,
            "duration": actual_duration,
            "codec": "h264",
            "kind": "video",
            "outbound": False,
        }
    finally:
        tmp.unlink(missing_ok=True)
