"""Reference for the 22 Arcana, scoped to methodology generation only.
The reference supplies source claims; author style is handled elsewhere.
"""
import json
import re
from pathlib import Path

_SOURCE = Path(__file__).resolve().parents[1] / 'resources' / 'arcana' / 'arcana_reference_22.json'

# Common name variants, but never infer an Arcana solely from a generic number.
_ALIASES = {
    1: ('маг', 'чарівник'), 2: ('жриця', 'верховна жриця'),
    3: ('імператриця',), 4: ('імператор',), 5: ('жрець', 'ієрофант'),
    6: ('закохані',), 7: ('колісниця',), 8: ('справедливість',),
    9: ('відлюдник',), 10: ('колесо фортуни',), 11: ('сила',),
    12: ('повішений',), 13: ('смерть',), 14: ('помірність',),
    15: ('диявол',), 16: ('вежа',), 17: ('зірка',), 18: ('місяць',),
    19: ('сонце',), 20: ('суд', 'страшний суд'), 21: ('світ',),
    22: ('дурень', 'блазень'),
}


def _names(text):
    text = str(text or '').casefold()
    hits = set()
    for number, aliases in _ALIASES.items():
        for alias in aliases:
            # Exact whole-word/phrase matching, not substring matching.
            if re.search(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', text):
                hits.add(number)
    for m in re.finditer(r'(?<!\w)(?:аркан(?:а|у|ом|и)?\s*(?:№\s*)?(\d{1,2})|(\d{1,2})\s*[-–.]?\s*(?:й|ий|го)?\s*аркан)(?!\w)', text):
        n = int(m.group(1) or m.group(2))
        if 1 <= n <= 22:
            hits.add(n)
    return hits


# ARCANA_EXPLICIT_PRIMARY_V2
# Explicitly declared primary Arcana overrides comparative mentions only.
def _primary_arcana(text):
    """Resolve explicit primary Arcana, never using comparative headings first."""
    text = str(text or '')

    def choose(patterns):
        found = set()
        for pattern in patterns:
            for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.MULTILINE):
                n = int(match.group(1))
                if 1 <= n <= 22:
                    found.add(n)
        if len(found) > 1:
            raise ValueError('Суперечливі вказівки основного Аркана: ' + ', '.join(map(str, sorted(found))))
        return next(iter(found)) if found else None

    # Priority 1: explicit main/target declaration, including "11, Сила".
    n = choose((
        r'основн(?:ий|ого|ому)\s+аркан(?:\s+для\s+генерац(?:ії|iї))?\s*[-–—:=№]*\s*(\d{1,2})(?!\d)',
        r'головн(?:ий|ого|ому)\s+аркан\s*[-–—:=№]*\s*(\d{1,2})(?!\d)',
        r'аркан\s+для\s+генерац(?:ії|iї)\s*[-–—:=№]*\s*(\d{1,2})(?!\d)',
    ))
    if n is not None:
        return n

    # Priority 2: direct request. Comparative lists are not requests.
    n = choose((
        r'(?:створи|напиши|згенеруй|підготуй|розкрий)\b[^\n]{0,180}?\b(?:для|про|на\s+тему)\s*(?:[«"*\s]*)?(\d{1,2})\s*(?:[-–—]?\s*)?(?:аркан\w*|енергі\w*)',
        r'(?:створи|напиши|згенеруй|підготуй|розкрий)\b[^\n]{0,180}?\b(?:для|про|на\s+тему)\s*(?:аркан\w*|енергі\w*)\s*(?:№\s*)?(\d{1,2})(?!\d)',
        r'використовуй\s+(?:reference\s+)?саме\s*(\d{1,2})\s*(?:аркан\w*|енергі\w*)',
    ))
    if n is not None:
        return n

    # Priority 3: heading, but only when unique across the prompt.
    return choose((
        r'^\s*(?:#{1,4}\s*)?(\d{1,2})\s*(?:аркан\w*|енергі\w*)\s*[-–—:]\s*',
    ))


def _select(context):
    # ARCANA_ROUTING_FIX_V1 + ARCANA_EXPLICIT_PRIMARY_V2
    if context:
        n = _primary_arcana(context[0])
        if n is not None:
            return n
    for index, item in enumerate(context):
        hits = _names(item)
        if len(hits) == 1:
            return next(iter(hits))
        if len(hits) > 1:
            if index == 0:
                raise ValueError("Запит містить кілька Арканів. Укажіть один Аркан.")
            return None
    return None


def append_arcana_reference(user_prompt, *, context, partial=False):
    base = str(user_prompt or '')
    n = _select(context)
    if n is None:
        return base
    try:
        payload = json.loads(_SOURCE.read_text(encoding='utf-8'))
        entries = payload['arcana']
        matches = [a for a in entries if int(a.get('number', -1)) == n]
        if len(matches) != 1:
            raise RuntimeError(f"Reference для Аркана {n} відсутній або неоднозначний")
        a = matches[0]
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"Не вдалося прочитати Reference для Аркана {n}: {exc}") from exc
    if 'ARCANA_REFERENCE_22_V1' in base:
        return base
    parts = [
        '\n\n--- ARCANA_REFERENCE_22_V1 ---',
        'ДЖЕРЕЛО ДЛЯ ЗМІСТУ: наведений нижче запис із навчальних PDF.',
        'Це описи в межах навчальної нумерологічної системи, а не встановлені наукові або медичні факти.',
        'Використовуй його як головне джерело рис цього Аркана. Не вигадуй характеристик, не змінюй плюс на мінус, не губи окремих пунктів.',
        'Не переносити сюди характеристики інших Арканів, навіть якщо вони є в локальній базі.',
        # ARCANA_DEPTH_AND_SOURCE_V1
        'ОБОВ’ЯЗКОВО: кожен окремий рядок блоку УСІ ПЛЮСОВІ РИСИ та кожен рядок блоку УСІ МІНУСОВІ РИСИ має бути явно розкритий у відповідному розділі. Не пропускай і не замінюй риси загальною символікою Таро.',
        'Для кожної вихідної риси спочатку наведи її оригінальне формулювання як жирний підзаголовок пункту, потім дай 3–5 змістовних речень: значення, спостережуваний прояв у поведінці, обережний приклад із повсякденного життя. Приклад є ілюстрацією риси, а не новою рисою чи гарантованим прогнозом.',
        'Якщо у Reference 8 позитивних та 9 негативних окремих рядків, розкрий усі 8 і всі 9. Для іншого Аркана кількість визначай лише його Reference. Таблиця не замінює пояснень.',
        'Перед відповіддю звір кожен рядок Reference з відповідним пунктом розділів 4 і 5. Якщо пункт відсутній — доповни його. Не виводь контрольний список.',
        'Не згадуй автора стилістичного модуля, назви внутрішніх модулів чи назву файлу Reference у готовій методичці.',
        f"АРКАН: {a['title']}",
        f"КЛЮЧОВІ ПОНЯТТЯ: {a['keywords']}",
        f"ЗАГАЛЬНИЙ ОПИС: {a['description']}",
        f"УСІ ПЛЮСОВІ РИСИ:\n{a['plus']}",
        f"УСІ МІНУСОВІ РИСИ:\n{a['minus']}",
    ]
    if partial:
        parts.append('РЕЖИМ РЕДАГУВАННЯ: збережи межі запитаного редагування; не додавай сім розділів, якщо змінюється лише фрагмент.')
    else:
        # ARCANA_ROUTING_FIX_V1: methodology rules are supplied via system role.
        pass
    parts.append('--- END ARCANA_REFERENCE_22_V1 ---')
    return base + '\n\n' + '\n'.join(parts)


def arcana_methodology_system_rules(*, partial=False):
    """Return methodology system instructions only for whole-document generation."""
    if partial:
        return ""
    path = Path(__file__).resolve().parents[1] / 'resources' / 'arcana' / 'ARCANA_METHODOLOGY_SYSTEM_V1.md'
    try:
        return path.read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(f"Не вдалося завантажити системний промпт методички: {exc}") from exc
