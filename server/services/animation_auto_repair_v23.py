"""Content AI V23: lossless deterministic scene splitting before V22 validation."""
import math
import re

MAX_SCENES = 40
MIN_SECONDS = 1.25


def _chunks(text, limit):
    text = str(text or '')
    if len(text) <= limit:
        return [text]
    pieces = []
    for paragraph in text.splitlines(keepends=True):
        if len(paragraph) <= limit:
            pieces.append(paragraph)
            continue
        words = re.findall(r'\S+\s*|\s+', paragraph)
        current = ''
        for word in words:
            if len(word) > limit:
                if current:
                    pieces.append(current); current = ''
                pieces.extend(word[i:i+limit] for i in range(0, len(word), limit))
            elif len(current) + len(word) > limit:
                pieces.append(current); current = word
            else:
                current += word
        if current: pieces.append(current)
    result = []; current = ''
    for piece in pieces:
        if len(current) + len(piece) > limit and current:
            result.append(current); current = ''
        current += piece
    if current: result.append(current)
    assert ''.join(result) == text
    return result


def _split(cue):
    """Split only overflow; never invent or modify content of any individual field."""
    formula = _chunks(cue.get('formula', ''), 620)
    result = _chunks(cue.get('result', ''), 320)
    table = cue.get('table')
    tables = [None]
    if isinstance(table, dict) and isinstance(table.get('rows'), list) and len(table['rows']) > 8:
        rows = table['rows']
        # Preserve all rows in their original order, no header duplication.
        tables = [{'rows': rows[i:i+8]} for i in range(0, len(rows), 8)]
    elif table is not None:
        tables = [table]
    count = max(len(formula), len(result), len(tables))
    out = []
    for index in range(count):
        part = dict(cue)
        part['formula'] = formula[index] if index < len(formula) else ''
        part['result'] = result[index] if index < len(result) else ''
        if len(tables) > 1:
            part['table'] = tables[index] if index < len(tables) else None
            # Row-specific highlight is recalculated only if its row falls in this chunk.
            highlight = cue.get('highlight')
            if isinstance(highlight, dict) and isinstance(highlight.get('row'), int) and not isinstance(highlight['row'], bool):
                row = highlight['row'] - index * 8
                if index < len(tables) and 0 <= row < len(tables[index]['rows']):
                    part['highlight'] = {**highlight, 'row': row}
                else:
                    part['highlight'] = {'row': -1, 'col': -1}
        out.append(part)
    return out


def repair(cues, duration):
    """Return new cues; fail safely when source timing cannot fit all required scenes."""
    if not isinstance(cues, list) or not 1 <= len(cues) <= MAX_SCENES:
        raise ValueError('V23: потрібна кількість сцен 1–40')
    duration = float(duration)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('V23: некоректна тривалість аудіо')
    output = []
    for i, cue in enumerate(cues):
        if not isinstance(cue, dict):
            raise ValueError('V23: некоректний формат сцени')
        try:
            start = float(cue['start'])
            end = float(cues[i+1]['start']) if i+1 < len(cues) else duration
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f'V23: сцена {i+1}: час start або наступний start відсутній чи не є числом') from exc
        # Only tolerate a sub-millisecond overshoot caused by decimal rounding.
        # Do not reorder, stretch, or merge scenes: doing so could desync narration.
        if math.isfinite(end) and duration < end <= duration + 0.001:
            end = duration
        if not all(math.isfinite(x) for x in (start, end)) or start < 0 or end > duration or end <= start:
            reason = ('час наступної сцени не більший за поточний' if end <= start
                      else 'час виходить за межі аудіо' if start < 0 or end > duration
                      else 'нечисловий або нескінченний час')
            raise ValueError(
                f'V23: некоректний час сцени {i+1}: start={start:.6f} с, '
                f'end={end:.6f} с, audio_duration={duration:.6f} с; {reason}. '
                'AI-план потрібно виправити; існуючий plan.json не змінено.'
            )
        parts = _split(cue)
        span = end - start
        if span + 1e-7 < len(parts) * MIN_SECONDS:
            raise ValueError(f'V23: сцена {i+1} має {len(parts)} блоків, але лише {span:.1f} с аудіо. Неможливо розділити без порушення синхронізації.')
        for j, part in enumerate(parts):
            part['start'] = round(start + span*j/len(parts), 3)
            output.append(part)
    if len(output) > MAX_SCENES:
        raise ValueError(f'V23: після розділення {len(output)} сцен (максимум {MAX_SCENES}); потрібен інший монтаж')
    return output
