"""Content AI V30: distinct authored-content layouts with animated reveals.
Compatible with V29 draw_frame signature. Never edits calculation content.
"""
import math
import re
from PIL import Image, ImageDraw

W,H=1280,720
BG=(8,15,30); WHITE=(244,248,255); MUTED=(163,185,209)
GOLD=(249,194,96); CYAN=(80,211,217); BLUE=(40,65,101)


def clamp(x): return max(0.,min(1.,float(x)))
def ease(x):
    x=clamp(x)
    return x*x*(3-2*x)

def mix(a,b,t):
    t=clamp(t)
    return tuple(round(x*(1-t)+y*t) for x,y in zip(a,b))

def rounded(d,rect,fill,r=24,outline=None,width=2):
    d.rounded_rectangle(tuple(int(v) for v in rect),radius=r,fill=fill,outline=outline,width=width)

def lines(d,text,font,max_width):
    out=[]
    for para in str(text).split('\n'):
        current=''
        for word in para.split():
            candidate=(current+' '+word).strip()
            if d.textbbox((0,0),candidate,font=font)[2]<=max_width:
                current=candidate
            else:
                if current:out.append(current)
                current=word
                if d.textbbox((0,0),current,font=font)[2]>max_width:
                    return None
        if current:out.append(current)
    return out or ['']

def txt(d,value,box,font_factory,size=36,min_size=17,color=WHITE,align='center'):
    x,y,w,h=box
    for sz in range(size,min_size-1,-2):
        font=font_factory(sz)
        ls=lines(d,str(value),font,w)
        if ls is None:continue
        step=sz+9
        if len(ls)*step>h:continue
        top=y+(h-len(ls)*step)/2
        for i,line in enumerate(ls):
            lw=d.textbbox((0,0),line,font=font)[2]
            dx=x+(w-lw)/2 if align=='center' else x
            d.text((int(dx),int(top+i*step)),line,font=font,fill=color)
        return
    raise ValueError('V30: текст не вміщується в дизайн-блок; скороти сцену або розбий її')

def items(c):
    raw=c.get('design_items')
    # V49: authored fields are canonical; design_items may be stale after editing.
    formula=str(c.get('formula','')).strip()
    result=str(c.get('result','')).strip()
    if formula or result:
        a=[s.strip() for s in re.split(r'\s*;\s*',formula) if s.strip()]
    elif isinstance(raw,list) and raw:
        a=[str(v.get('text','') if isinstance(v,dict) else v).strip() for v in raw]
    else:
        a=[]
    return [v for v in a if v][:6]

def kind(c):
    typ=str(c.get('scene_type') or c.get('design_type') or '').lower()
    if typ in ('table','matrix'):return 'delegate'
    title=str(c.get('title','')).lower()
    f=str(c.get('formula',''))
    r=str(c.get('result',''))
    if 'аркан' in title or re.search(r'\bаркан[ауі]?\b',f+' '+r,re.I):
        if not ('підсум' in title or 'схем' in title):return 'arcana'
    if 'підсум' in title or 'загальна схема' in title:return 'overview'
    if 'віков' in title or 'початок третього' in title or typ=='timeline':return 'timeline'
    if re.search(r'\d\s*[+−\-×*/=]\s*\d',f) or typ=='formula':return 'formula'
    if 'вступ' in title:return 'intro'
    if 'дата народження' in title or 'потрібна дата' in title:return 'date'
    if typ in ('process','steps'):return 'steps'
    if typ in ('compare','comparison'):return 'compare'
    if typ=='summary':return 'overview'
    return 'cards'

def header(d,c,active,total,ff,date):
    rounded(d,(57,36,69,84),GOLD,5)
    txt(d,_presentation_heading(date),(89,30,880,67),ff,22,14,MUTED,align='left')
    txt(d,f'{active+1:02d}  /  {total:02d}',(1050,36,175,46),ff,20,16,MUTED)
    txt(d,c.get('title') or 'Навчальний матеріал',(63,111,1140,104),ff,47,24,WHITE,align='left')
    d.line((63,222,1217,222),fill=(44,66,95),width=2)

def reveal(p,i,n):return ease((p*n-i)*1.15)

# CONTENT_AI_BLOCK_TIMING_V39
# Explicit block timings override the scene-progress animation; legacy scenes retain prior behavior.
def _v39_alpha(c, field, elapsed, default):
    motion=(c.get('block_motion') or {}).get(field)
    if not isinstance(motion,dict):
        return default
    start=float(c.get('start',0) or 0)
    local=max(0.,float(elapsed)-start)
    delay=max(0.,float(motion.get('delay',0) or 0))
    span=max(.1,float(motion.get('duration',.65) or .65))
    if motion.get('effect')=='none':
        return 1. if local>=delay else 0.
    return ease((local-delay)/span)

def draw_frame(path,date,cues,active,elapsed,duration,progress,font_factory,previous):
    c=cues[min(active,len(cues)-1)] if cues else {}
    mode=kind(c)
    if mode=='delegate':return previous(path,date,cues,active,elapsed,duration,progress)
    # CONTENT_AI_RENDER_SYNC_V49: apply scene palette without modifying shared constants.
    def color(value, fallback):
        if isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value):
            return tuple(int(value[i:i+2],16) for i in (1,3,5))
        return fallback
    global BG, WHITE, GOLD
    old_palette=(BG,WHITE,GOLD)
    BG=color(c.get('bg'),BG)
    WHITE=color(c.get('color_title'),WHITE)
    GOLD=color(c.get('color_result'),GOLD)
    try:
        return _v49_draw_colored(path,date,cues,active,elapsed,duration,progress,font_factory,previous)
    finally:
        BG,WHITE,GOLD=old_palette


def _v49_formula_color(value, fallback):
    if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return tuple(int(value[i:i+2], 16) for i in (1, 3, 5))
    return fallback


def _v49_draw_colored(path,date,cues,active,elapsed,duration,progress,font_factory,previous):
    c=cues[min(active,len(cues)-1)] if cues else {}
    mode=kind(c)
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
    p=clamp(progress)
    header(d,c,active,len(cues),font_factory,date)
    f=str(c.get('formula') or '').strip();r=str(c.get('result') or '').strip()
    if mode=='intro':
        d.ellipse((835,220,1355,740),outline=(35,91,116),width=5)
        d.ellipse((900,286,1285,671),outline=CYAN,width=3)
        rounded(d,(72,285,870,523),BLUE,30,outline=(68,114,149))
        txt(d,f,(115,311,720,182),font_factory,48,23,mix(MUTED,WHITE,_v39_alpha(c,"formula",elapsed,reveal(p,0,2))),align='left')
        if r:txt(d,r,(100,563,1040,78),font_factory,35,20,mix(BG,GOLD,_v39_alpha(c,"result",elapsed,reveal(p,1,2))),align='left')
    elif mode=='date':
        rounded(d,(73,276,1207,548),(20,38,64),30,outline=(61,107,146))
        txt(d,'ВИХІДНІ ДАНІ',(113,293,550,56),font_factory,21,17,CYAN,align='left')
        txt(d,f,(115,358,1035,118),font_factory,57,26,mix(MUTED,WHITE,_v39_alpha(c,"formula",elapsed,reveal(p,0,2))))
        if r:txt(d,r,(120,564,1035,72),font_factory,37,20,mix(BG,GOLD,_v39_alpha(c,"result",elapsed,reveal(p,1,2))))
    elif mode=='arcana':
        rounded(d,(82,259,427,611),(18,41,68),28,outline=GOLD,width=3)
        d.ellipse((148,314,362,528),outline=(106,152,180),width=4)
        num=re.search(r'\b(\d{1,2})\s*Аркан',f+' '+r,re.I)
        if num:txt(d,num.group(1),(161,343,189,140),font_factory,102,58,GOLD)
        else:txt(d,str(c.get('formula') or c.get('result') or ''),(161,343,189,140),font_factory,38,18,GOLD)
        txt(d,f,(474,278,704,153),font_factory,37,20,mix(MUTED,WHITE,_v39_alpha(c,"formula",elapsed,reveal(p,0,2))),align='left')
        rounded(d,(473,456,1187,589),(29,57,79),24)
        txt(d,r or f,(505,471,650,100),font_factory,51,24,mix((29,57,79),GOLD,_v39_alpha(c,"result",elapsed,reveal(p,1,2))))
    elif mode=='formula':
        rounded(d,(67,268,1213,504),(20,38,63),30,outline=(64,112,145))
        txt(d,'РОЗРАХУНОК',(104,284,600,47),font_factory,20,16,CYAN,align='left')
        # Reveal the exact formula as sequential tokens, without altering any symbols.
        toks=re.findall(r'\S+\s*',f)
        shown=''.join(toks[:max(0,math.ceil(_v39_alpha(c,"formula",elapsed,reveal(p,0,2))*len(toks)))])
        txt(d,shown,(96,348,1086,121),font_factory,56,23,_v49_formula_color(c.get('color_formula'),(248,206,101)))
        if r:
            rounded(d,(185,535,1095,645),(38,62,81),23,outline=GOLD if _v39_alpha(c,"result",elapsed,p)>.55 else BLUE)
            txt(d,r if _v39_alpha(c,"result",elapsed,p)>.55 else '',(214,550,850,76),font_factory,36,20,GOLD)
    elif mode=='timeline':
        # Real horizontal age line; one scene is one highlighted period.
        xs=[240,640,1040];y=422
        d.line((xs[0],y,xs[-1],y),fill=(61,99,130),width=10)
        labels=['0–37','38–47','48+']
        title=str(c.get('title','')).lower()
        selected=0 if 'перш' in title else 1 if 'друг' in title else 2
        for i,x in enumerate(xs):
            a=_v39_alpha(c,"formula",elapsed,reveal(p,i,3))
            fill=mix((41,70,98),GOLD if i==selected else CYAN,a)
            d.ellipse((x-23,y-23,x+23,y+23),fill=fill)
            txt(d,labels[i],(x-95,342,190,60),font_factory,32,20,WHITE)
        rounded(d,(91,495,1189,615),(20,39,66),22)
        txt(d,f,(115,501,1050,56),font_factory,32,19,WHITE)
        if r:txt(d,r,(115,557,1050,45),font_factory,26,17,GOLD)
    elif mode=='overview':
        a=items(c)
        if not a:a=[f]
        n=len(a);gap=16;w=(1140-(n-1)*gap)/n
        for i,v in enumerate(a):
            x=70+i*(w+gap);a0=_v39_alpha(c,"formula" if i==0 else "result",elapsed,reveal(p,i,n))
            rounded(d,(x,284,x+w,529),mix((19,35,57),(35,75,93),a0),22,outline=mix(BLUE,CYAN,a0))
            txt(d,f'{i+1:02d}',(x+14,300,w-28,54),font_factory,30,18,GOLD)
            txt(d,v,(x+15,369,w-30,131),font_factory,32,17,mix(MUTED,WHITE,a0))
        if r:txt(d,r,(87,562,1105,81),font_factory,30,18,GOLD)
    elif mode in ('cards','compare','steps'):
        a=items(c)
        if not a:a=[f]
        if r and r not in a:a.append(r)
        n=min(len(a),6);a=a[:n]
        if n<=2:
            for i,v in enumerate(a):
                x=76+i*578;v0=_v39_alpha(c,"formula" if i==0 else "result",elapsed,reveal(p,i,n))
                rounded(d,(x,291,x+548,561),mix((20,37,59),(35,73,93),v0),26,outline=mix(BLUE,CYAN if i==0 else GOLD,v0))
                txt(d,v,(x+29,329,490,192),font_factory,40,19,mix(MUTED,WHITE,v0))
        else:
            cols=3 if n>=3 else 2;rows=math.ceil(n/cols);gap=18
            w=(1140-gap*(cols-1))/cols;h=(312-gap*(rows-1))/rows
            for i,v in enumerate(a):
                x=70+(i%cols)*(w+gap);y=280+(i//cols)*(h+gap);v0=_v39_alpha(c,"formula" if i==0 else "result",elapsed,reveal(p,i,n))
                rounded(d,(x,y,x+w,y+h),mix((19,36,57),(34,72,92),v0),22,outline=mix(BLUE,CYAN,v0))
                txt(d,v,(x+18,y+17,w-36,h-34),font_factory,34,17,mix(MUTED,WHITE,v0))
    d.rectangle((0,710,int(1280*clamp(elapsed/max(.001,duration))),720),fill=GOLD)
    im.save(path)
    return True

# CONTENT_AI_CUSTOM_PRESENTATION_HEADING_V33
def _presentation_heading(date):
    import json
    from pathlib import Path
    settings=Path(__file__).resolve().parents[2]/'calculation_animation_settings.json'
    try:
        cfg=json.loads(settings.read_text(encoding='utf-8'))
        heading=str(cfg.get('heading') or '').strip()
        return heading[:120] if heading else str(date)[:120]
    except (OSError,ValueError,TypeError,AttributeError):
        return str(date)[:120]

# CONTENT_AI_CONTENT_FIX_V38


# CONTENT_AI_PREVIEW_PARITY_V49
_v49_previous_draw_frame=draw_frame
from services.preview_parity_v49 import draw_frame as _v49_draw_frame
def draw_frame(path,date,cues,active,elapsed,duration,progress,font_factory,previous):
    return _v49_draw_frame(path,date,cues,active,elapsed,duration,progress,font_factory,previous)

# CONTENT_AI_RENDER_SYNC_V49 installed: authored text and palette parity improvements.
