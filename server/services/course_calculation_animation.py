# CALC_ANIMATION_V1
"""Produce deterministic educational MP4 animations with audio and AI-assisted cue timing."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from tempfile import TemporaryDirectory
import subprocess, os, json, re, math

SIZE=(1280,720)
BG=(14,24,43); WHITE=(242,246,252); GOLD=(244,196,103); DIM=(170,189,212)
FONT_CANDIDATES=['/System/Library/Fonts/Supplemental/Arial Unicode.ttf','/System/Library/Fonts/Supplemental/Arial.ttf','/System/Library/Fonts/Supplemental/Helvetica.ttc','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']

def font(sz):
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            try: return ImageFont.truetype(p,sz)
            except Exception: pass
    return ImageFont.load_default()

def probe_seconds(ffprobe,audio):
    p=subprocess.run([ffprobe,'-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(audio)],capture_output=True,text=True,timeout=30)
    if p.returncode: raise ValueError('Не вдалося прочитати тривалість аудіо: '+p.stderr[-300:])
    return float(p.stdout.strip())

# CALC_ANIMATION_DETAILED_V3

def _wrap(draw, text, face, max_width):
    lines=[]
    for paragraph in str(text).splitlines() or ['']:
        words=paragraph.split()
        if not words:lines.append('');continue
        line=''
        for word in words:
            attempt=(line+' '+word).strip()
            if draw.textbbox((0,0),attempt,font=face)[2]<=max_width:
                line=attempt
            else:
                if line:lines.append(line)
                line=word
                while draw.textbbox((0,0),line,font=face)[2]>max_width and len(line)>1:
                    cut=len(line)-1
                    while cut>1 and draw.textbbox((0,0),line[:cut],font=face)[2]>max_width:cut-=1
                    lines.append(line[:cut]);line=line[cut:]
        if line:lines.append(line)
    return lines

def _fit_lines(draw,text,max_width,max_lines,initial=49,minimum=23):
    for sz in range(initial,minimum-1,-2):
        face=font(sz);lines=_wrap(draw,text,face,max_width)
        if len(lines)<=max_lines:return face,lines,sz
    face=font(minimum);lines=_wrap(draw,text,face,max_width)
    return face,lines[:max_lines],minimum

def _reveal(text,progress):
    words=str(text).split()
    if not words:return ''
    if progress>=1:return str(text)
    n=max(0,min(len(words),int(len(words)*max(0,progress))))
    return ' '.join(words[:n])

# CALC_MOTION_V5

def _wrap(draw, text, face, max_width):
    lines=[]
    for paragraph in str(text).splitlines() or ['']:
        words=paragraph.split()
        if not words:lines.append('');continue
        line=''
        for word in words:
            attempt=(line+' '+word).strip()
            if draw.textbbox((0,0),attempt,font=face)[2]<=max_width:
                line=attempt
            else:
                if line:lines.append(line)
                line=word
                while draw.textbbox((0,0),line,font=face)[2]>max_width and len(line)>1:
                    cut=len(line)-1
                    while cut>1 and draw.textbbox((0,0),line[:cut],font=face)[2]>max_width:cut-=1
                    lines.append(line[:cut]);line=line[cut:]
        if line:lines.append(line)
    return lines

def _fit_lines(draw,text,max_width,max_lines,initial=49,minimum=23):
    for sz in range(initial,minimum-1,-2):
        face=font(sz);lines=_wrap(draw,text,face,max_width)
        if len(lines)<=max_lines:return face,lines,sz
    face=font(minimum);lines=_wrap(draw,text,face,max_width)
    return face,lines[:max_lines],minimum

def _reveal(text,progress):
    text=str(text or '')
    progress=max(0,min(1,progress))
    if progress>=1:return text
    return text[:int(len(text)*progress)]

def _ease(p):
    p=max(0,min(1,p))
    return p*p*(3-2*p)

# UNIVERSAL_ANIMATION_V8
import json as _v8_json

def _v8_config():
    path=Path(__file__).resolve().parents[2]/'calculation_animation_settings.json'
    defaults={'heading':'','colors':{'background':'#09182f','eyebrow':'#c0c9d8','title':'#ffd166','formula':'#ffffff','result':'#ffd166','date':'#ffffff'}}
    try:
        raw=_v8_json.loads(path.read_text(encoding='utf-8'))
        if isinstance(raw,dict):
            defaults['heading']=str(raw.get('heading',''))
            if isinstance(raw.get('colors'),dict):defaults['colors'].update(raw['colors'])
    except (OSError,ValueError,TypeError):pass
    return defaults

def _v8_color(value,fallback):
    try:
        v=str(value)
        if len(v)!=7 or not v.startswith('#'):return fallback
        return tuple(int(v[i:i+2],16) for i in (1,3,5))
    except (TypeError,ValueError):return fallback

def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    im=Image.new('RGB',SIZE,BG);d=ImageDraw.Draw(im)
    cfg=_v8_config()
    colors=cfg['colors']
    im.paste(_v8_color(colors.get('background'),BG),(0,0,SIZE[0],SIZE[1]))
    d=ImageDraw.Draw(im)
    eyebrow=str(cfg.get('eyebrow',''))
    if eyebrow:d.text((62,35),eyebrow,font=font(22),fill=_v8_color(colors.get('eyebrow'),DIM))
    heading=str(cfg.get('heading',''))
    if heading:d.text((62,86),heading[:75],font=font(39),fill=_v8_color(colors.get('eyebrow'),WHITE))
    d.rounded_rectangle((62,151,1218,237),radius=16,fill=(28,45,70))
    f,lines,sz=_fit_lines(d,str(date),1100,1,35,24)
    d.text((85,171),lines[0] if lines else '',font=f,fill=_v8_color(colors.get('date'),WHITE))
    if cues:
        cue=cues[min(active,len(cues)-1)]
        title=str(cue.get('title','Етап розрахунку'))
        f,lines,sz=_fit_lines(d,title,1120,2,31,22)
        for i,line in enumerate(lines):d.text((76,260+i*(sz+7)),line,font=f,fill=_v8_color(colors.get('title'),GOLD))
        # Formula types on progressively, result appears only near the end.
        formula=_reveal(cue.get('formula',''),_ease((progress-.08)/.60))
        f,lines,sz=_fit_lines(d,formula,1100,4,49,24)
        block_height=len(lines)*(sz+13)
        y=max(358,465-block_height//2)
        for i,line in enumerate(lines):d.text((85,y+i*(sz+13)),line,font=f,fill=_v8_color(colors.get('formula'),WHITE))
        result=_reveal(cue.get('result',''),_ease((progress-.68)/.29))
        f,lines,sz=_fit_lines(d,result,1100,2,30,21)
        for i,line in enumerate(lines):d.text((85,608+i*(sz+7)),line,font=f,fill=_v8_color(colors.get('result'),GOLD))
        d.text((1050,38),f'{active+1} / {len(cues)}',font=font(21),fill=DIM)
    d.rectangle((0,706,int(1280*min(1,max(0,elapsed/max(.1,duration)))),720),fill=GOLD)
    im.save(path)

def render(audio,output,date,cues,ffmpeg='ffmpeg',ffprobe='ffprobe'):
    duration=probe_seconds(ffprobe,audio)
    if not (1<=duration<=3600):raise ValueError('Аудіо має тривати від 1 секунди до 60 хвилин')
    if not cues:raise ValueError('Немає кроків анімації')
    cues=sorted(cues,key=lambda x:float(x['start']))
    with TemporaryDirectory(prefix='calc_video_') as tmp:
        tmp=Path(tmp);frames=[]
        for i,c in enumerate(cues):
            start=max(0,float(c['start']))
            end=duration if i==len(cues)-1 else min(duration,float(cues[i+1]['start']))
            if start>=duration or end<=start:continue
            length=end-start
            count=max(2,min(360,int(math.ceil(length*8)))) # V49: 8 temporal samples/sec
            for k in range(count):
                fraction=(k+.5)/count
                t=start+length*fraction
                frame=tmp/f'frame_{i:03d}_{k:03d}.png'
                draw_frame(frame,date,cues,i,t,duration,fraction)
                frames.append((frame,length/count))
        if not frames:raise ValueError('Усі кроки поза межами аудіо')
        concat=tmp/'frames.txt'
        lines=[]
        for frame,seconds in frames:
            lines.append("file '"+str(frame).replace("'","'\\''")+"'")
            lines.append('duration %.6f'%seconds)
        lines.append("file '"+str(frames[-1][0]).replace("'","'\\''")+"'")
        concat.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        cmd=[ffmpeg,'-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(concat),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-vf','fps=24,format=yuv420p','-c:v','libx264','-preset','veryfast','-crf','23','-c:a','aac','-b:a','160k','-movflags','+faststart','-t',str(duration),str(output)]
        p=subprocess.run(cmd,capture_output=True,text=True,timeout=1800)
        if p.returncode:raise ValueError('FFmpeg: '+p.stderr[-1500:])
    return {'duration':round(duration,2),'path':str(output)}

DEFAULT_CUES=[
 {'title':'Дата народження','formula':'25.04.1988','result':'Три цикли життя'},
 {'title':'Перший цикл — число','formula':'25 − 22 = 3','result':'3 Аркан — Імператриця'},
 {'title':'Другий цикл — місяць','formula':'04 = 4','result':'4 Аркан — Імператор'},
 {'title':'Третій цикл — рік','formula':'1 + 9 + 8 + 8 = 26\n26 − 22 = 4','result':'4 Аркан — Імператор'},
 {'title':'Підсумок','formula':'3 — 4 — 4','result':'Схема циклічності життя'},
]

def distribute(duration,cues):
    return [{**x,'start':round(duration*i/len(cues),2)} for i,x in enumerate(cues)]

# CALC_METHODOLOGY_V2

def suggest_cues(audio, duration, date, methodology, api_key):
    """The methodology is the sole source for displayed formulas; audio only times them."""
    from openai import OpenAI
    if not methodology or len(methodology.strip()) < 30:
        raise ValueError('Встав текст методики (не менше 30 символів)')
    if len(methodology) > 30000:
        raise ValueError('Текст методики завеликий (максимум 30000 символів)')
    client=OpenAI(api_key=api_key)
    # AI_AUDIO_413_FIX_V14: temporary speech-optimized MP3; original audio unchanged.
    import tempfile as _v14_tempfile
    import subprocess as _v14_subprocess
    import shutil as _v14_shutil
    from pathlib import Path as _v14_Path
    _v14_ffmpeg = _v14_shutil.which('ffmpeg')
    if not _v14_ffmpeg:
        raise ValueError('FFmpeg не знайдено. Встанови: brew install ffmpeg')
    with _v14_tempfile.TemporaryDirectory(prefix='content_ai_whisper_') as _v14_tmp:
        _v14_mp3 = _v14_Path(_v14_tmp) / 'speech_for_ai.mp3'
        _v14_cmd = [_v14_ffmpeg, '-hide_banner', '-loglevel', 'error', '-y',
                    '-i', str(audio), '-vn', '-ac', '1', '-ar', '16000',
                    '-c:a', 'libmp3lame', '-b:a', '48k', str(_v14_mp3)]
        _v14_result = _v14_subprocess.run(_v14_cmd, capture_output=True, text=True, timeout=600)
        if _v14_result.returncode != 0:
            raise ValueError('Не вдалося підготувати аудіо для AI: ' + _v14_result.stderr[-700:])
        if not _v14_mp3.exists() or _v14_mp3.stat().st_size == 0:
            raise ValueError('FFmpeg створив порожнє аудіо')
        if _v14_mp3.stat().st_size >= 24 * 1024 * 1024:
            raise ValueError('Навіть стиснуте аудіо завелике для AI. Розділи запис на частини.')
        with open(_v14_mp3, 'rb') as f:
            transcript=client.audio.transcriptions.create(
                model='whisper-1', file=f, response_format='verbose_json',
                timestamp_granularities=['segment'])
    segments=[{'start':float(x.start),'text':x.text} for x in (transcript.segments or [])]
    content='\n'.join(f"{x['start']:.1f}: {x['text']}" for x in segments)
    if not segments:
        raise ValueError('Не вдалося отримати часові позначки аудіо')
    instruction=(
        'Ти монтуєш навчальну анімацію українською. ТЕКСТ МЕТОДИКИ — єдине '
        'джерело формул, результатів та назв. АУДІО — лише джерело часу. '
        'В JSON кожна сцена може містити scene_type (text, calculation, table, summary), table.rows (масив рядків таблиці) і highlight з row/col (індекси з нуля). ' 
        'Створюй таблиці лише з фактів методики, не вигадуй значення. ' 
        'Поверни тільки JSON {"cues":[{"start":0,"title":"...","formula":"...","result":"..."}],'
        '"warnings":[]}. Від 8 до 40 коротких кроків, у хронологічному порядку. '
        'Поля formula та result можна коротко перефразовувати й оформлювати для відео. '
        'Не змінюй числа, знаки, правила та результати розрахунків. '
        'Зістав час start із транскриптом, перший крок з 0 секунд. '
        'Якщо слова лектора суперечать методиці, додай попередження, '
        'але не змінюй формули. Не вигадуй зміст. '
        'ДИЗАЙН: scene_type — text, formula, process, timeline, cards, table або summary. '
        'Для process, timeline, cards додай design_items: 2–5 коротких фрагментів, що дослівно присутні у formula або методиці. '
        'Для формул вибирай formula, для вікових періодів timeline, для переліків cards. Не вигадуй даних. '
        'Розділяй пояснення на короткі дії: показ дати, вибір цифр, додавання, результат, віковий період, перехід до наступного циклу. Не об’єднуй увесь розрахунок в один екран. Кожне title — короткий підпис до етапу, а не нове твердження. '
        'ДИЗАЙН: для кожної сцени обери scene_type із formula, process, timeline, cards, compare, summary, text, table. Для process, timeline, cards, compare додай design_items — масив до шести коротких дослівних фрагментів методики. Чергування композицій доречне, але числа, формули та результати не змінюй.'
    )
    user='ТРИВАЛІСТЬ АУДІО: '+str(duration)+' с\nДАТА: '+date+'\nМЕТОДИКА:\n'+methodology+'\nТРАНСКРИПТ І ЧАС:\n'+content[:18000]
    r=client.chat.completions.create(model=os.getenv('OPENAI_MODEL','gpt-4o-mini'),messages=[{'role':'system','content':instruction},{'role':'user','content':user}],response_format={'type':'json_object'},temperature=0)
    data=json.loads(r.choices[0].message.content)
    cues=data.get('cues',[])
    if not isinstance(cues,list) or not 2<=len(cues)<=40:
        raise ValueError('AI повернув некоректну кількість кроків')
    previous=-1.0
    for idx,c in enumerate(cues):
        if not isinstance(c,dict): raise ValueError('Некоректний крок анімації')
        for field in ('formula','result'):
            val=str(c.get(field,'')).strip()
            c[field]=val
        c['title']=str(c.get('title',''))[:90]
        t=float(c.get('start',-1))
        if idx==0: t=0.0
        if t<previous or t>=duration: raise ValueError('AI повернув некоректний час кроків')
        c['start']=round(t,2);previous=t
    warnings=data.get('warnings',[])
    if not isinstance(warnings,list):warnings=[]
    # CONTENT_AI_SCENE_PLANNER_V22
    from services.animation_scene_planner_v22 import enrich as _v22_enrich
    # CONTENT_AI_AUTO_REPAIR_V23
    from services.animation_auto_repair_v23 import repair as _v23_repair
    # CONTENT_AI_AUDIO_DESIGN_INTEGRATION_V1
    from services.animation_audio_design_integration import align as _ca_align
    cues=_ca_align(cues,segments,duration)
    cues=_v23_repair(cues,duration)
    cues=_v22_enrich(cues,duration)
    # V48: per-block speech timing for newly generated scenes.
    from services.animation_block_alignment_v48 import align_blocks as _v48_align_blocks
    cues=_v48_align_blocks(cues,segments,duration)
    return cues,content,[str(x)[:300] for x in warnings[:8]]

# CALC_RELAXED_VALIDATION_V4


# CONTENT_AI_V18_PREVIEW_ENGINE
# Renderer is deliberately driven by the same per-scene fields as live V17 preview.
# The original draw_frame remains above as a fallback reference.
def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    from PIL import Image, ImageDraw
    import textwrap
    cfg=_v8_config()
    global_colors=cfg.get('colors',{})
    cue=cues[min(active,len(cues)-1)] if cues else {}
    def color(name, fallback):
        return _v8_color(cue.get(name),_v8_color(fallback,(255,255,255)))
    # V17 uses a centered 16:9 canvas. Do not add V8's header, date panel,
    # progress bar or scene number: they do not exist in the live preview.
    background=color('bg',global_colors.get('background','#101b31'))
    im=Image.new('RGB',SIZE,background)
    draw=ImageDraw.Draw(im)
    # Scale browser preview typography to 1280x720. Center all blocks.
    layout=[
        ('title',cue.get('title',''),50,'color_title',global_colors.get('title','#ffffff'),2),
        ('formula',cue.get('formula',''),66,'color_formula',global_colors.get('formula','#f8ce65'),3),
        ('result',cue.get('result',''),46,'color_result',global_colors.get('result','#ffffff'),3),
    ]
    speed=max(0.1,min(3.0,float(cue.get('speed',1) or 1)))
    # Preview uses a fade + upward motion on scene transition. The MP4 uses
    # the same duration (650 ms / speed) with smoothstep easing.
    fade_seconds=0.65/speed
    scene_start=max(0,float(cue.get('start',0)))
    local_seconds=max(0,elapsed-scene_start)
    opacity=_ease(min(1.0,local_seconds/fade_seconds))
    blocks=[]
    for field,content,sz,color_field,fallback,maxlines in layout:
        face,lines,_=_fit_lines(draw,str(content),1120,maxlines,sz,max(22,sz//2))
        lineheight=face.size+12 if hasattr(face,'size') else sz+12
        blocks.append((lines,face,lineheight,color(color_field,fallback)))
    heights=[len(lines)*lh for lines,face,lh,clr in blocks]
    gap=26
    total=sum(heights)+gap*2
    y=(720-total)//2+int((1-opacity)*14)
    for (lines,face,lineheight,clr),height in zip(blocks,heights):
        rgb=tuple(round(v*opacity+background[i]*(1-opacity)) for i,v in enumerate(clr))
        for line in lines:
            bbox=draw.textbbox((0,0),line,font=face)
            width=bbox[2]-bbox[0]
            draw.text(((1280-width)//2,y),line,font=face,fill=rgb)
            y+=lineheight
        y+=gap
    im.save(path)


# CONTENT_AI_BLOCKS_V19: render per-scene highlighted blocks, using V17's visual model.
def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    from PIL import Image, ImageDraw
    cfg=_v8_config(); palette=cfg.get('colors',{})
    cue=cues[min(active,len(cues)-1)] if cues else {}
    def rgb(value,default):
        return _v8_color(value,_v8_color(default,(255,255,255)))
    bg=rgb(cue.get('bg'),palette.get('background','#101b31'))
    im=Image.new('RGB',SIZE,bg); draw=ImageDraw.Draw(im)
    specs=[('title',50,2,palette.get('title','#ffffff')),
           ('formula',66,3,palette.get('formula','#f8ce65')),
           ('result',46,3,palette.get('result','#ffffff'))]
    speed=max(.1,min(3.,float(cue.get('speed',1) or 1)))
    local=max(0.,elapsed-max(0.,float(cue.get('start',0))))
    alpha=_ease(min(1.,local/(.65/speed)))
    blocks=[]
    for field,size,maxlines,default in specs:
        style=(cue.get('blocks') or {}).get(field) or {}
        enabled=bool(style.get('enabled',False))
        pad=max(4,min(32,int(style.get('padding',12)))) if enabled else 0
        width_pct=max(40,min(100,float(style.get('width',90))))
        width_limit=int(1150*width_pct/100)
        face,lines,_=_fit_lines(draw,str(cue.get(field,'')),max(200,width_limit-pad*2),maxlines,size,max(22,size//2))
        lineheight=(getattr(face,'size',size)+12)
        text_height=max(1,len(lines))*lineheight
        block_height=text_height+pad*2
        blocks.append((field,style,enabled,pad,width_limit,face,lines,lineheight,block_height,rgb(cue.get('color_'+field),default)))
    gap=26
    y=(720-(sum(x[8] for x in blocks)+gap*2))//2+int((1-alpha)*14)
    for field,style,enabled,pad,maxwidth,face,lines,lh,height,color in blocks:
        actualwidth=max((draw.textbbox((0,0),line,font=face)[2] for line in lines),default=0)+pad*2
        width=min(maxwidth,max(1,actualwidth))
        x=(1280-width)//2
        if enabled:
            fill=rgb(style.get('fill'),'#263958')
            # Fade the entire highlighted block with the text.
            fill=tuple(round(v*alpha+bg[i]*(1-alpha)) for i,v in enumerate(fill))
            radius=max(0,min(36,int(style.get('radius',14))))
            draw.rounded_rectangle((x,y,x+width,y+height),radius=radius,fill=fill)
            if style.get('border'):
                stroke=rgb(style.get('stroke'),'#64748b')
                stroke=tuple(round(v*alpha+bg[i]*(1-alpha)) for i,v in enumerate(stroke))
                draw.rounded_rectangle((x,y,x+width,y+height),radius=radius,outline=stroke,width=2)
        ink=tuple(round(v*alpha+bg[i]*(1-alpha)) for i,v in enumerate(color))
        yy=y+pad
        for line in lines:
            w=draw.textbbox((0,0),line,font=face)[2]
            draw.text(((1280-w)//2,yy),line,font=face,fill=ink)
            yy+=lh
        y+=height+gap
    im.save(path)


# CONTENT_AI_BLOCK_MOTION_V20: independent timing and effects for each text block.
def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    from PIL import Image, ImageDraw
    cfg=_v8_config(); palette=cfg.get('colors',{})
    cue=cues[min(active,len(cues)-1)] if cues else {}
    def rgb(value,default):
        return _v8_color(value,_v8_color(default,(255,255,255)))
    bg=rgb(cue.get('bg'),palette.get('background','#101b31'))
    im=Image.new('RGB',SIZE,bg); draw=ImageDraw.Draw(im)
    specs=[('title',50,2,palette.get('title','#ffffff')),
           ('formula',66,3,palette.get('formula','#f8ce65')),
           ('result',46,3,palette.get('result','#ffffff'))]
    speed=max(.1,min(3.,float(cue.get('speed',1) or 1)))
    local=max(0.,elapsed-max(0.,float(cue.get('start',0))))
    alpha=_ease(min(1.,local/(.65/speed))) # default fallback
    blocks=[]
    for field,size,maxlines,default in specs:
        style=(cue.get('blocks') or {}).get(field) or {}
        enabled=bool(style.get('enabled',False))
        motion=(cue.get('block_motion') or {}).get(field) or {}
        delay=max(0.,min(60.,float(motion.get('delay',0) or 0)))
        anim_duration=max(.1,min(10.,float(motion.get('duration',.65/speed) or .65/speed)))
        phase=max(0.,min(1.,(local-delay)/anim_duration))
        field_alpha=_ease(phase) if local>=delay else 0.
        field_effect=motion.get('effect','fade-up')
        if field_effect=='none':field_alpha=1. if local>=delay else 0.
        pad=max(4,min(32,int(style.get('padding',12)))) if enabled else 0
        width_pct=max(40,min(100,float(style.get('width',90))))
        width_limit=int(1150*width_pct/100)
        face,lines,_=_fit_lines(draw,str(cue.get(field,'')),max(200,width_limit-pad*2),maxlines,size,max(22,size//2))
        lineheight=(getattr(face,'size',size)+12)
        text_height=max(1,len(lines))*lineheight
        block_height=text_height+pad*2
        blocks.append((field,style,enabled,pad,width_limit,face,lines,lineheight,block_height,rgb(cue.get('color_'+field),default),field_alpha,field_effect))
    gap=26
    y=(720-(sum(x[8] for x in blocks)+gap*2))//2
    for field,style,enabled,pad,maxwidth,face,lines,lh,height,color,field_alpha,field_effect in blocks:
        actualwidth=max((draw.textbbox((0,0),line,font=face)[2] for line in lines),default=0)+pad*2
        width=min(maxwidth,max(1,actualwidth))
        x=(1280-width)//2
        dx=int((1-field_alpha)*40) if field_effect=='slide-right' else 0
        dy=int((1-field_alpha)*28) if field_effect=='fade-up' else 0
        x+=dx; yy_base=y+dy
        if enabled:
            fill=rgb(style.get('fill'),'#263958')
            # Fade the entire highlighted block with the text.
            fill=tuple(round(v*field_alpha+bg[i]*(1-field_alpha)) for i,v in enumerate(fill))
            radius=max(0,min(36,int(style.get('radius',14))))
            draw.rounded_rectangle((x,yy_base,x+width,yy_base+height),radius=radius,fill=fill)
            if style.get('border'):
                stroke=rgb(style.get('stroke'),'#64748b')
                stroke=tuple(round(v*field_alpha+bg[i]*(1-field_alpha)) for i,v in enumerate(stroke))
                draw.rounded_rectangle((x,yy_base,x+width,yy_base+height),radius=radius,outline=stroke,width=2)
        ink=tuple(round(v*field_alpha+bg[i]*(1-field_alpha)) for i,v in enumerate(color))
        yy=yy_base+pad
        for line in lines:
            w=draw.textbbox((0,0),line,font=face)[2]
            draw.text(((1280-w)//2+dx,yy),line,font=face,fill=ink)
            yy+=lh
        y+=height+gap
    im.save(path)


# CONTENT_AI_ADAPTIVE_ANIMATION_V21
# Compatibility: original render() calls this final draw_frame definition.
from services.animation_engine_v21 import draw_frame as _v21_draw_frame

def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    return _v21_draw_frame(path,date,cues,active,elapsed,duration,progress,
                           font_factory=font,palette=_v8_config().get('colors',{}))


# CONTENT_AI_VISUAL_QA_V24
# Samples the actual rendered frames before FFmpeg; adjusts only visual font scale.
from services.animation_visual_qa_v24 import prepare as _v24_prepare
_v24_original_draw_frame = draw_frame
_v24_original_render = render

def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    cue=cues[min(active,len(cues)-1)] if cues else {}
    scale=float(cue.get('visual_font_scale',1.0))
    if not .65 <= scale <= 1.0:
        raise ValueError('V24: некоректний масштаб шрифту')
    from services.animation_engine_v21 import draw_frame as _v24_v21_draw
    return _v24_v21_draw(path,date,cues,active,elapsed,duration,progress,
        font_factory=lambda size: font(max(12,int(round(size*scale)))),
        palette=_v8_config().get('colors',{}))

def render(audio,output,date,cues,ffmpeg='ffmpeg',ffprobe='ffprobe'):
    duration=probe_seconds(ffprobe,audio)
    prepared=_v24_prepare(cues,duration,date,draw_frame)
    return _v24_original_render(audio,output,date,prepared,ffmpeg,ffprobe)


# CONTENT_AI_SMART_COMPOSITION_V26
# Render table cells using measured, content-aware column widths and row heights.
_v26_original_draw_frame = draw_frame
from services.animation_smart_composition_v26 import draw_frame as _v26_composed_draw
def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    return _v26_composed_draw(path,date,cues,active,elapsed,duration,progress,
        _v26_original_draw_frame,font,_v8_config().get('colors',{}))


# CONTENT_AI_SEMANTIC_ANIMATION_V27
# Animate table emphasis from authored highlights or exact source values.
_v27_previous_draw_frame = draw_frame
from services.animation_semantic_v27 import draw_frame as _v27_draw_frame
def draw_frame(path, date, cues, active, elapsed, duration, progress=1):
    return _v27_draw_frame(path, date, cues, active, elapsed, duration, progress, _v27_previous_draw_frame)


# CONTENT_AI_FINAL_QA_V28
# Preflight content/timing/highlights, preserve V24 frame QA and V27 semantic rendering.
from services.animation_final_qa_v28 import validate as _v28_validate, verify_mp4 as _v28_verify_mp4
_v28_previous_render = render
def render(audio,output,date,cues,ffmpeg='ffmpeg',ffprobe='ffprobe'):
    duration=probe_seconds(ffprobe,audio)
    _v28_validate(cues,duration)
    result=_v28_previous_render(audio,output,date,cues,ffmpeg,ffprobe)
    _v28_verify_mp4(output,ffprobe)
    return result


# CONTENT_AI_DESIGN_STUDIO_V29
# Compositional scenes; delegate tables/legacy scenes to the existing V21–V28 stack.
from services.animation_design_studio_v29 import draw_frame as _design_draw_frame
_design_previous_draw_frame = draw_frame
def draw_frame(path,date,cues,active,elapsed,duration,progress=1):
    return _design_draw_frame(path,date,cues,active,elapsed,duration,progress,font,_design_previous_draw_frame)
