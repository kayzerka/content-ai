import json,asyncio
from pathlib import Path
from types import SimpleNamespace
from test_horar_audit_pipeline_v51 import request
from services.horary.adapter import analyze
from services.horary.models import CompletedAnalysis
from services.horary.serialization import analysis_sha256
from services.horary.author_integration_v55 import fact_values
from routes.horary_api import expert_interpretation_v22

def test_author_admission_control_and_expert(tmp_path):
    result=analyze(request(True))
    assert result.status=="COMPLETED_ANALYSIS",result
    saved=CompletedAnalysis.model_validate_json(result.model_dump_json())
    assert analysis_sha256(saved.analysis)==saved.analysis_sha256
    report=saved.analysis.doctrine_comparison["author_integration_v55"]
    a=report["author_admission_v61"]
    assert set(a)=={"lilly","frawley","frawley_moon"}
    assert all(v["judgment"]=="INDETERMINATE" for v in a.values())
    moon=next(x for x in a["frawley_moon"]["rows"] if x["contact"]["aspect_name"]=="CONJUNCTION")
    assert "INGRESS_CHANGE_CONTEXT_REQUIRED" in moon["blockers"]
    assert "INTERFERENCE_CONTEXT_REQUIRED" in moon["blockers"]
    assert "AUTHOR_ROLES_NOT_CONFIRMED" in moon["blockers"]
    assert all(not v["event_prediction_certified"] for v in a.values())
    calls=[]
    class Provider:
        model="offline-v61"
        def generate(self,*,system_prompt,payload):
            calls.append(payload)
            return {"text":"fixture only","cited_fact_ids":["PARAM:V61:INVENTED"]}
    class Repository:
        def get(self,h):
            assert h==saved.analysis_sha256
            return saved
    req=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(horary_repository=Repository(),
        horary_explanation_provider=Provider())))
    before=saved.model_dump_json()
    answer=asyncio.run(expert_interpretation_v22(saved.analysis_sha256,req))
    assert len(calls)==1
    assert answer["expert_interpretation"]["mode"]=="REJECTED"
    payload=calls[0]
    found={f.fact_id:f.value for f in (*payload.decisive_evidence,*payload.qualifying_evidence)}
    expected={k:v for k,v in fact_values(report).items() if k.startswith("PARAM:V61:")}
    assert len(expected)==3
    assert all(found[k]=={"authority":"diagnostic","value":v} for k,v in expected.items())
    assert saved.model_dump_json()==before
    audit={"status":"PASS","analysis_sha256":saved.analysis_sha256,"paid_calls":0,
        "canonical_judgment":saved.analysis.final_judgment,
        "canonical_timing":saved.analysis.timing_answer,"author_admission":a,
        "complete_author_doctrine":False}
    out=tmp_path/"author_admission_v61_report.json"
    out.write_text(json.dumps(audit,ensure_ascii=False,indent=2,default=str))
    print("V61 CONTROL + EXPERT PASS; REPORT:",out)
