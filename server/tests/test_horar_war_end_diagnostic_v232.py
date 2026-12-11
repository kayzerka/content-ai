
from types import SimpleNamespace
import pytest
from services.horary import war_end_diagnostic_v232 as m

def snapshot():
    return SimpleNamespace(analysis=SimpleNamespace(final_judgment=None,
        event_contract={"event_type":"WAR_END","judgment_status":"NOT_EVALUABLE",
                        "timing_allowed":False,"timing_eligible":False},
        doctrine_comparison={"event_specific_doctrine":{"event_kind":"WAR_END",
          "source_research_v23":{"conflict_review":{"party_binding_complete":True}}}}))

def test_scope_is_narrow():
    c=snapshot()
    assert m.eligible(c,"FINAL_JUDGMENT_REQUIRED")
    assert not m.eligible(c,"AI_EXPLANATION_PROVIDER_UNAVAILABLE")
    c.analysis.event_contract["timing_eligible"]=True
    assert not m.eligible(c,"FINAL_JUDGMENT_REQUIRED")
    c.analysis.event_contract["timing_eligible"]=False
    c.analysis.final_judgment={"status":"NOT_EVALUABLE"}
    assert not m.eligible(c,"FINAL_JUDGMENT_REQUIRED")

def test_reference_selection_and_record(monkeypatch):
    c=snapshot()
    keys=("LILLY","FRAWLEY","COMPARISON","TIMING")
    cat={k:{"fact_id":"PARAM:EVENT_DOCTRINE_V22:"+k,"allowed_emphasis":["SCOPE"]} for k in keys}
    refs={k:{"fact_id":r["fact_id"],"emphasis":"SCOPE"} for k,r in cat.items()}
    payload=SimpleNamespace(final_judgment={},fact_ids={r["fact_id"] for r in cat.values()})
    monkeypatch.setattr(m,"parameter_only_payload",lambda c:payload)
    monkeypatch.setattr(m,"enrich_payload",lambda c,p:p)
    monkeypatch.setattr(m,"catalogue",lambda p:cat)
    monkeypatch.setattr(m,"resolve",lambda raw,p:raw if raw==refs else {})
    monkeypatch.setattr(m,"panel",lambda c,r:{"ai_selected_count":len(r)})
    monkeypatch.setattr(m,"chart_summary",lambda c,reason:{"chart_interpretation":{},
        "explanation":{"summary":"Без судження.","judgment_explanation":"Правило завершення не допущено."},
        "user_result":{"timing":{"available":False}}})
    class Record:
        def __init__(self,ex):self.ex=ex;self.updates={}
        def model_copy(self,update):self.updates=update;return self
        def model_dump(self,mode):return {**self.updates,"explanation":self.ex.model_dump(mode=mode)}
    monkeypatch.setattr(m,"create_record",lambda p,e,model:Record(e))
    class Provider:
        model="fixture"
        raw={"event_references":refs}
        def generate(self,*,system_prompt,payload):return self.raw
    p=Provider()
    rec,body=m.select(c,p)
    assert rec.updates["validation_status"]==m.STATUS
    assert body["chart_interpretation"]["mode"]=="AI_DIAGNOSTIC_REFERENCES"
    assert body["explanation"]["event_references"]==refs
    assert body["user_result"]["timing"]["available"] is False
    assert c.analysis.final_judgment is None
    for raw in ({"event_references":refs,"summary":"untrusted"},
                {"event_references":{"LILLY":refs["LILLY"]}},
                {"event_references":{**refs,"LILLY":{"fact_id":"WRONG","emphasis":"SCOPE"}}}):
        p.raw=raw
        assert m.select(c,p) is None
