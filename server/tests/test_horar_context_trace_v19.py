
import json
from services.horary.context_claims_v17 import (context_reference_catalogue,
    resolve_context_references,context_repair_prompt)
from services.horary.chart_explanation import enrich_payload,chart_citation_tokens
from services.horary.explanation import build_grounding_payload,DeepSeekExplanationProvider
from test_horar_context_evidence_v14 import result

def test_exact_alias_resolution(result):
    p=enrich_payload(result,build_grounding_payload(result))
    cat=context_reference_catalogue(p)
    reverse={v:k for k,v in chart_citation_tokens(p).items()}
    refs={cid:{"fact_id":reverse[row["fact_id"]],"focus":"RECEPTION"} for cid,row in cat.items()}
    accepted,ids=resolve_context_references(refs,p)
    assert len(accepted)==len(ids)==4
    first,second=list(refs)[:2]
    refs[first]["fact_id"]=refs[second]["fact_id"]
    assert first not in resolve_context_references(refs,p)[0]

def test_repair_explicit_schema(result,monkeypatch,caplog):
    p=enrich_payload(result,build_grounding_payload(result))
    cat=context_reference_catalogue(p)
    missing={cid:row["fact_id"] for cid,row in cat.items()}
    expected=json.loads(context_repair_prompt(missing))
    calls=[]
    class Reply:
        def __init__(self,data):self.data=data
        def raise_for_status(self):pass
        def json(self):return {"choices":[{"message":{"content":json.dumps(self.data)}}]}
    def post(*args,**kwargs):
        calls.append(kwargs["json"])
        if len(calls)==1:return Reply({"cited_fact_ids":[],"context_claims":None})
        assert context_repair_prompt(missing) in calls[-1]["messages"][-1]["content"]
        return Reply(expected)
    monkeypatch.setattr("services.horary.explanation.requests.post",post)
    raw=DeepSeekExplanationProvider("test","mock","https://invalid").generate(system_prompt="test",payload=p)
    assert len(calls)==2
    assert len(raw["context_claims"])==4
    assert "stage=provider_final" in caplog.text
