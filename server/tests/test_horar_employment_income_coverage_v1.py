import json
import pytest
from services.horary.employment_income_coverage_v1 import normalize,dimensions
from services.horary.semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph
from services.horary.house_assistant import HouseAssistantRequest,validate_recommendation
from services.horary.modern_house_primary_v1 import apply_primary
from services.horary.complex_role_graph_v78 import plan,MARKER
from services.horary.models import ChartCalculationRequest,CompletedAnalysis
from services.horary.calculation import calculate

def fixture(question,other=False,matter="CAREER"):
    subject="Test subject" if other else "SELF"
    form={"questioner_perspective":"CLIENT_IS_QUERENT","querent_role":"CLIENT",
          "subject_name":subject,"relationship":"SPOUSE","subject_base_house":7,
          "base_house_source":"EXPLICIT_BASE_HOUSE","accepted":True,"explicit":True,
          "perspective_resolved":True,"reason":"Regression"} if other else None
    g=SemanticQuestionGraph.model_validate_json(json.dumps(dict(normalized_question=question,
        subject_scope="RELATED_PERSON" if other else "SELF",subject_label=subject,
        subject_relationship="SPOUSE" if other else None,matter_code=matter,matter_description="Початковий предмет",
        event_kind="OCCUR",event_description=question,question_intent="EVENT",timing_intent="WITHIN_PERIOD",
        entities=[dict(entity_id="q",label=subject,kind="PERSON",role="SUBJECT"),dict(entity_id="m",label="Предмет",kind="OTHER",role="MATTER")],
        relations=[dict(source_id="q",target_id="m",relation="HAS_MATTER")],
        knowledge_path=[dict(topic="CAREER_OFFICE" if matter=="CAREER" else "OWN_RESOURCES",owner_id="q",target_id="m")]),ensure_ascii=False))
    q=HouseAssistantRequest(question=question,questioner_perspective="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON" if other else "SELF",subject_perspective=form)
    return g,q,form

@pytest.mark.parametrize("question,other,expected",[
    ("Чи знайду високооплачувану роботу зі збільшеним доходом у 2027 році?",False,[(1,10),(1,2)]),
    ("Чи знайде мій чоловік високооплачувану роботу зі збільшеним доходом у 2027 році?",True,[(7,4),(7,8)]),
    ("Will I find a higher-paying job with increased income?",False,[(1,10),(1,2)]),
    ("Will I find a higher-paying job?",False,[(1,10),(1,2)]),
    ("Чи знайду краще оплачувану роботу?",False,[(1,10),(1,2)]),
    ("Найду ли я высокооплачиваемую работу?",False,[(1,10),(1,2)]),
    ("Найду ли я высокооплачиваемую работу с увеличенным доходом?",False,[(1,10),(1,2)]),
    ("Werde ich eine gut bezahlte Arbeit finden?",False,[(1,10),(1,2)]),
])
def test_mixed_scope(question,other,expected):
    g,q,_=fixture(question,other)
    n=normalize(g,q)
    assert n.question_intent=="OTHER"
    p=plan(n,q)
    assert [(b["subject_house"],b["matter_house"]) for b in p["branches"]]==expected
    assert [b["intent"] for b in p["branches"]]==["EVENT","QUALITY"]
    assert p["logic"]=="INDEPENDENT" and p["combined_event_policy"] is False
    rec=resolve_semantic_graph(n,q)
    assert MARKER in rec.reason_codes
    rec=validate_recommendation(rec.model_copy(update={"semantic_graph":{"source_question":question,"graph":n.model_dump(mode="json")},"recommendation_hash":None}))
    rec=apply_primary(rec,q)
    assert rec.house_source not in ("RADICAL","DERIVED")
    assert any(x.get("complex_role_graph")==p for x in rec.alternatives)

@pytest.mark.parametrize("question",["Чи зросте мій дохід у 2027 році?","Яка буде моя зарплата?","Will my income increase?"])
def test_income_scope(question):
    g,q,_=fixture(question,matter="MONEY")
    n=normalize(g,q)
    assert n.matter_code=="MONEY" and n.question_intent=="QUALITY"
    assert n.knowledge_path[0].topic=="OWN_RESOURCES"
    assert n.event_kind=="STATE"

@pytest.mark.parametrize("question",["Чи знайду я роботу?","Чи повернуть борг?","Чи отримаю зарплату, яку мені заборгували?","Чи отримаю зарплату цього місяця?","Чи отримаю зарплату на роботі?","Чи варто змінити роботу заради зарплати?"])
def test_unchanged_other_routes(question):
    g,q,_=fixture(question)
    assert normalize(g,q)==g

def test_real_derived_employment_income():
    question="Чи знайде мій чоловік високооплачувану роботу зі збільшеним доходом у 2027 році?"
    g,q,form=fixture(question,True);n=normalize(g,q);p=plan(n,q)
    rec=resolve_semantic_graph(n,q)
    rec=validate_recommendation(rec.model_copy(update={"semantic_graph":{"source_question":question,"graph":n.model_dump(mode="json")},"recommendation_hash":None}))
    rec=apply_primary(rec,q)
    req=ChartCalculationRequest.model_validate({"question":question,"event":{"datetime":"2026-12-10T16:57:00+02:00","timezone":"Europe/Kyiv","latitude":50.7069393,"longitude":30.7429533},
        "house":{"mode":"RADICAL","radical_house":4},"house_selection_source":"MANUAL",
        "house_recommendation_hash":rec.recommendation_hash,"house_assistant_version":rec.assistant_version,
        "include_house_system_comparison":True,"include_doctrine_comparison":True,
        "subject_mode":"OTHER_PERSON","subject_perspective":form,"questioner_perspective":"CLIENT_IS_QUERENT",
        "semantic_metadata":{"house_assistant":rec.model_dump(mode="json"),"open_house_operator_confirmed":True,
            "subject_mode":"OTHER_PERSON","subject_perspective":form,"questioner_perspective":"CLIENT_IS_QUERENT",
            "proposition_type":"EVENT_OCCURRENCE"}})
    r=calculate(req);assert isinstance(r,CompletedAnalysis),r
    a=r.analysis.model_dump(mode="json")
    c=a["semantic_metadata"]["semantic_contract_v75"]
    assert c["status"]=="COMPLEX_ROLE_GRAPH_SYMBOLIC",c
    ctx=a["doctrine_comparison"]["contextual_judgment_v78"]
    assert ctx["status"]=="COMPLEX_SYMBOLIC_ASSESSED",ctx
    assert ctx["combined_event_judgment"] is None
    for system,rows in ctx["modern_primary"]["systems"].items():
        assert set(rows)=={"employment","personal_income"},system
        assert rows["employment"]["binding"]["roles"]["matter"]["radical_house"]==4
        assert rows["personal_income"]["binding"]["roles"]["matter"]["radical_house"]==8
        assert rows["personal_income"]["intent"]=="QUALITY"
    from services.horary import modern_completion_v1 as completion
    packet=completion.scoped_packet(a,completion.build(a))
    assert set(packet["facts"][completion.FID]["primary_branches"])=={"employment","personal_income"}


def test_empty_provider_leaves_resolved_from_verified_owner():
    g,q,_=fixture("Чи знайде мій чоловік високооплачувану роботу?",True)
    g=g.model_copy(update={"entities":[],"relations":[],"knowledge_path":[]})
    n=normalize(g,q)
    assert [(b["subject_house"],b["matter_house"]) for b in plan(n,q)["branches"]]==[(7,4),(7,8)]

def test_owner_conflict_not_rewritten():
    g,q,_=fixture("Чи знайде мій чоловік високооплачувану роботу?",True)
    wrong=g.model_copy(update={"subject_label":"Different person"})
    assert normalize(wrong,q)==wrong
