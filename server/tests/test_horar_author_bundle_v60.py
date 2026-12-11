from types import SimpleNamespace
from datetime import datetime
from horary_engine.chart import build_chart
from services.horary import author_integration_v55 as mod
from services.horary.adapter import analyze
from test_horar_audit_pipeline_v51 import request
from services.horary.models import CompletedAnalysis
from services.horary.chart_explanation import parameter_only_payload

def test_real_bundle_saved_and_grounded():
    result=analyze(request(True))
    assert result.status=="COMPLETED_ANALYSIS",result
    saved=CompletedAnalysis.model_validate_json(result.model_dump_json())
    r=saved.analysis.doctrine_comparison["author_integration_v55"]
    assert len(r["lilly"]["rows"])==7
    facts=parameter_only_payload(saved)
    by_id={x.fact_id:x.value for x in (*facts.decisive_evidence,*facts.qualifying_evidence)}
    for p,row in r["lilly"]["rows"].items():
        v=row["strength_bundle_v60"]
        assert v["total_strength"] is None
        assert by_id["PARAM:V55:LILLY:"+p.upper()]["value"]==row
    assert all(c["reception_table"]=="FRAWLEY_V58_COMPLETE_DIGNITY_FAMILIES"
               for c in r["frawley_contacts"]["direct_candidates"])
    assert not r["independent_terminal_judgment"]

def test_confirmed_author_mapping_selects_own_pair(monkeypatch):
    chart=build_chart(datetime.fromisoformat("2026-12-06T21:04:18+00:00"),51.6576909,6.617087)
    pair=SimpleNamespace(querent=SimpleNamespace(planet="Sun"),quesited=SimpleNamespace(planet="Mercury"))
    calls=[]
    def track(c,a,b):
        calls.append((a,b))
        return {},{}
    monkeypatch.setattr(mod,"evaluate_pair_and_paths",track)
    monkeypatch.setattr(mod,"frawley",lambda *a,**k:{})
    monkeypatch.setattr(mod,"lilly",lambda c:{"rows":{}})
    v50={"frawley_house_context":{"subject_house":1,"subject_confirmed":True}}
    r=mod.build(chart,pair,{},v50,{"frawley_matter_code":"JOB_OR_CAREER","frawley_matter_confirmed":True})
    assert r["frawley_house_selection"]["radical_house"]==10
    assert r["pair_basis"]=="SOURCE_MAPPED_FRAWLEY_PAIR_RESEARCH_ONLY"
    assert r["principals"]==["Sun","Venus"]
    assert calls==[("Sun","Venus")]
    assert r["mapped_roles_v60"]["matter_house"]==10
    assert not r["independent_terminal_judgment"]
