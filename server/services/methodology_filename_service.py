"""Human-readable methodology names; no AI and no database access."""
# METHODOLOGY_UNIQUE_NAMES_V1
import re
import unicodedata
import uuid
from datetime import datetime, timezone

_ARCANA = {
    1: 'Маг', 2: 'Жриця', 3: 'Імператриця', 4: 'Імператор',
    5: 'Ієрофант', 6: 'Закохані', 7: 'Колісниця', 8: 'Сила',
    9: 'Відлюдник', 10: 'Колесо Фортуни', 11: 'Справедливість',
    12: 'Повішений', 13: 'Смерть', 14: 'Помірність', 15: 'Диявол',
    16: 'Вежа', 17: 'Зірка', 18: 'Місяць', 19: 'Сонце',
    20: 'Суд', 21: 'Світ', 22: 'Дурень',
}

def arcana_from_text(text):
    text = str(text or '')
    patterns = (
        r'(?<!\d)(\d{1,2})\s*(?:[-–—.]\s*)?(?:-?\s*го\s*)?(?:Аркан(?:а|у|ом)?|енергі[яї])\b',
        r'\bАркан(?:а|у|ом)?\s*№?\s*(\d{1,2})(?!\d)',
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            number = int(match.group(1))
            if number in _ARCANA:
                return number, _ARCANA[number]
    return None

# METHODOLOGY_DESCRIPTIVE_TITLE_V2
def effective_title(title, prompt='', content=''):
    """Use meaningful individual titles; replace generic timestamp titles."""
    title = str(title or '').strip()

    generic = (
        not title
        or bool(re.match(
            r'^Методичка\s*[·:—-]?\s*(?:'
            r'Урок\s*\d+\b|'
            r'\d{1,2}[._-]\d{1,2}[._-]\d{4}|'
            r'\d{4}[._-]\d{1,2}[._-]\d{1,2})',
            title, re.I
        ))
        or title.casefold() == 'методичка'
    )

    if not generic:
        return title

    # First prefer the document's actual Markdown heading.
    for raw in str(content or '').splitlines()[:80]:
        m = re.match(r'^#{1,3}\s+(.+?)\s*$', raw.strip())
        if not m:
            continue
        heading = re.sub(r'\*\*(.*?)\*\*', r'\1', m.group(1)).strip()
        if heading and not re.match(
            r'^(Методичка|Зміст|Генерація методички)(?:\s|$)',
            heading, re.I
        ):
            arcana = arcana_from_text(heading)
            if arcana:
                return f'{arcana[0]} ЕНЕРГІЯ — {arcana[1]}'
            return heading[:220]

    arcana = arcana_from_text(prompt)
    if arcana:
        return f'{arcana[0]} ЕНЕРГІЯ — {arcana[1]}'

    return title or 'Методичка'


def filename(title, prompt='', content='', *, revision=None, unique=False):
    name = effective_title(title, prompt, content)
    arcana = arcana_from_text(name) or arcana_from_text(prompt)
    if arcana:
        stem = f'Аркан_{arcana[0]:02d}_{arcana[1]}'
    else:
        stem = name
    stem = unicodedata.normalize('NFC', stem)
    stem = re.sub(r'[^\w\-]+', '_', stem, flags=re.UNICODE).strip('_')[:95] or 'Методичка'
    if revision is not None:
        stem += f'_v{int(revision)}'
    if unique:
        stem += '_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid.uuid4().hex[:8]
    return stem + '.pdf'
