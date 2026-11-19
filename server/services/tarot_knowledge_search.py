
import json
import re
from functools import lru_cache
from pathlib import Path

INDEX = (
    Path(__file__).resolve().parents[2]
    / "info_Baza_Taro"
    / "chrzanowska_expert_module"
    / "tarot_search_index.json"
)

STOP = {
    "для", "який", "яка", "яке", "які",
    "про", "цей", "ця", "це", "того",
    "урок", "лекція", "тема", "курс",
    "таро", "карти", "карта",
    "the", "and", "with",
}

@lru_cache(maxsize=1)
def load_pages():
    if not INDEX.is_file():
        return []
    data = json.loads(INDEX.read_text(encoding="utf-8"))
    return data.get("pages", [])

def words(text):
    return [
        w for w in re.findall(r"[^\W\d_]{3,}", text.lower())
        if w not in STOP
    ]

# ARCANA_AWARE_SEARCH_V1
# Each tuple: number, Ukrainian, Russian, English; matching uses word boundaries.
ARCANA = (
    (0, ('дурень', 'блазень', 'шут', 'дурак', 'fool')),
    (1, ('маг', 'волшебник', 'фокусник', 'magician')),
    (2, ('верховна жриця', 'жриця', 'верховная жрица', 'high priestess', 'priestess')),
    (3, ('імператриця', 'императрица', 'empress')),
    (4, ('імператор', 'император', 'emperor')),
    (5, ('ієрофант', 'иерофант', 'жрець', 'жрец', 'hierophant', 'папа')),
    (6, ('закохані', 'влюбленные', 'lovers')),
    (7, ('колісниця', 'колесница', 'chariot')),
    (8, ('сила', 'strength', 'справедливість', 'справедливость', 'justice')),
    (9, ('відлюдник', 'отшельник', 'hermit')),
    (10, ('колесо фортуни', 'колесо судьбы', 'wheel of fortune')),
    (11, ('справедливість', 'справедливость', 'justice', 'сила', 'strength')),
    (12, ('повішений', 'повешенный', 'hanged man')),
    (13, ('смерть', 'death')),
    (14, ('помірність', 'умеренность', 'temperance')),
    (15, ('диявол', 'дьявол', 'devil')),
    (16, ('вежа', 'башня', 'tower')),
    (17, ('зірка', 'звезда', 'star')),
    (18, ('місяць', 'луна', 'moon')),
    (19, ('сонце', 'солнце', 'sun')),
    (20, ('суд', 'страшний суд', 'страшный суд', 'judgement', 'judgment')),
    (21, ('світ', 'мир', 'world')),
)
# Tarot traditions interchange the numbers for Strength and Justice.
# We therefore do NOT infer an arcana from those ambiguous names alone.
_AMBIGUOUS = {'сила', 'strength', 'справедливість', 'справедливость', 'justice',
              'мир', 'світ', 'world', 'суд', 'death', 'смерть', 'moon', 'sun',
              'star', 'tower', 'папа'}
_ROMANS = ('0', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX',
           'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI', 'XVII', 'XVIII',
           'XIX', 'XX', 'XXI')


def _phrase_regex(phrase):
    return re.compile(r'(?<!\w)' + r'\s+'.join(re.escape(p) for p in phrase.split()) + r'(?!\w)', re.I)


def _arcana_number(query):
    # Require the word "arcana" beside a number, to avoid mistaking lesson numbers.
    explicit = re.search(r'(?<!\w)(?:аркан(?:а|у|ом|и|ів)?|arcana|arcanum)\s*'
                         r'(?:№\s*)?(\d{1,2}|XXI|XX|XIX|XVIII|XVII|XVI|XV|XIV|XIII|XII|XI|IX|VIII|VII|VI|IV|III|II|X|V|I)(?!\w)', query, re.I)
    if not explicit:
        explicit = re.search(r'(?<!\w)(\d{1,2}|XXI|XX|XIX|XVIII|XVII|XVI|XV|XIV|XIII|XII|XI|IX|VIII|VII|VI|IV|III|II|X|V|I)\s*'
                             r'(?:-?\s*)(?:й|ий|го|ого)?\s*(?:аркан|arcana)(?!\w)', query, re.I)
    if explicit:
        val = explicit.group(1).upper()
        num = int(val) if val.isdigit() else _ROMANS.index(val)
        return num if 0 <= num <= 21 else None
    return None


def _detect_arcana(query):
    number = _arcana_number(query)
    if number is not None:
        return number
    # Use the beginning of the user query first. Later body text can mention other cards.
    beginning = query[:450]
    for number, aliases in ARCANA:
        for alias in aliases:
            if alias in _AMBIGUOUS:
                continue
            if _phrase_regex(alias).search(beginning):
                return number
    return None


def _aliases(number):
    aliases = list(ARCANA[number][1])
    if number == 1:
        aliases += ['the magician', '1 аркан', 'аркан 1', 'i аркан', 'аркан i',
                    'первый аркан', 'перший аркан']
    else:
        aliases += [f'{number} аркан', f'аркан {number}',
                    f'{_ROMANS[number].lower()} аркан', f'аркан {_ROMANS[number].lower()}']
    return aliases


def _best_window(content, patterns, length):
    # Choose an excerpt around the strongest alias hit, rather than the first
    # occurrence of a generic word from the full prompt.
    hits = []
    for pattern in patterns:
        for match in list(pattern.finditer(content))[:30]:
            hits.append(match.start())
    if not hits:
        return content[:length]
    best = min(hits, key=lambda pos: abs(pos - min(hits)))
    start = max(0, best - min(350, length // 5))
    return content[start:start + length]


def search_tarot_knowledge(query, limit=6, max_chars=12000):
    terms = set(words(query))
    arcana = _detect_arcana(query)
    if not terms and arcana is None:
        return []
    patterns = [_phrase_regex(alias) for alias in _aliases(arcana)] if arcana is not None else []
    ranked = []
    seen = set()
    for page in load_pages():
        content = str(page.get('text') or '').strip()
        if not content:
            continue
        tokens = words(content)
        if not tokens:
            continue
        # Preserve existing lexical relevance for non-Arcana queries.
        base = sum(min(tokens.count(term), 8) for term in terms)
        hits = sum(min(len(p.findall(content)), 6) for p in patterns)
        if arcana is not None:
            if not hits:
                continue  # Avoid unrelated cards even when prompt words overlap.
            score = 100 * hits + min(base, 30)
        else:
            if base <= 0:
                continue
            score = base
        source = str(page.get('source', ''))
        page_no = page.get('page', '')
        key = (source, str(page_no), content[:100])
        if key in seen:
            continue
        seen.add(key)
        ranked.append((score, page, patterns))
    ranked.sort(key=lambda item: item[0], reverse=True)
    results = []
    remaining = max_chars
    for score, page, hit_patterns in ranked:
        if len(results) >= limit or remaining <= 0:
            break
        content = str(page['text']).strip()
        length = min(2400, remaining)
        if hit_patterns:
            excerpt = _best_window(content, hit_patterns, length)
        else:
            lower = content.lower()
            positions = [lower.find(term) for term in terms if lower.find(term) >= 0]
            pos = min(positions) if positions else 0
            excerpt = content[max(0, pos - 500):][:length]
        if not excerpt.strip():
            continue
        results.append({'source': page.get('source', ''), 'page': page.get('page', ''),
                        'score': score, 'text': excerpt})
        remaining -= len(excerpt)
    return results

def tarot_context(query):
    matches = search_tarot_knowledge(query)
    if not matches:
        return ""

    blocks = [
        "МАТЕРІАЛИ З ЛОКАЛЬНОЇ БАЗИ ТАРО:",
        "Використовуй наведені джерела, коли вони стосуються завдання.",
        "Не приписуй книзі твердження, яких немає у фрагментах.",
    ]

    for item in matches:
        blocks.append(
            f"Джерело: {item['source']}, PDF-сторінка {item['page']}\\n"
            f"{item['text']}"
        )

    return "\\n\\n".join(blocks)

# CHRZANOWSKA_PROD_CONNECTOR_V1
# Preserve existing JSON-index retrieval, augment with new SQLite OCR evidence.
_original_tarot_context_v1 = tarot_context

def tarot_context(query):
    original = _original_tarot_context_v1(query)
    try:
        import sys
        sys.path.insert(
            0,
            str(Path(__file__).resolve().parents[2] / "info_Baza_Taro")
        )
        from chrzanowska_expert_module import ChrzanowskaExpert
        expert = ChrzanowskaExpert()
        evidence = expert.search(query, limit=3)["results"]
    except Exception:
        # Existing production search remains available if SQLite fails.
        return original
    if not evidence:
        return original
    blocks = [
        "ДОДАТКОВІ ФРАГМЕНТИ КНИГИ ХШАНОВСЬКОЇ (OCR; PDF-сторінки зазначено):",
        "Це текст джерела, а не підтвердження конкретної комбінації карт. Не вигадуй відповідності."
    ]
    for item in evidence:
        blocks.append(f"PDF-сторінка {item['pdf_page']}: {item['snippet']}")
    return (original + "\n\n" if original else "") + "\n".join(blocks)
