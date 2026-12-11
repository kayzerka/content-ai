
import copy,json
from types import SimpleNamespace
import pytest
from services.horary.event_interpretation_v22 import (
    PREFIX,VERSION,catalogue,resolve,template,rows_for,panel,render_section,contact_text)
from services.horary.chart_explanation import enrich_payload,chart_prompt,chart_summary,attach_chart_interpretation
from services.horary.explanation import build_grounding_payload,explanation_provider_prompt,validate_provider_response
from test_horar_context_evidence_v14 import result
from test_horar_validator_scope_v13 import response,citations

def test_real_v20_facts_reach_payload(result):
    base=build_grounding_payload(result)
    p=enrich_payload(result,base)
    cat=catalogue(p)
    assert set(cat)=={"LILLY","FRAWLEY","COMPARISON","TIMING"}
    assert p.final_judgment==base.final_judgment
    assert p.timing_answer==base.timing_answer
    assert p.perfection_of_matter==base.perfection_of_matter
    assert VERSION in chart_prompt(p,explanation_provider_prompt(p))
    encoded=p.model_dump(mode="json")
    facts={f["fact_id"]:f["value"]["value"] for f in encoded["qualifying_evidence"] if f["fact_id"].startswith(PREFIX)}
    assert facts[PREFIX+"FRAWLEY"]["contact_research"]==result.analysis.doctrine_comparison["event_specific_doctrine"]["frawley_contact_research"]
    assert len(catalogue(enrich_payload(result,p)))==4

def test_independent_references_and_rejection(result):
    p=enrich_payload(result,build_grounding_payload(result))
    raw=template(catalogue(p))["event_references"]
    assert resolve(raw,p)==raw
    for bad in [{"fact_id":PREFIX+"FRAWLEY","emphasis":"SCOPE"},
                {"fact_id":PREFIX+"LILLY","emphasis":"PREDICT"},
                {"fact_id":PREFIX+"LILLY","emphasis":"SCOPE","outcome":"YES"}]:
        mutated={**raw,"LILLY":bad}
        assert "LILLY" not in resolve(mutated,p)
        assert len(resolve(mutated,p))==3
    base=response(p,cited_fact_ids=citations(p))
    checked=validate_provider_response(base.model_copy(update={"event_references":raw}),p)
    assert checked.event_references==raw
    assert set(x["fact_id"] for x in raw.values())<=set(checked.cited_fact_ids)
    view=attach_chart_interpretation(result,{"explanation":checked.model_dump(mode="json")})
    assert view["chart_interpretation"]["event_interpretation_v22"]["ai_selected_count"]==4

def test_substantive_independent_text(result):
    x=chart_summary(result)["chart_interpretation"]
    ev=x["event_interpretation_v22"]
    assert ev["mode"]=="ENGINE_ONLY"
    sections={r["section_id"]:r["text"] for r in ev["sections"]}
    assert "Венера" in sections["LILLY"] and "передач" in sections["LILLY"]
    assert "терм" in sections["LILLY"] and "фейс" in sections["LILLY"]
    assert "секстиль" in sections["FRAWLEY"]
    assert "альтернативних сигніфікаторів" in sections["FRAWLEY"]
    assert "різні доми" in sections["COMPARISON"]
    assert "математична перфекція підтверджена" in sections["COMPARISON"]
    assert "часового результату" in sections["TIMING"]
    assert not ev["event_authority_changed"]
    assert result.analysis.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    l=next(r for r in x["context_explanations"]["contexts"] if r["context_id"]=="LILLY")
    assert "наявна рецепція за гідностями" in l["explanation"]

def test_no_report_no_new_fact():
    obj=SimpleNamespace(analysis=SimpleNamespace(doctrine_comparison={}))
    assert rows_for(obj)=={}
    assert panel(obj) is None

@pytest.mark.parametrize("kind",["WAR_START","WAR_END"])
def test_war_scope_without_invented_roles(kind):
    r={"schema_version":"HORAR_EVENT_DOCTRINE_V20","event_kind":kind,
       "rules":[],"engine_timing_status":"TIMING_NOT_ELIGIBLE","missing_requirements":[]}
    obj=SimpleNamespace(analysis=SimpleNamespace(doctrine_comparison={"event_specific_doctrine":r}))
    view=panel(obj)
    assert len(view["sections"])==4
    assert "не встановлює" in view["sections"][0]["text"]
    assert "недоступний" in view["sections"][0]["text"]
    assert view["mode"]=="ENGINE_ONLY"

def test_no_contact_does_not_assert_impossibility():
    t=contact_text({"context_id":"FRAWLEY_H8","status":"NO_VERIFIED_CONTACT_IN_SEARCH_HORIZON",
                    "alternative_significator_review_required":True})
    assert "не доказ" in t and "не завершена" in t

def test_mock_provider_receives_event_data(result,monkeypatch):
    from services.horary.explanation import DeepSeekExplanationProvider
    from services.horary.context_claims_v17 import context_reference_catalogue
    p=enrich_payload(result,build_grounding_payload(result))
    cat=context_reference_catalogue(p)
    raw=template(catalogue(p))
    calls=[]
    class Reply:
        def raise_for_status(self):pass
        def json(self):
            return {"choices":[{"message":{"content":json.dumps({
              "cited_fact_ids":[],
              "context_references":{k:{"fact_id":v["fact_id"],"focus":"RECEPTION"} for k,v in cat.items()},
              **raw})}}]}
    def post(*args,**kw):
        calls.append(kw["json"]);return Reply()
    monkeypatch.setattr("services.horary.explanation.requests.post",post)
    out=DeepSeekExplanationProvider("test","mock","https://invalid").generate(system_prompt=chart_prompt(p,"test"),payload=p)
    assert len(calls)==1
    assert VERSION in calls[0]["messages"][0]["content"]
    assert resolve(out["event_references"],p)==raw["event_references"]
    assert PREFIX+"FRAWLEY" in json.dumps(calls[0],ensure_ascii=False)
