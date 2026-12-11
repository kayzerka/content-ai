"""V35 native accidental condition evidence, without unapproved weighting."""
from dataclasses import asdict
from horary_engine.planet_house_condition import resolve_planet_house_condition
from horary_engine.significator_motion_condition import evaluate_significator_motion_condition
from horary_engine.solar_condition import resolve_solar_condition
from horary_engine.significator_condition import chart_sect

def condition(chart,planet):
    h=resolve_planet_house_condition(chart,planet)
    m=evaluate_significator_motion_condition(chart,planet)
    solar=None if planet=="Sun" else asdict(resolve_solar_condition(chart,planet))
    return {"version":"HORAR_ACCIDENTAL_FACTS_V35","planet":planet,
        "house":asdict(h),"motion":m.to_certified_dict(),"solar":solar,
        "solar_applicability":"NOT_APPLICABLE_TO_SUN" if planet=="Sun" else "EVALUATED",
        "sect":chart_sect(chart),"numeric_score":None,
        "status":"PARTIAL_NATIVE_ACCIDENTAL_CONDITION",
        "unevaluated":["relative_speed","stationary_state","joys","benefic_malefic_aspects","numeric_weighting"],
        "authority":"DIAGNOSTIC_ONLY","house_policy":"RAW_LONGITUDE_SECTOR",
        "solar_policy":"ENGINE_STATIC_LONGITUDE_SEPARATION_V1"}

def collect(chart):
    return {p:condition(chart,p) for p in chart.planets}
