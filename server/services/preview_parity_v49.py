"""V49: shared preview-aligned scene geometry for Pillow MP4 output."""
from PIL import Image, ImageDraw
import re
from services import animation_design_studio_v29 as base

def _rgb(value, default):
    if isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value):
        return tuple(bytes.fromhex(value[1:]))
    return default

def _motion(c,role,t):
    m=(c.get('block_motion') or {}).get(role)
    if not isinstance(m,dict):return 1.
    delay=max(0.,float(m.get('delay',0) or 0));dur=max(.1,float(m.get('duration',.65) or .65))
    if m.get('effect')=='none':return float(t)>=delay and 1. or 0.
    return base.ease((float(t)-delay)/dur)

def _box(d,c,role,rect,default,opacity):
    style=(c.get('blocks') or {}).get(role) or {}
    if style.get('enabled',True) is False:return
    fill=_rgb(style.get('fill'),default)
    fill=base.mix(base.BG,fill,opacity)
    radius=max(0,min(36,int(style.get('radius',16) or 0)))
    outline=_rgb(style.get('stroke'),(65,112,145)) if style.get('border',True) else None
    base.rounded(d,rect,fill,radius,outline=outline)

def draw_frame(path,date,cues,active,elapsed,duration,progress,font_factory,previous):
    c=cues[min(active,len(cues)-1)] if cues else {}
    mode=base.kind(c)
    if mode not in ('intro','date','cards','overview','compare','steps'):
        return base._v49_previous_draw_frame(path,date,cues,active,elapsed,duration,progress,font_factory,previous)
    im=Image.new('RGB',(1280,720),_rgb(c.get('bg'),base.BG));d=ImageDraw.Draw(im)
    t=max(0.,float(elapsed)-float(c.get('start',0) or 0))
    ink=_rgb(c.get('color_title'),base.WHITE)
    formula_ink=_rgb(c.get('color_formula'),base.WHITE)
    result_ink=_rgb(c.get('color_result'),base.GOLD)
    # Browser stage: 5% horizontal padding, 3% vertical padding, compact heading.
    base.rounded(d,(64,42,72,95),base.GOLD,4)
    base.txt(d,base._presentation_heading(date),(88,40,860,48),font_factory,22,14,base.MUTED,align='left')
    base.txt(d,f'{active+1:02d} / {len(cues):02d}',(1110,42,112,44),font_factory,20,16,base.MUTED)
    title_alpha=_motion(c,'title',t)
    base.txt(d,str(c.get('title') or ''),(64,101,1152,94),font_factory,44,20,base.mix(base.BG,ink,title_alpha),align='left')
    d.line((64,203,1216,203),fill=(44,66,95),width=2)
    f=str(c.get('formula') or '').strip();r=str(c.get('result') or '').strip()
    fa=_motion(c,'formula',t);ra=_motion(c,'result',t)
    if mode in ('intro','date'):
        # No hard-coded ornamental circles: the browser preview has none.
        if mode=='date':
            rect=(106,296,1174,530)
        else:
            rect=(106,310,1174,525)
        _box(d,c,'formula',rect,(25,51,78),fa)
        if mode=='date':base.txt(d,'ВИХІДНІ ДАНІ',(137,316,920,43),font_factory,19,15,base.CYAN,align='left')
        base.txt(d,f,(141,342 if mode=='date' else 338,996,164),font_factory,43,20,base.mix(base.BG,formula_ink,fa),align='left')
        if r:
            _box(d,c,'result',(106,551,1174,644),(29,57,79),ra)
            base.txt(d,r,(132,563,1020,65),font_factory,31,18,base.mix(base.BG,result_ink,ra))
    else:
        values=base.items(c) or ([f] if f else [])
        if r and r not in values and mode!='overview':values.append(r)
        values=values[:6]
        if values:
            n=len(values);gap=22;start_x=90;available=1100
            width=(available-gap*(n-1))/n
            if n<=3:
                for i,value in enumerate(values):
                    x=start_x+i*(width+gap)
                    role='result' if value==r and r else 'formula';a=_motion(c,role,t)
                    _box(d,c,role,(x,300,x+width,575),(23,50,76),a)
                    base.txt(d,value,(x+18,330,width-36,206),font_factory,35,17,base.mix(base.BG,result_ink if role=='result' else formula_ink,a))
            else:
                cols=3;rows=(n+2)//3;gap_y=18;h=(300-gap_y*(rows-1))/rows;w=(1100-44)/3
                for i,value in enumerate(values):
                    x=90+(i%3)*(w+22);y=282+(i//3)*(h+gap_y)
                    role='result' if value==r and r else 'formula';a=_motion(c,role,t)
                    _box(d,c,role,(x,y,x+w,y+h),(23,50,76),a)
                    base.txt(d,value,(x+14,y+12,w-28,h-24),font_factory,29,15,base.mix(base.BG,result_ink if role=='result' else formula_ink,a))
        if mode=='overview' and r:
            base.txt(d,r,(100,609,1080,55),font_factory,27,17,base.mix(base.BG,result_ink,ra))
    d.rectangle((0,710,int(1280*base.clamp(elapsed/max(.001,duration))),720),fill=base.GOLD)
    im.save(path)
    return True
