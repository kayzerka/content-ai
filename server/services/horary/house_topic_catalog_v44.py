"""V4.4 advisory topic catalogue: house meaning, never a medical judgment.

Historical role mapping is separated from application certification. No new
entry grants event judgment, timing authority, diagnosis or treatment advice.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Topic:
    house: int
    label: str
    source: str
    medical: bool = False

LILLY_HOUSES = "LILLY_1647_BOOK_I_HOUSE_SIGNIFICATIONS"
LILLY_TURNING = "LILLY_1647_BOOK_I_CH_XXI"
LILLY_HEALTH = "LILLY_1647_BOOK_II_CH_XXII"
LILLY_SICKNESS = "LILLY_1647_BOOK_II_CH_XLIV"
COURSE_H12 = "P:QA-H12-R01|T:H12"
COURSE_BIRTH = "P:QA-H05-R01|T:H12"
TOPICS = {
    "HEALTH_STATE": Topic(1, "Тіло і загальний стан особи (символічна тема)", LILLY_HEALTH, True),
    "ILLNESS_TOPIC": Topic(6, "Тема хвороби, не встановлення діагнозу", LILLY_SICKNESS, True),
    "MEDICAL_PRACTITIONER": Topic(7, "Лікар як окрема роль у методиці Ліллі", LILLY_SICKNESS, True),
    "MEDICAL_TREATMENT": Topic(10, "Лікування як окрема роль у методиці Ліллі", LILLY_SICKNESS, True),
    "ILLNESS_END": Topic(4, "Завершення хвороби як історична символічна тема Ліллі", LILLY_SICKNESS, True),
    "HOSPITALIZATION": Topic(12, "Стаціонар у профілі авторського курсу", COURSE_H12, True),
    "SURGERY_TOPIC": Topic(12, "Хірургічне втручання у профілі авторського курсу, не універсальна доктрина", COURSE_H12, True),
    "PREGNANCY_STATUS": Topic(5, "Вагітність як символічна тема, не підтвердження вагітності", COURSE_BIRTH, True),
    "CHILDBIRTH": Topic(12, "Пологи у профілі авторського курсу", COURSE_BIRTH, True),
    "SELF_BODY": Topic(1, "Особа, тіло, власний стан", LILLY_HOUSES),
    "OWNED_MOVABLE": Topic(2, "Власні рухомі речі та кошти", LILLY_HOUSES),
    "SIBLING": Topic(3, "Брат або сестра", LILLY_HOUSES),
    "HOME_LAND": Topic(4, "Дім, земля, нерухомість", LILLY_HOUSES),
    "RECREATION": Topic(5, "Розваги та задоволення", LILLY_HOUSES),
    "SERVICE_EMPLOYEE": Topic(6, "Підлеглі та службовці", LILLY_HOUSES),
    "SMALL_ANIMAL": Topic(6, "Мала домашня тварина", LILLY_HOUSES),
    "LEGAL_OPPONENT": Topic(7, "Опонент як окрема роль", LILLY_HOUSES),
    "PARTNER_RESOURCES": Topic(8, "Ресурси контрагента, похідний другий від сьомого", LILLY_TURNING),
    "INHERITANCE_TOPIC": Topic(8, "Тема спадщини, не повна схема спадкової справи", LILLY_HOUSES),
    "RELIGION": Topic(9, "Релігія і духовні вчення", LILLY_HOUSES),
    "JUDGE_OFFICE": Topic(10, "Суддя або посада як окрема роль", LILLY_HOUSES),
    "FRIEND_SUPPORT": Topic(11, "Друг, союзник, підтримка", LILLY_HOUSES),
    "CONFINEMENT": Topic(12, "Ув'язнення або обмеження", LILLY_HOUSES),
    "LARGE_ANIMAL": Topic(12, "Великі тварини", LILLY_HOUSES),
}

SOURCE_URLS = {
    LILLY_HOUSES: "https://www.skyscript.co.uk/lilly_houses.html",
    LILLY_TURNING: "https://theemeraldtablet.com/books/lilly-christian-astrology-1647/book-1-chapter-21/",
    LILLY_HEALTH: "https://theemeraldtablet.com/books/lilly-christian-astrology-1647/book-2-chapter-22/",
    LILLY_SICKNESS: "https://theemeraldtablet.com/books/lilly-christian-astrology-1647/book-2-chapter-44/",
}
MEDICAL_BOUNDARY = (
    "Це лише вибір символічної теми в історичній астрології, не медична оцінка. "
    "Карта не встановлює діагноз, результат лікування, безпечність операції, "
    "вагітність, прогноз одужання або дату смерті. Медичні рішення приймають "
    "за клінічними даними з лікарем; невідкладні симптоми потребують невідкладної допомоги."
)
# Frawley is intentionally not promoted to a certified medical mapping.
# An independent source review must precede any Frawley medical doctrine.
