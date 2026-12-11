import json
from test_horar_audit_pipeline_v51 import request
from services.horary.adapter import analyze
from services.horary.models import CompletedAnalysis
from services.horary.chart_explanation import parameter_only_payload
from services.horary.serialization import analysis_sha256

def test_full_author_context_archive_and_grounding(tmp_path):
    result=analyze(request(True))
    assert result.status=="COMPLETED_ANALYSIS",result
    saved=CompletedAnalysis.model_validate_json(result.model_dump_json())
    assert analysis_sha256(saved.analysis)==saved.analysis_sha256
    report=saved.analysis.doctrine_comparison["author_integration_v55"]
    r=report["frawley_context_v62"]
    assert len(r["reception_matrix"])==42
    assert r["moon_role"]=="UNCONFIRMED_QUERENT_CO_SIGNIFICATOR_CANDIDATE"
    assert r["moon_voc"]["status"]=="ASPECT_BEFORE_SIGN_EXIT"
    assert r["planet_context"]["Jupiter"]["ruled_radical_houses"]==[5,8]
    assert r["planet_context"]["Jupiter"]["semantic_interference_role"]=="UNRESOLVED"
    assert any(x["third"]=="Jupiter" and x["channel"]=="MOON_DIRECT" for x in r["interference"])
    assert not r["complete"] and r["event_judgment"] is None
    facts=parameter_only_payload(saved)
    found={f.fact_id:f.value for f in (*facts.decisive_evidence,*facts.qualifying_evidence)}
    for p in r["planet_context"]:
        f=found["PARAM:V62:RECEPTION:"+p.upper()]["value"]
        assert len(f)==6 and all(x["actor"]==p for x in f)
    assert found["PARAM:V62:PLANET_CONTEXT"]["value"]==r["planet_context"]
    out=tmp_path/"horar_author_context_v62_report.json"
    out.write_text(json.dumps({"status":"PASS","analysis_sha256":saved.analysis_sha256,
        "analysis":saved.model_dump(mode="json")["analysis"],"paid_calls":0,
        "complete_author_doctrine":False},ensure_ascii=False,indent=2))
    print("V62 CONTROL REPORT:",out)
