"""Starter catalog for Product Promotion V1.

Product names/prices supplied by the owner. Descriptions are DRAFTS awaiting review.
No messaging, no AI calls, no activation of offers.
"""
import argparse
import sqlite3
from pathlib import Path

HIGH = [
 ("regression", "Регресія", 25000, 30000, "Індивідуальна регресійна сесія; формат, тривалість та метод уточнюються.", "Для клієнтів, які цікавляться самодослідженням та осмисленням власного досвіду.", "Персональний формат; можливість обговорити запит.", "Не гарантувати терапевтичного ефекту; не замінює медичну чи психологічну допомогу."),
 ("bv_training", "Навчання БВ", 55000, 55000, "Навчальна програма з практики БВ; зміст, сертифікація і тривалість уточнюються.", "Для тих, хто хоче вивчати практику БВ.", "Навчальний формат та можливість поставити питання викладачу.", "Не заявляти про професійну акредитацію без підтвердження."),
 ("numerology_course", "Курс нумерології", 60000, 60000, "Навчальний курс нумерології; програма й формат уточнюються.", "Для охочих системно вивчати нумерологічні підходи.", "Структуроване навчання за програмою, що потребує підтвердження.", "Не подавати нумерологію як науково підтверджений спосіб прогнозування."),
 ("bpotik", "БПотік", 15000, 15000, "Продукт «БПотік»; точний зміст і формат потребують опису власника.", "Запити клієнтів ще не визначено.", "Переваги потребують підтвердження.", "Не рекомендувати автоматично до затвердження опису."),
 ("mentorship_3m", "Наставництво — 3 місяці", 60000, 60000, "Тримісячна програма наставництва; теми, обсяг підтримки та графік уточнюються.", "Для клієнтів, які запитують триваліший супровід.", "Тривалість роботи — три місяці; інші умови уточнюються.", "Не обіцяти конкретного результату або доступності місць."),
]
LOW = [
 ("karma_review", "Карма-розбір", 5000, 5000, "Індивідуальний розбір у межах авторського підходу до кармічного менеджменту; формат уточнюється.", "Для тих, хто хоче розглянути свій запит через кармічний підхід.", "Тематичний персональний розбір.", "Не обіцяти гарантованого вирішення життєвих проблем."),
 ("numerology_self", "Нумеролог для себе", 6000, 6000, "Продукт для самостійного знайомства з нумерологією; формат уточнюється.", "Для початківців, які цікавляться нумерологією для себе.", "Доступний вступний формат; конкретний склад уточнюється.", "Не заявляти про наукову діагностику або передбачення."),
 ("horary_5", "Хорар — 5 питань", 3000, 3000, "Формат хорарного розбору п'яти запитань; умови уточнюються.", "Для клієнтів із конкретними питаннями, які хочуть астрологічний розбір.", "Можливість поставити п'ять запитань.", "Не гарантувати точність прогнозів; не замінювати професійні рішення."),
 ("bv_session", "Сеанс БВ", 2000, 2000, "Окремий сеанс практики БВ; тривалість та спосіб проведення уточнюються.", "Для тих, хто хоче познайомитися з практикою БВ.", "Разовий формат.", "Не обіцяти лікування чи заміну медичної допомоги."),
 ("bv_package", "Комплекс БВ", 6000, 6000, "Комплекс практик БВ; кількість сеансів і склад уточнюються.", "Для тих, хто цікавиться комплексним форматом БВ.", "Комплексний формат; конкретне наповнення потребує підтвердження.", "Не вигадувати кількість сеансів і результати."),
]

def install(db):
    for table in ("promo_low_ticket_products", "promo_high_ticket_products"):
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', price_minor INTEGER, currency TEXT NOT NULL DEFAULT 'EUR', active INTEGER NOT NULL DEFAULT 0, crm_product_id TEXT UNIQUE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        cols = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if "price_max_minor" not in cols:
            db.execute(f"ALTER TABLE {table} ADD COLUMN price_max_minor INTEGER")
        if "client_needs" not in cols:
            db.execute(f"ALTER TABLE {table} ADD COLUMN client_needs TEXT NOT NULL DEFAULT ''")
        if "benefits" not in cols:
            db.execute(f"ALTER TABLE {table} ADD COLUMN benefits TEXT NOT NULL DEFAULT ''")
        if "limitations" not in cols:
            db.execute(f"ALTER TABLE {table} ADD COLUMN limitations TEXT NOT NULL DEFAULT ''")
        if "review_status" not in cols:
            db.execute(f"ALTER TABLE {table} ADD COLUMN review_status TEXT NOT NULL DEFAULT 'draft'")

def seed(db):
    install(db)
    for table, items in (("promo_high_ticket_products", HIGH), ("promo_low_ticket_products", LOW)):
        for key, name, minimum, maximum, description, needs, benefits, limitations in items:
            db.execute(f"""INSERT OR IGNORE INTO {table}
                (id,name,description,price_minor,price_max_minor,currency,active,client_needs,benefits,limitations,review_status)
                VALUES (?,?,?,?,?,'EUR',0,?,?,?,'draft')""",
                (key,name,description,minimum,maximum,needs,benefits,limitations))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--install",action="store_true")
    a=p.parse_args()
    if not a.install:
        p.error("--install is required")
    if not a.db.is_file():
        p.error("database not found; refusing to create one")
    with sqlite3.connect(a.db,timeout=30) as db:
        db.execute("PRAGMA busy_timeout=30000")
        seed(db)
        for table in ("promo_low_ticket_products","promo_high_ticket_products"):
            print(table,db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        print("INTEGRITY:",db.execute("PRAGMA integrity_check").fetchone()[0])
    print("REVIEW_STATUS: draft; OFFERS_ACTIVE: 0; MESSAGES_SENT: 0")

if __name__=="__main__":
    main()
