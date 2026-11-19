"""V25 geometry QA for V21 layouts. Validates full content, not partial animation frames.
This is deterministic geometry validation, NOT computer vision/OCR.
"""
from PIL import Image, ImageDraw, ImageFont
from services.animation_engine_v21 import _fit, _table, _type


def check(cue, scale, font_factory=None):
    if not isinstance(cue, dict):
        raise ValueError('V25: сцена не є об’єктом')
    if font_factory is None:
        font_factory = lambda n: ImageFont.truetype('DejaVuSans.ttf', n)
    def face(n):
        return font_factory(max(12, int(round(n * scale))))
    draw = ImageDraw.Draw(Image.new('RGB', (1280, 720)))
    title = str(cue.get('title', '')).strip()
    _fit(draw, title, face, 1110, 57, 36, 20)
    kind = _type(cue)
    if kind == 'table':
        from services.animation_smart_composition_v26 import validate as _v26_validate
        return _v26_validate(cue, scale, font_factory)
        rows = _table(cue)
        if not rows:
            raise ValueError('V25: відсутні рядки таблиці')
        cols = max(map(len, rows))
        row_h = min(74, 440 // len(rows))
        col_w = 1120 // cols
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                try:
                    _fit(draw, value, face, col_w - 24, row_h - 12, 27, 14)
                except ValueError as exc:
                    raise ValueError(f'V25: клітинка таблиці ({r+1}, {c+1}) не вміщується') from exc
        highlight = cue.get('highlight')
        if isinstance(highlight, dict):
            for key, bound in (('row', len(rows)), ('col', cols)):
                val = highlight.get(key, -1)
                if type(val) is not int or val < -1 or val >= bound:
                    raise ValueError(f'V25: highlight.{key} поза таблицею')
    else:
        fields = [(name, str(cue.get(name, ''))) for name in ('formula', 'result')]
        fields = [(name, value) for name, value in fields if value.strip()]
        if not fields:
            fields = [('formula', '')]
        area = (460 - 22 * (len(fields)-1)) // len(fields)
        for name, value in fields:
            try:
                _fit(draw, value, face, 1050, area-26, 51 if name == 'formula' else 41, 18)
            except ValueError as exc:
                raise ValueError(f'V25: блок {name} не вміщується') from exc
    return True
