from types import SimpleNamespace
import pytest
from services.horary.models import HoraryAnalysisRequest,CompletedAnalysis
from services.horary.adapter import analyze
from services.horary.chart_explanation import parameter_only_payload
from services.horary.author_terminal_bridge_v63 import scope_context
from test_horar_audit_pipeline_v51 import request

def explicit():
    x=request(True).model_dump(mode="json")
    x.update(question="Will the matter proceed?",proposition_type="EVENT_OCCURRENCE",questioner_perspective="ASTROLOGER_IS_QUERENT",
        subject_perspective={"questioner_perspective":"ASTROLOGER_IS_QUERENT",
            "querent_role":"ASTROLOGER","subject_base_house":1,"source":"QUESTIONER_PERSPECTIVE",
            "accepted":True,"reason":"explicit own event"},
        author_event_context_v63={"source":"EXPLICIT_ASTROLOGER_SELECTION","subject_house":1,
            "matter_house":2,"matter":"OWN_MONEY","reason":"explicit own money event"})
    return HoraryAnalysisRequest.model_validate_json(__import__("json").dumps(x))

def test_explicit_scope_requires_same_owner_and_target():
    x=explicit()
    v={"frawley_house_context":{"operator_target":{"radical_house":2}}}
    assert scope_context(x,v,"EVENT_OCCURRENCE").matter=="OWN_MONEY"
    assert scope_context(x.model_copy(update={"proposition_type":"PROFIT_OR_GAIN"}),v,"EVENT_OCCURRENCE") is None
    assert scope_context(x,v,"PROFIT_OR_GAIN") is None
    assert scope_context(x,{"frawley_house_context":{"operator_target":{"radical_house":8}}},"EVENT_OCCURRENCE") is None
    assert scope_context(x.model_copy(update={"subject_perspective":None}),v,"EVENT_OCCURRENCE") is None

def test_missing_context_not_invented_and_expert_grounded():
    result=analyze(request(True))
    assert result.status=="COMPLETED_ANALYSIS",result
    saved=CompletedAnalysis.model_validate_json(result.model_dump_json())
    r=saved.analysis.doctrine_comparison["author_integration_v55"]["author_terminal_v63"]
    assert not r["operator_scope_confirmed"]
    assert all(x["historical_judgment"]=="INDETERMINATE" for x in r["results"].values())
    assert not r["canonical_judgment_changed"] and not r["event_prediction_certified"]
    payload=parameter_only_payload(saved)
    for author in ("LILLY","FRAWLEY"):
        assert "PARAM:V63:HISTORICAL:"+author in payload.fact_ids

def test_explicit_scope_reaches_real_adapter_without_automatic_yes():
    result=analyze(explicit())
    assert result.status=="COMPLETED_ANALYSIS",result
    r=result.analysis.doctrine_comparison["author_integration_v55"]
    assert r["frawley_house_selection"]["radical_house"]==2
    assert r["principals"]==["Sun","Mercury"]
    terminal=r["author_terminal_v63"]
    assert terminal["operator_scope_confirmed"]
    assert not terminal["canonical_judgment_changed"]
    assert all(x["symbolic_timing"] is None for x in terminal["results"].values())
    assert all(x["historical_judgment"]=="INDETERMINATE" for x in terminal["results"].values())
