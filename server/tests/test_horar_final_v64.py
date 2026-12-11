from types import SimpleNamespace
import pytest
from services.horary.models import HoraryAnalysisRequest,ChartCalculationRequest
from services.horary.calculation import calculate
from services.horary.author_terminal_bridge_v63 import scope_context
from services.horary.chart_explanation import parameter_only_payload
from test_horar_author_terminal_v63 import explicit

def marriage():
    raw=explicit().model_dump(mode="json")
    raw["question"]="Will I marry my intended partner?"
    raw["house"]={"mode":"RADICAL","radical_house":7}
    raw["proposition_type"]="RELATIONSHIP_UNION"
    raw["author_event_context_v63"]={"source":"EXPLICIT_ASTROLOGER_SELECTION",
        "subject_house":1,"matter_house":7,"matter":"MARRIAGE",
        "reason":"Explicit marriage question","marriage_intended":True}
    return raw

def test_scope_is_type_and_house_bound():
    x=HoraryAnalysisRequest.model_validate(marriage())
    v={"frawley_house_context":{"operator_target":{"radical_house":7}}}
    assert scope_context(x,v,"RELATIONSHIP_UNION").marriage_intended is True
    assert scope_context(x,v,"EVENT_OCCURRENCE") is None
    assert scope_context(x.model_copy(update={"proposition_type":"EVENT_OCCURRENCE"}),v,"EVENT_OCCURRENCE") is None
    assert scope_context(x,{"frawley_house_context":{"operator_target":{"radical_house":2}}},"RELATIONSHIP_UNION") is None

def test_case_transport_and_round_trip():
    raw=marriage()
    req=ChartCalculationRequest.model_validate(raw)
    assert req.semantic_metadata["author_event_context_v63"]==raw["author_event_context_v63"]
    assert req.author_event_context_v63 is None
    restored=ChartCalculationRequest.model_validate_json(req.model_dump_json())
    assert restored.semantic_metadata==req.semantic_metadata
    assert restored.include_doctrine_comparison is True

def test_case_calculation_and_expert_archive():
    req=ChartCalculationRequest.model_validate(marriage())
    result=calculate(req)
    assert result.status=="COMPLETED_ANALYSIS",result
    r=result.analysis.doctrine_comparison["author_integration_v55"]["author_terminal_v63"]
    assert r["proposition_type"]=="RELATIONSHIP_UNION"
    assert r["operator_scope_confirmed"] is True
    assert r["complete_author_doctrine"] is False
    assert not r["canonical_judgment_changed"]
    from services.horary.models import CompletedAnalysis
    restored=CompletedAnalysis.model_validate_json(result.model_dump_json())
    payload=parameter_only_payload(restored)
    rows={f.fact_id:f.value for f in (*payload.decisive_evidence,*payload.qualifying_evidence)}
    for author in ("lilly","frawley"):
        fact=rows["PARAM:V63:HISTORICAL:"+author.upper()]["value"]
        v=r["results"][author]
        assert v["contract"]=="AUTHOR_HISTORICAL_MARRIAGE_V64"
        assert fact["negative_testimonies"]==v["negative_testimonies"]
        assert fact["historical_source"]==v["source"]
        assert fact["separate_historical_model_result"]==v["historical_judgment"]
        assert v["symbolic_timing"] is None
