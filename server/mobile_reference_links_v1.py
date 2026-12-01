"""Download individual public reference videos for local analysis, without accounts."""
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

MAX_BYTES=500_000_000
MAX_SECONDS=180

def normalize_url(value):
    """Allow known video-page shapes only; discard tracking parameters.
    No generic URL extractor, arbitrary hosts, local files or playlists.
    """
    if not isinstance(value,str) or len(value)>2048 or any(ord(c)<32 for c in value):
        raise ValueError("Некоректне посилання.")
    try:
        p=urlsplit(value.strip())
        if p.scheme!="https" or p.username or p.password or p.port is not None:
            raise ValueError()
        host=p.hostname or ""
    except ValueError:
        raise ValueError("Потрібне звичайне HTTPS-посилання на ролик.") from None
    path=p.path
    if host in ("instagram.com","www.instagram.com","m.instagram.com"):
        m=re.fullmatch(r"/(reel|reels|p|tv)/([A-Za-z0-9_-]+)/?",path)
        if m:return "https://www.instagram.com/"+("reel" if m[1]=="reels" else m[1])+"/"+m[2]+"/"
    elif host in ("youtube.com","www.youtube.com","m.youtube.com","youtu.be"):
        if host=="youtu.be":m=re.fullmatch(r"/([A-Za-z0-9_-]{11})/?",path)
        elif path=="/watch":
            ids=parse_qs(p.query).get("v",[])
            m=re.fullmatch(r"([A-Za-z0-9_-]{11})",ids[0]) if len(ids)==1 else None
        else:m=re.fullmatch(r"/(?:shorts|live)/([A-Za-z0-9_-]{11})/?",path)
        if m:return "https://www.youtube.com/watch?v="+m[1]
    elif host in ("tiktok.com","www.tiktok.com","m.tiktok.com"):
        m=re.fullmatch(r"/(@[A-Za-z0-9_.-]+/video/[0-9]+|t/[A-Za-z0-9]+)/?",path)
        if m:return "https://www.tiktok.com/"+m[1]
    elif host in ("vm.tiktok.com","vt.tiktok.com"):
        if re.fullmatch(r"/[A-Za-z0-9]+/?",path):return "https://"+host+path
    elif host in ("facebook.com","www.facebook.com","m.facebook.com"):
        m=re.fullmatch(r"/(reel/[0-9]+|share/[rv]/[A-Za-z0-9]+|[A-Za-z0-9_.-]+/videos/[0-9]+)/?",path)
        if m:return "https://www.facebook.com/"+m[1]+"/"
        if path in ("/watch","/watch/"):
            ids=parse_qs(p.query).get("v",[])
            if len(ids)==1 and re.fullmatch(r"[0-9]+",ids[0]):return "https://www.facebook.com/watch/?v="+ids[0]
    elif host=="fb.watch" and re.fullmatch(r"/[A-Za-z0-9_-]+/?",path):
        return "https://fb.watch"+path
    raise ValueError("Підтримуються окремі Reels, TikTok, YouTube Shorts/відео та Facebook-ролики, не профілі чи плейлисти.")


def inspect_reference(path):
    """References can be silent; the actual talking-head editor still requires audio."""
    from marketing_video_renderer_v1 import binary
    result=subprocess.run([binary("ffprobe"),"-v","error","-show_format","-show_streams","-of","json",str(path)],
                          capture_output=True,check=True,timeout=30)
    info=json.loads(result.stdout)
    streams=info.get("streams",[])
    if not any(s.get("codec_type")=="video" for s in streams):raise ValueError("reference_missing_video")
    duration=float(info["format"]["duration"])
    if not math.isfinite(duration) or not .1<=duration<=MAX_SECONDS:raise ValueError("reference_duration_invalid")
    return duration,any(s.get("codec_type")=="audio" for s in streams)


def download_reference(url,directory):
    """Use a bounded subprocess and a private scratch directory.
    Platform access restrictions are surfaced, not bypassed.
    """
    from marketing_video_renderer_v1 import binary
    import importlib.util
    if importlib.util.find_spec("yt_dlp") is None:
        raise RuntimeError("На Mac не встановлено yt-dlp.")
    url=normalize_url(url)
    directory=Path(directory)
    if shutil.disk_usage(directory).free<MAX_BYTES*2+128_000_000:
        raise RuntimeError("Недостатньо місця на Mac.")
    cmd=[sys.executable,"-m","yt_dlp","--ignore-config","--no-plugin-dirs",
         "--no-playlist","--playlist-items","1","--no-warnings","--no-progress",
         "--socket-timeout","20","--retries","1","--fragment-retries","1",
         "--js-runtimes","node","--xff","never",
         "--match-filters","duration <=? 180 & !is_live",
         "--max-filesize","500M","--ffmpeg-location",binary("ffmpeg"),
         "--merge-output-format","mp4","--no-write-thumbnail",
         "-o",str(directory/"reference.%(ext)s"),
         "--print","after_move:%(title)j","--",url]
    try:
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=300,check=False)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Платформа не відповіла вчасно.") from exc
    files=[p for p in directory.glob("reference.*") if p.is_file() and p.suffix.lower() in (".mp4",".webm",".mkv",".mov",".m4v")]
    if result.returncode or len(files)!=1:
        # Do not expose cookies, signed CDN URLs or other credentials from stderr.
        errors=[line for line in result.stderr.splitlines() if line.startswith("ERROR:")]
        detail=errors[-1] if errors else "Немає завершеного відеофайлу"
        detail=re.sub(r"https?://[^\s]+","[URL]",detail)
        raise RuntimeError("Не вдалося отримати відео: "+detail[:240])
    path=files[0]
    if not 0<path.stat().st_size<=MAX_BYTES:raise RuntimeError("Відео перевищує допустимий розмір.")
    inspect_reference(path)
    try:title=json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError,IndexError):title=""
    return path,(title[:120] if isinstance(title,str) and title.strip() else url[:120])


def analyze_link(url,root,asr_mode):
    from mobile_video_editorial_v1 import reference_metrics
    with tempfile.TemporaryDirectory(prefix="link-",dir=root) as tmp:
        path,title=download_reference(url,tmp)
        return title,reference_metrics(path,asr_mode)
