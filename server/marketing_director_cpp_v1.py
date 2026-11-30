"""Local whisper.cpp adapter. Uses observed segment offsets, never inferred word timing."""
import json
import math
import os
import subprocess
from pathlib import Path
from typing import Literal

from marketing_director_cache_v1 import file_identity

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
    return {"version":1,"engine":"whisper.cpp","mode":mode,"duration":duration,
            "cli":file_identity(cli),"libs":[file_identity(p) for p in libs],
            "model":file_identity(model),"threads":threads,"language":"uk",
            "context":1500,"beam":1,"best_of":1,"word_split":True,"audio":"pcm16_16000_v1"}


def parse_json(data,duration):
    if not isinstance(data,dict) or not isinstance(data.get("transcription"),list):
        raise ValueError("director_whisper_cpp_invalid_json")
    words=[]
    last=0.
    for segment in data["transcription"]:
        text=" ".join(segment["text"].split())
        if not text:
            continue
        offsets=segment["offsets"]
        start=float(offsets["from"])/1000
        end=float(offsets["to"])/1000
        if not math.isfinite(start) or not math.isfinite(end) or start<0 or end>duration+.1 or end<=start or start<last-.08:
            raise ValueError("director_whisper_cpp_invalid_timing")
        start=max(last,start)
        end=min(end,duration)
        if end<=start:
            raise ValueError("director_whisper_cpp_invalid_timing")
        # Full JSON contains token-level probabilities. Exclude control tokens.
        probs=[]
        for token in segment.get("tokens",[]):
            t=token.get("text","").strip()
            p=token.get("p")
            if t and not t.startswith("[_") and type(p) in (float,int) and math.isfinite(p) and 0<=p<=1:
                probs.append(p)
        # Missing confidence is deliberately marked uncertain, not fabricated.
        probability=min(probs) if probs else 0.
        # A word-split segment may still contain multiple words. Preserve the
        # actual interval as one timed unit instead of inventing sub-word edges.
        words.append({"word":text,"start":start,"end":end,"probability":probability})
        last=end
    if not words:
        raise ValueError("no_spoken_words")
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
    result=subprocess.run([str(cli),"-m",str(model),"-f",str(normalized),"-l","uk",
                           "-t",str(threads),"-ng","-ac","1500","-bs","1","-bo","1",
                           "-ml","1","-sow","-ojf","-of",str(output)],
                          capture_output=True,timeout=max(600,int(duration*15)))
    path=output.with_suffix(".json")
    if result.returncode or not path.is_file() or path.stat().st_size>64*1024*1024:
        raise ValueError("director_whisper_cpp_failed")
    return parse_json(json.loads(path.read_text(encoding="utf-8")),duration)
