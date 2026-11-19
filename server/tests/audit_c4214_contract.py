"""Generate the frozen C42.14 semantic/doctrine corpus and result artifact."""
from __future__ import annotations

import json
from pathlib import Path

from services.horary.subject_entity_v2 import classify_subject_entity, resolve_house_doctrine_v2


ROOT = Path(__file__).resolve().parents[2] / "docs"


def build_corpus() -> list[dict]:
    families = {
        "PERSON": ["Коли я почну заробляти онлайн?", "Чи одружуся я?", "Чи знайде Даша роботу?", "Коли моя дитина почне отримувати гроші?", "Чи буде здоровою моя дитина?", "Чи повернеться мій чоловік?", "Чи отримає мій брат гроші?"],
        "FINANCE": ["Чи отримаю я гроші?", "Чи збільшиться мій дохід?", "Коли я отримаю оплату?", "Чи погашу борг?", "Чи варто інвестувати?"],
        "CAREER": ["Чи знайду я роботу?", "Коли почнеться моя нова робота?", "Чи отримаю я підвищення?", "Чи стане моя компанія прибутковою?"],
        "PROPERTY": ["Чи куплю я квартиру?", "Чи продам я будинок?", "Чи постраждає моя квартира через війну?", "Коли ми переїдемо?"],
        "TRAVEL": ["Чи поїду я до України?", "Через скільки відбудеться подорож?", "Чи доведеться мені виїхати через війну?"],
        "LEGAL": ["Чи виграю я суд?", "Коли завершиться суд?", "Чи буде рішення на мою користь?"],
        "EDUCATION": ["Чи вступлю я до університету?", "Коли складатиму іспит?"],
        "LOST_OBJECT": ["Чи знайду я телефон?", "Де моя загублена каблучка?"],
        "PUBLIC": ["Чи буде війна в Німеччині у 2027 році?", "Чи буде війна в моїй країні?", "Чи буде війна між Францією та Іспанією?", "Чи закриється ця компанія?", "Чи будуть вибори наступного року?"],
        "AMBIGUOUS": ["Коли це станеться?", "Чи буде?", "Коли він повернеться?"],
        "EXTRA": ["Чи отримаю я спадщину?", "Чи повернуть мені позику?", "Чи буде успішним мій проєкт?", "Чи підпишуть договір?", "Чи пройду лікування?", "Чи знайду документи?"],
    }
    timing_suffixes = ["", " коли саме?", " через скільки часу?", " до кінця року?", " у 2027 році?"]
    out: list[dict] = []
    i = 0
    for family, questions in families.items():
        for q in questions:
            variants = [q] if "?" not in q or any(x in q for x in ("2027", "війна", "це станеться", "Чи буде?")) else [q]
            for base in variants:
                for suffix in timing_suffixes:
                    text = base if not suffix else base.rstrip("?") + suffix
                    mode = "OTHER_ENTITY" if family in {"PUBLIC", "PROPERTY", "TRAVEL", "LEGAL", "EDUCATION", "LOST_OBJECT"} else ("OTHER_PERSON" if family == "PERSON" and "Даша" in text or "дитина" in text or "чоловік" in text else "QUESTIONER")
                    rel = "SPOUSE" if "чоловік" in text or "Даша" in text else "CHILD" if "дитина" in text else None
                    entity = classify_subject_entity(text, questioner_role="CLIENT_IS_QUERENT", subject_mode=mode, relationship=rel)
                    doctrine = resolve_house_doctrine_v2(entity)
                    out.append({"case_id": f"C42.14-{i:03d}", "family": family, "question": text, "subject_mode": mode, "relationship": rel, "semantic": entity.model_dump(mode="json"), "house": doctrine.model_dump(mode="json")})
                    i += 1
                    if len(out) >= 220:
                        return out
    return out


def main() -> None:
    ROOT.mkdir(exist_ok=True)
    corpus = build_corpus()
    (ROOT / "C42.14_SEMANTIC_CORPUS.json").write_text(json.dumps(corpus, ensure_ascii=False, indent=2), encoding="utf-8")
    entity_matrix = {"schema_version": "SUBJECT_ENTITY_V2", "kinds": [e.value for e in __import__("services.horary.subject_entity_v2", fromlist=["EntityKind"]).EntityKind]}
    (ROOT / "C42.14_ENTITY_MATRIX.json").write_text(json.dumps(entity_matrix, ensure_ascii=False, indent=2), encoding="utf-8")
    doctrine = {"schema_version": "HORARY_SUBJECT_ENTITY_V2", "rules": [
        {"family": "PERSON", "matter": "INCOME", "relationship": "QUESTIONER", "result": "H2", "provenance": "HORAR_HOUSE_SELECTION_DOCTRINE_V1"},
        {"family": "PERSON", "matter": "INCOME", "relationship": "SPOUSE", "base": "H7", "relative": 2, "engine_result": "H8", "provenance": "HORAR_HOUSE_SELECTION_DOCTRINE_V1+C42.6A"},
        {"family": "PERSON", "matter": "INCOME", "relationship": "CHILD", "base": "H5", "relative": 2, "engine_result": "H6", "provenance": "HORAR_HOUSE_SELECTION_DOCTRINE_V1+C42.6A"},
        {"family": "PUBLIC_EVENT", "scope": "IDENTIFIED_HOME_SIDE", "roles": {"identified_side": "H1", "opposition": "H7"}, "status": "SUPPORTED_DETERMINISTIC", "provenance": "HORARY_PUBLIC_EVENT_HOUSE_DOCTRINE_V1"},
        {"family": "PUBLIC_EVENT", "scope": "NEUTRAL_THIRD_PARTIES", "status": "HOUSE_DOCTRINE_REQUIRES_CLARIFICATION", "reason": "ROLE_CLARIFICATION_REQUIRED"},
    ]}
    (ROOT / "C42.14_HOUSE_DOCTRINE_MATRIX.json").write_text(json.dumps(doctrine, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = {}
    for x in corpus:
        status = x["house"]["status"]
        counts[status] = counts.get(status, 0) + 1
    (ROOT / "C42.14_ACCEPTANCE_RESULTS.json").write_text(json.dumps({"total": len(corpus), "house_status_counts": counts}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
