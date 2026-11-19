"""Content AI V21: deterministic adaptive educational scene rendering (Pillow)."""
import math
import re
from PIL import Image, ImageDraw


def _clamp(value, lo, hi):
    try: return max(lo, min(hi, float(value)))
    except (ValueError, TypeError): return lo


def _color(value, fallback):
    if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        return tuple(int(value[i:i+2], 16) for i in (1, 3, 5))
    return fallback


def _mix(color, background, alpha):
    return tuple(round(a*alpha+b*(1-alpha)) for a,b in zip(color, background))


def _wrap(draw, text, face, max_width):
    out=[]
    for para in str(text).split('\n'):
        words=para.split()
        if not words: out.append(''); continue
        line=''
        for word in words:
            test=(line+' '+word).strip()
            if draw.textbbox((0,0), test, font=face)[2] <= max_width:
                line=test
            else:
                if line: out.append(line)
                line=word
                while len(line)>1 and draw.textbbox((0,0),line,font=face)[2]>max_width:
                    cut=len(line)-1
                    while cut>1 and draw.textbbox((0,0),line[:cut],font=face)[2]>max_width:cut-=1
                    out.append(line[:cut]); line=line[cut:]
        if line: out.append(line)
    return out


def _fit(draw, text, font_factory, width, height, preferred=48, minimum=18):
    for size in range(preferred, minimum-1, -2):
        face=font_factory(size)
        lines=_wrap(draw,text,face,width)
        leading=int(size*1.30)
        if len(lines)*leading <= height:
            return face, lines, leading
    raise ValueError('V21: текст не вміщується в сцену; розділіть цей крок на кілька коротших')


def _table(cue):
    raw=cue.get('table')
    if isinstance(raw,dict) and isinstance(raw.get('rows'),list):
        rows=raw['rows']
        if 1<=len(rows)<=12 and all(isinstance(row,list) and 1<=len(row)<=6 for row in rows):
            return [[str(cell)[:200] for cell in row] for row in rows]
    formula=str(cue.get('formula',''))
    lines=[line.strip() for line in formula.splitlines() if line.strip()]
    if len(lines)>=2 and all('|' in line for line in lines):
        rows=[[cell.strip() for cell in line.strip('|').split('|')] for line in lines]
        if len(rows)<=12 and max(map(len,rows))<=6:return rows
    return None


def _type(cue):
    kind=cue.get('scene_type')
    if kind in ('table','calculation','text','summary'):return kind
    if _table(cue):return 'table'
    formula=str(cue.get('formula',''))
    if re.search(r'[=+×÷]|\s[−-]\s|→',formula):return 'calculation'
    return 'text'


def draw_frame(path, date, cues, active, elapsed, duration, progress=1, font_factory=None, palette=None):
    if font_factory is None:
        from PIL import ImageFont
        font_factory=lambda size:ImageFont.truetype('DejaVuSans.ttf',size)
    palette=palette or {}
    cue=cues[min(active,len(cues)-1)] if cues else {}
    bg=_color(cue.get('bg'),_color(palette.get('background'),(16,27,49)))
    im=Image.new('RGB',(1280,720),bg)
    draw=ImageDraw.Draw(im)
    accent=_color(cue.get('color_formula'),_color(palette.get('formula'),(248,206,101)))
    ink=_color(cue.get('color_title'),_color(palette.get('title'),(255,255,255)))
    subdued=(176,194,215)
    local=max(0,float(elapsed)-float(cue.get('start',0)))
    speed=_clamp(cue.get('speed',1),.1,3)
    kind=_type(cue)
    draw.rounded_rectangle((48,30,1232,100),radius=18,fill=(31,48,74))
    heading=str(cue.get('title','')).strip()
    face,lines,lh=_fit(draw,heading,font_factory,1110,57,36,20)
    for i,line in enumerate(lines):draw.text((76,38+i*lh),line,font=face,fill=ink)
    draw.text((1050,113),f'{active+1} / {len(cues)}',font=font_factory(20),fill=subdued)
    # Every scene has fixed, non-overlapping regions. Text is fitted, never silently clipped.
    top=160; bottom=620
    if kind=='table':
        rows=_table(cue)
        if not rows: raise ValueError('V21: table scene requires table.rows')
        cols=max(len(r) for r in rows)
        row_h=min(74,440//len(rows))
        col_w=1120//cols
        highlight=cue.get('highlight') or {}
        target_row=highlight.get('row',-1)
        target_col=highlight.get('col',-1)
        if target_row == -1 and target_col == -1:
            result=str(cue.get('result','')).strip()
            if result:
                for ri,row in enumerate(rows):
                    for ci,value in enumerate(row):
                        if value.strip()==result:
                            target_row,target_col=ri,ci
                            break
                    if target_row != -1:break
        if isinstance(target_row,bool):target_row=-1
        if isinstance(target_col,bool):target_col=-1
        reveal=_clamp((local-.3)*speed/1.2,0,1)
        visible=max(1,math.ceil(len(rows)*reveal))
        y=top+(440-row_h*len(rows))//2
        for r,row in enumerate(rows[:visible]):
            for c in range(cols):
                x=80+c*col_w
                marked=(r==target_row and (target_col<0 or c==target_col)) or (c==target_col and target_row<0)
                fill=(94,78,38) if marked else ((39,57,82) if r%2==0 else (31,47,69))
                draw.rounded_rectangle((x+2,y+r*row_h+2,x+col_w-3,y+(r+1)*row_h-3),radius=8,fill=fill)
                value=row[c] if c<len(row) else ''
                face,ls,lh=_fit(draw,value,font_factory,col_w-24,row_h-12,27,14)
                for j,line in enumerate(ls):draw.text((x+12,y+r*row_h+8+j*lh),line,font=face,fill=accent if marked else ink)
    else:
        fields=[('formula',str(cue.get('formula','')),accent),('result',str(cue.get('result','')),_color(cue.get('color_result'),ink))]
        nonempty=[(name,value,color) for name,value,color in fields if value.strip()]
        if not nonempty:nonempty=[('formula','',accent)]
        n=len(nonempty)
        gap=22
        area=(bottom-top-gap*(n-1))//n
        for idx,(name,value,color) in enumerate(nonempty):
            y=top+idx*(area+gap)
            motion=(cue.get('block_motion') or {}).get(name) or {}
            delay=_clamp(motion.get('delay',.25+idx*.6),0,60)
            period=_clamp(motion.get('duration',.7),.1,10)
            alpha=_clamp((local-delay)/period,0,1)
            alpha=alpha*alpha*(3-2*alpha)
            effect=motion.get('effect','fade-up')
            if effect=='none':alpha=1 if local>=delay else 0
            dy=int((1-alpha)*22) if effect=='fade-up' else 0
            dx=int((1-alpha)*25) if effect=='slide-right' else 0
            style=(cue.get('blocks') or {}).get(name) or {}
            fill=_color(style.get('fill'),(39,57,82))
            if style.get('enabled',True):
                draw.rounded_rectangle((80+dx,y+dy,1200+dx,y+area+dy),radius=18,fill=_mix(fill,bg,alpha))
            # Text animation reveals phrases, not raw characters.
            words=value.split()
            reveal=_clamp((local-delay-.1)/max(.4,period),0,1)
            if cue.get('text_animation','words')=='words' and words and reveal<1:
                value=' '.join(words[:math.ceil(len(words)*reveal)])
            if value:
                face,lines,lh=_fit(draw,value,font_factory,1050,area-26,51 if name=='formula' else 41,18)
                y_text=y+(area-len(lines)*lh)//2+dy
                for line in lines:
                    width=draw.textbbox((0,0),line,font=face)[2]
                    draw.text(((1280-width)//2+dx,y_text),line,font=face,fill=_mix(color,bg,alpha))
                    y_text+=lh
    # Persistent bottom band for source date and progress.
    date_text=str(date)[:90]
    draw.text((72,650),date_text,font=font_factory(22),fill=subdued)
    progress_all=_clamp(float(elapsed)/max(.1,float(duration)),0,1)
    draw.rectangle((0,710,int(1280*progress_all),720),fill=accent)
    im.save(path)
