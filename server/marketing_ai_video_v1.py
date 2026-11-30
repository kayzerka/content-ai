"""Local source-video analysis and independent timed captions. Never edits the original."""
import base64
import json
import math
import os
import subprocess
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID
from typing import Literal

from fastapi import Depends, HTTPException, Query
from marketing_director_cache_v1 import cached_analysis, file_identity
from marketing_director_progress_v1 import report, track, status as progress_status
from marketing_director_cpp_v1 import ASRMode
from pydantic import BaseModel, ConfigDict, Field

LOCK = threading.Lock()
from marketing_studio_limits_v1 import (MAX_PROJECT_SECONDS, MIN_PROJECT_SECONDS,
                                        MAX_CAPTIONS, MAX_SOURCE_WAV_BYTES)
MAX_DURATION = MAX_PROJECT_SECONDS


class CaptionCue(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    start: float = Field(ge=0, le=MAX_DURATION)
    end: float = Field(gt=0, le=MAX_DURATION)
    text: str = Field(min_length=1, max_length=100)


class CaptionStyle(BaseModel):
    """Geometry expressed in the 540x960 logical preview coordinate system."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    enabled: bool = True
    size: int = Field(default=24, ge=14, le=50)
    color: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    background: str = Field(default="#000000", pattern=r"^#[0-9a-fA-F]{6}$")
    opacity: float = Field(default=.765, ge=0, le=1)
    position: float = Field(default=.76, ge=.12, le=.86)
    font_family: Literal["sans", "serif"] = "sans"
    uppercase: bool = False
    outline: int = Field(default=0, ge=0, le=4)


class AnalyzeVideo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    asset_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    asr_mode: ASRMode = "legacy"


def validate_captions(cues, duration):
    last = 0.0
    if len(cues) > MAX_CAPTIONS:
        raise ValueError("too_many_captions")
    for cue in cues:
        if not (last <= cue.start < cue.end <= duration + 1e-6) or not cue.text.strip():
            raise ValueError("invalid_caption_timing")
        if "\n" in cue.text or "\r" in cue.text:
            raise ValueError("caption_single_line_required")
        last = cue.end
    return cues


def words_to_plan(observed, duration):
    """Use actual ASR timestamps, never invented word intervals. Keep original order."""
    words = []
    last = 0.0
    for item in observed:
        text = " ".join(str(item["word"]).split())
        start, end = float(item["start"]), float(item["end"])
        if not text:
            continue
        if not math.isfinite(start) or not math.isfinite(end):
            raise ValueError("invalid_asr_timing")
        start, end = max(last, start, 0), min(end, duration)
        if end <= start:
            continue
        words.append({"text": text, "start": round(start, 6), "end": round(end, 6),
                      "probability": max(0., min(1., float(item.get("probability", 0))))})
        last = end
    if not words:
        raise ValueError("no_spoken_words")
    gaps = [{"start": a["end"], "end": b["start"]}
            for a, b in zip(words, words[1:]) if b["start"] - a["end"] >= .65]
    cues, group = [], []
    def flush():
        if group:
            cues.append(CaptionCue(start=group[0]["start"], end=group[-1]["end"],
                                   text=" ".join(w["text"] for w in group)))
            group.clear()
    for word in words:
        if group and (len(group) >= 3 or len(" ".join(w["text"] for w in group)) + len(word["text"]) + 1 > 72
                      or word["start"] - group[-1]["end"] >= .35
                      or word["end"] - group[0]["start"] > 2.5):
            flush()
        group.append(word)
        if word["text"].endswith((".", "!", "?")):
            flush()
    flush()
    validate_captions(cues, duration)
    return {"words": words, "captions": [c.model_dump() for c in cues],
            "pause_candidates": gaps,
            "transcript": " ".join(w["text"] for w in words)}


def extract_file(path, *, transcribe=False, asr_mode: ASRMode = "legacy"):
    from marketing_video_renderer_v1 import binary
    # Audio ingest requires only ffmpeg, not Whisper or an LLM.
    if transcribe and asr_mode == "legacy":
        from marketing_voice_zonos3_v1 import ASR, ASR_MODEL, run
        from marketing_director_asr_v1 import DIRECTOR_ASR_CODE, settings, confidence
        if not ASR.is_file():
            raise ValueError("local_whisper_not_configured")
        model,profile,beam,prompt=settings(ASR_MODEL)
    elif transcribe:
        from marketing_director_cpp_v1 import configuration
        from marketing_director_asr_v1 import confidence
        _,model,threads=configuration(asr_mode)
        profile="fast" if asr_mode=="small" else "accurate"
    report("probe")
    probe = subprocess.run([binary("ffprobe"), "-v", "error", "-show_format", "-show_streams",
                            "-of", "json", str(path)], capture_output=True, check=True, timeout=30)
    info = json.loads(probe.stdout)
    streams = info.get("streams", [])
    if not any(s.get("codec_type") == "video" for s in streams):
        raise ValueError("source_video_required")
    if not any(s.get("codec_type") == "audio" for s in streams):
        raise ValueError("source_video_has_no_audio")
    duration = float(info["format"]["duration"])
    if not math.isfinite(duration) or not MIN_PROJECT_SECONDS <= duration <= MAX_DURATION:
        raise ValueError("source_video_duration_out_of_range")
    with TemporaryDirectory(prefix="studio_source_") as tmp:
        wav = Path(tmp) / "voice.wav"
        report("extract_audio")
        subprocess.run([binary("ffmpeg"), "-nostdin", "-v", "error", "-y", "-i", str(path),
                        "-map", "0:a:0", "-vn", "-af", "aresample=44100:async=1:first_pts=0,apad",
                        "-t", str(duration), "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)],
                       capture_output=True, check=True, timeout=max(90, int(duration * 2)))
        audio = wav.read_bytes()
        if not 44 < len(audio) <= MAX_SOURCE_WAV_BYTES:
            raise ValueError("source_audio_invalid_size")
        plan = {}
        hit = False
        if transcribe and asr_mode=="legacy":
            config={"version":2,"duration":duration,"python":file_identity(ASR),
                    "model":file_identity(model),"align_code":DIRECTOR_ASR_CODE,
                    "profile":profile,"beam":beam,"prompt":prompt,"audio":"mono_pcm16_44100_v1"}
            def recognize():
                raw = run(["nice", "-n", "19", ASR, "-c", DIRECTOR_ASR_CODE, wav, model, str(beam), prompt],
                          timeout=max(600, int(duration * 10)))
                return json.loads(raw.decode().splitlines()[-1])
            plan,hit = cached_analysis(path,"whisper",config,recognize,
                                      lambda observed: words_to_plan(observed,duration),
                                      lambda found: report("whisper_cache" if found else "whisper",
                                                           model=model.name,profile=profile))
            plan.update(asr_model=model.name,asr_profile=profile,asr_engine="pytorch",
                        asr_mode=asr_mode,asr_confidence=confidence(plan["words"]))
        elif transcribe:
            from marketing_director_cpp_v1 import cache_config, recognize
            config=cache_config(asr_mode,duration)
            plan,hit=cached_analysis(path,"whisper_cpp",config,
                                     lambda: recognize(wav,asr_mode,duration),
                                     lambda observed: words_to_plan(observed,duration),
                                     lambda found: report("whisper_cache" if found else "whisper",
                                                          model=model.name,profile=profile,threads=threads))
            plan.update(asr_model=model.name,asr_profile=profile,asr_engine="whisper.cpp",
                        asr_mode=asr_mode,asr_threads=threads,asr_confidence=confidence(plan["words"]),
                        asr_grouped_units=sum(len(w["text"].split())>1 for w in plan["words"]))
        return dict(plan, duration=duration, audio_b64=base64.b64encode(audio).decode("ascii"),
                    audio_bytes=len(audio), source="local_whisper" if transcribe else "source_audio",
                    transcript_cache_hit=hit)


def analyze_file(path, asr_mode: ASRMode = "legacy"):
    return extract_file(path, transcribe=True, asr_mode=asr_mode)


def draw_caption(image, cues, elapsed, style=None):
    from PIL import Image, ImageDraw, ImageColor
    from marketing_studio_cards_v1 import font
    style = style or CaptionStyle()
    cue = next((c for c in cues if c.start <= elapsed < c.end), None)
    if cue is None or not style.enabled:
        return image
    w, h = image.size
    scale = w / 540
    text = cue.text.upper() if style.uppercase else cue.text
    size = style.size
    overlay = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(overlay)
    face = font(max(1, round(size * scale)), style.font_family == "serif")
    while draw.textlength(text, font=face) > w * .84 and size > 11:
        size -= 1
        face = font(max(1, round(size * scale)), style.font_family == "serif")
    # Keep exceptionally wide strings inside the safe area.
    if draw.textlength(text, font=face) > w * .84:
        face = font(max(1, round(size * scale * w * .84 / draw.textlength(text, font=face))),
                    style.font_family == "serif")
    text_width = draw.textlength(text, font=face)
    x, y = w / 2, h * style.position
    half_height = (size * .5 + 7) * scale
    if style.opacity:
        draw.rounded_rectangle((x-text_width/2-12*scale, y-half_height,
                                x+text_width/2+12*scale, y+half_height),
                               radius=round(8*scale),
                               fill=(*ImageColor.getrgb(style.background), round(style.opacity*255)))
    draw.text((x, y), text, font=face, anchor="mm", fill=style.color,
              stroke_width=round(style.outline*scale), stroke_fill=style.background)
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def register(router, auth, connect):
    def process(cid: str, tid: str, body: AnalyzeVideo, transcribe: bool):
        if transcribe and os.getenv("AI_DIRECTOR_ENABLED", "0") != "1":
            raise HTTPException(503, "ai_director_disabled")
        from marketing_campaign_core_v1 import read
        from marketing_campaign_content_v1 import get
        from marketing_studio_cards_v1 import editable_local_media, load_file
        def checked():
            db = connect()
            try:
                campaign, task = read(db, cid), get(db, cid, tid)
                if campaign["product_stale"] or task["revision"] != body.revision or not editable_local_media(campaign, task):
                    raise HTTPException(409, "source_video_revision_conflict")
                path = load_file(db, body.asset_id, cid, tid)
                row = db.execute("SELECT kind,revision,palette FROM marketing_studio_card_v1 WHERE asset_id=?",
                                 (body.asset_id,)).fetchone()
                if row["kind"] != "video" or row["revision"] != body.revision or row["palette"] not in ("uploaded", "background"):
                    raise HTTPException(422, "invalid_source_video_asset")
                return path
            finally:
                db.close()
        if not LOCK.acquire(blocking=False):
            raise HTTPException(409, "source_video_analysis_busy")
        try:
            path = checked()
            try:
                result = analyze_file(path,body.asr_mode) if transcribe else extract_file(path)
            except subprocess.TimeoutExpired:
                raise HTTPException(503, "source_video_analysis_timeout") from None
            except subprocess.CalledProcessError:
                raise HTTPException(422, "source_video_decode_failed") from None
            except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
                allowed = {"local_whisper_not_configured", "director_whisper_model_missing",
                           "director_whisper_invalid_profile", "director_whisper_prompt_too_long",
                           "director_whisper_cpp_missing", "director_whisper_cpp_model_missing",
                           "director_whisper_cpp_failed", "director_whisper_cpp_invalid_json",
                           "director_whisper_cpp_invalid_timing",
                           "source_video_required", "source_video_has_no_audio",
                           "source_video_duration_out_of_range", "source_audio_invalid_size",
                           "no_spoken_words", "invalid_asr_timing", "invalid_caption_timing",
                           "too_many_captions", "local_voice_command_failed"}
                code = str(exc)
                raise HTTPException(422, code if code in allowed else "source_video_analysis_failed") from None
            checked()
            return dict(result, asset_id=body.asset_id, revision=body.revision)
        finally:
            LOCK.release()

    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/ai-director/analyze-video",
                 dependencies=[Depends(auth)])
    def analyze(cid: str, tid: str, body: AnalyzeVideo,
                operation_id: str | None = Query(default=None, pattern=r"^[a-f0-9]{32}$")):
        with track(cid,tid,body.revision,operation_id):
            return process(cid, tid, body, True)

    @router.get("/marketing/v1/campaigns/{cid}/content/{tid}/ai-director/asr-models",
                dependencies=[Depends(auth)])
    def asr_models(cid: str, tid: str):
        from marketing_campaign_core_v1 import read
        from marketing_campaign_content_v1 import get
        from marketing_director_cpp_v1 import available
        db=connect()
        try:
            read(db,cid)
            get(db,cid,tid)
            return {"available":available()}
        finally:
            db.close()

    @router.get("/marketing/v1/campaigns/{cid}/content/{tid}/ai-director/progress",
                dependencies=[Depends(auth)])
    def progress(cid: str, tid: str, revision: int,
                 operation_id: str = Query(pattern=r"^[a-f0-9]{32}$")):
        from marketing_campaign_core_v1 import read
        from marketing_campaign_content_v1 import get
        db=connect()
        try:
            read(db,cid)
            task=get(db,cid,tid)
            if task["revision"]!=revision:
                raise HTTPException(409,"source_video_revision_conflict")
            return progress_status(cid,tid,revision,operation_id)
        finally:
            db.close()

    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/ai-director/extract-source-audio",
                 dependencies=[Depends(auth)])
    def extract(cid: str, tid: str, body: AnalyzeVideo):
        return process(cid, tid, body, False)
