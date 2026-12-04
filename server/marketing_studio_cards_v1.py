"""Local editorial JPEG card studio. Preview-only by default; never posts externally.

Publishing eligibility requires an immutable locally verified JPEG and an explicit
HTTPS public-media configuration. Do not treat user-supplied media references as verified.
"""
import hashlib
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Literal

from marketing_campaign_core_v1 import now, read
from marketing_campaign_content_v1 import get
from marketing_promo_copy_policy_v1 import clean_public_copy
from marketing_verified_assets_v1 import schema as verified_schema
from marketing_ai_video_v1 import CaptionCue, CaptionStyle, validate_captions, draw_caption

ASSET_ROOT = Path(__file__).resolve().parent / "data" / "marketing_studio_cards"
PALETTES = {
    "burgundy": ((43, 16, 41), (116, 37, 68), (245, 207, 171)),
    "navy": ((10, 27, 53), (22, 63, 101), (156, 221, 225)),
    "ivory": ((238, 229, 212), (208, 185, 155), (51, 44, 42)),
}


from marketing_studio_limits_v1 import (MAX_PROJECT_SECONDS, MIN_PROJECT_SECONDS,
                                        MAX_CAPTIONS, MAX_EXPORT_AUDIO_BYTES, MAX_EXPORT_AUDIO_BASE64)


class AudioTrack(BaseModel):
    offset: float = Field(default=0, ge=0, le=MAX_PROJECT_SECONDS)
    rate: float = Field(default=1, ge=.5, le=2)
    data: str = Field(max_length=MAX_EXPORT_AUDIO_BASE64)
    start: float = Field(default=0, ge=0, le=36000)
    length: float = Field(default=8, gt=0, le=MAX_PROJECT_SECONDS)
    volume: float = Field(default=1, ge=0, le=2)
    fade_in: float = Field(default=0, ge=0, le=10)
    fade_out: float = Field(default=0, ge=0, le=10)


Animation = Literal["none","word","zoom","left","right","bottom","fade","typing"]

class BrandKit(BaseModel):
    background: str = Field(default="#650D39", pattern=r"^#[0-9a-fA-F]{6}$")
    accent: str = Field(default="#E7BC70", pattern=r"^#[0-9a-fA-F]{6}$")
    foreground: str = Field(default="#FFF5E9", pattern=r"^#[0-9a-fA-F]{6}$")
    middle: str = Field(default="#310B49", pattern=r"^#[0-9a-fA-F]{6}$")
    end: str = Field(default="#17296B", pattern=r"^#[0-9a-fA-F]{6}$")
    style: str = Field(default="Преміальний винно-фіолетово-синій градієнт, золоті акценти, молочний текст, шрифт із зарубками, центральна композиція.", max_length=2000)

def brand_kit(db):
    db.execute("CREATE TABLE IF NOT EXISTS marketing_brand_kit_v1 (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)")
    row=db.execute("SELECT payload FROM marketing_brand_kit_v1 WHERE id=1").fetchone()
    return BrandKit.model_validate_json(row[0]) if row else BrandKit()

def word_zoom_scale(p):
    p=max(0,min(1,p))
    return .55+.75*(p/.65) if p<.65 else 1.30-.30*((p-.65)/.35)


def word_progress(elapsed, start, end):
    return None if elapsed<start else min(1,max(0,(elapsed-start)/max(.001,end-start)))


class TextLayer(BaseModel):
    text: str = Field(max_length=500)
    x: float = Field(ge=0,le=1)
    y: float = Field(ge=0,le=1)
    size: int = Field(ge=10,le=100)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    serif: bool = True
    align: Literal["left","center","right"] = "center"
    animation: Animation = "none"
    start: float = Field(default=0,ge=0,le=MAX_PROJECT_SECONDS)
    speed: float = Field(default=1.2,ge=.1,le=60)
    # Absolute project seconds from the exact voice track used for export.
    # None entries are words removed by source trimming.
    word_times: list[tuple[float,float] | None] | None = Field(default=None,max_length=500)

class GradientColors(BaseModel):
    background: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    middle: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    end: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")

class CardInput(BaseModel):
    background_asset_id: str | None = None
    aspect_ratio: Literal['1:1','4:5','3:4','9:16'] | None = None
    gradient: GradientColors | None = None
    layers: list[TextLayer] | None = Field(default=None,max_length=12)
    headline_animation: Animation | None = None
    subtitle_animation: Animation | None = None
    cta_animation: Animation | None = None
    animation: Literal["none","word","zoom","left","right","bottom","fade","typing"] = "none"
    audio: list[AudioTrack] = Field(default_factory=list,max_length=2)
    captions: list[CaptionCue] = Field(default_factory=list,max_length=MAX_CAPTIONS)
    caption_style: CaptionStyle = Field(default_factory=CaptionStyle)
    director_export: bool = False
    director_style: Literal["none","subtle","dynamic"] = "none"
    director_master_audio: bool = False
    revision: int = Field(ge=0)
    kind: Literal["image", "video"] = "image"
    duration: float = Field(default=8, ge=MIN_PROJECT_SECONDS, le=MAX_PROJECT_SECONDS)
    palette: Literal["burgundy", "navy", "ivory"] = "burgundy"
    headline: str = Field(default="", max_length=150)
    subtitle: str = Field(default="", max_length=350)


def schema(db):
    verified_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_studio_card_v1 (
        asset_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL,
        content_id TEXT NOT NULL, revision INTEGER NOT NULL,
        sha256 TEXT NOT NULL, palette TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(content_id,revision,asset_id)
    )""")


    columns = {r[1] for r in db.execute(
        "PRAGMA table_info(marketing_studio_card_v1)"
    )}
    if "kind" not in columns:
        db.execute(
            "ALTER TABLE marketing_studio_card_v1 "
            "ADD COLUMN kind TEXT NOT NULL DEFAULT 'image'"
        )

def font(size, serif=False):
    from PIL import ImageFont
    choices = [
        os.getenv("MARKETING_STUDIO_FONT_PATH", "").strip(),
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Helvetica.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "DejaVuSans.ttf",
    ]
    if serif:
        choices = ["/System/Library/Fonts/Supplemental/Georgia.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "DejaVuSerif.ttf"] + choices
    for path in choices:
        if not path:
            continue
        try:
            return ImageFont.truetype(path, size)
        except (OSError, ValueError):
            continue
    raise RuntimeError("unicode_font_not_available")


def wrapped(draw, text, face, max_width, max_lines):
    """Fit author-supplied text; fail rather than truncate without review."""
    result = []
    for paragraph in str(text).splitlines():
        words = paragraph.split()
        if not words:
            continue
        line = ""
        for word in words:
            candidate = (line + " " + word).strip()
            if draw.textbbox((0, 0), candidate, font=face)[2] <= max_width:
                line = candidate
            else:
                if not line:
                    raise ValueError("unbreakable_text_exceeds_card_width")
                result.append(line)
                line = word
                if draw.textbbox((0, 0), line, font=face)[2] > max_width:
                    raise ValueError("unbreakable_text_exceeds_card_width")
        if line:
            result.append(line)
    if len(result) > max_lines:
        raise ValueError("card_text_exceeds_layout")
    return result


def layer_word_positions(draw, line, face):
    """Fixed advances in the complete unanimated line, including punctuation."""
    prefix = ""
    for word in line.split():
        yield word, draw.textlength(prefix, font=face), draw.textlength(word, font=face)
        prefix += word + " "


def card_jpeg(product, headline, subtitle, cta, palette, vertical=False, animation='none', elapsed=60, brand=None, animations=None, layers=None, aspect_ratio=None, background=None):
    """Original graphic generated deterministically from editorial source text."""
    from PIL import Image, ImageDraw
    bg, accent, fg = PALETTES[palette]
    if brand:
        from PIL import ImageColor
        bg, accent, fg = (ImageColor.getrgb(v) for v in (brand.background,brand.accent,brand.foreground))
    height = {'1:1':1080,'4:5':1350,'3:4':1440,'9:16':1920}.get(aspect_ratio,1920 if vertical else 1350)
    im = Image.new("RGB", (1080, 1350), bg)
    if brand:
        from PIL import ImageColor
        mid,end=(ImageColor.getrgb(v) for v in (brand.middle,brand.end))
        small=Image.new("RGB",(108,192 if vertical else 135))
        small.putdata([tuple(round(a+(b-a)*p) for a,b in zip(bg if q<.5 else mid,mid if q<.5 else end)) for yy in range(small.height) for xx in range(108) for q in [(xx/107+yy/(small.height-1))/2] for p in [q*2 if q<.5 else (q-.5)*2]])
        full=small.resize((1080,height if layers is not None else (1920 if vertical else 1350)),Image.Resampling.BILINEAR)
        im=full.crop((0,285,1080,1635)) if vertical else full.copy()
    if layers is not None:
        from PIL import ImageColor
        im=full.copy() if brand else Image.new("RGB",(1080,height),bg)
        if background is not None:
            from PIL import ImageOps
            im=ImageOps.fit(background, (1080,height), method=Image.Resampling.LANCZOS)
        for layer in layers:
            synced=layer.word_times is not None and layer.animation!="none"
            if not layer.text.strip() or (not synced and elapsed<layer.start): continue
            overlay=Image.new("RGBA",im.size)
            d=ImageDraw.Draw(overlay)
            face=font(layer.size*2,layer.serif)
            lines=wrapped(d,layer.text,face,840,20)
            total=sum(len(line.split()) for line in lines)
            chars=sum(len(line) for line in lines)
            if synced and len(layer.word_times)!=total:
                raise ValueError("animation_word_count_mismatch")
            p=min(1,max(0,(elapsed-layer.start)/layer.speed)) if layer.animation!="none" else 1
            color=ImageColor.getrgb(layer.color)
            idx=char_idx=0
            ascent=face.getmetrics()[0]
            for i,line in enumerate(lines):
                x=layer.x*1080-d.textlength(line,font=face)*{"left":0,"center":.5,"right":1}[layer.align]
                # y is the top of the line box, not the top of each glyph's ink.
                # All words (including dashes) share the same alphabetic baseline.
                y=layer.y*im.height+i*layer.size*2.5+ascent
                if synced or layer.animation in ("word","zoom"):
                    for word,advance,width in layer_word_positions(d,line,face):
                        timing=layer.word_times[idx] if synced else (layer.start+layer.speed*idx/max(1,total),layer.start+layer.speed*(idx+1)/max(1,total))
                        idx+=1
                        if timing is not None:
                            a,b=timing
                            q=word_progress(elapsed,a,b)
                            if q is not None:
                                xx,yy=x+advance,y
                                z=word_zoom_scale((elapsed-a)/max(.24 if synced else .32,b-a)) if layer.animation=="zoom" else 1
                                f=font(max(1,round(layer.size*2*z)),layer.serif) if z!=1 else face
                                if layer.animation=="zoom": xx+=(width-d.textlength(word,font=f))/2
                                if layer.animation=="left": xx-=1080*(1-q)
                                if layer.animation=="right": xx+=1080*(1-q)
                                if layer.animation=="bottom": yy+=im.height*(1-q)
                                visible=word[:int(len(word)*q)] if layer.animation=="typing" else word
                                alpha=round(255*q) if layer.animation=="fade" else 255
                                d.text((xx,yy),visible,font=f,fill=color+(alpha,),anchor="ls")
                    continue
                if layer.animation=="left": x-=1080*(1-p)
                if layer.animation=="right": x+=1080*(1-p)
                if layer.animation=="bottom": y+=im.height*(1-p)
                if layer.animation=="typing":
                    line_out=line[:max(0,min(len(line),int(chars*p)-char_idx))]
                    char_idx+=len(line)
                else: line_out=line
                d.text((x,y),line_out,font=face,fill=color+(round(255*p) if layer.animation=="fade" else 255,),anchor="ls")
            im=Image.alpha_composite(im.convert("RGBA"),overlay).convert("RGB")
        output=io.BytesIO()
        im.save(output,format="JPEG",quality=91)
        return output.getvalue()
    draw = ImageDraw.Draw(im)
    if not brand:
        draw.ellipse((690, -190, 1350, 470), outline=accent, width=14)
        draw.ellipse((760, -110, 1280, 410), outline=accent, width=4)
        draw.rounded_rectangle((64, 88, 1016, 1262), radius=48, outline=accent, width=3)
    draw.rectangle((109, 176, 183, 188), fill=fg)
    ink = fg
    import math
    def animated_text(x,y,line,face,offset=0,block="headline"):
        if brand: x=(1080-draw.textlength(line,font=face))/2
        animation_mode=(animations or {}).get(block) or animation
        p=max(0,min(1,(elapsed-offset)/1.2))
        if animation_mode=='none': p=1
        if animation_mode=='typing': line=line[:int(len(line)*p)]
        if animation_mode in ('word','zoom'):
            words=line.split(); count=min(len(words),int(p*len(words))+1) if p>0 else 0
            baseline=y+face.getmetrics()[0]
            for j,(word,advance,width) in enumerate(layer_word_positions(draw,line,face)):
                if j>=count: break
                size=face.size
                if animation_mode=='zoom' and j==count-1 and p<1: size=max(1,int(size*(0.5+0.5*((p*len(words))%1))))
                animated_face=face if size==face.size else font(size,bool(brand))
                xx=x+advance+(width-draw.textlength(word,font=animated_face))/2
                draw.text((xx,baseline),word,font=animated_face,fill=ink,anchor="ls")
            return
        if animation_mode=='left': x-=int(1080*(1-p))
        if animation_mode=='right': x+=int(1080*(1-p))
        if animation_mode=='bottom': y+=int(1350*(1-p))
        color=tuple(int(b+(c-b)*p) for b,c in zip(bg,ink)) if animation_mode=='fade' else ink
        draw.text((x,y),line,font=face,fill=color)
    face_label, face_title, face_sub, face_cta = font(37,bool(brand)), font(73,bool(brand)), font(38,bool(brand)), font(34,bool(brand))
    label = wrapped(draw, product, face_label, 805, 2)
    for i, line in enumerate(label):
        draw.text((112, 223 + i * 54), line, font=face_label, fill=ink)
    headline_lines = wrapped(draw, headline, face_title, 840, 6)
    if not headline_lines:
        raise ValueError("headline_required")
    title_height = 90 * len(headline_lines)
    y = max(395, 670 - title_height // 2)
    for line in headline_lines:
        ink = accent if brand and line == headline_lines[-1] else fg
        animated_text(108,y,line,face_title,0)
        y += 90
    if y > 1005:
        raise ValueError("headline_too_tall")
    ink=fg
    if subtitle.strip():
        sub_lines = wrapped(draw, subtitle, face_sub, 840, 4)
        if y + len(sub_lines) * 56 > 1142:
            raise ValueError("subtitle_too_tall")
        for line in sub_lines:
            animated_text(112,y+27,line,face_sub,0.8,"subtitle")
            y += 56
    if cta.strip():
        cta_lines = wrapped(draw, cta, face_cta, 836, 2)
        for i, line in enumerate(cta_lines):
            animated_text(112,1164+i*41,line,face_cta,1.5,"cta")
    draw.rectangle((110, 1129, 184, 1134), fill=accent)
    if vertical:
        canvas = full.copy() if brand else Image.new("RGB", (1080, 1920), bg)
        canvas.paste(im, (0, 285))
        im = canvas
    output = io.BytesIO()
    im.save(output, format="JPEG", quality=91, optimize=True, subsampling=0)
    return output.getvalue()


def public_base():
    if os.getenv("MARKETING_STUDIO_PUBLIC_ENABLED", "0") != "1":
        return None
    base = os.getenv("MARKETING_STUDIO_PUBLIC_BASE_URL", "").strip().rstrip("/")
    parsed = urlsplit(base)
    try:
        port = parsed.port
    except ValueError:
        return None
    hosts = {v.strip().casefold() for v in
             os.getenv("MARKETING_MEDIA_PUBLIC_HOSTS", "").split(",") if v.strip()}
    if (parsed.scheme != "https" or not parsed.hostname or
        parsed.hostname.casefold() not in hosts or parsed.username or
        parsed.password or port not in (None, 443) or
        parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        return None
    return base


def asset_path(asset_id, kind="image"):
    if not re.fullmatch(r"[a-f0-9]{32}", asset_id):
        raise HTTPException(404, "media_not_found")
    if kind not in ("image", "video"):
        raise HTTPException(404, "media_not_found")
    return ASSET_ROOT / (asset_id + (
        ".mp4" if kind == "video" else ".jpg"
    ))


def load_file(db, asset_id, cid=None, tid=None):
    schema(db)
    sql = "SELECT * FROM marketing_studio_card_v1 WHERE asset_id=?"
    args = [asset_id]
    if cid is not None:
        sql += " AND campaign_id=?"
        args.append(cid)
    if tid is not None:
        sql += " AND content_id=?"
        args.append(tid)
    row = db.execute(sql, args).fetchone()
    if not row:
        raise HTTPException(404, "media_not_found")
    path = asset_path(asset_id, row["kind"])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        raise HTTPException(404, "media_integrity_failure")
    return path


def editable_media(campaign, task):
    """Permit completing a scheduled but not yet active creative safely."""
    from stories_sales_method_v1 import rolling
    if task.get("existing_story") or (rolling(campaign) and task.get("publication_locked")):
        return False
    if rolling(campaign):
        return task["status"] in ("REVIEW_REQUIRED","APPROVED")
    status = campaign["status"]
    if status == "REVIEW_REQUIRED":
        return task["status"] in ("REVIEW_REQUIRED", "APPROVED")
    if status in ("READY", "SCHEDULED"):
        return task["status"] == "APPROVED"
    return False


def editable_local_media(campaign, task):
    """Allow private editorial work before the first publication text version."""
    if campaign.get("product_stale"):
        return False
    if task["revision"] == 0:
        return (campaign["status"] in ("PLAN_READY", "REVIEW_REQUIRED")
                and task["status"] == "DRAFT")
    return task["revision"] > 0 and editable_media(campaign, task)


def create_card(db, cid, tid, body):
    schema(db)
    campaign = read(db, cid)
    task = get(db, cid, tid)
    if (campaign["product_stale"] or not editable_local_media(campaign,task) or
        task["revision"] != body.revision):
        raise HTTPException(409, "card_requires_current_reviewed_draft")
    product_id = task["brief"]["product_id"]
    row = db.execute("SELECT name FROM crm_products WHERE id=? AND active=1", (product_id,)).fetchone()
    if not row:
        raise HTTPException(409, "product_missing_or_inactive")
    brand=brand_kit(db)
    if body.gradient:
        brand=brand.model_copy(update=body.gradient.model_dump())
    elif body.palette != "burgundy":
        shades={"navy":("#17296B","#310B49","#650D39"),"ivory":("#EEE5D4","#D8C3E5","#B9BCE1")}
        a,b,c=shades[body.palette]
        brand=brand.model_copy(update={"background":a,"middle":b,"end":c,**({"foreground":"#310B49"} if body.palette=="ivory" else {})})
    background=None
    background_video=None
    if body.background_asset_id:
        source=load_file(db,body.background_asset_id,cid,tid)
        asset=db.execute("SELECT kind,revision,palette FROM marketing_studio_card_v1 WHERE asset_id=?",(body.background_asset_id,)).fetchone()
        if asset["revision"]!=body.revision or asset["palette"] not in ("uploaded","background") or body.layers is None:
            raise HTTPException(422,"invalid_background_asset")
        if asset["kind"]=="image":
            from PIL import Image
            with Image.open(source) as picture:
                background=picture.convert("RGB")
        elif asset["kind"]=="video" and body.kind=="video":
            background_video=source
        else:
            raise HTTPException(422,"invalid_background_asset")
    internal_values = (campaign.get("draft", {}).get("title"), task["brief"].get("topic"))
    if body.layers is not None:
        public_layers = []
        for layer in body.layers:
            cleaned = clean_public_copy(layer.text, internal_values=internal_values)
            if not cleaned:
                continue
            if cleaned != layer.text and layer.word_times is not None:
                raise HTTPException(422, "public_text_changed_resync_required")
            public_layers.append(layer.model_copy(update={"text": cleaned}))
        body = body.model_copy(update={"layers": public_layers})
    if body.layers:
        for layer in body.layers:
            if layer.word_times is not None:
                if body.kind!="video" or len(layer.word_times)!=len(layer.text.split()) or any(v is not None and not 0<=v[0]<v[1]<=body.duration for v in layer.word_times):
                    raise HTTPException(422,"invalid_animation_word_times")
    director_scenes=[]
    if body.director_export or body.director_style!="none" or body.director_master_audio:
        from marketing_director_project_v1 import schema as project_schema
        from marketing_director_storyboard_v1 import scenes_for_map
        if body.kind!="video" or background_video is None:
            raise HTTPException(422,"director_render_requires_cut")
        project_schema(db)
        row_cut=db.execute("""SELECT manifest FROM marketing_director_cut_v1
            WHERE campaign_id=? AND content_id=? AND revision=? AND asset_id=?""",
            (cid,tid,body.revision,body.background_asset_id)).fetchone()
        if not row_cut:
            raise HTTPException(422,"director_render_requires_cut")
        manifest=json.loads(row_cut[0])
        if abs(float(manifest["duration"])-body.duration)>.12:
            raise HTTPException(422,"director_render_duration_mismatch")
        director_scenes=scenes_for_map(manifest["time_map"],body.director_style)
        if body.director_master_audio and not body.audio:
            raise HTTPException(422,"director_master_requires_audio")
    if body.captions:
        if body.kind != "video" or background_video is None or body.layers is None or not body.audio:
            raise HTTPException(422, "captions_require_source_video_and_audio")
        try:
            validate_captions(body.captions, body.duration)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    animations={k:getattr(body,k+"_animation") for k in ("headline","subtitle","cta")}
    headline = clean_public_copy(body.headline or task["brief"]["hook"], internal_values=internal_values)
    subtitle = clean_public_copy(body.subtitle, internal_values=internal_values)
    cta = clean_public_copy(task["brief"]["cta"], internal_values=internal_values)
    if body.layers is None and not headline:
        raise HTTPException(422, "card_text_missing")
    try:
        fmt = str(task["brief"].get("format", "")).strip().casefold()
        data = card_jpeg(
            row["name"], headline, subtitle, cta, body.palette,
            vertical=fmt in {"story", "stories", "сторіс"} or (body.layers is not None and body.kind=="video"), brand=brand, layers=body.layers,
            aspect_ratio=body.aspect_ratio if body.kind=='image' else None, background=background
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    if body.kind == "image" and body.aspect_ratio and body.layers is None:
        raise HTTPException(422, "aspect_ratio_requires_layers")
    if len(data) > 8_000_000:
        raise HTTPException(422, "card_image_too_large")
    kind = body.kind
    mastering=None
    qa=None
    if kind == "video":
        if fmt not in {"reel", "reels", "рілс", "story", "stories", "сторіс"}:
            raise HTTPException(422, "video_format_mismatch")
        from tempfile import TemporaryDirectory
        from marketing_video_renderer_v1 import render_reel, render_animated
        try:
            with TemporaryDirectory() as directory:
                source = Path(directory) / "source.jpg"
                output = Path(directory) / "video.mp4"
                source.write_bytes(data)
                if body.layers is None and body.animation=="none" and not body.audio and all(v in (None,"none") for v in animations.values()):
                    render_reel(source, output, body.duration)
                else:
                    import base64
                    tracks=[]
                    for i,track in enumerate(body.audio):
                        raw=base64.b64decode(track.data,validate=True)
                        if len(raw)>MAX_EXPORT_AUDIO_BYTES or not raw:
                            raise ValueError("invalid_audio_size")
                        audio_path=Path(directory)/("audio"+str(i))
                        audio_path.write_bytes(raw)
                        tracks.append(dict(track.model_dump(exclude={"data"}),path=audio_path))
                    def frame(elapsed, background_frame=None):
                        image = background
                        if background_frame is not None:
                            from PIL import Image
                            with Image.open(background_frame) as picture:
                                image = picture.convert("RGB")
                            if director_scenes:
                                from marketing_director_storyboard_v1 import zoom_at, zoom_background
                                image=zoom_background(image,zoom_at(director_scenes,elapsed))
                        data = card_jpeg(row["name"],headline,subtitle,cta,body.palette,vertical=True,animation=body.animation,elapsed=elapsed,brand=brand,animations=animations,layers=body.layers,background=image)
                        if not body.captions:
                            return data
                        from PIL import Image
                        with Image.open(io.BytesIO(data)) as original:
                            result = draw_caption(original, body.captions, elapsed, body.caption_style)
                            encoded = io.BytesIO()
                            result.save(encoded, format="JPEG", quality=91)
                            return encoded.getvalue()
                    if background_video is not None:
                        if director_scenes:
                            render_animated(output,body.duration,frame,tracks,background_video=background_video,fps=30)
                        else:
                            render_animated(output,body.duration,frame,tracks,background_video=background_video)
                    else:
                        render_animated(output,body.duration,frame,tracks)
                if body.director_master_audio:
                    from marketing_director_storyboard_v1 import master_audio
                    mastered=Path(directory)/"mastered.mp4"
                    mastering=master_audio(output,mastered,body.duration)
                    output=mastered
                if director_scenes:
                    from marketing_director_storyboard_v1 import verify_export
                    qa=verify_export(output,body.duration)
                data = output.read_bytes()
        except Exception as exc:
            message=str(exc)
            if isinstance(exc,ValueError) and message.startswith("director_") and len(message)<120:
                raise HTTPException(422,message) from exc
            raise HTTPException(422, "video_render_failed") from exc

    # Longer editorial exports stay private; the existing publication boundary is unchanged.
    asset=persist_media(db,cid,tid,body.revision,body.palette,kind,data,campaign,task,
                         private_only=kind == "video" and not 3 <= body.duration <= 60)
    if mastering is not None:
        asset["mastering"]=mastering
    if qa is not None:
        asset["qa"]=qa
    return asset


def persist_media(db,cid,tid,revision,palette,kind,data,campaign,task,*,private_only=False):
    extension = ".mp4" if kind == "video" else ".jpg"
    asset_id = uuid4().hex
    digest = hashlib.sha256(data).hexdigest()
    ASSET_ROOT.mkdir(parents=True, exist_ok=True)
    path = asset_path(asset_id, kind)
    tmp = ASSET_ROOT / (asset_id + ".tmp")
    try:
        with tmp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
        base = public_base()
        url = base + "/marketing-media/v1/" + asset_id + extension if base and revision>0 and palette!="background" and not private_only else None
        with db:
            db.execute("BEGIN IMMEDIATE")
            fresh, actual = read(db, cid), get(db, cid, tid)
            if (fresh["product_stale"] or not editable_local_media(fresh,actual) or
                actual["revision"] != revision or
                actual["status"] != task["status"] or
                fresh["status"] != campaign["status"] or
                fresh["product_digest"] != campaign["product_digest"]):
                raise HTTPException(409, "card_draft_changed_during_render")
            db.execute("""INSERT INTO marketing_studio_card_v1
                (asset_id,campaign_id,content_id,revision,sha256,palette,created_at,kind)
                VALUES(?,?,?,?,?,?,?,?)""",
                (asset_id,cid,tid,revision,digest,palette,now(),kind))
            if revision>0 and palette!="background" and not private_only:
                db.execute("""INSERT INTO marketing_media_reference_v1 VALUES(?,?,?,?,?,?)""",
                           (tid, revision, "local-card:" + asset_id,
                            asset_id, kind, now()))
            if url:
                db.execute("INSERT INTO marketing_verified_asset_v1 VALUES(?,?,?,?,?,?,?,?)",
                           (tid, revision, asset_id, "local-card:" + asset_id,
                            kind, url, digest, now()))
                db.execute("""INSERT OR IGNORE INTO marketing_selected_asset_v1
                    (content_id,revision,asset_id,selected_at) VALUES(?,?,?,?)""",
                    (tid,revision,asset_id,now()))
        return {
            "asset_id": asset_id, "revision": revision, "kind": kind,
            "status": "BACKGROUND_ONLY" if palette=="background" else ("VERIFIED_PUBLIC" if url else "PREVIEW_ONLY"),
            "public_url": url,
            "preview_url": "/api/crm/marketing/v1/campaigns/" + cid +
                           "/content/" + tid + "/studio-assets/" + asset_id,
            "outbound": False,
        }
    except Exception:
        tmp.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
        raise


def list_cards(db, cid, tid):
    schema(db)
    read(db, cid)
    get(db, cid, tid)
    result = []
    rows = db.execute("""SELECT s.*,v.url FROM marketing_studio_card_v1 s
        LEFT JOIN marketing_verified_asset_v1 v
          ON v.content_id=s.content_id AND v.revision=s.revision
          AND v.asset_id=s.asset_id
        WHERE s.campaign_id=? AND s.content_id=? ORDER BY s.created_at DESC""",
                      (cid, tid)).fetchall()
    for r in rows:
        item = dict(r)
        selected=db.execute("SELECT asset_id FROM marketing_selected_asset_v1 WHERE content_id=? AND revision=?",
                            (tid,item["revision"])).fetchone()
        item["selected"]=bool(selected and selected[0]==item["asset_id"])
        item["status"] = "BACKGROUND_ONLY" if item["palette"]=="background" else ("VERIFIED_PUBLIC" if item["url"] else "PREVIEW_ONLY")
        item["preview_url"] = "/api/crm/marketing/v1/campaigns/" + cid + \
            "/content/" + tid + "/studio-assets/" + item["asset_id"]
        result.append(item)
    return result


def select_card(db, cid, tid, asset_id):
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        c, t = read(db,cid), get(db,cid,tid)
        if c["product_stale"] or t["revision"]<=0 or not editable_media(c,t):
            raise HTTPException(409,"card_selection_requires_current_review")
        r=db.execute("""SELECT s.asset_id,s.kind,v.url FROM marketing_studio_card_v1 s
            JOIN marketing_verified_asset_v1 v ON v.asset_id=s.asset_id
                AND v.content_id=s.content_id AND v.revision=s.revision
            WHERE s.asset_id=? AND s.campaign_id=? AND s.content_id=? AND s.revision=?""",
            (asset_id,cid,tid,t["revision"])).fetchone()
        base=public_base()
        if not r or not base or r["url"]!=base+"/marketing-media/v1/"+asset_id+(
            ".mp4" if r["kind"]=="video" else ".jpg"):
            raise HTTPException(409,"verified_public_asset_required")
        load_file(db,asset_id,cid,tid)
        db.execute("""INSERT INTO marketing_selected_asset_v1 VALUES(?,?,?,?)
            ON CONFLICT(content_id,revision) DO UPDATE SET
            asset_id=excluded.asset_id,selected_at=excluded.selected_at""",
            (tid,t["revision"],asset_id,now()))
        return {"asset_id":asset_id,"revision":t["revision"],"selected":True,"outbound":False}


def delete_card(db,cid,tid,asset_id):
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        read(db,cid)
        get(db,cid,tid)
        row=db.execute("SELECT kind FROM marketing_studio_card_v1 WHERE asset_id=? AND campaign_id=? AND content_id=?",(asset_id,cid,tid)).fetchone()
        if not row:
            raise HTTPException(404,"media_not_found")
        for table in ("marketing_selected_asset_v1","marketing_verified_asset_v1"):
            if db.execute("SELECT 1 FROM "+table+" WHERE asset_id=?",(asset_id,)).fetchone():
                raise HTTPException(409,"published_or_selected_media_protected")
        path=asset_path(asset_id,row["kind"])
        db.execute("DELETE FROM marketing_studio_card_v1 WHERE asset_id=? AND campaign_id=? AND content_id=?",(asset_id,cid,tid))
    path.unlink(missing_ok=True)
    return {"deleted":True,"asset_id":asset_id}


def register(router, auth, connect):
    from marketing_voice_zonos3_v1 import register as register_voice
    register_voice(router, auth, connect)
    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/studio-assets/upload", dependencies=[Depends(auth)])
    async def upload_asset(cid: str, tid: str, revision: int, request: Request, purpose: Literal["publication","background"]="publication"):
        from starlette.concurrency import run_in_threadpool
        mime = request.headers.get("content-type","").split(";")[0].lower()
        if mime not in ("image/jpeg","image/png","image/webp","video/mp4"):
            raise HTTPException(415,"unsupported_media_type")
        limit = 100_000_000 if mime == "video/mp4" else 8_000_000
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>limit:
                raise HTTPException(413,"media_too_large")
            raw.extend(chunk)
        def store():
            db=connect()
            try:
                schema(db)
                campaign,task=read(db,cid),get(db,cid,tid)
                if campaign["product_stale"] or not editable_local_media(campaign,task) or task["revision"]!=revision:
                    raise HTTPException(409,"card_requires_current_reviewed_draft")
                kind="video" if mime=="video/mp4" else "image"
                fmt=str(task["brief"].get("format","")).strip().casefold()
                if kind=="video" and fmt not in {"reel","reels","рілс","story","stories","сторіс"}:
                    raise HTTPException(422,"video_format_mismatch")
                if purpose=="background" and fmt not in {"reel","reels","рілс","story","stories","сторіс"}:
                    raise HTTPException(422,"background_format_mismatch")
                if kind=="image" and purpose!="background" and fmt in {"reel","reels","рілс"}:
                    raise HTTPException(422,"image_format_mismatch")
                try:
                    if kind=="image":
                        from PIL import Image, ImageOps
                        with Image.open(io.BytesIO(raw)) as im:
                            if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>25_000_000:
                                raise ValueError("invalid_image")
                            im=ImageOps.exif_transpose(im).convert("RGB")
                            out=io.BytesIO()
                            im.save(out,format="JPEG",quality=91)
                            data=out.getvalue()
                        if len(data)>8_000_000: raise ValueError("image_too_large")
                    else:
                        import subprocess, json
                        from tempfile import TemporaryDirectory
                        with TemporaryDirectory() as directory:
                            source=Path(directory)/"upload.mp4"
                            source.write_bytes(raw)
                            probe=subprocess.run(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(source)],capture_output=True,check=True,timeout=30)
                            meta=json.loads(probe.stdout)
                            if "mp4" not in meta["format"]["format_name"].split(","):
                                raise HTTPException(422,"invalid_mp4_container")
                            if not any(x.get("codec_type")=="video" and x.get("codec_name")=="h264" for x in meta["streams"]):
                                raise HTTPException(422,"unsupported_mp4_video_codec")
                        data=bytes(raw)
                except HTTPException:
                    raise
                except Exception as exc:
                    raise HTTPException(422,"invalid_media_or_ffprobe_unavailable") from exc
                return persist_media(db,cid,tid,revision,"background" if purpose=="background" else "uploaded",kind,data,campaign,task)
            finally:
                db.close()
        return await run_in_threadpool(store)

    @router.delete("/marketing/v1/campaigns/{cid}/content/{tid}/studio-assets/{asset_id}",dependencies=[Depends(auth)])
    def delete_asset(cid:str,tid:str,asset_id:str):
        db=connect()
        try:
            return delete_card(db,cid,tid,asset_id)
        finally:
            db.close()

    @router.get("/marketing/v1/brand-kit",dependencies=[Depends(auth)])
    def get_brand():
        db=connect()
        try:
            kit=brand_kit(db)
            return {"configured":kit is not None,"kit":(kit or BrandKit()).model_dump()}
        finally:
            db.close()

    @router.put("/marketing/v1/brand-kit",dependencies=[Depends(auth)])
    def save_brand(body:BrandKit):
        db=connect()
        try:
            with db:
                brand_kit(db)
                db.execute("INSERT INTO marketing_brand_kit_v1 VALUES(1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",(body.model_dump_json(),))
            return {"configured":True,"kit":body.model_dump()}
        finally:
            db.close()

    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/render-card",
                 dependencies=[Depends(auth)])
    def render(cid: str, tid: str, body: CardInput):
        db = connect()
        try:
            return create_card(db, cid, tid, body)
        finally:
            db.close()

    @router.get("/marketing/v1/campaigns/{cid}/content/{tid}/studio-assets",
                dependencies=[Depends(auth)])
    def assets(cid: str, tid: str):
        db = connect()
        try:
            return list_cards(db, cid, tid)
        finally:
            db.close()

    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/studio-assets/{asset_id}/select",
                 dependencies=[Depends(auth)])
    def select(cid: str, tid: str, asset_id: str):
        db = connect()
        try:
            return select_card(db,cid,tid,asset_id)
        finally:
            db.close()

    @router.get("/marketing/v1/campaigns/{cid}/content/{tid}/studio-assets/{asset_id}",
                dependencies=[Depends(auth)])
    def preview(cid: str, tid: str, asset_id: str):
        db = connect()
        try:
            path = load_file(db, asset_id, cid, tid)
        finally:
            db.close()
        return FileResponse(path,
                            media_type="video/mp4" if path.suffix==".mp4" else "image/jpeg",
                            headers={"Cache-Control": "private, max-age=60"})

def register_public(app, connect):
    @app.get("/marketing-media/v1/{asset_id}.{extension}", include_in_schema=False)
    def public_media(asset_id: str, extension: str):
        if extension not in ("jpg", "mp4"):
            raise HTTPException(404, "media_not_available")
        if not public_base():
            raise HTTPException(404, "media_not_available")
        db = connect()
        try:
            schema(db)
            row = db.execute("""SELECT 1 FROM marketing_verified_asset_v1
                  WHERE asset_id=? AND url=?""",
                  (asset_id, public_base() + "/marketing-media/v1/" + asset_id + "." + extension)).fetchone()
            if not row:
                raise HTTPException(404, "media_not_verified")
            path = load_file(db, asset_id)
        finally:
            db.close()
        if path.suffix != "." + extension:
            raise HTTPException(404, "media_not_available")
        return FileResponse(path,
                            media_type="video/mp4" if extension=="mp4" else "image/jpeg",
                            headers={"Cache-Control": "public, max-age=31536000, immutable",
                                     "X-Content-Type-Options": "nosniff"})
