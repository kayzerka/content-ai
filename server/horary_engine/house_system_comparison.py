"""Evidence-only comparison of house systems for the canonical HORAR application.

This module does NOT certify three independent judgments. It preserves the
Regiomontanus/Lilly result and reports calculable house-system differences.
"""
from __future__ import annotations

from datetime import date, datetime
from math import isfinite

from .chart import Chart, build_chart_from_event
from .integration import chart_cusp_signs, resolve_chart_significators
from .rulership import domicile_ruler
from .question_target import resolve_question_target
from .chart_perfection import evaluate_chart_perfection
from .final_judgment import evaluate_deterministic_final_judgment
from .significator_condition import evaluate_significator_essential_condition
from .reception import evaluate_mutual_reception

def _json_safe(value):
    """Normalize comparison evidence to lossless, strict JSON-compatible data.

    Keep deterministic datetime ISO-8601 strings (including UTC offsets);
    reject unrecognized values rather than silently stringifying objects.
    """
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise ValueError("non-finite number in house-system evidence")
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("house-system evidence keys must be strings")
        return {key: _json_safe(item) for key, item in value.items()}
    raise TypeError(f"unsupported house-system evidence type: {type(value).__name__}")


HOUSE_SYSTEMS = (
    ("REGIOMONTANUS", b"R"),
    ("PLACIDUS", b"P"),
    ("WHOLE_SIGN", b"W"),
)


def _planet_houses(chart: Chart, *, whole_sign: bool = False) -> dict[str, int | None]:
    """Longitude-based cusp sectors; ambiguous/degenerate sectors stay unknown.

    Not a replacement for Swiss Ephemeris 3D house position (latitude matters).
    Whole Sign uses the ASC sign and zodiacal sign of the planet.
    """
    cusps = chart.cusps
    if len(cusps) != 12:
        raise ValueError("expected 12 cusps")
    if whole_sign:
        asc_sign = int(chart.asc // 30)
        return {name: ((int(p.longitude // 30) - asc_sign) % 12) + 1
                for name, p in chart.planets.items()}
    result = {}
    for name, planet in chart.planets.items():
        matches = [i + 1 for i in range(12)
                   if ((planet.longitude - cusps[i]) % 360)
                   < ((cusps[(i + 1) % 12] - cusps[i]) % 360)]
        result[name] = matches[0] if len(matches) == 1 else None
    return result


def compare_house_systems(event, target, *, primary_chart: Chart | None = None) -> dict:
    """Compute three real house frameworks and disclose material differences.

    Astronomy is checked against the canonical chart, not reinterpreted as
    independent evidence. The comparison is descriptive, not a voting system.
    """
    resolution = resolve_question_target(target)
    primary = primary_chart if primary_chart is not None else build_chart_from_event(event)
    systems = {}
    for name, code in HOUSE_SYSTEMS:
        chart = primary if name == "REGIOMONTANUS" else build_chart_from_event(event, code)
        if chart.jd_ut != primary.jd_ut or set(chart.planets) != set(primary.planets):
            raise ValueError("house systems must share one astronomical instant")
        for planet in primary.planets:
            if chart.planets[planet] != primary.planets[planet]:
                raise ValueError("planet coordinates changed across house systems")
        signs = chart_cusp_signs(chart)
        significators = resolve_chart_significators(chart, resolution)
        perfection = evaluate_chart_perfection(chart, significators)
        querent_condition = evaluate_significator_essential_condition(
            chart, significators.querent.planet
        )
        quesited_condition = evaluate_significator_essential_condition(
            chart, significators.quesited.planet
        )
        moon_condition = evaluate_significator_essential_condition(
            chart, significators.moon.planet
        )
        reception = evaluate_mutual_reception(
            significators.querent.planet, querent_condition.sign,
            significators.quesited.planet, quesited_condition.sign,
        )
        judgment = evaluate_deterministic_final_judgment(
            target=target, perfection=perfection,
            querent_condition=querent_condition,
            quesited_condition=quesited_condition,
            moon_condition=moon_condition,
        )
        systems[name] = {
            "status": "CANONICAL_DETERMINISTIC_RULES_EVALUATED",
            "judgment": _json_safe(judgment.to_dict()),
            "perfection": _json_safe(perfection.to_dict()),
            "reception": _json_safe(reception.to_dict()),
            "querent_essential_condition": _json_safe(querent_condition.to_dict()),
            "quesited_essential_condition": _json_safe(quesited_condition.to_dict()),
            "moon_essential_condition": _json_safe(moon_condition.to_dict()),
            "cusps": list(chart.cusps),
            "asc": chart.asc,
            "mc": chart.mc,
            "cusp_signs": list(signs),
            "house_rulers": [domicile_ruler(sign) for sign in signs],
            "subject_significator": significators.querent.planet,
            "event_significator": significators.quesited.planet,
            "planet_houses_longitude_only": _planet_houses(chart),
            "evidence_source": "Swiss Ephemeris + canonical significator resolver",
        }
    baseline = systems["REGIOMONTANUS"]
    differences = []
    for name in ("PLACIDUS", "WHOLE_SIGN"):
        other = systems[name]
        for field in ("subject_significator", "event_significator"):
            if baseline[field] != other[field]:
                differences.append({
                    "system": name, "field": field,
                    "primary": baseline[field], "alternative": other[field],
                    "material": True,
                })
        for index in range(12):
            if baseline["house_rulers"][index] != other["house_rulers"][index]:
                differences.append({
                    "system": name, "field": "house_ruler",
                    "house": index + 1,
                    "primary": baseline["house_rulers"][index],
                    "alternative": other["house_rulers"][index],
                    "material": (index + 1) in (1, resolution.radical_house),
                })
        for planet, house in baseline["planet_houses_longitude_only"].items():
            alternative = other["planet_houses_longitude_only"][planet]
            if house != alternative:
                differences.append({
                    "system": name, "field": "planet_house_longitude_only",
                    "planet": planet, "primary": house,
                    "alternative": alternative, "material": False,
                })
    verdicts = {name: item["judgment"]["status"] for name, item in systems.items()}
    if len(set(verdicts.values())) > 1:
        judgment_comparison = "FUNDAMENTALLY_DIVERGENT"
    elif any(d["material"] for d in differences):
        judgment_comparison = "PARTIALLY_DIVERGENT"
    else:
        judgment_comparison = "CONSISTENT"
    return {
        "schema_version": "1.1",
        "judgment_comparison": judgment_comparison,
        "verdicts": verdicts,
        "primary_system": "REGIOMONTANUS",
        "systems": systems,
        "differences": differences,
        "stability_status": (
            "MATERIAL_HOUSE_DIFFERENCE" if any(d["material"] for d in differences)
            else "HOUSE_SIGNIFICATORS_CONSISTENT"
        ),
        "unified_interpretation_status": "DETERMINISTIC_COMPARISON_ONLY",
        "note": (
            "Each house system runs the same existing deterministic perfection, "
            "reception and final judgment rules with its own house cusps and "
            "significators. No majority vote or empirical validation. "
            "Longitude-only house sectors are not 3D house positions. "
            "LLM narrative synthesis and external production API are not certified."
        ),
    }
