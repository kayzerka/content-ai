"""Conservative, deterministic Content AI scene design enrichment.
Never changes timing, mathematical text, or authored numeric content.
"""
import re

SUPPORTED = {'text','calculation','formula','process','timeline','cards','compare','summary','table'}
_ARITH = re.compile(r'\d\s*(?:\+|−|-|×|\*|÷|/|=)\s*\d')
_AGE = re.compile(r'\b\d+\s*[–—-]\s*\d+\s*(?:рок|:)|\b(?:з|від)\s*\d+\s*рок', re.I)

def _parts(text, sep):
    return [p.strip() for p in re.split(sep, text) if p.strip()]

def enrich(cues):
    if not isinstance(cues, list):
        raise ValueError('Design Pipeline: cues має бути списком')
    out=[]
    for cue in cues:
        if not isinstance(cue,dict):
            raise ValueError('Design Pipeline: некоректна сцена')
        c=dict(cue)
        formula=str(c.get('formula',''))
        result=str(c.get('result',''))
        original=str(c.get('scene_type','text')).lower()
        # Preserve explicit table and authored design; do not overwrite existing structures.
        if c.get('table') or original == 'table':
            c['scene_type']='table'
            out.append(c);continue
        if isinstance(c.get('design_items'),list) and c['design_items']:
            if original in SUPPORTED:
                out.append(c);continue
        kind=None;items=[]
        if '|' in formula and '\n' in formula:
            kind='text' # Never reinterpret raw table text as decorative cards.
        elif _AGE.search(formula) and (';' in formula or '\n' in formula):
            candidate=_parts(formula,r'\s*;\s*|\n+')
            if 2<=len(candidate)<=5:
                kind='timeline';items=candidate
        elif _ARITH.search(formula):
            kind='formula'
        elif ('→' in formula or '⇒' in formula) and len(_parts(formula,r'\s*(?:→|⇒)\s*'))>=3:
            candidate=_parts(formula,r'\s*(?:→|⇒)\s*')
            if len(candidate)<=5:
                kind='process';items=candidate
        elif ';' in formula:
            candidate=_parts(formula,r'\s*;\s*')
            if 3<=len(candidate)<=5 and max(map(len,candidate))<=95:
                kind='cards';items=candidate
        if not kind:
            kind='formula' if original=='calculation' else 'text'
        c['scene_type']=kind
        if items:
            c['design_items']=items
        out.append(c)
    return out
