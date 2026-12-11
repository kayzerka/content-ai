from test_horar_audit_pipeline_v51 import request
from services.horary.adapter import analyze
from horary_engine import author_chronology_v57 as shared
from horary_engine import frawley_perfection_v53 as direct

def test_actual_adapter_uses_one_main_inventory_and_one_lunar_inventory(monkeypatch):
    calls=[]
    def track(name,fn):
        def wrapped(c,**kw):
            calls.append((name,c.jd_ut,kw))
            return fn(c,**kw)
        return wrapped
    monkeypatch.setattr(shared,"inventory",track("main",shared.inventory))
    monkeypatch.setattr(direct,"inventory",track("moon",direct.inventory))
    result=analyze(request(True))
    assert result.status=="COMPLETED_ANALYSIS",result
    r=result.analysis.doctrine_comparison["author_integration_v55"]
    assert r["frawley_contacts"] and r["frawley_paths"] and r["moon_contacts"]
    assert calls==[
        ("main",r["epoch_jd"],{"past_days":2.,"future_days":35.}),
        ("moon",r["epoch_jd"],{"past_days":2.,"future_days":7.})],calls
    print("V57: one main and one lunar inventory; no duplicate 35-day scan")
