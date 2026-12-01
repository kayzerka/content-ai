"""Local whisper.cpp adapter. Uses observed segment offsets, never inferred word timing."""
import json
import logging
import math
import os
import subprocess
from pathlib import Path
from typing import Literal

from marketing_director_cache_v1 import file_identity

LOG = logging.getLogger("uvicorn.error")

ASRMode = Literal["legacy", "small", "turbo"]
ROOT_DEFAULT = "/Volumes/B/Regresolog/whisper_director"
PROFILES = {"small": ("ggml-small.bin",4), "turbo": ("ggml-large-v3-turbo-q5_0.bin",8)}


def configuration(mode):
    if mode not in PROFILES:
        raise ValueError("director_whisper_invalid_profile")
    root=Path(os.getenv("AI_DIRECTOR_CPP_ROOT",ROOT_DEFAULT)).expanduser()
    filename,threads=PROFILES[mode]
    cli=root/"build/bin/whisper-cli"
    model=root/"models"/filename
    if not cli.is_file() or not os.access(cli,os.X_OK):
        raise ValueError("director_whisper_cpp_missing")
    if not model.is_file():
        raise ValueError("director_whisper_cpp_model_missing")
    return cli,model,threads


def available():
    result={"legacy":True}
    for mode in PROFILES:
        try:
            configuration(mode)
        except (ValueError,OSError):
            result[mode]=False
        else:
            result[mode]=True
    return result


def cache_config(mode,duration):
    cli,model,threads=configuration(mode)
    # Include linked libraries as well: replacing the dylib can change decoding.
    libs=sorted(p for p in cli.parent.glob("*.dylib") if p.is_file())
    return {"version":2,"engine":"whisper.cpp","mode":mode,"duration":duration,
            "cli":file_identity(cli),"libs":[file_identity(p) for p in libs],
            "model":file_identity(model),"threads":threads,"language":"uk",
            "context":1500,"beam":1,"best_of":1,"word_split":True,"audio":"pcm16_16000_v1"}


def parse_json(data,duration):
    if not isinstance(data,dict) or not isinstance(data.get("transcription"),list):
        raise ValueError("director_whisper_cpp_invalid_json")
    words=[]
    grouped=0
    clipped=0
    trimmed=0
    previous_start=0.
    has_positive=False

    def invalid(index,start,end,reason):
        LOG.warning("director whisper.cpp invalid timing segment=%s start=%s end=%s duration=%s reason=%s",
                    index,start,end,duration,reason)
        raise ValueError("director_whisper_cpp_invalid_timing")

    def combine(left,right):
        # Preserve text and the union of observed intervals; do not interpolate.
        return {"word":left["word"]+" "+right["word"],
                "start":min(left["start"],right["start"]),
                "end":max(left["end"],right["end"]),
                "probability":min(left["probability"],right["probability"])}

    for index,segment in enumerate(data["transcription"]):
        text=" ".join(segment["text"].split())
        if not text:
            continue
        offsets=segment["offsets"]
        start=float(offsets["from"])/1000
        end=float(offsets["to"])/1000
        if not math.isfinite(start) or not math.isfinite(end) or start<0 or end<start:
            invalid(index,start,end,"invalid_interval")
        if start>duration or (start==duration and end>duration):
            invalid(index,start,end,"outside_media")
        if start<previous_start-.08:
            invalid(index,start,end,"backwards_start")
        previous_start=start
        if end>duration:
            # Only use the portion of a real interval inside the source.
            end=duration
            clipped+=1
        has_positive=has_positive or end>start
        probs=[]
        for token in segment.get("tokens",[]):
            t=token.get("text","").strip()
            p=token.get("p")
            if t and not t.startswith("[_") and type(p) in (float,int) and math.isfinite(p) and 0<=p<=1:
                probs.append(p)
        unit={"word":text,"start":start,"end":end,"probability":min(probs) if probs else 0.}
        # A small boundary overlap can be resolved using the previous
        # observed end, preserving individual timed words.
        if words and 0<words[-1]["end"]-start<=.08+1e-9 and end>words[-1]["end"] and end>start:
            unit["start"]=words[-1]["end"]
            trimmed+=1
        # Word splitting can emit punctuation or words with zero-length
        # offsets, and adjacent intervals can overlap. Keep their text in
        # an observed timed group, not a fake individual word interval.
        while words and (unit["start"]<words[-1]["end"] or
                         unit["start"]==unit["end"] or
                         words[-1]["start"]==words[-1]["end"]):
            if unit["end"]<words[-1]["start"]:
                invalid(index,start,end,"disjoint_backwards_interval")
            unit=combine(words.pop(),unit)
            grouped+=1
        words.append(unit)
    if not words:
        raise ValueError("no_spoken_words")
    if not has_positive or any(w["end"]<=w["start"] for w in words):
        invalid(len(data["transcription"])-1,words[0]["start"],words[-1]["end"],"no_positive_interval")
    if grouped or clipped or trimmed:
        LOG.warning("director whisper.cpp timing normalized grouped=%s clipped=%s trimmed=%s units=%s duration=%s",
                    grouped,clipped,trimmed,len(words),duration)
    return words


def recognize(wav,mode,duration):
    from marketing_video_renderer_v1 import binary
    cli,model,threads=configuration(mode)
    wav=Path(wav)
    normalized=wav.parent/"asr16.wav"
    output=wav.parent/"cpp_result"
    subprocess.run([binary("ffmpeg"),"-nostdin","-v","error","-y","-i",str(wav),
                    "-ac","1","-ar","16000","-c:a","pcm_s16le",str(normalized)],
                   capture_output=True,check=True,timeout=90)
    args=[str(cli),"-m",str(model),"-f",str(normalized),"-l","uk",
          "-t",str(threads),"-ng","-ac","1500","-bs","1","-bo","1",
          "-ml","1","-sow","-ojf","-of",str(output)]
    from marketing_director_progress_v1 import ACTIVE,report
    key=ACTIVE.get()
    timeout=max(600,int(duration*15))
    if key and key[0]=="mobile":
        result=run_with_progress(args+["-pp"],wav.parent,timeout,report)
    else:
        result=subprocess.run(args,capture_output=True,timeout=timeout)
    path=output.with_suffix(".json")
    if result.returncode or not path.is_file() or path.stat().st_size>64*1024*1024:
        raise ValueError("director_whisper_cpp_failed")
    return parse_json(json.loads(path.read_text(encoding="utf-8")),duration)


def run_with_progress(args,folder,timeout,report):
    """Read real whisper.cpp -pp output without blocking on pipes."""
    import re
    import time
    from types import SimpleNamespace
    log=Path(folder)/"whisper-progress.log"
    started=time.monotonic()
    last=-1
    carry=b""
    with log.open("wb") as out,log.open("rb") as reader:
        proc=subprocess.Popen(args,stdout=out,stderr=subprocess.STDOUT)
        try:
            while True:
                code=proc.poll()
                block=carry+reader.read()
                # Preserve a split progress line between reads.
                matches=re.findall(rb"progress\s*=\s*(\d{1,3})%",block)
                carry=block[-128:]
                for value in matches:
                    percent=min(100,int(value))
                    if percent>last:
                        last=percent
                        report("whisper_percent",percent=percent)
                if code is not None:
                    return SimpleNamespace(returncode=code)
                if time.monotonic()-started>timeout:
                    raise subprocess.TimeoutExpired(args,timeout)
                time.sleep(.5)
        finally:
            if proc.poll() is None:
                proc.kill();proc.wait()
