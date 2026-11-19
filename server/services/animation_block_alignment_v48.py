"""Align block entrances to Whisper segment content; no fabricated word timestamps."""
import math
import re

WORD = re.compile(r"[а-яіїєґa-z0-9]+", re.I)
STOP = {'це','для','про','вона','він','від','який','яка','життя','цикл','циклу','перший','другий','третій','розрахунок','енергія','результат','число','числа','народження','років','року','роки','дата','у','і','та','на','за','ми','що','до','з','в','не','є','як','по','чи'}

def _words(value):
    return [w for w in WORD.findall(str(value).lower()) if w not in STOP]

def _match(text, segment):
    key = _words(text)
    words = _words(segment)
    if not key or not words:
        return 0., 0.
    positions = [j for j, word in enumerate(words) if word in set(key)]
    overlap = len(set(key) & set(words)) / len(set(key))
    if not positions:
        return 0., 0.
    # Segment-relative estimate, NOT word-level alignment.
    return overlap, min(positions) / max(1, len(words))

def align_blocks(cues, segments, duration):
    """Set block_motion delays (relative to scene start) and expose confidence metadata.

    Only called on newly generated plans. Existing manually edited JSON is untouched.
    """
    if not isinstance(cues, list) or not cues:
        return cues
    duration = float(duration)
    valid = []
    for s in segments or []:
        try:
            t = float(s['start'])
        except (ValueError, TypeError, KeyError):
            continue
        if math.isfinite(t) and 0 <= t < duration:
            valid.append((t, str(s.get('text', ''))))
    valid.sort(key=lambda s: s[0])
    out = []
    for i, original in enumerate(cues):
        cue = dict(original)
        start = max(0., float(cue.get('start', 0)))
        end = float(cues[i+1].get('start', duration)) if i+1 < len(cues) else duration
        if end <= start or end > duration + .001:
            raise ValueError(f'Block Alignment: неправильні межі сцени {i+1}: {start}–{end}')
        length = end-start
        # Include one earlier segment for phrases crossing a scene boundary.
        in_scene = [(j,t,txt) for j,(t,txt) in enumerate(valid) if start-1.5 <= t < end]
        motion = dict(cue.get('block_motion') or {})
        evidence = {}
        last = 0.
        for field in ('title', 'formula', 'result'):
            content = str(cue.get(field, '')).strip()
            if not content:
                continue
            matches = []
            for j,t,txt in in_scene:
                confidence, frac = _match(content, txt)
                if confidence <= 0:
                    continue
                next_t = valid[j+1][0] if j+1 < len(valid) else min(duration, t+5.)
                span = max(.1, min(12., next_t-t))
                estimated = t + span*frac
                matches.append((confidence, estimated))
            # Require meaningful lexical evidence; otherwise use a visibly flagged estimate.
            matches.sort(key=lambda x: (-x[0], abs(x[1]-start)))
            good = matches and matches[0][0] >= .35
            if good:
                confidence, absolute = matches[0]
                delay = max(0., min(length-.05, absolute-start))
                source = 'segment_lexical_estimate'
            else:
                confidence = matches[0][0] if matches else 0.
                fraction = {'title':0., 'formula':.24, 'result':.63}[field]
                delay = length*fraction
                source = 'estimated_no_reliable_match'
            # Keep natural ordering, without placing everything at the scene start.
            delay = min(length-.05, max(last, delay))
            last = delay
            duration_in = max(.15, min(.7, length-delay))
            current = motion.get(field) if isinstance(motion.get(field), dict) else {}
            if current.get('manual') or current.get('locked'):
                evidence[field] = {'source':'manual_preserved','confidence':None}
                continue
            motion[field] = {'delay':round(delay, 2), 'duration':round(duration_in, 2), 'effect':current.get('effect','fade-up')}
            evidence[field] = {'source':source,'confidence':round(confidence, 2)}
        cue['block_motion'] = motion
        cue['block_alignment'] = evidence
        out.append(cue)
    return out
