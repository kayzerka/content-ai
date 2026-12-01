"""Local editorial video rendering. No external publication."""
import json
import os
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4
from marketing_studio_limits_v1 import MAX_PROJECT_SECONDS, MIN_PROJECT_SECONDS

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
    if not MIN_PROJECT_SECONDS <= duration <= MAX_PROJECT_SECONDS:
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
        ], check=True, timeout=max(180, int(duration * 12)), capture_output=True)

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


def audio_track_filter(index, track):
    """Apply the same whole-track parameters as the timeline preview."""
    rate = track.get("rate", 1)
    offset = track.get("offset", 0)
    length = track["length"] / rate
    fade_in = min(length, track["fade_in"])
    fade_out = min(length, track["fade_out"])
    filters = [
        f"atrim=duration={track['length']}",
        "asetpts=PTS-STARTPTS",
        f"atempo={rate}",
        "aresample=48000",
        "aformat=channel_layouts=stereo",
        f"volume={track['volume']}",
    ]
    if fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in}")
    if fade_out > 0:
        filters.append(f"afade=t=out:st={length-fade_out}:d={fade_out}")
    filters.extend([f"adelay={round(offset*1000)}:all=1", "apad"])
    return f"[{index}:a]" + ",".join(filters) + f"[a{index}]"


def render_animated(destination, duration, frame, tracks, background_video=None, *, fps=12):
    """Render original frames and mix explicitly supplied local audio fragments."""
    from tempfile import TemporaryDirectory
    from marketing_director_progress_v1 import report
    destination = Path(destination)
    if destination.exists():
        raise ValueError("immutable_video_exists")
    if not MIN_PROJECT_SECONDS <= duration <= MAX_PROJECT_SECONDS:
        raise ValueError("invalid_video_duration")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        if fps not in (12,30):
            raise ValueError("invalid_render_fps")
        import math
        count = math.ceil(duration * fps)
        # The existing renderer materializes JPEG frames. Reserve conservative
        # headroom before starting long jobs rather than filling the disk.
        if shutil.disk_usage(root).free < count * 500_000 * (2 if background_video is not None else 1) + 128_000_000:
            raise ValueError("insufficient_render_disk_space")
        report("mobile_phase",phase="prepare_frames")
        backgrounds = None
        if background_video is not None:
            # Match the canvas cover crop and repeat short clips. Source audio
            # is intentionally excluded; only explicit montage tracks are mixed.
            backgrounds = root / "background"
            backgrounds.mkdir()
            subprocess.run([
                binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin",
                "-stream_loop", "-1", "-i", str(background_video), "-an",
                "-vf", f"fps={fps},scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1",
                "-frames:v", str(count), "-start_number", "0", "-q:v", "2",
                str(backgrounds / "%05d.jpg")
            ], check=True, timeout=max(180, int(duration * 12)), capture_output=True)
            if not all((backgrounds / ("%05d.jpg" % n)).is_file() for n in range(count)):
                raise ValueError("background_video_frames_missing")
        report("mobile_phase",phase="render_graphics")
        for n in range(count):
            data = frame(n / fps, backgrounds / ("%05d.jpg" % n)) if backgrounds is not None else frame(n / fps)
            (root / ("%05d.jpg" % n)).write_bytes(data)
            if n==0 or (n+1)%max(1,fps)==0 or n+1==count:report("render_frames",done=n+1,total=count)
        args = [binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin",
                "-framerate", str(fps), "-i", str(root / "%05d.jpg")]
        filters = []
        for i, track in enumerate(tracks, 1):
            args += ["-ss", str(track["start"]), "-i", str(track["path"])]
            filters.append(audio_track_filter(i, track))
        if filters:
            filters.append("".join(f"[a{i}]" for i in range(1,len(tracks)+1))+f"amix=inputs={len(tracks)}:duration=longest:normalize=0,alimiter=limit=0.95:level=0:latency=1[a]")
            args += ["-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[a]"]
        else:
            args += ["-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-map","0:v","-map","1:a"]
        tmp = root / "render.mp4"
        args += ["-t",str(duration),"-vf","scale=1080:1920,setsar=1,format=yuv420p","-r","30","-c:v","libx264","-preset","fast","-crf","21","-c:a","aac","-movflags","+faststart",str(tmp)]
        report("mobile_phase",phase="encode")
        subprocess.run(args,check=True,timeout=max(240, int(duration * 16)),capture_output=True)
        shutil.copyfile(tmp,destination)
