"""Canonical CRM offer catalog and conservative Ukrainian/Russian intent matcher.

Amounts supplied by the owner are not catalog prices. They are excluded from CRM.
"""
import re

PRODUCTS = [
    ("regression", "Регресія", None, ["регресія", "регрессия", "регрес", "регресійний сеанс", "регрессионный сеанс", "квантова регресія", "квантовая регрессия", "погруження в минуле", "погружение в прошлое"]),
    ("bv_training", "Навчання БВ", None, ["навчання бв", "обучение бв", "навчитися бв", "научиться бв", "вивчити бв", "освоїти бв", "освоить бв", "інструктор бв", "инструктор бв", "навчання божественному вирівнюванню", "обучение божественному выравниванию"]),
    ("numerology_course", "Курс нумерології", None, ["курс нумерології", "курс нумерологии", "навчання нумерології", "обучение нумерологии", "вивчати нумерологію", "изучать нумерологию", "стати нумерологом", "стать нумерологом"]),
    ("divine_flow", "Божественний Потік", None, ["божественний потік", "божественный поток", "бпотік", "б поток", "сеанс потоку", "сеанс потока", "божественного потоку", "божественного потока"]),
    ("mentorship", "Наставництво", None, ["наставництво", "наставничество", "менторство", "менторинг", "особистий супровід", "личное сопровождение", "тримісячний супровід", "трехмесячное сопровождение"]),
    ("ethics_power", "Курс «Етика. Сила»", None, ["етика сила", "этика сила", "курс етика", "курс этика", "етика і сила", "этика и сила"]),
    ("karma_reading", "Кармічний розбір", None, ["карма розбір", "кармічний розбір", "кармический разбор", "розбір карми", "разбор кармы", "аналіз карми", "анализ кармы", "кармічний аналіз"]),
    ("numerology_self", "Нумеролог для себе", None, ["нумеролог для себе", "нумеролог для себя", "нумерологія для себе", "нумерология для себя", "розібрати свою дату народження", "разобрать свою дату рождения"]),
    ("horary_five", "Хорар — 5 питань", None, ["хорар", "хорарна астрологія", "хорарная астрология", "хорарне питання", "хорарный вопрос", "5 питань", "5 вопросов"]),
    ("bv_session", "Сеанс БВ", None, ["сеанс бв", "сеанс божественного вирівнювання", "сеанс божественного выравнивания", "вирівнювання тіла", "выравнивание тела", "пройти бв", "пройти сеанс бв"]),
    ("bv_complex", "Комплекс БВ", None, ["комплекс бв", "комплекс божественного вирівнювання", "комплекс божественного выравнивания", "пакет бв", "пакет сеансів бв", "пакет сеансов бв", "кілька сеансів бв", "несколько сеансов бв"]),
]

def normalize(value):
    return re.sub(r"\s+", " ", str(value).casefold().replace("ё", "е").replace("’", "'").replace("-", " ")).strip()

def matches(text):
    normalized = normalize(text)
    found = []
    for pid, name, price, aliases in PRODUCTS:
        if any(re.search(r"(?<!\w)" + re.escape(normalize(alias)) + r"(?!\w)", normalized)
               for alias in aliases):
            found.append(pid)
    # Never treat generic '5 questions' as horary without horary context.
    if "horary_five" in found and not any(
        re.search(r"(?<!\w)" + re.escape(normalize(a)) + r"(?!\w)", normalized)
        for a in PRODUCTS[8][3] if a not in ("5 питань", "5 вопросов")
    ):
        found.remove("horary_five")
    # Specific BV variants outrank a general session mention.
    if "bv_complex" in found and "bv_session" in found:
        found.remove("bv_session")
    return found

def seed(db):
    from crm_context_memory_v1 import upsert_product
    for pid, name, price, aliases in PRODUCTS:
        upsert_product(db, product_id=pid, name=name,
            description=("Тримісячне наставництво" if pid == "mentorship" else name),
            audience="both", tags=["product:" + pid] + aliases,
            price_minor=None, currency=None)
    return len(PRODUCTS)

if __name__ == "__main__":
    import argparse
    import sqlite3
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(Path(__file__).resolve().parent / "data/crm_v1.sqlite"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.apply:
        db = sqlite3.connect(args.db)
        try:
            print("PRODUCTS SEEDED:", seed(db))
        finally:
            db.close()
    else:
        for pid, name, price, _ in PRODUCTS:
            print(pid, "|", name)
        print("MODE: READ ONLY")
