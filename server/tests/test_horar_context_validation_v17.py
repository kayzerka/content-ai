
import copy
import pytest
from services.horary.explanation import validate_provider_response
from services.horary.explanation_claims import validate_authority_claims, SemanticClaimError
from services.horary.serialization import serialize_structure
from services.horary.chart_explanation import enrich_payload,attach_chart_interpretation,chart_summary
from services.horary.explanation import build_grounding_payload
from services.horary.context_claims_v17 import claim_values,validate_context_claims,coverage
from test_horar_validator_scope_v13 import payload,response,citations
from test_horar_context_evidence_v14 import result

@pytest.mark.parametrize("separator",[" — "," – ","; ",", "])
@pytest.mark.parametrize("predicate",["вони мають статус NOT_EVALUABLE","вони залишаються зі статусом NOT_EVALUABLE",
                                     "вони перебувають у статусі NOT_EVALUABLE","вони — NOT_EVALUABLE",
                                     "вони не оцінені (NOT_EVALUABLE)"])
def test_scoped_status(payload,separator,predicate):
    sentence="Прямий механізм і трансляції не є заблокованими"+separator+predicate+"."
    assert validate_provider_response(response(payload,blockers_explanation=sentence),payload).blockers_explanation==sentence

@pytest.mark.parametrize("status",["BLOCKED","CERTIFIED","FAKE_STATUS"])
def test_false_anaphoric_status(payload,status):
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(payload,blockers_explanation=
          "Прямий механізм і трансляції не є заблокованими — вони мають статус "+status+"."),payload)

@pytest.mark.parametrize("status",["BLOCKED","CERTIFIED"])
def test_mutated_route(payload,status):
    pom=serialize_structure(payload.perfection_of_matter)
    pom["translations"][0]["status"]=status
    p=payload.model_copy(update={"perfection_of_matter":pom})
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(response(p,blockers_explanation=
            "Прямий механізм і трансляції не є заблокованими — вони мають статус NOT_EVALUABLE."),p)

def test_all_context_claims(result):
    p=enrich_payload(result,build_grounding_payload(result))
    rows=result.analysis.doctrine_comparison["context_evidence"]["contexts"]
    raw={r["context_id"]:{**claim_values(r),"focus":"RECEPTION"} for r in rows}
    ids=["PARAM:CONTEXT:"+cid for cid in raw]
    assert validate_context_claims(raw,p,ids)==raw
    assert coverage(rows,raw)["status"]=="VALIDATED"
    for cid in raw:
        bad=copy.deepcopy(raw)
        bad[cid]["directions"][0][2]=not bad[cid]["directions"][0][2]
        validated=validate_context_claims(bad,p,ids)
        assert cid not in validated
        assert len(validated)==len(raw)-1
    assert len(validate_context_claims(raw,p,ids[:-1]))==len(raw)-1
    bad=copy.deepcopy(raw)
    cid=next(iter(bad))
    bad[cid]["directions"][0][2]=int(bad[cid]["directions"][0][2])
    assert cid not in validate_context_claims(bad,p,ids)
    bad=copy.deepcopy(raw)
    bad[cid]["outcome"]="YES"
    assert cid not in validate_context_claims(bad,p,ids)
    # Full API model preserves only independently validated rows.
    base=response(p,cited_fact_ids=sorted(set(citations(p)+ids)))
    checked=validate_provider_response(base.model_copy(update={"context_claims":raw}),p)
    assert checked.context_claims==raw
    rejected=validate_provider_response(base.model_copy(update={"context_claims":bad}),p)
    assert cid not in rejected.context_claims
    panel=attach_chart_interpretation(result,{"explanation":checked.model_dump(mode="json")})["chart_interpretation"]
    assert panel["context_explanations"]["ai_coverage"]["status"]=="VALIDATED"
    assert all(r["ai_status"]=="AI_VALIDATED_STRUCTURED" for r in panel["context_explanations"]["contexts"])
    fallback=chart_summary(result)["chart_interpretation"]["context_explanations"]
    assert fallback["ai_coverage"]["status"]=="DETERMINISTIC_ONLY"
    assert len(fallback["contexts"])==len(rows)

from test_house_assistant import api

@pytest.mark.parametrize("transport_status,expected_code",[
    (402,"HOUSE_SEMANTIC_PROVIDER_BALANCE_REQUIRED"),
    (429,"HOUSE_SEMANTIC_PROVIDER_TRANSPORT_ERROR"),
])
def test_graph_transport_402(api,monkeypatch,transport_status,expected_code):
    from services.horary.house_semantics_v2 import SemanticProviderError
    client,app=api
    calls=[]
    class Provider:
        def classify_graph(self,question):
            calls.append(question)
            raise SemanticProviderError(f"GRAPH_TRANSPORT_ERROR:HTTPError:{transport_status}")
    monkeypatch.setenv("HORARY_GRAPH_V3_ENABLED","1")
    monkeypatch.setattr(app.state,"horary_semantic_provider_v2",Provider())
    question="Чи отримаю лист?"
    r=client.post("/api/horary/house-assistant",json={"question":question,"subject_mode":"SELF"})
    assert calls==[question],r.text
    assert r.status_code==503,r.text
    assert r.json()["code"]==expected_code
