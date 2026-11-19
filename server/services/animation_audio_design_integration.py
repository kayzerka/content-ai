"""Ground scene starts to Whisper segments; render every ordinary scene in Design Studio."""
import re
import math

"""V52 bounded monotonic Whisper alignment with explicit confidence labels."""
import math
import re

STOP={'це','для','про','вона','він','від','який','яка','років','року','життя','цикл','циклу','перший','другий','третій','розрахунок','енергія','результат','позиція','число','числа','аркан','аркану','дата','народження','сума','показ','значення','пояснення','використовуємо','роки','після','початок'}
def tokens(text):
    return {x for x in re.findall(r'[а-яіїєґa-z0-9]+',str(text).lower()) if x not in STOP}

def align(cues, segments, duration):
    if not isinstance(cues,list) or not cues or not isinstance(segments,list) or not segments:
        raise ValueError('Audio Alignment: відсутні сцени або сегменти Whisper')
    duration=float(duration)
    if not math.isfinite(duration) or duration<=0: raise ValueError('Audio Alignment: некоректна тривалість аудіо')
    n=len(cues)
    # V53: the V23 repairer requires 1.25 seconds per split scene.
    # Calculate the requirement before choosing Whisper anchors.
    from services.animation_auto_repair_v23 import _split, MIN_SECONDS
    required=[len(_split(c))*MIN_SECONDS+0.002 for c in cues]
    if sum(required)>duration+1e-7:
        raise ValueError('Audio Alignment: аудіо надто коротке для кількості та обсягу сцен; потрібен коротший сценарій або довший запис')
    remaining=[0.0]*(n+1)
    for k in range(n-1,-1,-1):
        remaining[k]=remaining[k+1]+required[k]
    if n==1:
        x=dict(cues[0]);x.update(start=0.0,alignment_status='fixed_start');return [x]
    seg=[]
    for x in segments:
        if not isinstance(x,dict): continue
        try: t=float(x['start'])
        except (KeyError,ValueError,TypeError): continue
        if math.isfinite(t) and 0<=t<duration: seg.append((t,tokens(x.get('text',''))))
    seg=sorted(seg,key=lambda x:x[0]);seg=[s for i,s in enumerate(seg) if i==0 or s[0]>seg[i-1][0]]
    if not seg: raise ValueError('Audio Alignment: немає валідних сегментів Whisper')
    original=[]
    for c in cues:
        try: t=float(c.get('start'))
        except (TypeError,ValueError): t=float('nan')
        original.append(t)
    valid_prior=all(math.isfinite(t) and 0<=t<duration for t in original) and all(a<b for a,b in zip(original,original[1:]))
    # A previous plan is a timing hint, never evidence that speech was recognized.
    targets=[(original[i] if valid_prior else duration*i/n) for i in range(n)]
    typical=duration/n
    # Explicit upper bound prevents the 9 -> 304 second anchor jump.
    max_gap=max(75.0,2.5*typical)
    keys=[tokens(' '.join(str(c.get(k,'')) for k in ('title','formula','result'))) for c in cues]
    # Candidate Whisper boundaries are restricted to a plausible neighborhood of each
    # expected scene. A far-away repeated phrase cannot steal a scene anchor.
    radius=max(typical*1.8,25.0)
    choices=[]
    for i in range(1,n):
        opts=[]
        for j,(t,words) in enumerate(seg):
            overlap=keys[i]&words
            if not overlap or abs(t-targets[i])>radius: continue
            lexical=len(overlap)/max(1.,math.sqrt(min(len(keys[i]),len(words))))
            opts.append((j,t,lexical-0.35*abs(t-targets[i])/radius))
        choices.append(opts)
    # Beam search includes unmatched scenes; these receive estimated boundaries.
    # Penalize anchors which would create a huge gap, not just individual matches.
    beam=[(0.,0.,[],[])]  # score, last time, chosen indices, statuses
    for i,opts in enumerate(choices,1):
        nxt=[]
        for score,last,path,labels in beam:
            # No lexical support: keep a transparent estimate near the expected time.
            earliest=last+required[i-1]
            latest=duration-remaining[i]
            est=min(max(earliest,targets[i]),latest)
            if earliest<=latest+1e-7 and est-last<=max_gap:
                nxt.append((score-.28,est,path+[est],labels+['estimated']))
            for j,t,quality in opts:
                if t-last+1e-7<required[i-1] or t-last>max_gap or t>duration-remaining[i]+1e-7: continue
                # soft duration prior: prefer evenly distributed anchors over long pauses
                penalty=.18*abs((t-last)-typical)/typical
                nxt.append((score+quality-penalty,t,path+[t],labels+['lexical']))
        if not nxt:
            raise ValueError('Audio Alignment: не знайдено послідовних меж; потрібні точніші сегменти Whisper')
        nxt.sort(key=lambda x:x[0],reverse=True)
        # Deduplicate by rounded time and preserve diversity.
        seen=set();beam=[]
        for state in nxt:
            key=round(state[1],1)
            if key in seen:continue
            seen.add(key);beam.append(state)
            if len(beam)>=80:break
    best=None
    for score,last,path,labels in beam:
        gap=duration-last
        if gap+1e-7>=required[-1] and gap<=max_gap and (best is None or score>best[0]):best=(score,last,path,labels)
    if best is None:raise ValueError('Audio Alignment: немає допустимих меж сцен за тривалістю V23; потрібна перевірка Whisper або сценарію')
    starts=[0.]+best[2]; statuses=['fixed_start']+best[3]
    # Verify exact (unrounded) boundaries before emitting the plan.
    for i in range(n):
        end=starts[i+1] if i+1<n else duration
        if end-starts[i]+1e-7<required[i]:
            raise ValueError(f'Audio Alignment: сцена {i+1} коротша за мінімум V23')
    output=[]
    for i,c in enumerate(cues):
        x=dict(c);x['start']=round(starts[i],3);x['alignment_status']=statuses[i];output.append(x)
    return output

def design(cues):
    """Use only existing authored text. Preserve tables; assign every other scene a layout."""
    out=[]
    for c in cues:
        x=dict(c)
        kind=str(x.get('scene_type','text')).lower()
        formula=str(x.get('formula','')).strip()
        result=str(x.get('result','')).strip()
        if isinstance(x.get('table'),dict):
            x['scene_type']='table'
        elif kind in ('text','calculation',''):
            if re.search(r'\d\s*[+−\-×*/=]\s*\d',formula):
                x['scene_type']='formula'
            elif re.search(r'\d+\s*[–-]\s*\d+\s*рок|з\s*\d+\s*рок',formula,re.I):
                x['scene_type']='timeline'
                x['design_items']=[formula]
            elif ';' in formula and 2<=len(formula.split(';'))<=6:
                x['scene_type']='cards'
                x['design_items']=[p.strip() for p in formula.split(';') if p.strip()]
            else:
                x['scene_type']='summary' if 'підсум' in str(x.get('title','')).lower() else 'cards'
                x['design_items']=[v for v in (formula,result) if v]
        elif kind in ('timeline','cards','process','compare') and not x.get('design_items'):
            x['design_items']=[v for v in (formula,result) if v]
        x['design_type']=x['scene_type']
        x['design_blocks']=[{'role':k,'text':str(x.get(k,''))} for k in ('title','formula','result') if str(x.get(k,''))]
        out.append(x)
    return out
