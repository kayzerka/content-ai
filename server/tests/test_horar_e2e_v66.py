"""V66: real provider wire and actual Engine/adapter, without any paid call.

Only the HTTP transport and archive repository are replaced. No mock of house
resolver, adapter, calculation, provider serializer, or expert validator.
"""
import asyncio
import json
from types import SimpleNamespace
import pytest

from routes.horary_api import house_assistant, expert_interpretation_v22
from services.horary.house_semantics_v2 import DeepSeekSemanticProvider
from services.horary.explanation import DeepSeekExplanationProvider
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import ChartCalculationRequest, CompletedAnalysis
from services.horary.calculation import calculate
from services.horary.adapter import analyze
from test_derived_owner_v65 import req, graph
from test_horar_audit_pipeline_v51 import request as control_request

class HTTPReply:
    def __init__(self, value):
        self.value=value
    def raise_for_status(self): pass
    def json(self):
        return {"choices":[{"message":{"content":json.dumps(self.value,ensure_ascii=False)}}],
                "usage":{"prompt_tokens":0,"completion_tokens":0}}

def state(**kwargs):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(**kwargs)))

@pytest.mark.parametrize("kind",["SELF","PARTNER","MANUAL_H9"])
def test_real_semantic_wire_and_engine_binding(monkeypatch,kind):
    from horary_engine.subject_perspective import certified_subject_house
    from horary_engine.houses import resolve_turned_house
    monkeypatch.setenv("HORARY_GRAPH_V3_ENABLED","1")
    monkeypatch.setenv("HORAR_EXPERT_KNOWLEDGE_V1","1")
    if kind=="SELF":
        x=HouseAssistantRequest(question="Чи зароблю я гроші?",questioner_perspective="CLIENT_IS_QUERENT",
            subject_mode="SELF")
        g=graph(scope="SELF",label="querent")
        expected=("RADICAL",None,None,2)
    elif kind=="PARTNER":
        x=req("BUSINESS_PARTNER")
        # Simulate the real form where Engine must establish the base.
        from services.horary.models import SubjectPerspective
        f=SubjectPerspective.model_validate({**x.subject_perspective.model_dump(),
            "subject_base_house":None,"base_house_source":None,"accepted":False})
        x=x.model_copy(update={"subject_perspective":f})
        g=graph()
        b=certified_subject_house("BUSINESS_PARTNER")
        assert b==7
        expected=("DERIVED",b,2,resolve_turned_house(b,2).radical_house)
    else:
        x=req("OTHER",9).model_copy(update={"question":"Чи заробить він гроші?"})
        g=graph(role="OTHER",scope="UNRELATED_PERSON")
        expected=("DERIVED",9,2,10)
    g=g.model_copy(update={"normalized_question":x.question,"question_intent":"EVENT",
        "timing_intent":"NONE","knowledge_path":[]})
    calls=[]
    def post(url,**kwargs):
        wire=kwargs["json"]
        sent=json.loads(wire["messages"][1]["content"])
        prompt=wire["messages"][0]["content"]
        calls.append(sent)
        assert sent["question"]==x.question
        assert "BUSINESS_NET_PROFIT" in prompt
        assert "HEALTH_STATE" in prompt, "V44 topics lost"
        assert "HORAR_SEMANTIC_INTENT_V67" in prompt
        assert "future occurrence" in prompt
        c=sent["operator_context"]
        assert c["questioner_perspective"]=="CLIENT_IS_QUERENT"
        assert c["querent_role"]=="CLIENT" and c["querent_base_house"]==1
        if kind!="SELF":
            assert c["subject_name"]=="Сергій"
            assert c["querent_name"]=="Іван"
            assert c["accepted_identity"] is True
            assert c["subject_base_confirmed"] is True
            assert c["subject_base_house"]==expected[1]
        print("SEMANTIC_WIRE",kind,json.dumps(c,ensure_ascii=False))
        return HTTPReply(g.model_dump(mode="json"))
    monkeypatch.setattr("services.horary.house_semantics_v2.requests.post",post)
    provider=DeepSeekSemanticProvider("offline-fixture","deepseek-chat","https://invalid.invalid")
    r=asyncio.run(house_assistant(x,state(horary_semantic_provider_v2=provider)))
    assert not hasattr(r,"status_code"),getattr(r,"body",None)
    assert len(calls)==1
    assert (r.house_source,r.base_house,r.turned_house,r.resulting_radical_house)==expected,r
    assert r.semantic_graph and r.semantic_graph["graph"]["matter_code"]=="MONEY"
    print("ENGINE_HOUSE",kind,expected)
    if kind=="PARTNER":
        # Actual production case calculation serializer/validator, not a mock.
        q=control_request(False).model_dump(mode="json")
        q.update(question=x.question,house={"mode":"TURNED","reference_house":r.base_house,
            "turned_house_number":r.turned_house},subject_mode="OTHER_PERSON",
            questioner_perspective="CLIENT_IS_QUERENT",
            subject_perspective=r.subject_perspective.model_dump(mode="json"),
            proposition_type=r.proposition_type)
        cr=ChartCalculationRequest.model_validate(q)
        cr=ChartCalculationRequest.model_validate_json(cr.model_dump_json())
        result=calculate(cr)
        assert result.status=="COMPLETED_ANALYSIS",result
        assert result.analysis.house_resolution["radical_house"]==expected[-1]
        # A correctly bound chart can have an unresolved event doctrine.
        assert result.analysis.chart and len(result.analysis.chart["cusps"])==12
        print("CASE_CALCULATION_ENGINE",result.analysis.house_resolution)

def test_real_expert_wire_contains_archived_engine_evidence(monkeypatch):
    completed=analyze(control_request(True))
    assert completed.status=="COMPLETED_ANALYSIS",completed
    saved=CompletedAnalysis.model_validate_json(completed.model_dump_json())
    frozen=saved.model_dump_json()
    audit=saved.analysis.doctrine_comparison["audit_integration_v50"]
    author=saved.analysis.doctrine_comparison["author_integration_v55"]["author_terminal_v63"]
    calls=[]
    def post(url,**kwargs):
        msgs=kwargs["json"]["messages"]
        sent=json.loads(msgs[1]["content"])
        calls.append(sent)
        assert sent["analysis_sha256"]==saved.analysis_sha256
        facts={r["fact_id"]:r for k in ("decisive_evidence","qualifying_evidence") for r in sent.get(k,[])}
        assert any(k.startswith("PARAM:EXPERT_V19:") for k in facts)
        assert facts["PARAM:V50:HOUSE_CONTEXT"]["value"]["value"]==audit["frawley_house_context"]
        for p,row in audit["essential"].items():
            assert facts["PARAM:V50:ESSENTIAL:"+p.upper()]["value"]["value"]==row
        for a,v in author["results"].items():
            data=facts["PARAM:V63:HISTORICAL:"+a.upper()]["value"]["value"]
            assert data["separate_historical_model_result"]==v["historical_judgment"]
            assert data["negative_testimonies"]==v.get("negative_testimonies",[])
        print("EXPERT_WIRE",len(facts),"facts",len(msgs[1]["content"].encode("utf-8")),"bytes")
        print("EXPERT_ENGINE_FACTS",sorted(k for k in facts if k.startswith(("PARAM:V50:","PARAM:V63:"))))
        # Deliberately fabricated citation: real validator MUST reject.
        return HTTPReply({"text":"Тестова відповідь.","cited_fact_ids":["PARAM:V66:INVENTED"]})
    monkeypatch.setattr("services.horary.explanation.requests.post",post)
    class Repo:
        def get(self,h):
            assert h==saved.analysis_sha256
            return saved
    provider=DeepSeekExplanationProvider("offline-fixture","deepseek-chat","https://invalid.invalid")
    result=asyncio.run(expert_interpretation_v22(saved.analysis_sha256,
        state(horary_repository=Repo(),horary_explanation_provider=provider)))
    assert len(calls)==1,result
    assert result["analysis_sha256"]==saved.analysis_sha256
    assert result["expert_interpretation"]["mode"]=="REJECTED",result
    assert not result["expert_interpretation"]["sections"]
    assert saved.model_dump_json()==frozen
    print("EXPERT_INVALID_CITATION_REJECTED; paid_calls=0")
