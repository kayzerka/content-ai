"""Shared frame-anchored visual events and verified local final audio mastering."""
import json
import math
import subprocess
from typing import Literal

Style = Literal["none", "subtle", "dynamic"]
FPS = 30


def scenes_for_map(mapping, style):
    if style not in ("none","subtle","dynamic"):
        raise ValueError("director_invalid_style")
    events=[]
    for i,clip in enumerate(mapping):
        start,end=clip["output_start_frame"],clip["output_end_frame"]
        amount=0 if style=="none" or i%2 else (.04 if style=="subtle" else .08)
        events.append({"id":f"scene-{i}","kind":"zoom" if amount else "hold",
                       "start_frame":start,"end_frame":end,"scale_from":1.,
                       "scale_to":1+amount,"ramp_frames":min(8,max(1,end-start)),
                       "anchor":f"cut-{i}","transition":"hard_cut"})
    return events


def scene_presets(mapping):
    return {style:scenes_for_map(mapping,style) for style in ("none","subtle","dynamic")}


def zoom_at(scenes, time):
    frame=math.floor(max(0,time)*FPS+1e-6)
    for scene in scenes:
        if scene["start_frame"]<=frame<scene["end_frame"]:
            t=min(1.,(frame-scene["start_frame"])/scene["ramp_frames"])
            t=t*t*(3-2*t)
            return scene["scale_from"]+(scene["scale_to"]-scene["scale_from"])*t
    return 1.


def zoom_background(image, scale):
    if scale<=1:
        return image
    from PIL import Image
    w,h=image.size
    cw,ch=w/scale,h/scale
    return image.resize((w,h),Image.Resampling.BICUBIC,
                        box=((w-cw)/2,(h-ch)/2,(w+cw)/2,(h+ch)/2))


def measurement(source, duration):
    from marketing_video_renderer_v1 import binary
    cmd=[binary("ffmpeg"),"-nostdin","-hide_banner","-v","info","-i",str(source),
         "-map","0:a:0","-vn","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
         "-f","null","-"]
    raw=subprocess.run(cmd,capture_output=True,check=True,timeout=max(90,int(duration*4))).stderr.decode(errors="replace")
    start,end=raw.rfind("{"),raw.rfind("}")
    if start<0 or end<start:
        raise ValueError("director_loudness_measurement_failed")
    values=json.loads(raw[start:end+1])
    keys=("input_i","input_tp","input_lra","input_thresh","target_offset")
    measured={k:float(values[k]) for k in keys}
    if not all(math.isfinite(v) for v in measured.values()):
        raise ValueError("director_loudness_no_measurable_audio")
    return measured


def master_audio(source,destination,duration):
    """Two-pass loudnorm on the finished mix. Video is stream-copied unchanged."""
    from marketing_video_renderer_v1 import binary
    if destination.exists():
        raise ValueError("director_master_destination_exists")
    measured=measurement(source,duration)
    af=("loudnorm=I=-14:TP=-1.5:LRA=11:"
        f"measured_I={measured['input_i']}:measured_TP={measured['input_tp']}:"
        f"measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}:"
        f"offset={measured['target_offset']}:linear=true:print_format=summary")
    try:
        subprocess.run([binary("ffmpeg"),"-nostdin","-v","error","-i",str(source),
            "-map","0:v:0","-map","0:a:0","-c:v","copy","-af",af,
            "-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart",
            str(destination)],capture_output=True,check=True,timeout=max(90,int(duration*6)))
        result=measurement(destination,duration)
        if abs(result["input_i"]+14)>1 or result["input_tp"]>-1:
            raise ValueError("director_loudness_target_not_met")
        return {"integrated_lufs":result["input_i"],"true_peak_dbtp":result["input_tp"]}
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def verify_export(source,duration,*,width=1080,height=1920):
    """Check actual encoded streams before the existing publication boundary."""
    from fractions import Fraction
    from marketing_video_renderer_v1 import binary
    data=json.loads(subprocess.check_output([binary("ffprobe"),"-v","error","-show_streams",
        "-show_format","-of","json",str(source)],timeout=30))
    video=next((s for s in data["streams"] if s.get("codec_type")=="video"),None)
    audio=next((s for s in data["streams"] if s.get("codec_type")=="audio"),None)
    if not video or not audio:
        raise ValueError("director_qa_missing_stream")
    if (video.get("width"),video.get("height"),video.get("codec_name"))!=(width,height,"h264") or audio.get("codec_name")!="aac":
        raise ValueError("director_qa_invalid_format")
    try:
        fps=float(Fraction(video["avg_frame_rate"]))
        frames=int(video["nb_frames"])
        video_sec=float(video["duration"])
        audio_sec=float(audio["duration"])
        actual=float(data["format"]["duration"])
    except (ValueError,TypeError,KeyError,ZeroDivisionError):
        raise ValueError("director_qa_missing_timing") from None
    if not all(math.isfinite(x) for x in (fps,video_sec,audio_sec,actual)):
        raise ValueError("director_qa_missing_timing")
    if abs(fps-30)>.05 or abs(frames-round(duration*30))>2:
        raise ValueError("director_qa_frame_count")
    if max(abs(video_sec-duration),abs(audio_sec-duration),abs(actual-duration),abs(video_sec-audio_sec))>.15:
        raise ValueError("director_qa_duration_mismatch")
    return {"width":width,"height":height,"fps":fps,"frames":frames,
            "video_duration":video_sec,"audio_duration":audio_sec,"duration":actual,
            "video_codec":"h264","audio_codec":"aac","validated":True}
