"""V26 deterministic smart composition for Content AI. No semantic data mutation."""
import math
from PIL import Image, ImageDraw
from services.animation_engine_v21 import _fit, _table, _type, _color, _clamp, _mix

W,H=1280,720

def _font(factory, size, scale):
    return factory(max(12, int(round(size*scale))))

def _fit_cell(draw, text, factory, width, height, scale, preferred=30):
    return _fit(draw,str(text),lambda n:_font(factory,n,scale),width,height,preferred,14)

def _row_geometry(draw, rows, factory, scale):
    cols=max(len(r) for r in rows)
    if cols>6 or not cols:raise ValueError('V26: таблиця має містити 1–6 колонок')
    # Allocate column width according to measured content, not equal-width cells.
    weights=[]
    for c in range(cols):
        texts=[str(r[c]) if c<len(r) else '' for r in rows]
        measured=max((draw.textbbox((0,0),t[:90],font=_font(factory,22,scale))[2] for t in texts),default=0)
        weights.append(max(1.0,min(3.0,math.sqrt(max(1,measured)/125))))
    total=sum(weights)
    widths=[int(1120*w/total) for w in weights]
    widths[-1]=1120-sum(widths[:-1])
    # Long rows get more vertical room; every cell must fit without clipping.
    minima=[]
    for row in rows:
        h=44
        for c in range(cols):
            val=str(row[c]) if c<len(row) else ''
            fitted=False
            for candidate in range(44,181,4):
                try:_fit_cell(draw,val,factory,widths[c]-24,candidate-12,scale);fitted=True;h=max(h,candidate);break
                except ValueError:pass
            if not fitted:raise ValueError('V26: вміст клітинки не вміщується; потрібен поділ таблиці')
        minima.append(h)
    if sum(minima)>440:raise ValueError('V26: таблиця завелика для одного кадру; потрібен поділ сцени')
    remaining=440-sum(minima)
    heights=[h+remaining//len(rows) for h in minima]
    heights[-1]+=440-sum(heights)
    return widths,heights

def validate(cue,scale,font_factory):
    if _type(cue)!='table':return True
    rows=_table(cue)
    if not rows:raise ValueError('V26: відсутня таблиця')
    draw=ImageDraw.Draw(Image.new('RGB',(W,H)))
    _fit(draw,str(cue.get('title','')),lambda n:_font(font_factory,n,scale),1110,57,36,20)
    _row_geometry(draw,rows,font_factory,scale)
    hl=cue.get('highlight')
    if isinstance(hl,dict):
        for k,lim in [('row',len(rows)),('col',max(map(len,rows)))]:
            v=hl.get(k,-1)
            if type(v)!=int or not -1<=v<lim:raise ValueError(f'V26: highlight.{k} поза таблицею')
    return True

def draw_frame(path,date,cues,active,elapsed,duration,progress,original_draw,font_factory,palette):
    cue=cues[min(active,len(cues)-1)] if cues else {}
    if _type(cue)!='table':
        return original_draw(path,date,cues,active,elapsed,duration,progress)
    scale=float(cue.get('visual_font_scale',1.0))
    if not .65<=scale<=1:raise ValueError('V26: некоректний масштаб')
    rows=_table(cue)
    bg=_color(cue.get('bg'),_color(palette.get('background'),(16,27,49)))
    ink=_color(cue.get('color_title'),_color(palette.get('title'),(255,255,255)))
    accent=_color(cue.get('color_formula'),_color(palette.get('formula'),(248,206,101)))
    im=Image.new('RGB',(W,H),bg);draw=ImageDraw.Draw(im)
    ff=lambda n:_font(font_factory,n,scale)
    widths,heights=_row_geometry(draw,rows,font_factory,scale)
    draw.rounded_rectangle((48,30,1232,100),radius=18,fill=(31,48,74))
    face,lines,lh=_fit(draw,str(cue.get('title','')).strip(),ff,1110,57,36,20)
    for i,line in enumerate(lines):draw.text((76,38+i*lh),line,font=face,fill=ink)
    draw.text((1050,113),f'{active+1} / {len(cues)}',font=ff(20),fill=(176,194,215))
    hl=cue.get('highlight') if isinstance(cue.get('highlight'),dict) else {}
    target_r=hl.get('row',-1);target_c=hl.get('col',-1)
    if target_r==-1 and target_c==-1:
        result=str(cue.get('result','')).strip()
        for r,row in enumerate(rows):
            for c,val in enumerate(row):
                if result and str(val).strip()==result:target_r,target_c=r,c;break
            if target_r!=-1:break
    local=max(0,float(elapsed)-float(cue.get('start',0)))
    speed=_clamp(cue.get('speed',1),.1,3)
    visible=max(1,math.ceil(len(rows)*_clamp((local-.3)*speed/1.2,0,1)))
    y=160
    for r,row in enumerate(rows[:visible]):
        x=80
        for c,width in enumerate(widths):
            marked=(r==target_r and (target_c<0 or c==target_c)) or (c==target_c and target_r<0)
            fill=(94,78,38) if marked else ((39,57,82) if r%2==0 else (31,47,69))
            draw.rounded_rectangle((x+2,y+2,x+width-3,y+heights[r]-3),radius=8,fill=fill)
            val=str(row[c]) if c<len(row) else ''
            face,lines,lh=_fit_cell(draw,val,font_factory,width-24,heights[r]-12,scale)
            yy=y+(heights[r]-len(lines)*lh)//2
            for line in lines:
                draw.text((x+12,yy),line,font=face,fill=accent if marked else ink);yy+=lh
            x+=width
        y+=heights[r]
    draw.text((72,650),str(date)[:90],font=ff(22),fill=(176,194,215))
    draw.rectangle((0,710,int(1280*_clamp(float(elapsed)/max(.1,float(duration)),0,1)),720),fill=accent)
    im.save(path)
