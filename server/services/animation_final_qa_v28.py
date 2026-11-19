"""V28 final deterministic preflight for Content AI animation.
Validates scene timing, content, semantic highlights, and output video metadata.
No edits to user plans, numbers, audio or Telegram.
"""
import math
import subprocess
import json
from pathlib import Path


def _number(v, label):
    if isinstance(v, bool):
        raise ValueError(f'V28: {label} must be a finite number')
    try: x=float(v)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f'V28: {label} must be a finite number') from None
    if not math.isfinite(x):
        raise ValueError(f'V28: {label} must be finite')
    return x


def validate(cues, duration):
    """Return an audit summary; fail before any video is rendered."""
    from services.animation_semantic_v27 import plan
    duration=_number(duration,'audio duration')
    if duration<=0 or not isinstance(cues,list) or not 1<=len(cues)<=40:
        raise ValueError('V28: invalid audio duration or scene count (1..40)')
    starts=[]; tables=0; highlights=0
    for i,cue in enumerate(cues):
        if not isinstance(cue,dict):
            raise ValueError(f'V28: scene {i+1} must be an object')
        start=_number(cue.get('start'),f'scene {i+1} start')
        if start<0 or start>=duration or (starts and start<=starts[-1]):
            raise ValueError(f'V28: scene {i+1} has invalid ordering or timing')
        starts.append(start)
        for key in ('title','formula','result'):
            value=cue.get(key,'')
            if value is not None and not isinstance(value,(str,int,float)):
                raise ValueError(f'V28: scene {i+1} {key} has unsupported type')
        table=cue.get('table')
        if table is not None:
            if not isinstance(table,dict) or not isinstance(table.get('rows'),list):
                raise ValueError(f'V28: scene {i+1} table must have rows')
            rows=table['rows']
            if not rows or len(rows)>100 or any(not isinstance(row,list) or not row or len(row)>30 for row in rows):
                raise ValueError(f'V28: scene {i+1} table dimensions invalid')
            tables+=1
            for r,row in enumerate(rows):
                for c,cell in enumerate(row):
                    if not isinstance(cell,(str,int,float)) or isinstance(cell,bool):
                        raise ValueError(f'V28: scene {i+1} cell {r},{c} invalid')
            hl=cue.get('highlight')
            if hl is not None:
                if not isinstance(hl,dict) or type(hl.get('row')) is not int or type(hl.get('col')) is not int or not 0<=hl['row']<len(rows) or not 0<=hl['col']<len(rows[hl['row']]):
                    raise ValueError(f'V28: scene {i+1} highlight outside table')
        elif cue.get('highlight_steps'):
            raise ValueError(f'V28: scene {i+1} has highlight_steps without table')
    for i,cue in enumerate(cues):
        end=starts[i+1] if i+1<len(starts) else duration
        span=end-starts[i]
        if span<.25:
            raise ValueError(f'V28: scene {i+1} too short ({span:.2f}s)')
        if cue.get('table') is not None:
            highlights+=len(plan(cue,span))
    return {'scenes':len(cues),'tables':tables,'highlight_steps':highlights,'duration_seconds':duration}


def verify_mp4(output, ffprobe='ffprobe'):
    """Check video exists, decodes as MP4 with H.264, expected geometry and duration."""
    output=Path(output)
    if not output.is_file() or output.stat().st_size<1024:
        raise ValueError('V28: output MP4 missing or empty')
    cmd=[str(ffprobe),'-v','error','-show_entries','format=duration:stream=codec_type,codec_name,width,height','-of','json',str(output)]
    try:
        proc=subprocess.run(cmd,capture_output=True,text=True,timeout=30,check=False)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ValueError(f'V28: ffprobe unavailable: {exc}') from exc
    if proc.returncode:
        raise ValueError(f'V28: ffprobe rejected MP4: {proc.stderr[:250]}')
    try: info=json.loads(proc.stdout)
    except (ValueError,TypeError): raise ValueError('V28: invalid ffprobe JSON') from None
    videos=[s for s in info.get('streams',[]) if s.get('codec_type')=='video']
    if not videos or videos[0].get('codec_name')!='h264' or (videos[0].get('width'),videos[0].get('height'))!=(1280,720):
        raise ValueError('V28: expected 1280x720 H.264 video')
    duration=_number(info.get('format',{}).get('duration'),'rendered duration')
    if duration<=0: raise ValueError('V28: empty video duration')
    return {'duration_seconds':duration,'bytes':output.stat().st_size,'codec':'h264','size':'1280x720'}
