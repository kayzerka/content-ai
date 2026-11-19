"""V27: deterministic, time-aware semantic emphasis without altering source values."""
from copy import deepcopy
import math


def _index(value, limit):
    return type(value) is int and 0 <= value < limit


def _table_rows(cue):
    table = cue.get('table')
    if not isinstance(table, dict):
        return []
    rows = table.get('rows')
    return rows if isinstance(rows, list) and rows and all(isinstance(r, list) for r in rows) else []


def plan(cue, seconds):
    """Return semantic steps. Explicit steps are respected; otherwise use exact table data.

    All highlights are zero-based and never guessed from partial text matches.
    """
    if not isinstance(cue, dict):
        raise ValueError('V27: cue must be an object')
    rows = _table_rows(cue)
    if not rows:
        return []
    columns = max(map(len, rows))
    explicit = cue.get('highlight_steps')
    if explicit is not None:
        if not isinstance(explicit, list) or len(explicit) > 24:
            raise ValueError('V27: invalid highlight_steps')
        result = []
        for step in explicit:
            if not isinstance(step, dict):
                raise ValueError('V27: highlight step must be an object')
            r, c = step.get('row'), step.get('col')
            if not _index(r, len(rows)) or not _index(c, len(rows[r])):
                raise ValueError('V27: highlight step is outside the table')
            at = step.get('at', 0)
            if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at) or not 0 <= at <= 1:
                raise ValueError('V27: highlight step at must be within 0..1')
            result.append({'at': float(at), 'row': r, 'col': c})
        if any(result[i]['at'] > result[i+1]['at'] for i in range(len(result)-1)):
            raise ValueError('V27: highlight steps must be sorted by at')
        return result
    # Existing manually authored highlight always wins.
    hl = cue.get('highlight')
    if isinstance(hl, dict) and _index(hl.get('row'), len(rows)) and _index(hl.get('col'), len(rows[hl['row']])):
        return [{'at': 0.0, 'row': hl['row'], 'col': hl['col']}]
    target = str(cue.get('result', '')).strip()
    matches = [(r, c) for r, row in enumerate(rows) for c, value in enumerate(row) if target and str(value).strip() == target]
    if len(matches) == 1:
        r, c = matches[0]
        return [{'at': 0.0, 'row': r, 'col': c}]
    # No ungrounded semantic guess: reveal the first column, then each data row's last cell.
    if len(rows) < 2 or seconds < 2.0:
        return []
    steps = []
    for r in range(1, min(len(rows), 9)):
        if rows[r]:
            steps.append({'at': (r-1)/max(1, len(rows)-1), 'row': r, 'col': len(rows[r])-1})
    return steps


def emphasis(cue, elapsed, end):
    """Return shallow copy of cue with a transient highlight; never mutate saved plan."""
    if not _table_rows(cue):
        return cue
    start = float(cue.get('start', 0))
    seconds = max(0.001, float(end)-start)
    steps = plan(cue, seconds)
    if not steps:
        return cue
    phase = max(0.0, min(1.0, (float(elapsed)-start)/seconds))
    selected = steps[0]
    for step in steps:
        if phase >= step['at']:
            selected = step
        else:
            break
    result = dict(cue)
    result['highlight'] = {'row': selected['row'], 'col': selected['col']}
    return result


def draw_frame(path, date, cues, active, elapsed, duration, progress, previous):
    if not cues or not 0 <= active < len(cues):
        return previous(path, date, cues, active, elapsed, duration, progress)
    cue = cues[active]
    if not isinstance(cue, dict) or not _table_rows(cue):
        return previous(path, date, cues, active, elapsed, duration, progress)
    end = float(cues[active+1].get('start', duration)) if active+1 < len(cues) else float(duration)
    updated = emphasis(cue, elapsed, end)
    if updated is cue:
        return previous(path, date, cues, active, elapsed, duration, progress)
    local = list(cues)
    local[active] = updated
    return previous(path, date, local, active, elapsed, duration, progress)
