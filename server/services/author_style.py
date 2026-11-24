"""Single source of truth for the existing author voice rules.

Style controls presentation only. Source facts, format, safety and explicit user
instructions retain precedence. Never inject reference examples here.
"""
from pathlib import Path

_STYLE_FILE = Path(__file__).resolve().parents[1] / "resources" / "dasha" / "DASHA_CONTENT_GENERATION_SYSTEM_V1.md"
_STYLE_MARKER = "DASHA CONTENT GENERATION SYSTEM V1"



_CRM_DIALOGUE = """
РЕЖИМ CRM_DIALOGUE — особисте листування, не пост і не урок.
Пиши коротко, прямо, тепло, від першої особи жіночого роду. Для існуючого контакту почни з «Привіт!» і одного доречного питання або короткого приводу звернення. Не представляйся повторно. Не починай з визначення продукту, якщо людина його не просила. Не припускай, що контакт уже цікавився продуктом. Не переходь автоматично на ти: збережи форму звернення з історії, інакше використовуй нейтральне формулювання або ви. Не повторюй привітання. Відповідай на конкретну репліку, а не переказуй всю картку продукту. Один природний крок за повідомлення; без лекцій, рекламних списків і шаблонних запитань про найважливіші потреби. Емодзі необов'язкові. Не вигадуй особисті факти або попередні розмови. Якщо питають про AI, чесно поясни його роль. Збережи всі правила фактів, бронювання, ціни та JSON-контракту.
Приклади конструкцій (редакційні, не цитати Дарії): «Привіт! Хочу розповісти про формат роботи з хораром. Цікаво?»; «Так, це питання теж можна розглянути.»; «На який день вам було б зручно?»; «Хвилинку, перевірю свій графік.» Не копіюй їх механічно.
"""

def apply_author_style(system_prompt: str, *, content_type: str = "text") -> str:
    base = str(system_prompt or "")
    if content_type == "crm_dialogue":
        profile = _STYLE_FILE.with_name("DASHA_CRM_DIALOGUE_STYLE_V1.md")
        try:
            crm_style = profile.read_text(encoding="utf-8").strip()
        except OSError:
            crm_style = ""
        return base + "\n\n" + _CRM_DIALOGUE + "\n\n" + crm_style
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
    return base + ("" if already_included else "\n\n" + style) + rules + (_CRM_DIALOGUE if content_type == "crm_dialogue" else "")
