"""V24 deterministic visual preflight: sample actual Pillow frames and repair font fit.
No OCR, no network, no edits to methodology or audio.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
import math

SCALES=(1.0,.92,.84,.76,.68)


def _safe_number(value, name):
    try: n=float(value)
    except (ValueError,TypeError,OverflowError): raise ValueError(f'V24: некоректне {name}')
    if not math.isfinite(n): raise ValueError(f'V24: некоректне {name}')
    return n


def prepare(cues, duration, date, drawer):
    """Return independent cues, with smallest font reduction that renders actual frames.
    drawer(path,date,cues,idx,t,duration,progress) must render a real Pillow frame.
    """
    duration=_safe_number(duration,'duration')
    if not isinstance(cues,list) or not cues or len(cues)>40 or duration<=0:
        raise ValueError('V24: некоректні сцени або тривалість')
    output=[dict(c) for c in cues]
    starts=[_safe_number(c.get('start'),'start') for c in output]
    if starts[0]<0 or starts[-1]>=duration or any(b<=a for a,b in zip(starts,starts[1:])):
        raise ValueError('V24: часові позначки сцен не зростають')
    with TemporaryDirectory(prefix='content_ai_v24_qa_') as tmp:
        for i,cue in enumerate(output):
            start=starts[i]; end=starts[i+1] if i+1<len(starts) else duration
            if end-start<.25:raise ValueError(f'V24: сцена {i+1} занадто коротка')
            last_error=None
            for scale in SCALES:
                cue['visual_font_scale']=scale
                try:
                    _v25_geometry_check(cue, scale, drawer.__globals__.get('font'))
                    # Sample at visible animation points; QA checks the actual renderer.
                    for k,progress in enumerate((.35,.75,.98)):
                        t=start+(end-start)*progress
                        frame=Path(tmp)/f'scene_{i:02d}_{k}.png'
                        drawer(frame,date,output,i,t,duration,progress)
                        with Image.open(frame) as im:
                            if im.size!=(1280,720):raise ValueError('розмір кадру не 1280×720')
                            im.verify()
                    last_error=None
                    break
                except (ValueError,OverflowError,OSError) as exc:
                    last_error=exc
            if last_error is not None:
                raise ValueError(f'V24 Visual QA: сцена {i+1} не вміщується навіть після адаптації шрифту: {last_error}')
    return output

# CONTENT_AI_GEOMETRY_QA_V25
from services.animation_geometry_qa_v25 import check as _v25_geometry_check
