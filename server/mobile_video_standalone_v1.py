"""Standalone private phone editor. No CRM, campaigns, publishing or proxy token.

Reuse the local Director, ASR, caption and video renderer modules directly.
Each upload is an immutable project; the current project is remembered on Mac.
"""
import argparse
import asyncio
import hmac
import io
import math
import json
import logging
import os
import re
import shutil
import subprocess
import threading
from marketing_director_progress_v1 import report,track,status as director_progress_status
from pathlib import Path
from typing import Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

HERE = Path(__file__).resolve().parent
LOG = logging.getLogger("uvicorn.error")
COLOR = r"^#[0-9a-fA-F]{6}$"
ID = r"[a-f0-9]{32}"
from marketing_ai_video_v1 import CaptionStyle as BaseCaptionStyle, CaptionCue, validate_captions
from marketing_ai_semantic_cut_v1 import Range, AudioRange, SavedPassage, validate_ranges, validate_audio_ranges


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: str = Field(default="Вибери найсильніші фрагменти, прибери повтори та довгі паузи.", min_length=3, max_length=1200)
    target_seconds: int = Field(default=45, ge=5, le=180)
    mode: Literal["local", "deepseek", "hybrid"] = "deepseek"

    @field_validator("mode")
    @classmethod
    def mobile_deepseek_only(cls, value):
        # Old mobile clients and drafts may still send local/hybrid.
        return "deepseek"

    asr_mode: Literal["legacy", "small", "turbo"] = "turbo"
    tighten: bool = True
    strongest_first: bool = False
    style_id: str = Field(default="", max_length=80)


# Prompt library is independent of the current upload and browser storage.
DEFAULT_PROMPTS = (
    {"id":"gladkova-reels","name":"Reels — повний AI-монтаж","text":"Змонтуй нове відео для Reels. Вибери сильний самодостатній хук для перших 3 секунд, збережи логіку розповіді, конкретні аргументи та висновок. Прибери невдалі дублі, повтори, зайві відступи й довгі паузи. Орієнтуйся на щільне природне мовлення без штучного прискорення. Збережи наявний у записі заклик до дії для фінальних 4–6 секунд, якщо він доречний. Виділи важливі іменники та цифри для графічних акцентів. Не вигадуй реплік, цифр чи обіцянок. Використовуй вибраний стиль монтажу, кольори графіки та субтитрів."},
    {"id":"reels","name":"Динамічний Reels","text":"Вибери найсильніші самодостатні фрагменти для Reels. Почни з чіпкої репліки, прибери повтори, зайві відступи та довгі паузи. Збережи логіку і природне мовлення."},
    {"id":"expert","name":"Експертне відео","text":"Залиши чітке пояснення основної думки, важливі аргументи та практичні висновки. Прибери повтори й слова-паразити. Збережи контекст і послідовність пояснення."},
    {"id":"sales","name":"Продаж / презентація послуги","text":"Вибери репліки, які розкривають потребу клієнта, цінність послуги, конкретну користь та наявний у відео заклик до дії. Прибери повтори. Не додавай вигаданих обіцянок."},
    {"id":"natural","name":"Природний монтаж","text":"Збережи послідовність і зміст розповіді. Прибери лише явні повтори, невдалі дублі, зайві відступи та довгі паузи. Не виривай репліки з контексту."},
)


QUICK_TOPICS = (
    {"id":"auto","name":"AI визначає за змістом","text":DEFAULT_PROMPTS[0]["text"]},
    {"id":"expert","name":"Експертне пояснення","text":DEFAULT_PROMPTS[2]["text"]},
    {"id":"sales","name":"Продаж / послуга","text":DEFAULT_PROMPTS[3]["text"]},
    {"id":"education","name":"Навчання / інструкція","text":"Збережи послідовність кроків і всі необхідні умови. Графіка має пояснювати сказане, а не вигадувати дані."},
    {"id":"story","name":"Особиста історія / кейс","text":"Збережи контекст, поворотні моменти й результат у природній послідовності. Не вигадуй подій, не виривай репліки з контексту."},
    {"id":"inspiration","name":"Мотивація / усвідомлення","text":"Підсиль головну думку та емоційний розвиток, збережи важливі паузи. Не додавай вигаданих обіцянок."},
    {"id":"interview","name":"Інтерв’ю / діалог","text":"Збережи зв’язок питання та відповіді, логіку й контекст кожної репліки."},
    {"id":"announcement","name":"Анонс / подія","text":"Акцентуй лише названі в записі дату, час, місце, умови та наступну дію."},
)
QUICK_PALETTES = (
    {"id":"burgundy","name":"Бордо / кремовий","text":"#FFF2E5","bg":"#681F39","outline":"#2D101C","caption":"#FFFFFF","caption_bg":"#28141B","font":"sans"},
    {"id":"midnight","name":"Темно-синій / білий","text":"#F5F8FF","bg":"#163454","outline":"#0C1C30","caption":"#FFFFFF","caption_bg":"#0C1726","font":"sans"},
    {"id":"minimal","name":"Монохром","text":"#FFFFFF","bg":"#232323","outline":"#101010","caption":"#FFFFFF","caption_bg":"#161616","font":"sans"},
    {"id":"gold","name":"Чорний / золото","text":"#FFE0A0","bg":"#302720","outline":"#17110D","caption":"#FFF5DF","caption_bg":"#211B16","font":"serif"},
    {"id":"sage","name":"Шавлія / кремовий","text":"#FFF8E8","bg":"#385E4C","outline":"#172C23","caption":"#FFFFFF","caption_bg":"#1E3328","font":"sans"},
    {"id":"violet","name":"Фіолетовий / лавандовий","text":"#F2E9FF","bg":"#53358B","outline":"#21113D","caption":"#FFFFFF","caption_bg":"#281B40","font":"sans"},
)


class PromptInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=3, max_length=1200)


from mobile_video_vision_v1 import Tracking, TECHNIQUES, SUPPORTED


class CaptionStyle(BaseCaptionStyle):
    """Mobile-only horizontal positioning; older profiles remain compatible."""
    x: float = Field(default=.5, ge=.15, le=.85)


class Look(BaseModel):
    model_config = ConfigDict(extra="forbid")
    captions: CaptionStyle = Field(default_factory=CaptionStyle)
    # Optional signature overlay; legacy keys retained for saved profiles.
    brand_enabled: bool = False
    brand: str = Field(default="", max_length=80)
    brand_color: str = Field(default="#ffffff", pattern=COLOR)
    brand_background: str = Field(default="#681f39", pattern=COLOR)
    brand_opacity: float = Field(default=.85, ge=0, le=1)
    brand_position: float = Field(default=.10, ge=.04, le=.30)
    brand_size: int = Field(default=22, ge=14, le=50)
    zoom: Literal["none", "subtle", "dynamic"] = "subtle"
    master: bool = False
    graphics: bool = False
    accent_color: str = Field(default="#ffffff",pattern=COLOR)
    accent_background: str = Field(default="#681f39",pattern=COLOR)
    accent_opacity: float = Field(default=220/255,ge=0,le=1)
    accent_font_family: Literal["sans","serif"] = "sans"
    accent_outline_color: str = Field(default="#000000",pattern=COLOR)
    accent_size: int = Field(default=38,ge=20,le=65)
    accent_interval: float = Field(default=2.5,ge=2,le=4)
    sound_effects: bool = False
    word_highlight: bool = False
    rhythm_seconds: float = Field(default=0,ge=0,le=10)
    techniques: list[Literal["kinetic_text","ui_card","split_screen","zoom_blur","background_blur","progress_check","cta_pill","whip_pan","collage","text_behind_person","hand_attached_graphic"]] = Field(default_factory=list,max_length=11)


class Method(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    rules: str = Field(default="Зберігай зміст і природне мовлення. Відбирай самодостатні репліки, прибирай явні повтори та невдалі дублі. Не вигадуй сказаного.", min_length=3, max_length=1200)
    word_pause: float = Field(default=.16, ge=.10, le=1)
    sentence_pause: float = Field(default=.35, ge=.16, le=2)


class StyleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1,max_length=80)
    guidance: str = Field(default="",max_length=800)
    look: Look = Field(default_factory=Look)
    tighten: bool = True
    strongest_first: bool = False


def default_styles():
    # Adaptations of the guide, not newly measured reference profiles.
    return [
        dict(id="gladkova-reels-v1", guide="AI-монтажер для Reels, с. 7–8",
            description="Готова адаптація STYLE.md: ритм 1–3 с, хук 0–3 с, титри по словах, акценти, картки, переходи, звук −14 LUFS.",
            **StyleInput(name="Reels — графіка та динаміка",
                guidance="Відбирай щільні, самодостатні репліки; орієнтир темпу 165–180 слів/хв і близько 93% мовлення, але не прискорюй голос штучно. Сильний хук на початку, конкретні ключові іменники та цифри, логічна аргументація. Зберігай наявний CTA наприкінці, не вигадуй його. Кольори й шрифти бери з вибраного оформлення графіки та субтитрів. Постійний підпис тільки за окремим увімкненням.",
                look=Look(captions=CaptionStyle(enabled=True,uppercase=False),zoom="dynamic",master=True,
                          graphics=True,sound_effects=True,word_highlight=True,rhythm_seconds=2.0,
                          accent_interval=2.0,techniques=["kinetic_text","ui_card","split_screen","zoom_blur","background_blur","progress_check","cta_pill","whip_pan","collage"]),
                tighten=True,strongest_first=True).model_dump()),
        dict(id="reels-dynamic", **StyleInput(name="Динамічний Reels",
            guidance="Віддай перевагу сильному початку, конкретним тезам і коротким самодостатнім реплікам.",
            look=Look(zoom="dynamic",master=True,graphics=True,sound_effects=True,word_highlight=True,rhythm_seconds=2.5), strongest_first=True).model_dump()),
        dict(id="expert-natural", **StyleInput(name="Спокійний експертний",
            guidance="Збережи послідовність аргументації та зміст пояснення.",
            look=Look(zoom="subtle",master=True,graphics=True,word_highlight=True,techniques=["kinetic_text","ui_card"]), strongest_first=False).model_dump()),
        dict(id="cinematic-story",description="М’які переходи, емоційні акценти, плавний рух.",
            **StyleInput(name="Кінематографічна історія",
                guidance="Збережи хронологію, емоційні паузи та контекст; м’який рух і змістовна композиція, без хаотичних переходів.",
                look=Look(zoom="subtle",master=True,graphics=True,sound_effects=True,word_highlight=True,rhythm_seconds=3.0,accent_interval=3.5,techniques=["kinetic_text","ui_card","zoom_blur"]),strongest_first=False).model_dump()),
        dict(id="expert-visual",description="Схеми, порівняння, короткі графічні картки.",
            **StyleInput(name="Експертний з графікою",
                guidance="Збережи логіку аргументів. Картки, порівняння, схеми та ключові слова пояснюють зміст, без вигаданих даних.",
                look=Look(zoom="subtle",master=True,graphics=True,sound_effects=True,word_highlight=True,rhythm_seconds=3.0,accent_interval=3.0,techniques=["ui_card","split_screen","progress_check","kinetic_text","background_blur"]),strongest_first=False).model_dump()),
        dict(id="premium-minimal",description="Чистий дизайн, стриманий рух і делікатний звук.",
            **StyleInput(name="Преміальний мінімалізм",
                guidance="Лаконічні композиції, вільний простір, плавні акценти лише на змістовних словах, без візуального шуму.",
                look=Look(zoom="subtle",master=True,graphics=True,sound_effects=True,word_highlight=True,accent_interval=4.0,accent_size=34,techniques=["kinetic_text","ui_card","cta_pill"]),strongest_first=False).model_dump()),
        dict(id="fast-social",description="Активні переходи, кінетичний текст, швидкий ритм.",
            **StyleInput(name="Енергійний TikTok / Shorts",
                guidance="Сильний самодостатній початок, швидкі осмислені зміни графіки, виразні акценти та переходи. Не прискорюй голос штучно.",
                look=Look(zoom="dynamic",master=True,graphics=True,sound_effects=True,word_highlight=True,rhythm_seconds=1.5,accent_interval=2.0,techniques=["kinetic_text","ui_card","split_screen","zoom_blur","whip_pan","progress_check","collage","cta_pill"]),strongest_first=True).model_dump()),
        dict(id="calm-emotional",description="М’які акценти, природна мова, спокійний ритм.",
            **StyleInput(name="М’який емоційний",
                guidance="Не руйнуй емоційний ритм і важливі паузи. Графіка ненав’язлива, підсилює головну фразу.",
                look=Look(zoom="subtle",master=True,graphics=True,sound_effects=False,word_highlight=True,accent_interval=4.0,techniques=["kinetic_text","background_blur","ui_card"]),tighten=False,strongest_first=False).model_dump()),
    ]


def plan_with_rules(body,duration,method,style,visual,ranker=None):
    from marketing_ai_semantic_cut_v1 import make_semantic_plan, rank_batch
    ranker=ranker or rank_batch
    def rank(provider,goal,batch):
        combined="Постійні правила відбору: "+method.rules
        if style and style["guidance"]:
            combined+="\nСтиль відбору: "+style["guidance"]
        if style and style.get("measurements"):
            m=style["measurements"]
            combined+="\nВиміряний ритм референсів: "+str(m.get("scene_seconds"))+" с між візуальними змінами; темп мови "+str(m.get("words_per_minute"))+" слів/хв. Не прискорюй голос штучно."
        combined+="\nЗавдання цього ролика: "+goal
        return ranker(provider,combined,batch)
    return make_semantic_plan(body,duration,ranker=rank,visual_samples=visual,
                              pause_targets=(method.word_pause,method.sentence_pause))


class RuleInput(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    rule:str=Field(min_length=3,max_length=400)


class ReferenceLinks(BaseModel):
    model_config=ConfigDict(extra="forbid")
    urls:list[str]=Field(min_length=1,max_length=6)
    asr_mode:Literal["legacy","small","turbo"]="turbo"


class ReferenceStyle(StyleInput):
    reference_ids: list[str] = Field(min_length=1,max_length=6)


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passages: list[SavedPassage] = Field(min_length=1, max_length=80)
    expected_cut: str | None = Field(default=None, pattern=r"^cut-[a-f0-9]{32}\.mp4$")


def edited_passages(body, state):
    """Preserve immutable source correction anchors and the user-selected ordering."""
    if body.expected_cut is not None and body.expected_cut != state.get("cut"):
        raise HTTPException(409,"Монтаж змінився. Оновіть сторінку перед застосуванням правок.")
    original={p["id"]:p for p in state["passages"]}
    result=[]
    seen=set()
    for model in body.passages:
        p=model.model_dump()
        key=p["id"]
        if key in seen or key not in original:
            raise HTTPException(422,"Некоректний ідентифікатор фрагмента.")
        seen.add(key)
        prev=original[key]
        p["text"]=" ".join(p["text"].split())
        if not p["text"]:
            raise HTTPException(422,"Текст фрагмента не може бути порожнім.")
        p["original_text"]=prev.get("original_text") or prev["text"]
        p["text_ranges"]=prev.get("text_ranges") or prev["ranges"]
        result.append(p)
    try:
        ranges=[Range.model_validate(r) for p in result if p["keep"] for r in p["ranges"]]
        validate_ranges(ranges,state["source_duration"],allow_source_overlap=True)
    except ValueError as exc:
        raise HTTPException(422,"Перевірте межі та загальну тривалість фрагментів: "+str(exc)) from exc
    return result


class ManualText(BaseModel):
    """User-authored title, independent of transcript, brand and AI scenes."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    text: str = Field(default="", max_length=400)
    enabled: bool = True
    x: float = Field(default=.5, ge=.12, le=.88)
    y: float = Field(default=.28, ge=.08, le=.86)
    size: int = Field(default=38, ge=18, le=70)


class SceneEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    enabled: bool = True
    x: float | None = Field(default=None,ge=.06,le=.94)
    y: float | None = Field(default=None,ge=.05,le=.88)
    scale: float = Field(default=1,ge=.25,le=2)
    opacity: float = Field(default=1,ge=0,le=1)
    start_frame: int | None = Field(default=None,ge=0,le=5400)
    end_frame: int | None = Field(default=None,ge=1,le=5400)
    enter_frames: int | None = Field(default=None,ge=0,le=5400)
    exit_frames: int | None = Field(default=None,ge=0,le=5400)


class SignatureLayout(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    x: float = Field(default=.5,ge=.12,le=.88)
    y: float = Field(default=.10,ge=.05,le=.88)
    size: int = Field(default=22,ge=14,le=50)


class Export(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tracking: Tracking = Field(default_factory=Tracking)
    look: Look
    captions: list[CaptionCue] = Field(max_length=2000)
    manual_text: ManualText = Field(default_factory=ManualText)
    scene_notes: str = Field(default="",max_length=2000)
    scene_edit_plan: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    scene_edits: dict[str,SceneEdit] = Field(default_factory=dict,max_length=200)
    signature_layout: SignatureLayout | None = None


AUTO_STYLE_ID = "gladkova-reels-v1"

def auto_settings():
    return Settings(goal=DEFAULT_PROMPTS[0]["text"],style_id=AUTO_STYLE_ID,
                    strongest_first=True,tighten=True,asr_mode="turbo")

def auto_look():
    return Look.model_validate(next(p["look"] for p in default_styles() if p["id"]==AUTO_STYLE_ID))

class AutoAnalyze(BaseModel):
    model_config = ConfigDict(extra="forbid")
    settings: Settings = Field(default_factory=auto_settings)
    look: Look = Field(default_factory=auto_look)
    manual_text: ManualText = Field(default_factory=ManualText)
    scene_notes: str = Field(default="",max_length=2000)
    signature_layout: SignatureLayout | None = None

class Proofread(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    provider: Literal["local", "deepseek"] = "deepseek"

    @field_validator("provider")
    @classmethod
    def mobile_deepseek_only(cls, value):
        return "deepseek"


def atomic_json(path, value):
    tmp = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def normalize_source(original, target):
    """Phone MOV/HEVC sources become browser-compatible H.264 + AAC."""
    from marketing_video_renderer_v1 import binary
    from marketing_ai_semantic_cut_v1 import inspect_source
    # Support clips without an audio stream by adding a silent audio track.
    try:
        duration = inspect_source(original)
        inputs = ["-i", str(original)]
        audio_map = "0:a:0"
    except ValueError as exc:
        if str(exc) != "director_source_missing_audio":
            raise
        probe = subprocess.run([binary("ffprobe"), "-v", "error", "-show_format",
                                "-of", "json", str(original)], capture_output=True,
                               check=True, timeout=30)
        duration = float(json.loads(probe.stdout)["format"]["duration"])
        from marketing_studio_limits_v1 import MAX_PROJECT_SECONDS
        if not math.isfinite(duration) or not .1 <= duration <= MAX_PROJECT_SECONDS:
            raise ValueError("director_source_duration_invalid")
        inputs = ["-i", str(original), "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        audio_map = "1:a:0"
    # Preserve the original upload separately; cap working resolution, not duration.
    subprocess.run([binary("ffmpeg"), "-nostdin", "-v", "error", "-y", *inputs,
                    "-map", "0:v:0", "-map", audio_map, "-t", str(duration), "-vf",
                    "scale=w='min(iw,1920)':h='min(ih,1920)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)],
                   check=True, capture_output=True, timeout=max(180, int(duration*20)))
    return inspect_source(target)


def analyze_project(folder, state, settings):
    from marketing_ai_video_v1 import analyze_file
    from marketing_ai_semantic_cut_v1 import PlanRequest, make_semantic_plan
    from marketing_director_cache_v1 import cached_analysis, validate_visual
    from marketing_director_visual_v1 import sample_frames
    source = folder / "source.mp4"
    report("mobile_phase",phase="source_asr")
    raw = None
    if not state.get("silent_source"):
        try:
            raw = analyze_file(source, settings.asr_mode)
        except ValueError as exc:
            if str(exc) not in ("no_spoken_words", "source_video_has_no_audio"):
                raise
            state["silent_source"] = True
    if raw is not None:
        transcript=" ".join(str(w.get("text","")) for w in raw.get("words",[])).strip()
        # Whisper can produce non-speech marker tokens on music/silence.
        spoken=re.sub(r"\[(?:blank_audio|music|silence|applause|музика|музыка|тиша|тишина)\]|\((?:music|silence|музика|музыка|тиша|тишина)\)", "", transcript, flags=re.I)
        if not any(ch.isalnum() for ch in spoken):
            state["silent_source"] = True
    if state.get("silent_source"):
        manual = ManualText.model_validate(state.get("manual_text") or {})
        state.update(settings=settings.model_dump(),provider="deepseek",words=[],captions=[],
                     passages=[],needs_text=manual.enabled and not bool(manual.text.strip()),duration=state["source_duration"])
        if state["needs_text"]:
            return
        target = folder / ("cut-" + uuid4().hex + ".mp4")
        shutil.copyfile(source,target)
        frames = max(1,round(state["source_duration"]*30))
        state.update(cut=target.name,time_map=[{"source_start_frame":0,"source_end_frame":frames,
                     "output_start_frame":0,"output_end_frame":frames}],preview=None,exported=None,
                     qa=None,director_plan_key=None,director_preview_key=None,director_storyboard=None,
                     preview_request=None,correction_report={},credits=[])
        return
    if not os.getenv("DEEPSEEK_API_KEY", "").strip():
        raise ValueError("DeepSeek API не налаштовано: перевірте DEEPSEEK_API_KEY на Mac.")
    state["needs_text"] = False
    duration = raw["duration"]
    body = PlanRequest(revision=0, asset_id=folder.name, words=raw["words"], **settings.model_dump(exclude={"asr_mode","style_id"}))
    report("mobile_phase",phase="visual")
    visual, _ = cached_analysis(source, "visual", {"version":1,"duration":duration,"width":96,"height":54,"interval":2},
                                lambda: sample_frames(source,duration), validate_visual)
    method=Method.model_validate(state.get("method_snapshot",{}))
    report("mobile_phase",phase="rank")
    plan = plan_with_rules(body,duration,method,state.get("style_snapshot"),visual)
    passages = [dict(p, keep=True, original_text=p["text"], text_ranges=p["ranges"]) for p in plan["passages"]]
    state.update(settings=settings.model_dump(), provider=plan["provider"], passages=passages,
                 source_duration=duration)
    make_cut(folder, state, passages)


def make_cut(folder, state, passages):
    from marketing_ai_semantic_cut_v1 import cut_file, default_audio_ranges
    from marketing_ai_video_v1 import analyze_file
    from marketing_director_text_v1 import plan_corrections, apply_corrections
    ranges = [Range.model_validate(r) for p in passages if p.get("keep", True) for r in p["ranges"]]
    validate_ranges(ranges, state["source_duration"], allow_source_overlap=True)
    audio = default_audio_ranges(ranges)
    target = folder / ("cut-" + uuid4().hex + ".mp4")
    try:
        report("mobile_phase",phase="cut_video")
        mapping = cut_file(folder / "source.mp4", target, ranges, state["source_duration"], audio,
                           allow_source_overlap=True)
        report("mobile_phase",phase="cut_asr")
        result = analyze_file(target, state["settings"]["asr_mode"])
        report("mobile_phase",phase="corrections")
        result = apply_corrections(result, plan_corrections(passages), audio)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    state.update(passages=passages, cut=target.name, duration=result["duration"], captions=result["captions"],
                 correction_report=result["correction_report"], time_map=mapping, words=result["words"],
                 exported=None,preview=None,preview_request=None,qa=None,credits=[],tracking=None,preview_tracking=None,preview_qa=None,editorial_choices=None,director_plan_key=None,director_preview_key=None,director_storyboard=None)


def draw_optional_signature(picture,look):
    """The signature is independent of every graphic and subtitle setting."""
    if not look.brand_enabled or not look.brand.strip():
        return picture
    from PIL import Image,ImageDraw,ImageColor
    from marketing_studio_cards_v1 import font
    w,h=picture.size
    overlay=Image.new("RGBA",picture.size)
    draw=ImageDraw.Draw(overlay)
    size=round(look.brand_size*w/540)
    face=font(size)
    while size>10 and draw.textlength(look.brand,font=face)>w*.84:
        size-=1;face=font(size)
    tw=draw.textlength(look.brand,font=face)
    x,y=w/2,h*look.brand_position
    draw.rounded_rectangle((x-tw/2-20,y-size*.8,x+tw/2+20,y+size*.8),
                           radius=12,fill=(*ImageColor.getrgb(look.brand_background),round(255*look.brand_opacity)))
    draw.text((x,y),look.brand,font=face,anchor="mm",fill=look.brand_color)
    return Image.alpha_composite(picture.convert("RGBA"),overlay).convert("RGB")


def export_project(folder, state, body, *, sounds=(), sound_root=None, preview=False):
    from marketing_director_storyboard_v1 import master_audio, verify_export
    from mobile_video_editorial_v1 import rhythm_scenes, editorial_profile
    from mobile_remotion_v1 import render
    validate_captions(body.captions,state["duration"])
    duration = state["duration"]  # Preview covers the complete edit.
    look = body.look
    source = folder / state["cut"]
    output = folder / (("preview-" if preview else "export-") + uuid4().hex + ".mp4")
    style_id=state.get("settings",{}).get("style_id","")
    motion=editorial_profile(style_id)
    scenes = rhythm_scenes(state["time_map"],look.zoom,look.rhythm_seconds,style_id)
    from mobile_scene_director_v1 import load_plan,compile_scenes,sound_for_render,plan_quality,apply_scene_edits
    events=[];key=None;skipped=[];catalog=[]
    tracks=[{"path":source,"start":0,"length":duration,"fade_in":0,"fade_out":0,"volume":1}]
    credits=[];missing=[];sound_audit=[];audible_events=[]
    if look.graphics or look.sound_effects:
        key,plan_dir,plan=load_plan(folder,state,body)
        if not preview and state.get("director_preview_key")!=key:
            raise ValueError("Спочатку погодьте розкадровку і перегляньте тестове відео з цими налаштуваннями.")
        full_events=plan["events"]
        if body.scene_edits and body.scene_edit_plan!=key:
            raise ValueError("Розкадровка змінилася. Відкрий редактор ефектів нового прев’ю.")
        valid_ids={e.get("scene_id") for e in full_events if e["kind"]!="cut"}
        if set(body.scene_edits)-valid_ids:
            raise ValueError("Невідомий ефект у правках.")
        if look.graphics:
            report("mobile_phase",phase="scene_code")
            skipped=list(plan.get("migrated_preview_skipped_scenes") or [])
            if state.get("director_preview_key")==key:
                skipped=list((state.get("preview_qa") or {}).get("skipped_scenes") or [])
            full_events=compile_scenes(plan_dir,plan,state,body,allow_generate=preview,skipped=skipped)
        catalog=[{k:v for k,v in e.items() if k!="jsx"} for e in full_events if e["kind"]!="cut"]
        events=apply_scene_edits([e for e in full_events if e["start_frame"]<round(duration*30)],body.scene_edits,round(duration*30))
        if look.sound_effects:
            audible_events=[e for e in events if e.get("sound") and (look.graphics or e["kind"]=="cut") and (e.get("text_mode")!="caption_accent" or look.captions.enabled)]
            extra,credits,missing,sound_audit=sound_for_render(plan_dir,duration,allowed_frames={e["start_frame"] for e in audible_events})
            tracks.extend(extra)
    try:
        tracking_qa=render(source,output,duration,look,body.captions,state.get("words",[]),events,scenes,
                           body.tracking,state["time_map"],tracks,preview=preview,manual_text=body.manual_text.model_dump(),
                           motion=motion,frame_layout=state.get("frame_layout",[]),
                           signature_layout=body.signature_layout.model_dump() if body.signature_layout else None)
        if look.master and not preview:
            report("mobile_phase",phase="master")
            mastered=folder/("export-"+uuid4().hex+".mp4")
            master_audio(output,mastered,duration)
            output.unlink()
            output=mastered
        report("mobile_phase",phase="quality")
        qa=verify_export(output,duration,width=540 if preview else 1080,height=960 if preview else 1920)
        qa["engine"]="remotion"
        qa["scene_engine"]="llm_react_jsx" if look.graphics else "none"
        qa["generated_scenes"]=sum(bool(e.get("jsx")) for e in events)
        qa["kinetic_text_scenes"]=sum(bool(e.get("jsx")) and e.get("text_mode")=="kinetic_text" for e in events)
        qa["infographic_scenes"]=sum(bool(e.get("jsx")) and e.get("text_mode")=="semantic_graphic" for e in events)
        qa["caption_accents"]=sum(e.get("text_mode")=="caption_accent" for e in events)
        qa["motion_profile"]=motion
        qa["design_system"]="unified_subtitle_theme_v11"
        qa["style_design"]=motion["design"]["kind"]
        qa["style_caption_cues"]=len(body.captions) if look.captions.enabled else 0
        qa["style_title_enabled"]=bool(body.manual_text.enabled and body.manual_text.text.strip())
        qa["caption_art_scenes"]=sum(bool(e.get("jsx")) and e.get("text_mode")=="caption_accent" for e in events)
        qa["frame_layout_samples"]=len(state.get("frame_layout",[]))
        qa["skipped_scenes"]=skipped
        if key:
            qa["director_plan_key"]=key
            qa["storyboard_quality"]=plan_quality(full_events,state["duration"])
        qa["graphic_events"]=sum(e["kind"]!="cut" for e in events) if look.graphics else 0
        qa["transition_events"]=sum(e["kind"]=="cut" for e in events) if look.graphics else 0
        if tracking_qa:
            layout=tracking_qa.pop("scene_layout",None)
            if layout is not None:qa["scene_layout"]=layout
            if tracking_qa:qa["tracking"]=tracking_qa
        independent_catalog=[e for e in catalog if e.get("text_mode")!="caption_accent"]
        manually_hidden={sid for sid,edit in body.scene_edits.items() if not edit.enabled or edit.opacity==0}
        qa["manually_hidden_scenes"]=sorted(manually_hidden)
        intentionally_hidden=bool(independent_catalog) and all(e["scene_id"] in manually_hidden for e in independent_catalog)
        if look.graphics and state.get("words") and not intentionally_hidden and not qa.get("scene_layout",{}).get("placed_scenes"):
            qa["graphics_warning"]="Окремі AI-композиції не підтверджені на кадрах. Перевірте розкадровку та діагностику Remotion."
        if not preview:
            from marketing_director_storyboard_v1 import measurement
            try:
                levels=measurement(output,duration)
                qa.update(lufs=levels["input_i"],peak_dbtp=levels["input_tp"],
                          audio_target_met=abs(levels["input_i"]+14)<=1 and levels["input_tp"]<=-1)
            except Exception:
                qa.update(lufs=None,peak_dbtp=None,audio_target_met=False,audio_warning="Гучність не вдалося виміряти")
            qa["missing_sounds"]=missing
            if look.sound_effects:
                from mobile_earshot_v1 import review_mix
                report("mobile_phase",phase="earshot_review")
                qa["earshot"]=review_mix(output,audible_events,folder)
                qa["earshot_selection"]=sound_audit
    except Exception:
        output.unlink(missing_ok=True)
        raise
    if preview:
        # Keep hidden instances editable. Reuse earlier stills of the same
        # immutable plan when a scene was disabled in this render.
        old_catalog=state.get("scene_edit_catalog",[]) if state.get("scene_edit_catalog_plan")==key else []
        old_by_id={e["scene_id"]:e for e in old_catalog}
        layout_by_id={e["scene_id"]:e for e in qa.get("scene_layout",{}).get("scenes",[])}
        for e in catalog:
            sid=e["scene_id"]
            previous=old_by_id.get(sid,{})
            info=layout_by_id.get(sid,{})
            if info.get("thumbnail_warning"):e["thumbnail_warning"]=info["thumbnail_warning"]
            if info.get("thumbnail"):
                e["thumbnail"]=info["thumbnail"]
                e["thumbnail_box"]=info["thumbnail_box"]
                e["thumbnail_frame"]=info["sample_frame"]
                e["thumbnail_scale"]=body.scene_edits[sid].scale if sid in body.scene_edits else 1
                e["thumbnail_opacity"]=body.scene_edits[sid].opacity if sid in body.scene_edits else 1
            else:
                for k in ("thumbnail","thumbnail_box","thumbnail_frame","thumbnail_scale","thumbnail_opacity"):
                    if k in previous:e[k]=previous[k]
            if info.get("sample_box"):e["sample_box"]=info["sample_box"]
            elif previous.get("sample_box"):e["sample_box"]=previous["sample_box"]
        state.update(scene_edit_catalog=catalog,scene_edit_catalog_plan=key)
        state.update(director_storyboard=[{k:v for k,v in e.items() if k!="jsx"} for e in events] if key else [],exported=None,qa=None,credits=[],captions=[c.model_dump() for c in body.captions],tracking=body.tracking.model_dump(),preview=output.name,preview_missing_sounds=missing,preview_tracking=qa.get("tracking"),preview_qa=qa,preview_render_version=15,director_preview_key=key,preview_request=body.model_dump(),manual_text=body.manual_text.model_dump(),look=look.model_dump(),director_scene_notes=body.scene_notes)
    else:
        state.update(exported=output.name,look=look.model_dump(),captions=[c.model_dump() for c in body.captions],qa=qa,credits=credits,storyboard=[{k:v for k,v in e.items() if k!="jsx"} for e in events],tracking=body.tracking.model_dump())
        (folder/(output.stem+"-credits.txt")).write_text("\n".join(f"{s['name']} — {s['author']} — {s['license']} — {s['url']}" for s in credits),encoding="utf-8")


def create_app(owner, public_host, storage=None):
    owner=owner.strip().casefold()
    public_host=public_host.strip().lower()
    if not owner or not re.fullmatch(r"[a-z0-9][a-z0-9.-]+\.ts\.net",public_host):
        raise ValueError("Configure Tailscale owner and hostname")
    root=Path(storage or os.getenv("MOBILE_VIDEO_DATA_DIR", str(HERE/"data"/"mobile-video"))).resolve()
    root.mkdir(parents=True,exist_ok=True)
    current=root/"current.json"
    prompts_path=root/"prompts.json"
    method_path=root/"method.json"
    styles_path=root/"styles.json"
    refs_dir=root/"references";refs_dir.mkdir(exist_ok=True)
    inbox=root/"reference-inbox";inbox.mkdir(exist_ok=True)
    for group in ["common",*[p["id"] for p in default_styles()]]:
        (inbox/group).mkdir(exist_ok=True)
    link_job_path=root/"reference-link-job.json"
    link_active=threading.Event()
    sounds_dir=root/"sounds";sounds_dir.mkdir(exist_ok=True)
    sound_index=sounds_dir/"index.json"
    prompts_lock=threading.Lock()
    lock=threading.Lock()
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    from routes.personal_tasks_api_v1 import shared_router as personal_tasks_router
    app.include_router(personal_tasks_router)

    def load():
        if not current.exists():
            return None,None
        key=json.loads(current.read_text())["id"]
        if not re.fullmatch(ID,key):
            raise ValueError("Invalid project ID")
        folder=root/key
        return folder,json.loads((folder/"state.json").read_text())

    def save(folder,state):
        atomic_json(folder/"state.json",state)

    def job(name, folder, state, work, *, master=False):
        if not lock.acquire(False):
            raise HTTPException(409,"Монтаж уже виконується.")
        operation_id=uuid4().hex
        working=dict(state,stage=name,error=None,progress_id=operation_id,last_operation=name,operation_master=master)
        try:
            save(folder,working)
        except Exception:
            lock.release()
            raise
        def run():
            try:
                with track("mobile",folder.name,0,operation_id):
                    work(working)
                measured=director_progress_status("mobile",folder.name,0,operation_id)
                history=dict(state.get("progress_history") or {})
                history[name]={"phase_durations":measured.get("phase_durations",{}),
                               "elapsed_seconds":measured.get("elapsed_seconds")}
                working.update(stage="ready",error=None,progress_history=history,
                               last_progress=measured)
            except Exception as exc:
                LOG.exception("mobile video %s failed",name)
                # Retain the last completed project state, not partial changes.
                working.clear()
                working.update(state,stage="error",error=str(exc)[:800],progress_id=operation_id,last_operation=name,operation_master=master)
            finally:
                try:
                    save(folder,working)
                finally:
                    lock.release()
        threading.Thread(target=run,daemon=True,name="mobile-video-"+name).start()
        return {"stage":name}

    @app.middleware("http")
    async def authorize(request,call_next):
        login=request.headers.get("tailscale-user-login","").strip().casefold()
        peer=request.client.host if request.client else ""
        if peer not in ("127.0.0.1","::1") or not hmac.compare_digest(login.encode(),owner.encode()):
            return JSONResponse({"detail":"Відкрийте приватний редактор через свій Tailscale."},403)
        if request.method not in ("GET","HEAD"):
            if request.headers.get("x-mobile-editor")!="1" or request.headers.get("origin","https://"+public_host)!="https://"+public_host:
                return JSONResponse({"detail":"Invalid editor origin"},403)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Content-Security-Policy"]="frame-ancestors 'none'"
        return response

    @app.get("/")
    @app.get("/editor")
    def page():
        # Always provide built-in presets with the first HTML response. Custom
        # libraries load independently, so a failed API call cannot empty them.
        preset_json=json.dumps({"prompts":DEFAULT_PROMPTS,"styles":default_styles(),"topics":QUICK_TOPICS,"palettes":QUICK_PALETTES},ensure_ascii=False).replace("<","\\u003c")
        html=(HERE/"static"/"mobile-video.html").read_text(encoding="utf-8")
        html=html.replace("__MOBILE_BUILTIN_PRESETS__",preset_json)
        return Response(html,media_type="text/html")

    @app.get("/tasks")
    def personal_tasks_page():
        return FileResponse(HERE/"static"/"personal-tasks-mobile.html",media_type="text/html")

    @app.get("/personal-tasks.js")
    def personal_tasks_js():
        return FileResponse(HERE/"static"/"js"/"personal-tasks-v1.js",media_type="application/javascript")

    @app.get("/mobile-video.js")
    def js():
        return FileResponse(HERE/"static"/"js"/"mobile-video-v1.js",media_type="application/javascript")

    @app.get("/manifest.webmanifest")
    def manifest():
        return {"name":"AI Video Studio","short_name":"AI Video","start_url":"/","scope":"/","display":"standalone",
                "background_color":"#101827","theme_color":"#101827","icons":[{"src":"/icon.png","sizes":"192x192","type":"image/png"}]}

    @app.get("/icon.png")
    def icon():
        from PIL import Image, ImageDraw
        im=Image.new("RGB",(192,192),"#101827")
        d=ImageDraw.Draw(im)
        d.rounded_rectangle((23,38,169,154),radius=24,fill="#7c3aed")
        d.polygon([(76,65),(76,127),(132,96)],fill="white")
        out=io.BytesIO()
        im.save(out,"PNG")
        return Response(out.getvalue(),media_type="image/png")

    def read_prompts():
        return json.loads(prompts_path.read_text(encoding="utf-8")) if prompts_path.exists() else []

    @app.get("/api/mobile/prompts")
    def list_prompts():
        with prompts_lock:
            return [*DEFAULT_PROMPTS, *read_prompts()]

    @app.post("/api/mobile/prompts")
    def save_prompt(body:PromptInput):
        with prompts_lock:
            custom=read_prompts()
            if any(p["name"].casefold()==body.name.casefold() for p in [*DEFAULT_PROMPTS,*custom]):
                raise HTTPException(409,"Промпт з такою назвою вже існує. Введіть іншу назву.")
            if len(custom)>=100:
                raise HTTPException(422,"Досягнуто ліміт 100 власних промптів.")
            entry=dict(id=uuid4().hex,**body.model_dump())
            atomic_json(prompts_path,[*custom,entry])
            return entry

    def read_method():
        return Method.model_validate_json(method_path.read_text(encoding="utf-8")) if method_path.exists() else Method()

    def read_styles():
        custom=json.loads(styles_path.read_text(encoding="utf-8")) if styles_path.exists() else []
        # Migrate old saved appearances in memory, without changing user files
        # on read. An old signature string never implicitly enables an overlay.
        for profile in custom:
            look=dict(profile.get("look") or {})
            look.setdefault("accent_background",look.get("brand_background","#681f39"))
            look.setdefault("accent_font_family",(look.get("captions") or {}).get("font_family","sans"))
            profile["look"]=Look.model_validate(look).model_dump()
        return default_styles()+custom

    @app.get("/api/mobile/method")
    def get_method():
        with prompts_lock:
            return read_method()

    @app.post("/api/mobile/method")
    def save_method(body:Method):
        with prompts_lock:
            atomic_json(method_path,body.model_dump())
            return body

    @app.post("/api/mobile/method/remember")
    def remember_rule(body:RuleInput):
        with prompts_lock:
            method=read_method()
            if body.rule not in method.rules.splitlines():
                combined=method.rules+"\n"+body.rule
                if len(combined)>1200:raise HTTPException(422,"Відредагуйте постійні правила: досягнуто 1200 символів.")
                method=Method.model_validate(dict(method.model_dump(),rules=combined))
                atomic_json(method_path,method.model_dump())
            return method

    @app.get("/api/mobile/styles")
    def list_styles():
        with prompts_lock:
            return read_styles()

    @app.post("/api/mobile/styles")
    def save_style(body:StyleInput):
        with prompts_lock:
            styles=read_styles()
            if any(p["name"].casefold()==body.name.casefold() for p in styles):
                raise HTTPException(409,"Стиль з такою назвою вже існує. Введіть іншу назву.")
            custom=[p for p in styles if re.fullmatch(ID,p["id"])]
            if len(custom)>=100:
                raise HTTPException(422,"Досягнуто ліміт 100 власних стилів.")
            entry=dict(id=uuid4().hex,**body.model_dump())
            atomic_json(styles_path,[*custom,entry])
            return entry

    @app.post("/api/mobile/styles/{style_id}")
    def update_style(style_id:str,body:StyleInput):
        if not re.fullmatch(ID,style_id):raise HTTPException(422,"Збережіть окрему копію базового стилю.")
        with prompts_lock:
            styles=read_styles()
            if any(p["id"]!=style_id and p["name"].casefold()==body.name.casefold() for p in styles):
                raise HTTPException(409,"Інший стиль має таку назву.")
            custom=[p for p in styles if re.fullmatch(ID,p["id"])]
            for i,old in enumerate(custom):
                if old["id"]==style_id:
                    entry=dict(old,**body.model_dump())
                    custom[i]=entry
                    atomic_json(styles_path,custom)
                    return entry
            raise HTTPException(404,"Стиль не знайдено.")

    def reference_rows():
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(refs_dir.glob("*.json"))]

    def read_sounds():
        return json.loads(sound_index.read_text(encoding="utf-8")) if sound_index.exists() else []

    async def receive(request,path,limit):
        size=0
        with path.open("wb") as stream:
            async for chunk in request.stream():
                size+=len(chunk)
                if size>limit or shutil.disk_usage(path.parent).free<len(chunk)+128_000_000:
                    raise HTTPException(413,"Файл завеликий або недостатньо місця.")
                stream.write(chunk)
        if not size:raise HTTPException(422,"Порожній файл.")

    @app.get("/api/mobile/render-engine")
    def render_engine():
        from mobile_remotion_v1 import status
        from mobile_earshot_v1 import status as earshot_status
        return {**status(),"earshot":earshot_status()}

    @app.get("/api/mobile/vision/status")
    def vision_status():
        from mobile_video_vision_v1 import vision_status,cv_module
        result=vision_status()
        try:cv_module();result["tracking_available"]=True
        except (ImportError,RuntimeError):result["tracking_available"]=False
        return result

    @app.get("/api/mobile/reference-links")
    def reference_link_status():
        if not link_job_path.exists():return {"stage":"idle","items":[]}
        data=json.loads(link_job_path.read_text(encoding="utf-8"))
        if data["stage"]=="running" and not link_active.is_set():
            data["stage"]="interrupted"
        return data

    @app.post("/api/mobile/reference-links")
    def import_reference_links(body:ReferenceLinks):
        from mobile_reference_links_v1 import normalize_url,analyze_link
        try:urls=list(dict.fromkeys(normalize_url(u) for u in body.urls))
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        if not lock.acquire(False):raise HTTPException(409,"Інший монтаж або аналіз уже виконується.")
        link_active.set()
        try:
            previous={r.get("source_url"):r for r in reference_rows() if r.get("source_url")}
            if len(reference_rows())+sum(u not in previous for u in urls)>30:
                raise HTTPException(422,"Ліміт 30 референсів.")
            data={"id":uuid4().hex,"stage":"running","items":[{"url":u,"status":"queued"} for u in urls]}
            atomic_json(link_job_path,data)
        except BaseException:
            link_active.clear();lock.release();raise

        def run():
            try:
                for item in data["items"]:
                    url=item["url"];old=previous.get(url)
                    try:
                        item["status"]="analyzing";atomic_json(link_job_path,data)
                        if old and (old.get("vision") or {}).get("status")=="analyzed":
                            entry=old
                        else:
                            title,metrics=analyze_link(url,refs_dir,body.asr_mode)
                            key=old["id"] if old else uuid4().hex
                            entry=dict(id=key,name=title,source_url=url,**metrics)
                            atomic_json(refs_dir/(key+".json"),entry)
                        item.update(status="done",reference_id=entry["id"],name=entry["name"])
                    except Exception as exc:
                        LOG.exception("reference link analysis failed")
                        item.update(status="error",error=str(exc)[:400])
                    atomic_json(link_job_path,data)
                data["stage"]="complete"
            except Exception:
                LOG.exception("reference link batch failed")
                data["stage"]="interrupted"
            finally:
                try:atomic_json(link_job_path,data)
                finally:link_active.clear();lock.release()

        threading.Thread(target=run,daemon=True,name="mobile-reference-links").start()
        return data

    @app.get("/api/mobile/reference-folder")
    def reference_folder():
        with prompts_lock:
            groups=["common",*[p["id"] for p in read_styles()]]
        return {"path":str(inbox),"groups":groups}

    @app.post("/api/mobile/reference-folder")
    def import_reference_folder():
        from mobile_reference_library_v1 import inbox_files,file_identity,DESIGN_VERSION
        from mobile_video_editorial_v1 import reference_metrics
        if not lock.acquire(False):raise HTTPException(409,"Інший монтаж або аналіз уже виконується.")
        link_active.set()
        try:
            with prompts_lock:
                groups=["common",*[p["id"] for p in read_styles()]]
            candidates=inbox_files(inbox,groups)
            if not candidates:raise HTTPException(422,"Папка reference-inbox порожня. Додайте MP4 або MOV на Mac.")
            if len(candidates)>30:raise HTTPException(422,"До 30 відео в папці референсів.")
            data={"id":uuid4().hex,"stage":"running","items":[{"url":p.name,"name":p.name,"group":g,"status":"queued"} for g,p in candidates]}
            atomic_json(link_job_path,data)
        except BaseException:
            link_active.clear();lock.release();raise
        def run():
            try:
                for item,(group,path) in zip(data["items"],candidates):
                    try:
                        item["status"]="analyzing";atomic_json(link_job_path,data)
                        key=file_identity(path,group)
                        target=refs_dir/(key+".json")
                        entry=json.loads(target.read_text(encoding="utf-8")) if target.is_file() else None
                        v=(entry or {}).get("vision") or {}
                        if not entry or v.get("status")!="analyzed" or v.get("design_version")!=DESIGN_VERSION:
                            if not entry and len(reference_rows())>=30:raise ValueError("Ліміт 30 референсів.")
                            metrics=reference_metrics(path,"turbo")
                            if key!=file_identity(path,group):raise ValueError("Файл змінено під час аналізу.")
                            entry=dict(id=key,name=path.name[:120],group=group,local_reference=True,**metrics)
                            atomic_json(target,entry)
                        item.update(status="done",reference_id=key,vision_status=(entry.get("vision") or {}).get("status","unavailable"))
                    except Exception as exc:
                        LOG.exception("reference folder analysis failed")
                        item.update(status="error",error=str(exc)[:400])
                    atomic_json(link_job_path,data)
                data["stage"]="complete"
            except Exception:
                LOG.exception("reference folder batch failed");data["stage"]="interrupted"
            finally:
                try:atomic_json(link_job_path,data)
                finally:link_active.clear();lock.release()
        threading.Thread(target=run,daemon=True,name="mobile-reference-folder").start()
        return data

    @app.get("/api/mobile/references")
    def references():
        return reference_rows()

    @app.post("/api/mobile/references")
    async def add_reference(request:Request, name:str="Reference", asr_mode:Literal["legacy","small","turbo"]="turbo"):
        from mobile_video_editorial_v1 import reference_metrics
        if not lock.acquire(False):raise HTTPException(409,"Інший монтаж уже виконується.")
        key=uuid4().hex;path=refs_dir/(key+".video")
        try:
            if len(reference_rows())>=30:raise HTTPException(422,"Ліміт 30 референсів.")
            await receive(request,path,500_000_000)
            # Finish CPU work even if the request disconnects, before releasing the shared lock.
            task=asyncio.create_task(asyncio.to_thread(reference_metrics,path,asr_mode))
            try:metrics=await asyncio.shield(task)
            except asyncio.CancelledError:
                await task
                raise
            entry=dict(id=key,name=name[:120],**metrics)
            atomic_json(refs_dir/(key+".json"),entry)
            return entry
        except HTTPException:raise
        except Exception as exc:
            LOG.exception("reference analysis failed")
            raise HTTPException(422,str(exc)[:400]) from exc
        finally:
            path.unlink(missing_ok=True)
            lock.release()

    @app.post("/api/mobile/reference-style")
    def reference_style(body:ReferenceStyle):
        from mobile_video_editorial_v1 import summarize_references
        with prompts_lock:
            selected=[r for r in reference_rows() if r["id"] in body.reference_ids]
            if len(selected)!=len(set(body.reference_ids)):raise HTTPException(422,"Референс не знайдено.")
            summary=summarize_references(selected)
            styles=read_styles()
            if any(p["name"].casefold()==body.name.casefold() for p in styles):
                raise HTTPException(409,"Стиль з такою назвою вже існує.")
            custom=[p for p in styles if re.fullmatch(ID,p["id"])]
            if len(custom)>=100:raise HTTPException(422,"Ліміт 100 стилів.")
            look=body.look.model_copy(update={"graphics":True,"word_highlight":True,"rhythm_seconds":max(1,min(10,summary["scene_seconds"])),"accent_interval":max(2,min(4,summary["scene_seconds"])),
                                             "zoom":"dynamic" if summary["scene_seconds"]<=3 else "subtle","master":True})
            if summary["vision"]["analyzed_references"]:
                look=look.model_copy(update={"techniques":summary["vision"]["renderable"]})
            entry=dict(id=uuid4().hex,**body.model_dump(exclude={"reference_ids","look"}),look=look.model_dump(),measurements=summary,reference_ids=body.reference_ids)
            atomic_json(styles_path,[*custom,entry])
            return entry

    @app.get("/api/mobile/openverse")
    def openverse(kind:Literal["hit","pop","ding","whoosh"]):
        import requests
        queries={"hit":"recorded impact hit","pop":"bubble pop click","ding":"notification bell ding","whoosh":"air whoosh"}
        try:
            response=requests.get("https://api.openverse.org/v1/audio/",
                params={"q":queries[kind],"license":"cc0,by","category":"sound_effect","page_size":10},
                timeout=(5,20),allow_redirects=False)
            response.raise_for_status()
            results=[]
            for row in response.json()["results"]:
                license=row.get("license")
                url=row.get("foreign_landing_url") or row.get("url") or ""
                if license not in ("cc0","by") or not url.startswith("https://"):
                    continue
                author=row.get("creator") or ""
                if license=="by" and not author:continue
                results.append({"name":(row.get("title") or kind)[:120],"author":author[:200],
                                "license":"CC BY" if license=="by" else "CC0",
                                "url":url[:1000],"license_url":row.get("license_url") or ""})
                if len(results)>=5:break
            return results
        except (requests.RequestException,ValueError,KeyError,TypeError) as exc:
            raise HTTPException(502,"Openverse недоступний: "+str(exc)[:200]) from exc

    @app.get("/sound/{sound_id}.wav")
    def sound_preview(sound_id:str):
        if not re.fullmatch(ID,sound_id):raise HTTPException(404)
        path=sounds_dir/(sound_id+".wav")
        if not path.is_file():raise HTTPException(404)
        return FileResponse(path,media_type="audio/wav")

    @app.get("/api/mobile/sounds")
    def list_sounds():
        return read_sounds()

    @app.post("/api/mobile/sounds")
    async def add_sound(request:Request,kind:Literal["hit","pop","ding","whoosh"],name:str,
                        license:Literal["CC0","CC BY","own"],author:str="",url:str=""):
        from mobile_video_editorial_v1 import normalize_sound
        if not name.strip() or len(name)>120 or len(author)>200 or len(url)>1000 or (license=="CC BY" and (not author.strip() or not url.startswith("https://"))):
            raise HTTPException(422,"Для CC BY потрібні автор і HTTPS-посилання на джерело.")
        if not lock.acquire(False):raise HTTPException(409,"Інший монтаж уже виконується.")
        key=uuid4().hex;path=sounds_dir/(key+".upload");target=sounds_dir/(key+".wav")
        try:
            sounds=read_sounds()
            if len(sounds)>=100:raise HTTPException(422,"Ліміт 100 звуків.")
            await receive(request,path,20_000_000)
            # Short local decode, use the same cancellation-safe lock.
            task=asyncio.create_task(asyncio.to_thread(normalize_sound,path,target))
            try:metrics=await asyncio.shield(task)
            except asyncio.CancelledError:
                await task
                raise
            entry=dict(id=key,kind=kind,name=name,license=license,author=author,url=url,**metrics)
            atomic_json(sound_index,[*sounds,entry])
            return entry
        except HTTPException:
            target.unlink(missing_ok=True)
            raise
        except asyncio.CancelledError:
            target.unlink(missing_ok=True)
            raise
        except Exception as exc:
            target.unlink(missing_ok=True)
            raise HTTPException(422,str(exc)[:400]) from exc
        finally:
            path.unlink(missing_ok=True)
            lock.release()

    def build_storyboard(folder,working,body):
        from mobile_scene_director_v1 import prepare_storyboard
        validate_captions(body.captions,working["duration"])
        if working.get("frame_layout_cut")!=working.get("cut"):
            from mobile_remotion_v1 import sample_frame_layout
            working["frame_layout"]=sample_frame_layout(folder/working["cut"],working["duration"])
            working["frame_layout_cut"]=working["cut"]
        key,plan=prepare_storyboard(folder,working,body,sounds=read_sounds(),sound_root=sounds_dir)
        if working.get("director_plan_key")!=key:
            working.update(director_preview_key=None,preview=None,preview_qa=None,exported=None,qa=None)
        working.update(director_plan_key=key,director_storyboard=plan["events"],
                       director_scene_notes=body.scene_notes)

    @app.post("/api/mobile/storyboard")
    def get_storyboard(body:Export):
        folder,data=load()
        if not data or not data.get("cut"):raise HTTPException(422,"Спочатку виконайте монтаж.")
        validate_captions(body.captions,data["duration"])
        return job("storyboard",folder,data,lambda working:build_storyboard(folder,working,body))

    @app.get("/api/mobile/state")
    def state():
        folder,data=load()
        if data is None:
            return {"stage":"empty"}
        if data["stage"] in ("normalize","analyze","cut","storyboard","export","preview") and lock.acquire(False):
            try:
                # A worker may have saved its final state after our first read.
                # Re-read while holding the same lock used by every worker.
                folder,data=load()
                if data["stage"] in ("normalize","analyze","cut","storyboard","export","preview"):
                    data=dict(data,stage="error",error="Попередню операцію перервано перезапуском. Повторіть її.")
            finally:
                lock.release()
        if data.get("progress_id"):
            progress=director_progress_status("mobile",folder.name,0,data["progress_id"])
            if data["stage"]=="ready" and progress["stage"]=="pending":
                progress=data.get("last_progress") or progress
            data["progress"]=progress
        return data

    @app.post("/api/mobile/upload")
    async def upload(request:Request):
        if not lock.acquire(False):
            raise HTTPException(409,"Дочекайтеся завершення монтажу.")
        folder=root/uuid4().hex
        original=folder/"original.video"
        size=0
        try:
            folder.mkdir(mode=0o700)
            with original.open("wb") as stream:
                async for chunk in request.stream():
                    if shutil.disk_usage(folder).free < len(chunk)+128_000_000:
                        raise HTTPException(507,"Недостатньо місця на Mac")
                    size+=len(chunk)
                    stream.write(chunk)
            if not size:
                raise HTTPException(422,"Порожній відеофайл")
            data={"id":folder.name,"stage":"normalize","error":None,"settings":Settings().model_dump(),"look":Look().model_dump()}
            save(folder,data)
            atomic_json(current,{"id":folder.name})
        except BaseException:
            shutil.rmtree(folder,ignore_errors=True)
            lock.release()
            raise
        def run():
            try:
                duration=normalize_source(original,folder/"source.mp4")
                data.update(stage="ready",source_duration=duration)
            except Exception as exc:
                LOG.exception("mobile source normalization")
                data.update(stage="error",error=str(exc)[:800])
            finally:
                try:save(folder,data)
                finally:lock.release()
        threading.Thread(target=run,daemon=True).start()
        return {"stage":"normalize","id":folder.name}

    def start_analysis(body:Settings, automatic:AutoAnalyze=None):
        folder,data=load()
        if folder is None or not (folder/"source.mp4").is_file() or "source_duration" not in data:
            raise HTTPException(422,"Спочатку завантажте відео")
        with prompts_lock:
            method=read_method()
            style=next((p for p in read_styles() if p["id"]==body.style_id),None)
            if body.style_id and style is None:
                raise HTTPException(422,"Стиль монтажу не знайдено.")
        def work(working):
            if automatic is not None:
                working["manual_text"]=automatic.manual_text.model_dump()
            from mobile_reference_library_v1 import design_context,research_context
            refs=reference_rows()
            working.update(method_snapshot=method.model_dump(),style_snapshot=style,
                           reference_design=design_context(refs,style),research_principles=research_context(refs))
            analyze_project(folder,working,body)
            if automatic is not None:
                working.update(look=automatic.look.model_dump(),director_scene_notes=automatic.scene_notes)
                if working.get("needs_text"):
                    return
                render_body=Export(look=automatic.look,captions=working["captions"],
                                   scene_notes=automatic.scene_notes,manual_text=automatic.manual_text,signature_layout=automatic.signature_layout)
                # The montage action owns the entire pipeline, including preview.
                try:
                    if automatic.look.graphics or automatic.look.sound_effects:
                        build_storyboard(folder,working,render_body)
                    export_project(folder,working,render_body,sounds=read_sounds(),sound_root=sounds_dir,preview=True)
                    working["preview_request"]=render_body.model_dump()
                    working["preview_render_version"]=15
                except Exception as exc:
                    LOG.exception("automatic preview failed after cut")
                    working.update(director_warning=str(exc)[:800])
        return job("analyze",folder,dict(data,auto_director=automatic is not None,director_warning=None),work)

    @app.post("/api/mobile/analyze")
    def analyze(body:Settings):
        return start_analysis(body)

    @app.post("/api/mobile/auto-analyze")
    def auto_analyze(body:AutoAnalyze):
        return start_analysis(body.settings,body)

    @app.post("/api/mobile/cut")
    def cut(body:Edit):
        folder,data=load()
        if not data or not data.get("passages"):
            raise HTTPException(422,"Спочатку виконайте AI Director")
        passages=edited_passages(body,data)
        return job("cut",folder,data,lambda working:make_cut(folder,working,passages))

    @app.post("/api/mobile/proofread")
    def proofread(body:Proofread):
        from marketing_ai_semantic_cut_v1 import proofread_text
        if not lock.acquire(False):
            raise HTTPException(409,"Дочекайтеся завершення монтажу")
        try:
            LOG.info("mobile proofreading provider=deepseek")
            return {"text":proofread_text(body.text,body.provider)}
        except Exception as exc:
            LOG.exception("mobile proofreading")
            raise HTTPException(422,str(exc)[:400]) from exc
        finally:
            lock.release()

    @app.post("/api/mobile/export")
    def export(body:Export):
        folder,data=load()
        if not data or not data.get("cut"):
            raise HTTPException(422,"Спочатку виконайте монтаж")
        if data.get("preview_request") is not None and (data["preview_request"]!=body.model_dump() or data.get("preview_render_version")!=15):
            raise HTTPException(422,"Спочатку застосуйте зміни та перегляньте оновлене відео.")
        if body.look.graphics or body.look.sound_effects:
            from mobile_scene_director_v1 import plan_key
            if data.get("director_preview_key")!=plan_key(data,body):
                raise HTTPException(422,"Спочатку погодьте розкадровку і перегляньте тестове відео.")
        # Existing callers without SFX retain the renderer contract.
        if body.look.sound_effects:
            return job("export",folder,data,lambda working:export_project(folder,working,body,sounds=read_sounds(),sound_root=sounds_dir),master=body.look.master)
        return job("export",folder,data,lambda working:export_project(folder,working,body),master=body.look.master)

    @app.post("/api/mobile/preview")
    def preview(body:Export):
        folder,data=load()
        if not data or not data.get("cut"):raise HTTPException(422,"Спочатку виконайте монтаж.")
        if data.get("stage")=="ready" and data.get("preview_render_version")==15 and data.get("preview_request")==body.model_dump() and data.get("preview") and (folder/data["preview"]).is_file():
            return {"stage":"ready","reused":True}
        if body.look.graphics or body.look.sound_effects:
            from mobile_scene_director_v1 import plan_key
            if data.get("director_plan_key")!=plan_key(data,body):
                raise HTTPException(422,"Спочатку побудуйте і перевірте розкадровку для цих налаштувань.")
        return job("preview",folder,data,lambda working:export_project(folder,working,body,sounds=read_sounds(),sound_root=sounds_dir,preview=True))

    @app.post("/api/mobile/auto-preview")
    def auto_preview(body:Export):
        folder,data=load()
        if not data or not data.get("cut"):
            raise HTTPException(422,"Спочатку виконайте монтаж.")
        validate_captions(body.captions,data["duration"])
        if data.get("silent_source") and body.manual_text.enabled and not body.manual_text.text.strip():
            raise HTTPException(422,"Введіть текст для відео без мовлення.")
        if data.get("stage")=="ready" and data.get("preview_render_version")==15 and data.get("preview_request")==body.model_dump() and data.get("preview") and (folder/data["preview"]).is_file():
            return {"stage":"ready","reused":True}
        def work(working):
            from mobile_scene_director_v1 import plan_key
            render_body=body
            if (body.look.graphics or body.look.sound_effects) and working.get("director_plan_key")!=plan_key(working,body):
                build_storyboard(folder,working,body)
                # Scene identifiers are local to a plan. Never apply old edits
                # to a different generated composition.
                render_body=body.model_copy(update={"scene_edits":{},"scene_edit_plan":None})
            working["director_warning"]=None
            export_project(folder,working,render_body,sounds=read_sounds(),sound_root=sounds_dir,preview=True)
            working.update(preview_request=render_body.model_dump(),preview_render_version=15,manual_text=render_body.manual_text.model_dump(),
                           look=render_body.look.model_dump(),director_scene_notes=render_body.scene_notes)
        return job("preview",folder,dict(data,auto_director=True),work)

    @app.get("/api/mobile/credits")
    def credits():
        folder,data=load()
        if not data or not data.get("exported"):raise HTTPException(404)
        path=folder/(Path(data["exported"]).stem+"-credits.txt")
        if not path.is_file():raise HTTPException(404)
        return FileResponse(path,filename="credits.txt",media_type="text/plain")

    @app.get("/scene-image/{project}/{name}")
    def scene_image(project:str,name:str):
        if not re.fullmatch(ID,project) or not re.fullmatch(r"preview-[a-f0-9]{32}-scene-\d{4}\.png",name):
            raise HTTPException(404)
        path=root/project/name
        if not path.is_file():raise HTTPException(404)
        return FileResponse(path,media_type="image/png")

    @app.get("/media/{project}/{name}")
    def media(project:str,name:str,download:bool=False):
        if not re.fullmatch(ID,project) or not re.fullmatch(r"(?:source|(?:cut|export|preview)-[a-f0-9]{32})\.mp4",name):
            raise HTTPException(404)
        path=root/project/name
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path,media_type="video/mp4",filename="AI-video.mp4" if download else None)

    return app


if __name__=="__main__":
    import uvicorn
    load_dotenv(HERE/".env")
    parser=argparse.ArgumentParser()
    parser.add_argument("--owner",required=True)
    parser.add_argument("--host",required=True)
    args=parser.parse_args()
    uvicorn.run(create_app(args.owner,args.host),host="127.0.0.1",port=8001,proxy_headers=False,access_log=False)
