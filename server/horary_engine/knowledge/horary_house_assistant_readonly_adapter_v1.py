"""Read-only knowledge adapter for House Assistant integration.

Fail closed for incomplete/unverified data; never silently enable a new
interpretive engine. A host must explicitly import and call this adapter.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import json

KNOWLEDGE_DIR = Path(__file__).resolve().parent
PART_FILES = tuple(f"horary_1440_contextual_readings_uk_part_{i}_v1.json" for i in (1, 2, 3))
EXPECTED_COUNTS = (576, 432, 432)
MODERN = frozenset(("Uranus", "Neptune", "Pluto"))

@lru_cache(maxsize=1)
def _load():
    index = {}
    for name, count in zip(PART_FILES, EXPECTED_COUNTS):
        path = KNOWLEDGE_DIR / name
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data["entries"]
        if len(rows) != count:
            raise ValueError(f"Unexpected number of interpretations in {name}")
        for row in rows:
            key = (row["planet"], row["sign"], row["house"])
            if key in index:
                raise ValueError(f"Duplicate knowledge key: {key}")
            if row.get("evidence_status") != "SYNTHESIZED_FROM_REFERENCE_CATEGORIES_NOT_CASE_VERIFIED":
                raise ValueError("Unexpected provenance classification")
            index[key] = row
    if len(index) != 1440:
        raise ValueError("Incomplete interpretation matrix")
    return index

def lookup_interpretation(planet, sign, house, *, school="traditional"):
    """Return a provenance-tagged educational interpretation or None.

    Modern-only planets are excluded from traditional school; explicit
    modern school permits all 10. No chart calculation or forecast occurs.
    """
    if school not in ("traditional", "modern"):
        raise ValueError("school must be traditional or modern")
    if school == "traditional" and planet in MODERN:
        return None
    if type(house) is not int or not 1 <= house <= 12:
        raise ValueError("house must be integer 1..12")
    record = _load().get((planet, sign, house))
    if record is None:
        return None
    return {"record_id": record["id"], "school": school,
            "text_uk": record["focus_uk"],
            "positive_uk": record["supporting_reading_uk"],
            "challenging_uk": record["challenging_reading_uk"],
            "evidence_status": "SYNTHESIS_NOT_INDEPENDENTLY_VERIFIED",
            "predictive_claim": False,
            "production_authority": "READ_ONLY_EDUCATIONAL"}

def load_case_library():
    path = KNOWLEDGE_DIR / "horary_verified_case_library_uk_v2.json"
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def list_historical_cases():
    """Enumerate source-linked cases without changing live horary decisions."""
    from .horary_historical_case_assistant_v1 import list_historical_case_ids
    return list_historical_case_ids()


def lookup_historical_case(case_id):
    """Opt-in historical audit, including calculated geometry where reproducible.

    This function does not evaluate a client's question or authorize a trade,
    medical judgement, death forecast, or military prediction.
    """
    from .horary_historical_case_assistant_v1 import historical_case_report
    report = historical_case_report(case_id)
    report["production_authority"] = "READ_ONLY_EDUCATIONAL"
    return report


def lookup_life_domain_topics(house):
    """List source-catalogued question themes, not verified case outcomes."""
    if type(house) is not int or not 1 <= house <= 12:
        raise ValueError("house must be integer 1..12")
    path = KNOWLEDGE_DIR / "horary_all_life_domains_source_catalog_uk_v1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if len(data["topics"]) != data["topic_count"]:
        raise ValueError("Inconsistent life-domain catalogue")
    return [{"id": row["id"], "question_theme_uk": row["question_theme_uk"],
             "classification": row["classification"]}
            for row in data["topics"] if row["house"] == house]
