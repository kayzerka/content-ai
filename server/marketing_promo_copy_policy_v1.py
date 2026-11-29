"""Keep editorial metadata out of customer-facing promotional copy."""
import re

# Only structural markers at the beginning of a line. Do not remove ordinary
# uses of these words inside a sentence or a legitimate product name.
_FORMAT = re.compile(r"^\s*(?:[-*#>]+\s*)?\**(?:серія|серия|сері[яї]|формат)\s+(?:stories|story|reels?|стор[іи]с|р[іи]лс|пост[іо]в|публікацій)\b", re.I)
_LABEL = re.compile(r"^\s*(?:[-*#>]+\s*)?\**(?:заголовок|підзаголовок|хук|hook|cta|заклик до дії|headline|subtitle|текст (?:посту|публікації|на екрані)|опис (?:посту|публікації))\s*\**\s*[:：]\s*\**\s*", re.I)
_INTERNAL = re.compile(r"^\s*(?:[-*#>]+\s*)?\**(?:назва кампанії|назва матеріалу|назва заголовка|тема(?: матеріалу| публікації| посту)?|topic|campaign title|internal notes?|службов[аі] (?:інформація|примітки)|внутрішн[яі] (?:інформація|примітки)|ціль кампанії|мета кампанії|цільова аудиторія|етап воронки|сценарій|кадр\s*\d+|слайд\s*\d+|день\s*\d+)\s*\**\s*(?:[:：]|$)", re.I)
_HEADING_ONLY = re.compile(r"^\s*(?:[-*#>]+\s*)?\**(?:заголовок|підзаголовок|хук|hook|cta|headline|subtitle|заклик до дії)\**\s*$", re.I)

PUBLIC_COPY_RULES = (
    "Публічний промоматеріал містить лише дослівний текст, який має прочитати або почути клієнт. "
    "Не друкуй службові назви полів, рубрики, назви кампаній, внутрішню тему topic, дату, формат, мету, "
    "аудиторію, етап воронки, номери кадрів і технічні вказівки. "
    "Заборонені видимі мітки «Заголовок:», «Підзаголовок:», «Hook:», «CTA:», "
    "«Серія Stories:», «Сценарій:», «Кадр 1:». Не додавай їх навіть у Markdown. "
    "Сам рекламний заголовок, змістовне питання, справжня назва продукту за потреби та заклик до дії дозволені; "
    "пиши їх без службових підписів. Не повторюй hook під виглядом підзаголовка. "
    "Тема topic є внутрішнім редакційним описом і не копіюється у видимий текст. "
    "Наприклад, замість «Заголовок: Скільки питань залишилися без відповіді?» "
    "пиши лише «Скільки питань залишилися без відповіді?»."
)

def normalize_metadata(value):
    return " ".join(str(value or "").split()).casefold()

def clean_public_copy(value, *, internal_values=()):
    """Strip known metadata and field labels without inventing replacement copy."""
    if not isinstance(value, str):
        return ""
    internal = {normalize_metadata(v) for v in internal_values if normalize_metadata(v)}
    result = []
    for line in value.splitlines():
        if _FORMAT.match(line) or _INTERNAL.match(line) or _HEADING_ONLY.match(line):
            continue
        line = _LABEL.sub("", line)
        if _FORMAT.match(line) or _INTERNAL.match(line) or normalize_metadata(line) in internal:
            continue
        result.append(line)
    return "\n".join(result).strip()
