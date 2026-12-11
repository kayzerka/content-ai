"""Real adapter -> archived snapshot -> expert endpoint -> offline provider.
No browser, no live database, no network requests, no paid AI."""
import asyncio
from types import SimpleNamespace
import pytest
from services.horary.adapter import analyze
from services.horary.models import HoraryAnalysisRequest,CompletedAnalysis
from services.horary.serialization import analysis_sha256
from services.horary.chart_explanation import parameter_only_payload
from routes.horary_api import expert_interpretation_v22

def request(enabled):
    return HoraryAnalysisRequest.model_validate({
        "question":"Чи почну я заробляти онлайн?",
        "event":{"datetime":"2026-12-06T22:04:18+01:00","timezone":"Europe/Berlin",
                 "latitude":51.6576909,"longitude":6.617087},
        "house":{"mode":"RADICAL","radical_house":2},
        "include_doctrine_comparison":enabled,
    })

@pytest.fixture(scope="module")
def results():
    off=analyze(request(False))
    on=analyze(request(True))
    assert off.status==on.status=="COMPLETED_ANALYSIS",(off,on)
    return off,on

def test_adapter_opt_in_preserves_authority(results):
    off,on=results
    assert "audit_integration_v50" not in (off.analysis.doctrine_comparison or {})
    r=on.analysis.doctrine_comparison["audit_integration_v50"]
    assert r["authority"]=="DIAGNOSTIC_ONLY"
    assert len(r["essential"])==7
    assert r["frawley_house_context"]["operator_target"]["radical_house"]==2
    for field in ("chart","house_resolution","significators","perfection","final_judgment","timing_answer"):
        assert getattr(off.analysis,field)==getattr(on.analysis,field),field
    assert analysis_sha256(on.analysis)==on.analysis_sha256
    assert off.analysis_sha256!=on.analysis_sha256

def test_expert_endpoint_receives_exact_archived_facts(results):
    _,on=results
    saved=CompletedAnalysis.model_validate_json(on.model_dump_json())
    expected=saved.analysis.doctrine_comparison["audit_integration_v50"]
    expected_rows={"PARAM:V50:HOUSE_CONTEXT":expected["frawley_house_context"]}
    expected_rows.update({"PARAM:V50:ESSENTIAL:"+p.upper():v for p,v in expected["essential"].items()})
    calls=[]
    class OfflineProvider:
        model="offline-v51"
        def generate(self,*,system_prompt,payload):
            calls.append((system_prompt,payload))
            # Deliberately invalid: test transport and rejection, never fabricate approved prose.
            return {"text":"fixture only","cited_fact_ids":["PARAM:V51:INVENTED"]}
    class Repository:
        def get(self,h):
            assert h==saved.analysis_sha256
            return saved
    req=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
        horary_repository=Repository(),horary_explanation_provider=OfflineProvider())))
    before=saved.model_dump_json()
    result=asyncio.run(expert_interpretation_v22(saved.analysis_sha256,req))
    assert result["analysis_sha256"]==saved.analysis_sha256
    assert len(calls)==1,result
    prompt,payload=calls[0]
    assert payload.analysis_sha256==saved.analysis_sha256
    rows={f.fact_id:f for f in (*payload.decisive_evidence,*payload.qualifying_evidence)}
    for fid,value in expected_rows.items():
        assert rows[fid].value=={"authority":"diagnostic","value":value},fid
    assert result["expert_interpretation"]["mode"]=="REJECTED",result
    assert saved.model_dump_json()==before
    assert not result["expert_interpretation"]["sections"]
    fallback=parameter_only_payload(saved)
    assert set(expected_rows)<=fallback.fact_ids
    print("V51: exact archived evidence reached offline provider; fabricated ID rejected; paid calls=0")
