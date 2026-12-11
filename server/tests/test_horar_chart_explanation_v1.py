from types import SimpleNamespace
import pytest
from services.horary.chart_explanation import catalogue, enrich_payload, parameter_only_payload, validate_selection, selection_explanation, house_at, position

def snapshot():
    a=SimpleNamespace(chart={"cusps":[350,20,50,80,110,140,170,200,230,260,290,320],"planets":{"Sun":{"longitude":0},"Moon":{"longitude":90},"Mars":{"longitude":180,"speed_longitude":-0.2},"Jupiter":{"longitude":240},"Saturn":{"longitude":120}}},significators={"querent":{"planet":"Jupiter"},"quesited":{"planet":"Saturn"},"moon":{"planet":"Moon"}},proposition=None,house_resolution={"radical_house":2},essential_conditions={"quesited":{"fall":True}},moon_void_of_course={"is_void_of_course":False},moon_chronology={},perfection_summary={"status":"NOT_EVALUABLE"},perfection={"direct":{"status":"NO_PRIMARY_PERFECTION"}},final_judgment={"status":"INDETERMINATE"},reception={"mutual":False},timing_answer={"status":"TIMING_NOT_REQUESTED"},question="Чи отримаю прибуток?",proposition_type="PROFIT_OR_GAIN")
    return SimpleNamespace(analysis=a,analysis_sha256="a"*64,analysis_authority={})

def test_same_chart_panel_geometry_and_priority():
    c=snapshot()
    facts={f.fact_id:f for f in catalogue(c)}
    assert house_at(0,c.analysis.chart["cusps"])==1
    assert position(359.999)=="Овен 0° 00′"
    assert facts["PARAM:PLANET:JUPITER"].value["priority"]=="primary"
    assert facts["PARAM:DIGNITY:QUESITED:FALL"].value["priority"]=="negative"
    assert facts["PARAM:MOON:PHASE"].value["value"].startswith("Перша чверть")
    assert any(f.value["label"]=="Тау-квадрат" and f.value["authority"]=="diagnostic" for f in facts.values())
    assert len(facts)==len(catalogue(c))

def test_selection_rejects_prose_unknown_and_duplicate():
    c=snapshot()
    p=parameter_only_payload(c)
    valid={"selected_fact_ids":["PARAM:PLANET:SATURN","PARAM:DIGNITY:QUESITED:FALL"]}
    assert "PARAM:JUDGMENT" in validate_selection(valid,p)
    for bad in ({"selected_fact_ids":["PARAM:FAKE"]},{"selected_fact_ids":["PARAM:ASC","PARAM:ASC"]},{"selected_fact_ids":["PARAM:ASC"],"prose":"YES"}):
        with pytest.raises(ValueError):validate_selection(bad,p)

def test_selection_does_not_invent_judgment_or_modify_snapshot(monkeypatch):
    from services.horary import chart_explanation as mod
    c=snapshot()
    c.analysis.final_judgment=None
    p=parameter_only_payload(c)
    assert p.final_judgment=={}
    monkeypatch.setattr(mod,"deterministic_safe_summary",lambda completed,reason=None:{"validation_status":"SAFE_FALLBACK","fallback_reason":reason})
    class Provider:
        def generate(self,*,system_prompt,payload):
            assert "PARAM:PLANET:SATURN" in payload.fact_ids
            return {"selected_fact_ids":["PARAM:PLANET:SATURN"]}
    r=selection_explanation(c,p,Provider(),"FINAL_JUDGMENT_REQUIRED")
    assert r["chart_interpretation"]["mode"]=="AI_SELECTED_FACTS"
    assert any(x["fact_id"]=="PARAM:JUDGMENT_ABSENT" for x in r["chart_interpretation"]["items"])
    assert c.analysis.final_judgment is None

def test_enrichment_preserves_original_authority():
    c=snapshot()
    p=parameter_only_payload(c).model_copy(update={"decisive_evidence":()})
    enriched=enrich_payload(c,p)
    assert enriched.final_judgment==p.final_judgment
    assert "PARAM:PLANET:SATURN" in enriched.fact_ids
    assert not p.fact_ids


@pytest.mark.parametrize("allow_retry,expected_calls,expected_mode", [
    (False, 1, "DETERMINISTIC_FACTS"),
    (True, 2, "AI_SELECTED_FACTS"),
])
def test_full_calculation_grounded_explanation_recovery(monkeypatch, allow_retry, expected_calls, expected_mode):
    monkeypatch.setenv("HORAR_ALLOW_PAID_CONTEXT_REPAIR", "1" if allow_retry else "0")
    # The previously installed end-to-end harness builds a real saved result.
    from test_horar_explicit_ruler_bridge_v1 import money_result, explanation_response
    class Provider:
        model="fixture-chart-grounding"
        calls=0
        def generate(self,*,system_prompt,payload):
            self.calls+=1
            assert "PARAM:PLANET:SATURN" in payload.fact_ids or any(i.startswith("PARAM:PLANET:") for i in payload.fact_ids)
            assert "PARAM:JUDGMENT" in payload.fact_ids
            if self.calls==1:
                assert "CHART PARAMETER CATALOGUE" in system_prompt
                return {"unexpected":"invalid provider response"}
            assert "selected_fact_ids" in system_prompt
            ids=[f.fact_id for f in payload.decisive_evidence if f.fact_id.startswith("PARAM:") and f.value.get("priority")=="primary"]
            return {"selected_fact_ids":ids[:4]}
    p=Provider()
    result=money_result()
    body=explanation_response(result,p)
    assert p.calls == expected_calls
    assert body["chart_interpretation"]["mode"] == expected_mode
    assert body["validation_status"]=="SAFE_FALLBACK"
    assert body["user_result"]
    assert body["chart_interpretation"]["items"]
