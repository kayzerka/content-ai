"""V22 scene planning and deterministic validation for Content AI V21."""
import re

def _text(v, limit=1500):
    return str(v or '').strip()[:limit]

def _table(cue):
    value=cue.get('table')
    if isinstance(value,dict) and isinstance(value.get('rows'),list):
        rows=value['rows']
    else:
        lines=[x.strip() for x in _text(cue.get('formula')).splitlines() if x.strip()]
        if len(lines)<2 or not all('|' in x for x in lines):return None
        rows=[[cell.strip() for cell in line.strip('|').split('|')] for line in lines]
    if not 2<=len(rows)<=10 or any(not isinstance(row,list) or not 1<=len(row)<=5 for row in rows):return None
    width=max(len(row) for row in rows)
    return {'rows':[[_text(x,110) for x in row]+['']*(width-len(row)) for row in rows]}

def enrich(cues, duration):
    """Conservative: no invented numbers, formulas, or table contents."""
    if not isinstance(cues,list) or not 1<=len(cues)<=40:raise ValueError('V22: некоректна кількість сцен')
    result=[]; previous=-1
    for i,raw in enumerate(cues):
        if not isinstance(raw,dict):raise ValueError('V22: некоректна сцена')
        cue=dict(raw)
        start=float(cue.get('start',-1))
        if not 0<=start<float(duration) or start<previous:raise ValueError('V22: некоректний час')
        previous=start
        for key in ('title','formula','result'):cue[key]=_text(cue.get(key),90 if key=='title' else 1500)
        table=_table(cue)
        if table:cue['table']=table
        typ=cue.get('scene_type')
        if typ not in ('table','calculation','text','summary'):
            typ='table' if table else ('calculation' if re.search(r'[=+×÷→]|\s[−-]\s',cue['formula']) else 'text')
        if typ=='table' and not table:typ='text'
        cue['scene_type']=typ
        if table:
            highlight=cue.get('highlight')
            rows=table['rows']; n=len(rows); m=len(rows[0])
            valid=(isinstance(highlight,dict) and type(highlight.get('row')) is int and type(highlight.get('col')) is int and 0<=highlight['row']<n and 0<=highlight['col']<m)
            if not valid:
                found=None
                target=cue['result'].strip()
                if target:
                    for r,row in enumerate(rows):
                        for c,cell in enumerate(row):
                            if cell.strip()==target:found={'row':r,'col':c};break
                        if found:break
                cue['highlight']=found or {'row':-1,'col':-1}
        cue.setdefault('text_animation','words')
        cue.setdefault('block_motion',{'formula':{'effect':'fade-up','delay':.2,'duration':.8},'result':{'effect':'fade-up','delay':1.1,'duration':.7}})
        result.append(cue)
    return result

def check(cues, duration):
    """Fast, deterministic checks before expensive MP4 encoding."""
    issues=[]
    try:normalized=enrich(cues,duration)
    except (ValueError,TypeError,OverflowError) as exc:return [str(exc)]
    for i,c in enumerate(normalized):
        end=float(duration) if i==len(normalized)-1 else float(normalized[i+1]['start'])
        seconds=end-float(c['start'])
        if seconds<=0:issues.append(f'Сцена {i+1}: нульова тривалість')
        if seconds<1.2:issues.append(f'Сцена {i+1}: менше 1.2 с для читання')
        if len(c['formula'])>650 or len(c['result'])>350:issues.append(f'Сцена {i+1}: забагато тексту для одного кадру')
        if c['scene_type']=='table':
            rows=c['table']['rows']
            if len(rows)>8:issues.append(f'Сцена {i+1}: таблиця понад 8 рядків')
            if any(len(cell)>65 for row in rows for cell in row):issues.append(f'Сцена {i+1}: надто довга клітинка таблиці')
    return issues
