"""Offline contract tests. Mock model output is not semantic accuracy."""
import pytest
from services.horary.hybrid_v3_provider import HybridV3Provider, HybridTransportError
from services.horary.house_semantics_v2 import SemanticProviderError
from services.horary.explanation import GroundedFact, GroundedHoraryExplanationPayload

class FakeTransport:
    def __init__(self, raw):
        self.raw=raw
        self.calls=[]
    def complete(self,operation,prompt,data,schema):
        self.calls.append(operation)
        return self.raw

def graph(question):
    return {"schema_version":"HORAR_SEMANTIC_QUESTION_GRAPH_V3",
        "normalized_question":question,"subject_scope":"SELF","subject_label":"querent",
        "subject_relationship":None,"matter_code":"NO_CERTIFIED_RULE","matter_description":"Elementary learning",
        "event_kind":"STATE","event_description":"Evaluate benefit",
        "question_intent":"ADVISABILITY","timing_intent":"NONE","advisory_matter_house":3,
        "entities":[],"relations":[],"qualifiers":[],"ambiguity":[]}

def test_graph_one_call():
    q="Чи варто мені брати додаткові уроки?"
    t=FakeTransport(graph(q))
    result=HybridV3Provider(t).classify_graph(q)
    assert result.question_intent=="ADVISABILITY"
    assert t.calls==["SEMANTIC_GRAPH"]

@pytest.mark.parametrize("patch",[{"normalized_question":"Different"},{"question_intent":None},
                                 {"timing_intent":None},{"radical_house":7}])
def test_bad_graph_rejected_without_retry(patch):
    q="Чи варто мені брати додаткові уроки?"
    t=FakeTransport({**graph(q),**patch})
    with pytest.raises(SemanticProviderError):
        HybridV3Provider(t).classify_graph(q)
    assert len(t.calls)==1

def test_other_person_identity_not_replaced():
    q="Чи варто дитині брати уроки?"
    t=FakeTransport(graph(q))
    with pytest.raises(SemanticProviderError):
        HybridV3Provider(t).classify_graph_with_context(q,{"subject_mode":"OTHER_PERSON",
            "subject_name":"Child","relationship":"CHILD","accepted_identity":True})

def make_payload():
    rows=tuple(GroundedFact(fact_id="PARAM:"+key,category="CHART_PARAMETER",
            value={"label":key,"value":"test","priority":priority,"authority":"geometry"},
            source="chart") for key,priority in [("A","primary"),("B","support"),("C","background"),("D","background"),("E","background")])
    return GroundedHoraryExplanationPayload(analysis_sha256="b"*64,question="test",
        house_resolution={"radical_house":3},final_judgment={},perfection_of_matter={},decisive_evidence=rows)

def test_valid_selection_single_call():
    t=FakeTransport({"selected_fact_ids":["F001","F002","F003"]})
    assert "PARAM:A" in HybridV3Provider(t).select_chart(make_payload())
    assert t.calls==["SELECT_CHART_EVIDENCE"]

@pytest.mark.parametrize("ids",[["F003","F004","F005"],
    ["F001","F002","F999"],["F001","F001","F002"],["F001"]])
def test_selection_rejects_false_pass(ids):
    t=FakeTransport({"selected_fact_ids":ids})
    with pytest.raises(HybridTransportError):
        HybridV3Provider(t).select_chart(make_payload())
    assert len(t.calls)==1

def test_unknown_operation_rejected():
    t=FakeTransport({})
    with pytest.raises(HybridTransportError,match="OPERATION_NOT_SUPPORTED"):
        HybridV3Provider(t).generate(system_prompt="unknown",payload=make_payload())
    assert t.calls==[]


def test_selection_legacy_adapter_returns_only_original_selection():
    t=FakeTransport({"selected_fact_ids":["F001","F003","F004"]})
    provider=HybridV3Provider(t)
    raw=provider.generate(system_prompt="Select the most relevant existing PARAM: facts",payload=make_payload())
    assert raw=={"selected_fact_ids":["PARAM:A","PARAM:C","PARAM:D"]}

def test_references_are_request_local_and_deterministic():
    from services.horary.hybrid_v3_provider import reference_map
    facts=make_payload().decisive_evidence
    assert reference_map(facts)==reference_map(reversed(facts))
    assert reference_map(facts)["F001"]=="PARAM:A"


def expert_payload():
    fact=GroundedFact(fact_id="ROLE:QUERENT:PLANET",category="ROLE",value="Venus",source="significators.querent.planet")
    return GroundedHoraryExplanationPayload(analysis_sha256="b"*64,question="Чи варто починати заняття?",
        house_resolution={"radical_house":3},querent={"planet":"Venus"},final_judgment={},
        perfection_of_matter={},decisive_evidence=(fact,))

def expert_raw(payload):
    return {"identity":{"analysis_sha256":payload.analysis_sha256,"question":payload.question,
                        "question_intent":None,"subject_label":None},"status":"INTERPRETED",
            "claims":[{"section":k,"text":v,"fact_ids":["F001"]} for k,v in (
                ("summary","Кверент — Венера."),
                ("judgment_explanation","Роль планети сама не встановлює результат."),
                ("practical_interpretation","Це один із факторів оцінки."))]}

def test_expert_expands_exact_claim_references():
    p=expert_payload()
    t=FakeTransport(expert_raw(p))
    raw=HybridV3Provider(t).generate(system_prompt="HORAR_EXPERT_EVIDENCE_V1",payload=p)
    assert raw["claim_evidence"]["summary"]==["ROLE:QUERENT:PLANET"]
    assert t.calls==["EXPERT_STRUCTURED_CLAIMS"]

def test_expert_rejects_mars_with_valid_venus_ref():
    from services.horary.explanation import ExplanationError
    p=expert_payload()
    raw=expert_raw(p)
    raw["claims"][0]["text"]="Кверент — Марс."
    with pytest.raises(ExplanationError):
        HybridV3Provider(FakeTransport(raw)).generate(system_prompt="HORAR_EXPERT_EVIDENCE_V1",payload=p)

def test_expert_rejects_unknown_ref():
    p=expert_payload()
    raw=expert_raw(p)
    raw["claims"][0]["fact_ids"]=["F999"]
    with pytest.raises(HybridTransportError):
        HybridV3Provider(FakeTransport(raw)).generate(system_prompt="HORAR_EXPERT_EVIDENCE_V1",payload=p)

def test_expert_rejects_wrong_question():
    p=expert_payload()
    raw=expert_raw(p)
    raw["identity"]["question"]="Another question"
    with pytest.raises(HybridTransportError):
        HybridV3Provider(FakeTransport(raw)).generate(system_prompt="HORAR_EXPERT_EVIDENCE_V1",payload=p)

@pytest.mark.parametrize("text",["This is a completely English answer.","Это объяснение не имеет смысла.","這是一個回答","Це інтерпретація. 这是错误"])
def test_mixed_or_wrong_language_surface_rejected(text):
    from services.horary.hybrid_v3_provider import validate_ukrainian_surface
    with pytest.raises(HybridTransportError):
        validate_ukrainian_surface([text])

def test_ukrainian_surface_accepts_ukrainian():
    from services.horary.hybrid_v3_provider import validate_ukrainian_surface
    validate_ukrainian_surface(["Кверент — Венера. Це один із чинників оцінки."])
