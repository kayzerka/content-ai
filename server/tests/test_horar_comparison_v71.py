from types import SimpleNamespace
import pytest
from services.horary.comparison_context_v71 import catalogue,sections_for,generate_checked
from services.horary.explanation import GroundedFact

def fixture():
    rows=tuple(GroundedFact(fact_id="PARAM:V63:HISTORICAL:"+a,category="PARAMETER",source="fixture",
        value={"authority":"diagnostic","value":{"separate_historical_model_result":status,
            "scope_satisfied":False,"admitted_routes":[],"unresolved":["EVENT_SPECIFIC_SCOPE_NOT_CERTIFIED"]}})
        for a,status in (("LILLY","INDETERMINATE"),("FRAWLEY","NO")))
    return SimpleNamespace(decisive_evidence=rows,qualifying_evidence=(),fact_ids={r.fact_id for r in rows})

def test_comparison_must_be_rendered_even_when_author_verdicts_differ():
    p=fixture()
    rows=catalogue(p)
    ids=[r["id"] for r in rows if r["required"]]
    result=sections_for(rows,ids)
    assert len(result)==2
    assert "невизначено" in result[0]["paragraphs"][0]["text"]
    assert "ні" in result[1]["paragraphs"][0]["text"]
    assert sections_for(rows,ids[:-1])==result
    with pytest.raises(ValueError):sections_for(rows,ids+["INVENTED"])
    class Provider:
        def generate(self,**kwargs):return {"text":"canonical","cited_fact_ids":["PARAM:V63:HISTORICAL:LILLY"],"comparison_ids":ids}
    text,cited,sections=generate_checked(Provider(),"prompt",p,lambda raw,p:(raw["text"],raw["cited_fact_ids"]))
    assert text=="canonical" and cited==["PARAM:V63:HISTORICAL:LILLY"] and len(sections)==2
    assert {i for s in sections for paragraph in s["paragraphs"] for i in paragraph["fact_ids"]}==p.fact_ids

def test_missing_comparison_rendered_by_server_not_silently_dropped():
    p=fixture();calls=[]
    class Provider:
        def generate(self,**kwargs):
            calls.append(1)
            return {"text":"canonical","cited_fact_ids":list(p.fact_ids),"comparison_ids":[]}
    text,ids,sections=generate_checked(Provider(),"prompt",p,lambda raw,p:(raw["text"],raw["cited_fact_ids"]))
    assert len(calls)==1 and len(sections)==2
    assert all(s["authority"]=="ARCHIVE_GROUNDED_SERVER" for s in sections)


def test_v70_actual_archive_role_and_occupied_house():
    import os
    from pathlib import Path
    from services.horary.models import CompletedAnalysis
    from services.horary.explanation import build_grounding_payload,HoraryAIExplanation,ExplanationError
    from services.horary.chart_explanation import enrich_payload,parameter_only_payload
    from services.horary.explanation_claims import validate_authority_claims,SemanticClaimError
    path=os.getenv("HORAR_V71_ARCHIVE")
    if not path:pytest.skip("Set HORAR_V71_ARCHIVE to V70 BOTH_archive.json")
    completed=CompletedAnalysis.model_validate_json(Path(path).read_text())
    try:p=enrich_payload(completed,build_grounding_payload(completed))
    except ExplanationError:
        p=parameter_only_payload(completed)
        sig=completed.analysis.significators or {}
        p=p.model_copy(update={k:sig.get(k) for k in ("querent","quesited","moon")})
    phrase="Кверента представляє Сонце, предмет питання (прибуток, H2) — Меркурій; обидва фізично в H4, тож рольовий дім і фізичне розташування не збігаються."
    ids=sorted(p.fact_ids)
    def candidate(text,refs=ids):
        return HoraryAIExplanation(summary=text,judgment_explanation="Формальне судження Engine збережено без змін.",cited_fact_ids=refs)
    validate_authority_claims(candidate(phrase),p)
    for wrong in (phrase.replace("H4","H5"),phrase.replace("H2","H3"),phrase.replace("Меркурій","Венера")):
        with pytest.raises(SemanticClaimError):validate_authority_claims(candidate(wrong),p)
    with pytest.raises(SemanticClaimError):
        validate_authority_claims(candidate(phrase,[i for i in ids if i!="PARAM:V34:RELATIONSHIP_GRAPH"]),p)
