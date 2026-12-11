
import json
import pytest
from services.horary.chart_explanation import enrich_payload,recover_chart_sections
from services.horary.explanation import build_grounding_payload,DeepSeekExplanationProvider
from services.horary.context_claims_v17 import context_reference_catalogue,resolve_context_references
from test_horar_context_evidence_v14 import result
from test_horar_validator_scope_v13 import payload,response,citations
from services.horary.explanation_claims import validate_authority_claims,SemanticClaimError

def test_reference_contract(result):
    p=enrich_payload(result,build_grounding_payload(result))
    cat=context_reference_catalogue(p)
    raw={cid:{"fact_id":row["fact_id"],"focus":"RECEPTION"} for cid,row in cat.items()}
    claims,ids=resolve_context_references(raw,p)
    assert len(claims)==len(ids)==4
    for cid,row in cat.items():
        assert claims[cid]=={**row["values"],"focus":"RECEPTION"}
    cid=next(iter(raw))
    raw[cid]["fact_id"]="PARAM:CONTEXT:OTHER"
    assert cid not in resolve_context_references(raw,p)[0]
    raw[cid]={"fact_id":cat[cid]["fact_id"],"focus":"RECEPTION","outcome":"YES"}
    assert cid not in resolve_context_references(raw,p)[0]

def test_bounded_provider_repair(result,monkeypatch):
    p=enrich_payload(result,build_grounding_payload(result))
    cat=context_reference_catalogue(p)
    calls=[]
    class Reply:
        def __init__(self,value):self.value=value
        def raise_for_status(self):pass
        def json(self):return {"choices":[{"message":{"content":json.dumps(self.value)}}]}
    def post(*args,**kwargs):
        calls.append(kwargs["json"])
        if len(calls)==1:return Reply({"cited_fact_ids":[],"context_claims":None})
        return Reply({"context_references":{cid:{"fact_id":row["fact_id"],"focus":"RECEPTION"} for cid,row in cat.items()}})
    monkeypatch.setattr("services.horary.explanation.requests.post",post)
    raw=DeepSeekExplanationProvider("test","mock","https://invalid").generate(system_prompt="test",payload=p)
    assert len(calls)==2
    assert len(raw["context_claims"])==4
    assert set(raw["cited_fact_ids"])=={row["fact_id"] for row in cat.values()}

def test_live_status_predicate(payload):
    text="Прямий механізм і трансляції не є заблокованими — вони залишаються NOT_EVALUABLE."
    validate_authority_claims(response(payload,blockers_explanation=text),payload)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(payload,blockers_explanation=text.replace("NOT_EVALUABLE","CERTIFIED")),payload)
