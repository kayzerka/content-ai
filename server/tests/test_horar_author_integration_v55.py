import asyncio
from types import SimpleNamespace
from test_horar_audit_pipeline_v51 import request
from services.horary.adapter import analyze
from services.horary.models import CompletedAnalysis
from services.horary.serialization import analysis_sha256
from services.horary.author_integration_v55 import fact_values
from routes.horary_api import expert_interpretation_v22

def test_real_author_integration_and_offline_expert():
    off,on=analyze(request(False)),analyze(request(True))
    assert off.status==on.status=="COMPLETED_ANALYSIS",(off,on)
    assert "author_integration_v55" not in off.analysis.doctrine_comparison
    r=on.analysis.doctrine_comparison["author_integration_v55"]
    assert r["authority"]=="DIAGNOSTIC_ONLY"
    assert len(r["lilly"]["rows"])==7
    assert r["principals"]==["Sun","Mercury"]
    assert r["pair_basis"]=="CANONICAL_PAIR_RESEARCH_ONLY"
    assert any(x["contact"]["aspect_name"]=="CONJUNCTION" for x in r["frawley_contacts"]["direct_candidates"])
    assert any(x["contact"]["aspect_name"]=="CONJUNCTION" for x in r["moon_contacts"]["direct_candidates"])
    assert not r["independent_terminal_judgment"]
    for field in ("chart","significators","perfection","final_judgment","timing_answer"):
        assert getattr(off.analysis,field)==getattr(on.analysis,field),field
    saved=CompletedAnalysis.model_validate_json(on.model_dump_json())
    assert analysis_sha256(saved.analysis)==saved.analysis_sha256
    expected=fact_values(saved.analysis.doctrine_comparison["author_integration_v55"])
    calls=[]
    class Provider:
        model="offline-v55"
        def generate(self,*,system_prompt,payload):
            calls.append((system_prompt,payload))
            return {"text":"fixture only","cited_fact_ids":["PARAM:V55:INVENTED"]}
    class Repository:
        def get(self,h):
            assert h==saved.analysis_sha256
            return saved
    req=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
        horary_repository=Repository(),horary_explanation_provider=Provider())))
    before=saved.model_dump_json()
    result=asyncio.run(expert_interpretation_v22(saved.analysis_sha256,req))
    assert len(calls)==1,result
    prompt,payload=calls[0]
    assert "V55: Historical profiles" in prompt
    found={f.fact_id:f.value for f in (*payload.decisive_evidence,*payload.qualifying_evidence)}
    for k,v in expected.items():assert found[k]=={"authority":"diagnostic","value":v},k
    assert result["expert_interpretation"]["mode"]=="REJECTED"
    assert saved.model_dump_json()==before
    print("V55 AUTHOR PIPELINE PASS; paid calls=0; canonical judgment unchanged")
