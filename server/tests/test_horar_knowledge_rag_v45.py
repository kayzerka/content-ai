"""Offline retrieval and privacy boundary tests."""
from services.horary import knowledge_rag_v45 as rag
def card(sid,profile,question,answer,**extra):
    return {"source_id":sid,"profile":profile,"question":question,"source_body":{"answer":answer},
            "case_only":False,"approved":False,"provenance":{"refs":["test"]},**extra}
def test_retrieval_excludes_cases_and_preserves_profile():
    cards=[card("A","MARINA_TSAKHLO","Який дім здоров'я?","H6"),
           card("B","COURSE_PRACTICE_MODERN_RULERS","Хвороба здоров'я","H6 — тема хвороби"),
           {**card("C","MARINA_TSAKHLO","здоров'я","private"),"case_only":True},
           {**card("D","MARINA_TSAKHLO","здоров'я","private"),"source_body":{"actual_outcome":"private"}}]
    result=rag.retrieve("здоров'я хвороба",matter="HEALTH_STATE",cards=cards)
    assert {r["source_id"] for r in result}=={"A","B"}
    assert {r["profile"] for r in result}=={"MARINA_TSAKHLO","COURSE_PRACTICE_MODERN_RULERS"}
    assert not any(r["approved"] for r in result)
def test_cloud_opt_in(monkeypatch):
    monkeypatch.setenv("HORAR_V45_RAG","1")
    monkeypatch.delenv("HORAR_V45_CLOUD_KNOWLEDGE",raising=False)
    monkeypatch.setattr(rag,"retrieve",lambda *a,**k:[])
    assert rag.prompt_context("health",cloud=True)==""
    monkeypatch.setenv("HORAR_V45_CLOUD_KNOWLEDGE","1")
    assert "not Engine facts" in rag.prompt_context("health",cloud=True)
def test_budget_and_disable(monkeypatch):
    c=card("A","MARINA_TSAKHLO","здоров'я","x"*2000)
    assert rag.retrieve("здоров'я",cards=[c],budget=50)==[]
    monkeypatch.setenv("HORAR_V45_RAG","0")
    assert rag.prompt_context("здоров'я")==""
