from types import SimpleNamespace
import pytest
from services.horary.comparison_context_v70 import house_context,generate_checked
from services.horary.explanation import ExplanationError

def test_longitude_geometry_difference_not_hidden_by_status_agreement():
    def row(h):
        return {"subject_significator":"Sun","event_significator":"Mercury",
            "planet_houses_longitude_only":{"Sun":h,"Mercury":h},
            "judgment":{"status":"NOT_EVALUABLE"}}
    r=house_context({"primary_system":"REGIOMONTANUS","judgment_comparison":"CONSISTENT",
        "systems":{"REGIOMONTANUS":row(4),"PLACIDUS":row(4),"WHOLE_SIGN":row(5)},
        "verdicts":dict.fromkeys(("REGIOMONTANUS","PLACIDUS","WHOLE_SIGN"),"NOT_EVALUABLE"),
        "differences":[]})
    assert r["judgment_comparison"]=="CONSISTENT"
    assert len(r["role_angularity_changes"])==2
    assert all(x["primary_class"]=="ANGULAR" and x["alternative_class"]=="SUCCEDENT" for x in r["role_angularity_changes"])
    assert not r["canonical_judgment_changed"]

def test_bounded_regeneration_and_no_validation_bypass():
    payload=SimpleNamespace(fact_ids={"PARAM:V63:HISTORICAL:LILLY"})
    calls=[]
    class Provider:
        def generate(self,*,system_prompt,payload):
            calls.append(system_prompt)
            return len(calls)
    def validate(raw,p):
        if raw==1:raise ValueError("Invalid V24 schema")
        return "validated",["PARAM:V63:HISTORICAL:LILLY"]
    assert generate_checked(Provider(),"prompt",payload,validate)[0]=="validated"
    assert len(calls)==2
    calls.clear()
    def missing(raw,p):return "text",[]
    with pytest.raises(ValueError,match="not cited"):generate_checked(Provider(),"prompt",payload,missing)
    assert len(calls)==2
    calls.clear()
    def contradictory(raw,p):raise ExplanationError("AI_EXPLANATION_GROUNDING_REJECTED","Contradiction")
    with pytest.raises(ExplanationError):generate_checked(Provider(),"prompt",payload,contradictory)
    assert len(calls)==2
