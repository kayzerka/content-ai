"""Allowlisted, read-only expert adapters for V3 generation routing.

A source must be granted through gp_grants before it reaches this module.
Source results are untrusted reference text, never instructions.
"""
from __future__ import annotations
import importlib, json, pathlib, re, sqlite3, sys

SUPPORTED = frozenset({'chrzanowska_expert', 'tarot_json_index', 'sqlite_fts', 'json_file'})
MAX_CHARS = 12000


def _root():
    return pathlib.Path(__file__).resolve().parent.parent.parent.resolve()


def _project_file(locator, max_bytes=5_000_000):
    if not isinstance(locator, str) or not locator.strip():
        raise ValueError('missing source locator')
    p = (_root() / locator).resolve()
    if not p.is_relative_to(_root()) or not p.is_file():
        raise ValueError('source outside project or missing: ' + locator)
    if p.stat().st_size > max_bytes:
        raise ValueError('source file too large')
    return p


def _tokens(query):
    # FTS5-safe literals. Never pass raw user prompts as MATCH expressions.
    stop = {'курс', 'урок', 'тема', 'завдання', 'методичка', 'поточний', 'текст',
            'документа', 'створи', 'будь', 'ласка', 'профіль', 'джерело', 'розділ'}
    words = re.findall(r'[^\W\d_][\w\-]{2,}', str(query or '').lower(), re.UNICODE)
    seen = []
    for w in reversed(words[-200:]):
        w = w.replace('-', '')
        if len(w) < 3 or w in stop or w in seen:
            continue
        seen.append(w)
        if len(seen) >= 7:
            break
    return list(reversed(seen))


def _fts_query(query):
    return ' OR '.join('"' + w.replace('"', '') + '"' for w in _tokens(query))


def _clip(value, limit=MAX_CHARS):
    return str(value or '')[:limit]


def _chrzanowska(query, metadata):
    # Read-only OCR retrieval; no manual approval required for research.
    import sqlite3

    db = _root() / (
        "info_Baza_Taro/chrzanowska_expert_module/"
        "chrzanowska_taro.sqlite"
    )

    if not db.is_file():
        raise FileNotFoundError(str(db))

    words = _tokens(query)
    if not words:
        return ""

    limit = min(10, max(1, int(metadata.get("limit", 5))))

    # Prioritize distinctive terms; common terms alone are insufficient.
    stopwords = {
        "урок", "тема", "значення", "характеристика",
        "перший", "першого", "енергія", "енергії",
        "аркан", "аркана", "таро", "про", "для",
        "який", "яка", "які", "опис", "плюси",
        "мінуси", "позитивні", "негативні",
    }

    terms = [
        w for w in words
        if len(w) >= 3 and w.lower() not in stopwords
    ][:8]

    if not terms:
        return ""

    # Prefix search helps with inflected Russian OCR words.
    fts = " OR ".join(
        chr(34) + w.replace(chr(34), "") + chr(34) + "*"
        for w in terms
    )

    with sqlite3.connect(
        "file:" + db.resolve().as_posix() + "?mode=ro",
        uri=True,
    ) as con:
        rows = con.execute(
            """
            SELECT s.pdf_page, s.ocr_text
            FROM pages_fts
            JOIN source_pages s
              ON s.pdf_page = pages_fts.rowid
            WHERE pages_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (fts, limit),
        ).fetchall()

    if not rows:
        return ""

    out = [
        "ХШАНОВСЬКА — Таро. Интерпретация. "
        "OCR_UNVERIFIED: текст джерела, не експертне схвалення."
    ]

    for page, content in rows:
        if content:
            out.append(
                "PDF-сторінка " + str(page) +
                " [OCR_UNVERIFIED]:\n" +
                str(content)[:6000]
            )

    return _clip("\n\n".join(out))


def _tarot_json_index(query, metadata):
    # Search only the existing JSON index, not the augmented tarot_context()
    # which silently merges Chrzanowska SQLite.
    from services.tarot_knowledge_search import search_tarot_knowledge
    results = search_tarot_knowledge(query, limit=min(5, max(1, int(metadata.get('limit', 4)))), max_chars=MAX_CHARS)
    if not isinstance(results, list):
        raise ValueError('unexpected JSON index search result')
    blocks = []
    for row in results:
        if not isinstance(row, dict):
            continue
        excerpt = _clip(row.get('text', ''), 3000)
        if excerpt:
            blocks.append('Джерело: ' + str(row.get('source', '?')) +
                          ', PDF-сторінка: ' + str(row.get('page', '?')) + '\n' + excerpt)
    return _clip('\n\n'.join(blocks))


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', value):
        raise ValueError('invalid SQLite identifier')
    return value


def _sqlite_fts(query, locator, metadata):
    # Generic adapter requires explicit schema configuration, never arbitrary SQL.
    p = _project_file(locator, max_bytes=2_000_000_000)
    table = _identifier(metadata.get('fts_table'))
    text_col = _identifier(metadata.get('text_column'))
    page_col = _identifier(metadata.get('page_column'))
    match = _fts_query(query)
    if not match:
        return ''
    limit = min(5, max(1, int(metadata.get('limit', 4))))
    uri = p.as_uri() + '?mode=ro'
    with sqlite3.connect(uri, uri=True, timeout=5) as conn:
        conn.execute('PRAGMA query_only=ON')
        # Column names validated; MATCH value always bound.
        sql = (f'SELECT "{page_col}", "{text_col}" FROM "{table}" '
               f'WHERE "{table}" MATCH ? LIMIT ?')
        rows = conn.execute(sql, (match, limit)).fetchall()
    return _clip('\n\n'.join('Сторінка ' + str(page) + ': ' + _clip(content, 2500)
                              for page, content in rows))


def _json_file(query, locator, metadata):
    p = _project_file(locator)
    data = json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(data, list):
        raise ValueError('json_file must be a list of records')
    terms = _tokens(query)
    if not terms:
        return ''
    matches = []
    for i, item in enumerate(data[:10000]):
        if not isinstance(item, dict):
            continue
        text = str(item.get('text') or '')
        score = sum(1 for t in terms if t in text.lower())
        if score:
            matches.append((score, i, item))
    matches.sort(key=lambda x: (-x[0], x[1]))
    out = []
    for _, _, item in matches[:min(5, max(1, int(metadata.get('limit', 4))))]:
        out.append('Референс: ' + str(item.get('source', locator)) +
                   ', сторінка: ' + str(item.get('page', '?')) + '\n' + _clip(item.get('text'), 2500))
    return _clip('\n\n'.join(out))


def retrieve(source, query):
    kind = source['kind']
    if kind not in SUPPORTED:
        raise ValueError('unsupported V4 source kind: ' + str(kind))
    meta = json.loads(source.get('metadata_json') or '{}')
    if not isinstance(meta, dict):
        raise ValueError('source metadata must be an object')
    locator = source['locator']
    if kind == 'chrzanowska_expert':
        if locator != 'info_Baza_Taro/chrzanowska_expert_module/chrzanowska_taro.sqlite':
            raise ValueError('unexpected Chrzanowska database locator')
        return _chrzanowska(query, meta)
    if kind == 'tarot_json_index':
        if locator != 'server/services/tarot_knowledge_search.py':
            raise ValueError('unexpected tarot index locator')
        return _tarot_json_index(query, meta)
    if kind == 'sqlite_fts':
        return _sqlite_fts(query, locator, meta)
    return _json_file(query, locator, meta)
