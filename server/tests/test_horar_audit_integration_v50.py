from datetime import datetime
from types import SimpleNamespace
from horary_engine.chart import build_chart
from horary_engine.houses import resolve_radical_house,resolve_turned_house
from services.horary.audit_integration_v50 import build

def test_full_diagnostic_contract():
    c=build_chart(datetime.fromisoformat("2026-12-06T21:04:18+00:00"),51.6576909,6.617087)
    req=SimpleNamespace(subject_perspective=None)
    for h in (resolve_radical_house(2),resolve_turned_house(7,2)):
        r=build(c,req,h,{"status":"HOUSE_DOCTRINE_UNRESOLVED"})
        assert len(r["essential"])==7
        assert r["frawley_house_context"]["operator_target"]["radical_house"]==h.radical_house
        assert r["essential"]["Mercury"]["certified_positive"]==["face/decan"]
        assert not r["judgment_changed"] and not r["timing_changed"]
        assert not r["frawley_house_context"]["author_house_certified"]
