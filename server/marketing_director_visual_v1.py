"""Local measured frame characteristics. No face/emotion recognition or image LLM."""
import math
import subprocess
from statistics import mean

WIDTH, HEIGHT, INTERVAL = 96, 54, 2
PIXELS = WIDTH * HEIGHT


def frame_metrics(raw, previous=None):
    if len(raw) != PIXELS or previous is not None and len(previous) != PIXELS:
        raise ValueError("director_visual_invalid_frame")
    light = sum(raw) / PIXELS
    contrast = math.sqrt(sum((p-light)**2 for p in raw)/PIXELS)
    horizontal = sum(abs(raw[y*WIDTH+x]-raw[y*WIDTH+x-1])
                     for y in range(HEIGHT) for x in range(1,WIDTH))
    vertical = sum(abs(raw[y*WIDTH+x]-raw[(y-1)*WIDTH+x])
                   for y in range(1,HEIGHT) for x in range(WIDTH))
    detail = (horizontal+vertical)/(HEIGHT*(WIDTH-1)+(HEIGHT-1)*WIDTH)
    change = sum(abs(a-b) for a,b in zip(raw,previous))/PIXELS if previous is not None else None
    clipped = sum(p<=8 or p>=247 for p in raw)/PIXELS
    return {"brightness":round(light,2),"contrast":round(contrast,2),
            "edge_detail":round(detail,2),"frame_change":round(change,2) if change is not None else None,
            "clipped_fraction":round(clipped,4)}


def sample_frames(path,duration):
    from marketing_video_renderer_v1 import binary
    # Fixed small grayscale frames; bounded to at most 301 samples for 10 minutes.
    # FPS filter gives regular output timestamps, not an exact source shot boundary.
    count = min(301,max(1,math.ceil(duration/INTERVAL)))
    result = subprocess.run([binary("ffmpeg"),"-nostdin","-v","error","-i",str(path),
        "-map","0:v:0","-an","-sn","-vf",
        f"fps=1/{INTERVAL}:start_time=0,scale={WIDTH}:{HEIGHT},format=gray",
        "-frames:v",str(count),"-f","rawvideo","-pix_fmt","gray","pipe:1"],
        capture_output=True,check=True,timeout=max(90,int(duration*3)))
    raw = result.stdout
    if not raw or len(raw)%PIXELS or len(raw)>count*PIXELS:
        raise ValueError("director_visual_sampling_failed")
    samples=[]
    previous=None
    for i in range(len(raw)//PIXELS):
        frame=raw[i*PIXELS:(i+1)*PIXELS]
        samples.append(dict(frame_metrics(frame,previous),time=i*INTERVAL))
        previous=frame
    return samples


def summarize_interval(samples,start,end):
    selected=[s for s in samples if start<=s["time"]<end]
    # Short passages between samples do not receive invented measurements.
    if not selected:
        return None
    result={"samples":len(selected)}
    for key in ("brightness","contrast","edge_detail","frame_change","clipped_fraction"):
        values=[s[key] for s in selected if s[key] is not None]
        result[key]=round(mean(values),3) if values else None
    return result


def quality_hint(features):
    # Conservative technical tie-break only, never a proxy for human expression.
    if not features:
        return 0
    return -features["clipped_fraction"] + min(features["edge_detail"]/25,1)*.15
