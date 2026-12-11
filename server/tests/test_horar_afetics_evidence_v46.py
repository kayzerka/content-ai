from types import SimpleNamespace
from services.horary.afetics_evidence_v46 import rows,guidance,PLANETS
from horary_engine.dignities import complete_essential_dignity

def chart():
    longitudes=[254.55,228.55,240.5,211.55,153.93,146.95,7.93]
    return {"planets":{p:{"longitude":lon,"speed_longitude":-0.1 if p=="Saturn" else 0.1}
                       for p,lon in zip(PLANETS,longitudes)}}

def test_seven_planets_and_host_is_not_own():
    a=SimpleNamespace(chart=chart(),essential_conditions={
        "querent":{"dignity":complete_essential_dignity("Mercury","Sagittarius",0.5,"NIGHT").to_dict()}})
    r=dict(rows(a))
    assert set(r)==set(PLANETS)
    assert r["Mercury"]["rulers"]["R"]=="Jupiter"
    assert r["Mercury"]["own"]["domicile"] is False
    assert r["Mercury"]["own"]["detriment"] is True
    assert r["Saturn"]["own"]["fall"] is True
    assert r["Saturn"]["retrograde"] is True
    assert all(v["almuten"] is None and v["accidental_score"] is None for v in r.values())
    assert all(v["scope"]=="TRADITIONAL_7_DIAGNOSTIC_ONLY" for v in r.values())
def test_no_sect_does_not_invent_complete_state():
    a=SimpleNamespace(chart=chart(),essential_conditions={})
    r=dict(rows(a))
    assert r["Sun"]["own"]["triplicity"] is None
    assert r["Sun"]["peregrine"] is None
    assert r["Sun"]["rulers"]["T"] is None
def test_conflicting_saved_sign_not_replaced():
    a=SimpleNamespace(chart=chart(),essential_conditions={
        "querent":{"dignity":complete_essential_dignity("Mercury","Gemini",0.5,"DAY").to_dict()}})
    assert "Mercury" not in dict(rows(a))
def test_guidance_keeps_unknown_and_reception_separate():
    a=SimpleNamespace(chart=chart(),essential_conditions={})
    v=dict(rows(a))["Mercury"]
    p=SimpleNamespace(decisive_evidence=[SimpleNamespace(fact_id="PARAM:AFETICS:MERCURY",value={"value":v})],
                      qualifying_evidence=[])
    t=guidance(p)
    assert "unknown is not false" in t
    assert "do not reverse" in t
    assert "Do not replace an Engine judgment" in t
