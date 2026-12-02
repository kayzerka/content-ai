"""Local measured reference profiles, frame-anchored graphics and recorded SFX.
No image/audio semantic claims beyond measured values. No external publication.
"""
import json
import math
import re
import subprocess
import wave
from array import array
from pathlib import Path
from statistics import median
from marketing_video_renderer_v1 import binary

FPS=30
KINDS=("hit","pop","ding","whoosh")


def reference_metrics(path, asr_mode="turbo", *, progress=None, checkpoint=None, transcript_out=None,research_client=None):
    from mobile_reference_links_v1 import inspect_reference
    from marketing_ai_video_v1 import analyze_file
    from marketing_director_storyboard_v1 import measurement
    if progress:progress("measure_video")
    duration,has_audio=inspect_reference(path)
    if duration>180:
        raise ValueError("reference_limit_180_seconds")
    proc=subprocess.run([binary("ffmpeg"),"-nostdin","-hide_banner","-v","info","-i",str(path),
                         "-an","-vf","scale=320:-2,select='gt(scene,0.3)',showinfo","-f","null","-"],
                        capture_output=True,check=True,timeout=180)
    cuts=sorted(set(float(x) for x in re.findall(r"pts_time:([0-9.]+)",proc.stderr.decode(errors="replace")) if 0<float(x)<duration))
    intervals=[b-a for a,b in zip([0]+cuts,cuts+[duration])]
    result={"duration":duration,"detected_changes":len(cuts),"median_scene_seconds":round(median(intervals),3),
            "words_per_minute":None,"speech_fraction":None,"lufs":None,"peak_dbtp":None,"has_audio":has_audio}
    try:
        if not has_audio:raise ValueError("reference_has_no_audio")
        if progress:progress("whisper")
        raw=analyze_file(path,asr_mode)
        words=raw["words"]
        if transcript_out is not None:transcript_out.extend(words)
        result["words_per_minute"]=round(sum(len(w["text"].split()) for w in words)*60/duration,1)
        result["speech_fraction"]=round(min(1,sum(w["end"]-w["start"] for w in words)/duration),3)
    except Exception as exc:
        result["speech_warning"]=str(exc)[:200]
    try:
        if not has_audio:raise ValueError("reference_has_no_audio")
        if progress:progress("measure_audio")
        levels=measurement(path,duration)
        result.update(lufs=levels["input_i"],peak_dbtp=levels["input_tp"])
    except Exception as exc:
        result["audio_warning"]=str(exc)[:200]
    from mobile_video_vision_v1 import analyze_reference
    try:
        if research_client is not None:
            result["vision"]=analyze_reference(path,duration,checkpoint=checkpoint,progress=progress,research_client=research_client)
        else:
            result["vision"]=analyze_reference(path,duration,checkpoint=checkpoint,progress=progress) if progress or checkpoint else analyze_reference(path,duration)
    except Exception as exc:
        if research_client is not None and research_client.blocked:raise
        result["vision"]={"status":"error","events":[],"sampled_windows":0,"error":str(exc)[:200]}
    return result


def summarize_references(rows):
    if not rows:
        raise ValueError("no_reference_measurements")
    def med(key):
        values=[r[key] for r in rows if r.get(key) is not None]
        return round(median(values),3) if values else None
    from mobile_video_vision_v1 import reference_techniques
    return {"count":len(rows),"vision":reference_techniques(rows),"scene_seconds":med("median_scene_seconds"),
            "words_per_minute":med("words_per_minute"),"speech_fraction":med("speech_fraction"),
            "lufs":med("lufs"),"peak_dbtp":med("peak_dbtp")}


def storyboard(words,cues,mapping,duration,interval=2.5,techniques=()):
    """Only real ASR units trigger graphics. Corrected cue must contain the unit."""
    events=[]
    end_frame=math.floor(duration*FPS+1e-6)
    def add(kind,text,start,end,sound):
        a=max(0,math.ceil(start*FPS-1e-6));b=min(end_frame,max(a+1,math.ceil(end*FPS)))
        if b>a:
            events.append(dict(kind=kind,text=text[:80],start_frame=a,end_frame=b,sound=sound))
    if not cues:
        return events
    valid=[w for w in words if w["text"].strip() and any(
        c.start<=w["start"]+1e-6 and w["end"]<=c.end+1e-6 and
        w["text"].casefold().strip(".,!?…") in c.text.casefold() for c in cues)]
    first=cues[0]
    if first.start<3:
        add("hook",first.text.upper(),first.start,min(3,first.start+2.5),"hit")
    next_time=max(3,first.start+2.5)
    for w in valid:
        if w["start"]<next_time:
            continue
        token=w["text"].strip(".,!?…:;«»")
        number=any(ch.isdigit() for ch in token)
        if not number and len(token)<5:
            continue
        add("card" if number else "accent",token.upper(),w["start"],min(duration,w["start"]+1.15),"ding" if number else "pop")
        next_time=w["start"]+max(2,interval)
    # Scene transitions may be audible when separated from another accent.
    for r in mapping[1:]:
        a=r["output_start_frame"]
        if a<end_frame and all(abs(e["start_frame"]-a)>=2*FPS for e in events):
            events.append(dict(kind="cut",text="",start_frame=a,end_frame=min(end_frame,a+1),sound="whoosh"))
    # Use recognized, renderable techniques in the new storyboard, not the reference's content.
    from mobile_video_vision_v1 import SUPPORTED
    choices=[k for k in techniques if k in SUPPORTED]
    for i,e in enumerate(events):
        if e["kind"]=="cut":
            if "zoom_blur" in choices:
                e["technique"]="zoom_blur";e["end_frame"]=min(end_frame,e["start_frame"]+8)
        elif choices:
            options=[k for k in choices if k!="zoom_blur"]
            if options:e["technique"]=options[i%len(options)]
    return sorted(events,key=lambda e:e["start_frame"])


def remotion_storyboard(words,cues,mapping,duration,interval=2.5,techniques=(),*,tracking=None,semantic=None):
    """Frame-anchored plan for Remotion. Every displayed claim is from the
    corrected transcript. Transitions and graphical events have separate layers.
    """
    import re
    from mobile_video_vision_v1 import SUPPORTED
    allowed=set(techniques or ("kinetic_text","ui_card","zoom_blur","progress_check"))&set(SUPPORTED)
    if not tracking or tracking.mode=="none":
        allowed-= {"hand_attached_graphic","text_behind_person"}
    if not tracking or tracking.mode!="object":
        allowed.discard("text_behind_person")
    frames=max(1,round(duration*FPS))
    events=[]
    def add(kind,text,start,end,technique,sound):
        a=max(0,math.ceil(start*FPS-1e-6));b=min(frames,max(a+1,math.ceil(end*FPS-1e-6)))
        if a<b:events.append(dict(kind=kind,text=text[:80],start_frame=a,end_frame=b,technique=technique,sound=sound))
    if cues:
        first=cues[0]
        if first.start<3:
            hook=" ".join(c.text for c in cues if c.start<min(3,first.start+2.5))
            hook=" ".join(hook.split()[:7])
            add("hook",hook.upper(),first.start,min(3,first.start+2.5),"kinetic_text","hit")
        cta=None
        cta_re=re.compile(r"\b(?:напиш\w*|пиш\w*|коментар\w*|коммент\w*|підпис\w*|подпис\w*|збереж\w*|записуй\w*|переходь\w*|comment|follow|subscribe)\b",re.I)
        for i,cue in enumerate(cues):
            if duration-6<=cue.start<duration and cta_re.search(cue.text):
                phrase=" ".join(c.text for c in cues[i:] if c.start<duration)
                cta=(cue.start," ".join(phrase.split()[:10]))
                break
        stop=cta[0] if cta else duration
        valid=[]
        for i,w in enumerate(words):
            token=w["text"].strip(".,!?…:;«»")
            if token and any(c.start<=w["start"]+1e-6 and w["end"]<=c.end+1e-6 and
                        token.casefold() in c.text.casefold() for c in cues):
                valid.append((i,w,token))
        # AI decisions are optional and validated against actual word IDs. A
        # deterministic fallback has explicit content-based choices, not cycling.
        preferred={e["word_index"]:e["technique"] for e in (semantic or {}).get("selections",[]) if e.get("technique") in allowed}
        cursor=max(3,first.start+2.5)
        step=max(2,min(4,interval))
        while cursor<stop:
            window=[(i,w,t) for i,w,t in valid if cursor<=w["start"]<min(stop,cursor+step)
                    and (len(t)>=5 or any(ch.isdigit() for ch in t))]
            if not window:
                cursor+=step;continue
            i,w,token=max(window,key=lambda r:(r[0] in preferred,any(ch.isdigit() for ch in r[2]),len(r[2])))
            number=any(ch.isdigit() for ch in token)
            # Do not silently schedule an occlusion without a suitable target.
            kind=preferred.get(i)
            if not kind or kind in ("whip_pan","zoom_blur","cta_pill"):
                options=(("ui_card","progress_check","kinetic_text") if number else
                    ("progress_check","ui_card","kinetic_text") if re.search(r"результат|успіх|готов|перевір|правиль",token,re.I) else
                    ("split_screen","background_blur","collage","kinetic_text") if re.search(r"приклад|показ|варіант|порівня|спосіб",token,re.I) else
                    ("kinetic_text","ui_card","background_blur"))
                kind=next((k for k in options if k in allowed),None)
            if kind:
                add("card" if number else "accent",token.upper(),w["start"],min(stop,w["start"]+1.25),kind,"ding" if number else "pop")
            cursor=w["start"]+step
        if cta:
            add("cta",cta[1].upper(),cta[0],duration,"cta_pill","hit")
    transitions=[k for k in ("zoom_blur","whip_pan") if k in allowed]
    last_transition=-999
    for i,r in enumerate(mapping[1:]):
        a=r["output_start_frame"]
        if a>=frames or a-last_transition<30:continue
        # Visual transition is allowed near a graphic; audio accents remain spaced.
        sound="whoosh" if all(not e["sound"] or abs(e["start_frame"]-a)>=2*FPS for e in events) else None
        if transitions:
            events.append(dict(kind="cut",text="",start_frame=a,end_frame=min(frames,a+8),technique=transitions[i%len(transitions)],sound=sound))
        elif sound:
            events.append(dict(kind="cut",text="",start_frame=a,end_frame=min(frames,a+1),technique="hard_cut",sound=sound))
        last_transition=a
    return sorted(events,key=lambda e:(e["start_frame"],e["kind"]=="cut"))


# These are actual rendering constraints, not just prompt adjectives.
def editorial_profile(style_id):
    common=dict(min_interval=2.0,max_effect_seconds=2.4,sound_gap=2.0,
                transition_frames=8,transitions=["hard_cut","zoom_blur"],
                zoom_amount=.045,enter_frames=7,exit_frames=6,motion="reels")
    overrides={
        "gladkova-reels-v1":dict(zoom_amount=.055,transitions=["hard_cut","zoom_blur","whip_pan"]),
        "reels-dynamic":dict(zoom_amount=.065,transitions=["hard_cut","zoom_blur","whip_pan"]),
        "fast-social":dict(min_interval=1.5,max_effect_seconds=1.8,sound_gap=1.6,transition_frames=5,zoom_amount=.085,enter_frames=4,exit_frames=4,motion="fast",transitions=["hard_cut","zoom_blur","whip_pan"]),
        "cinematic-story":dict(min_interval=4.0,max_effect_seconds=3.0,sound_gap=5.0,transition_frames=16,zoom_amount=.025,enter_frames=14,exit_frames=12,motion="cinema"),
        "expert-natural":dict(min_interval=5.0,max_effect_seconds=2.5,sound_gap=6.0,zoom_amount=.015,enter_frames=12,exit_frames=10,motion="natural",transitions=["hard_cut"]),
        "expert-visual":dict(min_interval=3.0,max_effect_seconds=3.0,sound_gap=3.0,zoom_amount=.02,enter_frames=9,exit_frames=9,motion="expert",transitions=["hard_cut"]),
        "premium-minimal":dict(min_interval=4.5,max_effect_seconds=2.5,sound_gap=5.0,zoom_amount=.012,enter_frames=14,exit_frames=12,motion="minimal",transitions=["hard_cut"]),
        "calm-emotional":dict(min_interval=5.0,max_effect_seconds=3.0,sound_gap=6.0,zoom_amount=.01,enter_frames=16,exit_frames=14,motion="calm",transitions=["hard_cut"]),
    }
    # Mandatory renderer-owned design, independent of optional LLM scenes.
    # Each preset has a different kinetic typography and edge treatment.
    designs={
        "gladkova-reels-v1":dict(kind="split_rail",rise=14,scale=.12,stroke=5),
        "reels-dynamic":dict(kind="sweep",rise=16,scale=.10,stroke=5),
        "fast-social":dict(kind="snap",rise=22,scale=.17,stroke=6),
        "cinematic-story":dict(kind="cinema",rise=8,scale=.025,stroke=3),
        "expert-natural":dict(kind="baseline",rise=5,scale=.015,stroke=2),
        "expert-visual":dict(kind="brackets",rise=10,scale=.04,stroke=4),
        "premium-minimal":dict(kind="centerline",rise=5,scale=.02,stroke=2),
        "calm-emotional":dict(kind="soft",rise=7,scale=.025,stroke=3),
    }
    return {**common,**overrides.get(style_id,{}),
            "design":designs.get(style_id,designs["gladkova-reels-v1"])}


def rhythm_scenes(mapping,style,rhythm,style_id=""):
    from marketing_director_storyboard_v1 import scenes_for_map
    if not style_id:
        if rhythm<=0 or style=="none":return scenes_for_map(mapping,style)
        step=max(30,round(rhythm*FPS))
        intervals=[]
        for r in mapping:
            start,end=r["output_start_frame"],r["output_end_frame"]
            for a in range(start,end,step):
                intervals.append({"output_start_frame":a,"output_end_frame":min(end,a+step)})
        return scenes_for_map(intervals,style)
    p=editorial_profile(style_id);result=[]
    calm=p["motion"] in ("cinema","calm","minimal","natural","expert")
    for r in mapping:
        start,end=r["output_start_frame"],r["output_end_frame"]
        if end<=start:continue
        step=end-start if calm or not rhythm else max(30,round(max(rhythm,p["min_interval"])*FPS))
        for a in range(start,end,step):
            b=min(end,a+step)
            amount=0 if style=="none" else p["zoom_amount"]*(.65 if style=="subtle" else 1)
            if calm:
                scale_from,scale_to,ramp=1.,1.+amount,b-a
            else:
                scale_from,scale_to,ramp=1.+amount,1.,min(b-a,p["enter_frames"]+6)
            result.append({"id":f"scene-{len(result)}","kind":"zoom" if amount else "hold",
                "start_frame":a,"end_frame":b,"scale_from":scale_from,"scale_to":scale_to,
                "ramp_frames":max(1,ramp),"transition":"hard_cut"})
    return result


def draw_word_caption(image,cues,words,elapsed,style):
    from marketing_ai_video_v1 import draw_caption
    cue=next((c for c in cues if c.start<=elapsed<c.end),None)
    if cue is None or not style.enabled:return image
    units=[w for w in words if cue.start<=w["start"]+1e-6 and w["end"]<=cue.end+1e-6]
    if " ".join(w["text"] for w in units)!=cue.text:
        # A manual edit without observed matching timestamps stays a normal cue.
        return draw_caption(image,cues,elapsed,style)
    from PIL import Image,ImageDraw,ImageColor
    from marketing_studio_cards_v1 import font
    w,h=image.size;scale=w/540
    text=cue.text.upper() if style.uppercase else cue.text
    layer=Image.new("RGBA",image.size);d=ImageDraw.Draw(layer)
    size=style.size;face=font(round(size*scale),style.font_family=="serif")
    while size>11 and d.textlength(text,font=face)>w*.84:
        size-=1;face=font(round(size*scale),style.font_family=="serif")
    if d.textlength(text,font=face)>w*.84:
        face=font(max(1,round(size*scale*w*.84/d.textlength(text,font=face))),style.font_family=="serif")
    tw=d.textlength(text,font=face);x=w/2-tw/2;y=h*style.position
    half=(size*.5+7)*scale
    if style.opacity:
        d.rounded_rectangle((x-12*scale,y-half,x+tw+12*scale,y+half),radius=round(8*scale),
                            fill=(*ImageColor.getrgb(style.background),round(style.opacity*255)))
    for unit in units:
        word=unit["text"].upper() if style.uppercase else unit["text"]
        alpha=255 if elapsed>=unit["start"] else 115
        d.text((x,y),word,font=face,anchor="lm",fill=(*ImageColor.getrgb(style.color),alpha),
               stroke_width=round(style.outline*scale),stroke_fill=style.background)
        x+=d.textlength(word+" ",font=face)
    return Image.alpha_composite(image.convert("RGBA"),layer).convert("RGB")


def draw_event(image,event,elapsed,look):
    if not event:
        return image
    technique=event.get("technique","")
    if event["kind"]=="cut":
        if technique=="zoom_blur":
            from PIL import ImageFilter
            t=max(0,min(1,(elapsed*FPS-event["start_frame"])/8))
            return image.filter(ImageFilter.GaussianBlur(radius=9*(1-t)))
        return image
    from PIL import Image,ImageDraw,ImageColor
    from marketing_studio_cards_v1 import font
    w,h=image.size
    scale=w/540
    t=max(0,min(1,(elapsed*FPS-event["start_frame"])/8))
    if technique in ("split_screen","background_blur"):
        from PIL import ImageFilter,ImageOps
        source=image
        if technique=="split_screen":
            # Actual two-part composition: source video above, graphic text panel below.
            image=Image.new("RGB",(w,h),look.accent_background)
            upper=ImageOps.fit(source,(w,round(h*.56)))
            image.paste(upper,(0,0))
        else:
            image=source.filter(ImageFilter.GaussianBlur(radius=20))
            inset=ImageOps.contain(source,(round(w*.8),round(h*.66)))
            image.paste(inset,((w-inset.width)//2,round(h*.04)))

    size=round((look.accent_size if event["kind"]!="hook" else look.accent_size*1.12)*scale*(.86+.14*t))
    face=font(size,look.accent_font_family=="serif")
    layer=Image.new("RGBA",image.size)
    d=ImageDraw.Draw(layer)
    while size>14 and d.textlength(event["text"],font=face)>w*.78:
        size-=1;face=font(size,look.accent_font_family=="serif")
    if d.textlength(event["text"],font=face)>w*.78:
        face=font(max(1,round(size*w*.78/d.textlength(event["text"],font=face))),look.accent_font_family=="serif")
    tw=d.textlength(event["text"],font=face)
    x,y=w/2,h*(.64 if technique=="split_screen" else .70 if technique=="background_blur" else .33)
    if technique=="progress_check":
        draw_text="✓ "+event["text"]
        face=font(max(12,round(size*.8)),look.accent_font_family=="serif")
        while d.textlength(draw_text,font=face)>w*.78 and face.size>12:face=font(face.size-1,look.accent_font_family=="serif")
        tw=d.textlength(draw_text,font=face)
    else:draw_text=event["text"]
    if event["kind"] in ("card","hook") or technique in ("ui_card","cta_pill","progress_check"):
        d.rounded_rectangle((x-tw/2-18*scale,y-size*.8,x+tw/2+18*scale,y+size*.8),
                            radius=round(14*scale),fill=(*ImageColor.getrgb(look.accent_background),round(255*look.accent_opacity)))
    d.text((x,y),draw_text,font=face,anchor="mm",fill=look.accent_color,
           stroke_width=max(1,round(scale)),stroke_fill=look.accent_outline_color)
    return Image.alpha_composite(image.convert("RGBA"),layer).convert("RGB")


def normalize_sound(source,target):
    # Decode the supplied recording; no synthetic fallback.
    subprocess.run([binary("ffmpeg"),"-nostdin","-v","error","-y","-i",str(source),"-vn",
                    "-t","4","-ac","1","-ar","48000","-c:a","pcm_s16le",str(target)],
                   check=True,capture_output=True,timeout=45)
    with wave.open(str(target),"rb") as f:
        rate=f.getframerate()
        data=array("h",f.readframes(f.getnframes()))
    if len(data)<rate*.03 or not any(data):
        raise ValueError("sound_empty")
    import sys
    if sys.byteorder!="little":data.byteswap()
    peak=max(abs(x) for x in data)
    peak_index=max(range(len(data)),key=lambda i:abs(data[i]))
    return {"duration":len(data)/rate,"peak_time":peak_index/rate,"peak":peak/32768}


def sound_tracks(events,sounds,root,duration):
    tracks=[];credits=[];missing=set()
    by_kind={k:[s for s in sounds if s["kind"]==k and (root/(s["id"]+".wav")).is_file()] for k in KINDS}
    for e in events:
        k=e["sound"]
        if not k:continue
        choices=by_kind.get(k,[])
        if not choices:
            missing.add(k);continue
        # Prefer concise recordings for each event, deterministic tie-break.
        target=.45 if k in ("pop","ding") else .8
        s=min(choices,key=lambda item:(abs(item["duration"]-target),item["id"]))
        anchor=e["start_frame"]/FPS
        offset=anchor-s["peak_time"]
        start=max(0,-offset);offset=max(0,offset)
        length=min(s["duration"]-start,duration-offset)
        if length<=.03:continue
        tracks.append({"path":root/(s["id"]+".wav"),"start":start,"offset":offset,"length":length,
                       "fade_in":min(.006,length/2),"fade_out":min(.012,length/2),
                       "volume":min(1,.15/max(.05,s["peak"]))})
        if s not in credits:credits.append(s)
    return tracks,credits,sorted(missing)
