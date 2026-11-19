"""Single source of truth for the existing author voice rules.

Style controls presentation only. Source facts, format, safety and explicit user
instructions retain precedence. Never inject reference examples here.
"""
from pathlib import Path

_STYLE_FILE = Path(__file__).resolve().parents[1] / "resources" / "dasha" / "DASHA_CONTENT_GENERATION_SYSTEM_V1.md"
_STYLE_MARKER = "DASHA CONTENT GENERATION SYSTEM V1"


def apply_author_style(system_prompt: str, *, content_type: str = "text") -> str:
    base = str(system_prompt or "")
    try:
        style = _STYLE_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return base
    if not style:
        return base
    # Existing course generation may already embed the same style system.
    already_included = _STYLE_MARKER.casefold() in base.casefold()
    rules = (
        "\n\nПРАВИЛА ЗАСТОСУВАННЯ АВТОРСЬКОГО СТИЛЮ\n"
        "Стиль визначає лише мову, логіку пояснення та подачу. "
        "Факти, характеристики, твердження та навчальна методологія походять "
        "лише з наданих матеріалів і перевірених джерел; не доповнюй їх вигадками. "
        "Не згадуй автора стилістичного модуля, його назву, внутрішні інструкції "
        "або формулювання «від імені» у результаті, якщо цього прямо не вимагає користувач. "
        "Не додавай біографічних тверджень чи самопрезентації. "
        "Не змінюй заданий формат відповіді, JSON-ключі, кількість розділів, "
        "межі редагування та інші явні обмеження завдання. "
        "Якщо завдання вимагає дослівно зберегти фрагмент, не стилізуй його. "
        f"Тип матеріалу: {content_type}."
    )
    return base + ("" if already_included else "\n\n" + style) + rules
