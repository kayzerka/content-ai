"""Focused expert mode regression, no paid provider calls."""
import pytest
from services.horary.explanation import GroundedHoraryExplanationPayload, GroundedFact, ExplanationError
from services.horary.expert_interpretation import validate_expert, explain, MODE

def fixture():
    fact = GroundedFact(fact_id="ROLE:QUERENT:PLANET", category="ROLE", value="Venus", source="significators.querent.planet")
    return GroundedHoraryExplanationPayload(analysis_sha256="b"*64, question="Чи варто починати заняття?",
        house_resolution={"radical_house":3}, querent={"planet":"Venus"}, final_judgment={},
        perfection_of_matter={}, decisive_evidence=(fact,))

def response():
    fid="ROLE:QUERENT:PLANET"
    p = fixture()
    return {"analysis_sha256":p.analysis_sha256,"question":p.question,"question_intent":None,"subject_label":None,
            "summary":"Кверент — Венера.", "judgment_explanation":"Роль планети сама не встановлює результат.",
            "practical_interpretation":"Це один із факторів оцінки.",
            "supporting_factors":[], "qualifying_factors":[], "blocking_factors":[], "limitations":[],
            "cited_fact_ids":[fid], "unsupported_claims":[],
            "claim_evidence":{k:[fid] for k in ("summary","judgment_explanation","practical_interpretation")}}

def test_accept_role_consistent_expert_response():
    result, claims = validate_expert(response(),fixture())
    assert result.summary == "Кверент — Венера."
    assert claims["summary"] == ["ROLE:QUERENT:PLANET"]

@pytest.mark.parametrize("replacement", ["Кверент — Марс.", "Остаточне судження: YES.", "Подія буде через 3 тижні."])
def test_reject_false_claim_with_valid_id(replacement):
    raw=response()
    raw["summary"]=replacement
    with pytest.raises(ExplanationError):
        validate_expert(raw, fixture())

def test_provider_unavailable_no_paid_calls(horary_completed):
    record, body=explain(horary_completed,None)
    assert record is None
    assert body["interpretation_mode"]=="PROVIDER_UNAVAILABLE"


@pytest.mark.parametrize("key,value",[("analysis_sha256","c"*64),("question","Different question"),
    ("question_intent","EVENT"),("subject_label","Different subject")])
def test_expert_rejects_identity_mismatch(key,value):
    raw=response()
    raw[key]=value
    with pytest.raises(ExplanationError):
        validate_expert(raw,fixture())


def _panel_fixture(value="Венера",source="significators.querent",authority="engine"):
    p=fixture()
    extra=GroundedFact(fact_id="PARAM:ROLE:SIGNIFICATORS.QUERENT",category="CHART_PARAMETER",
        value={"value":value,"group":"roles","authority":authority},source=source)
    return p.model_copy(update={"decisive_evidence":p.decisive_evidence+(extra,)})

def _alias_response(fid):
    raw=response()
    raw["cited_fact_ids"]=[fid]
    raw["claim_evidence"]={k:[fid] for k in raw["claim_evidence"]}
    return raw

def test_local_role_panel_reference_is_equivalent():
    fid="PARAM:ROLE:SIGNIFICATORS.QUERENT"
    raw=_alias_response(fid)
    result,bindings=validate_expert(raw,_panel_fixture())
    assert bindings["summary"]==[fid,"ROLE:QUERENT:PLANET"]
    assert set(result.cited_fact_ids)=={fid,"ROLE:QUERENT:PLANET"}
    assert raw["claim_evidence"]["summary"]==[fid]

@pytest.mark.parametrize("changes",[
    {"value":"Марс"},{"source":"significators.quesited"},{"authority":"diagnostic"},
])
def test_role_panel_non_equivalence_rejected(changes):
    with pytest.raises(ExplanationError):
        validate_expert(_alias_response("PARAM:ROLE:SIGNIFICATORS.QUERENT"),_panel_fixture(**changes))

def test_wrong_role_planet_still_rejected_with_equivalent_alias():
    raw=_alias_response("PARAM:ROLE:SIGNIFICATORS.QUERENT")
    raw["summary"]="Кверент — Марс."
    with pytest.raises(ExplanationError):
        validate_expert(raw,_panel_fixture())

def test_legacy_role_identity_citation_local_normalization():
    p=fixture()
    fid="ROLE:QUERENT:Venus"
    p=p.model_copy(update={"decisive_evidence":p.decisive_evidence+(
        GroundedFact(fact_id=fid,category="ROLE",value="Venus",source="significators.querent"),)})
    result,bindings=validate_expert(_alias_response(fid),p)
    assert bindings["summary"]==[fid,"ROLE:QUERENT:PLANET"]
    assert set(result.cited_fact_ids)=={fid,"ROLE:QUERENT:PLANET"}

def test_never_infer_role_reference_from_placement():
    p=fixture()
    fid="PARAM:PLANET:VENUS"
    p=p.model_copy(update={"decisive_evidence":p.decisive_evidence+(
        GroundedFact(fact_id=fid,category="CHART_PARAMETER",value={"value":"Venus in Scorpio"},source="chart.planets.venus"),)})
    with pytest.raises(ExplanationError):
        validate_expert(_alias_response(fid),p)

def test_rejected_attempts_preserve_raw_provider_responses(monkeypatch):
    from services.horary import expert_interpretation as e
    from services.horary.explanation import DeepSeekExplanationProvider
    monkeypatch.setenv("HORAR_EXPERT_REPAIR","1")
    provider=DeepSeekExplanationProvider("test","test","https://example.invalid")
    calls=[]
    def generate(**kw):
        calls.append(kw)
        return {"draft":len(calls)}
    def reject(*args):
        raise ExplanationError("TEST","Missing citation")
    monkeypatch.setattr(provider,"generate",generate)
    monkeypatch.setattr(e,"validate_expert",reject)
    trace=[]
    with pytest.raises(ExplanationError):
        e._generate_checked(provider,fixture(),trace)
    assert [r["raw_response"] for r in trace]==[{"draft":1},{"draft":2}]
    assert all(r["status"]=="REJECTED" and r["detail"]=="Missing citation" for r in trace)
