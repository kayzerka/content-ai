
from services.horary.chart_explanation import chart_summary,context_explanations,attach_chart_interpretation
from test_horar_context_evidence_v14 import result

def test_full_context_coverage(result):
    report=result.analysis.doctrine_comparison["context_evidence"]
    output=chart_summary(result)["chart_interpretation"]["context_explanations"]
    assert output["expected_context_ids"]==output["rendered_context_ids"]
    assert len(output["contexts"])==4
    for original,rendered in zip(report["contexts"],output["contexts"]):
        assert rendered["fact_id"]=="PARAM:CONTEXT:"+original["context_id"]
        assert rendered["subject_planet"]==original["subject_planet"]
        assert rendered["event_planet"]==original["event_planet"]
        assert rendered["direct_status"]==original["direct_status"]
        assert rendered["translations"]==original["translations"]
        assert rendered["collections"]==original["collections"]
        assert len(rendered["directions"])==2
        for direction,source in zip(rendered["directions"],original["reception"]["directions"]):
            assert direction["receiver"]==source["receiver"]
            assert direction["received"]==source["received"]
            assert {f["family"]:f["value"] for f in direction["families"]}==source["by_family"]
        assert rendered["event_interpretation_allowed"] is False
    assert output["event_timing_available"] is False

def test_validated_ai_keeps_complete_evidence(result):
    response={"explanation":{"summary":"Original validated text"}}
    out=attach_chart_interpretation(result,response)
    assert out["explanation"]["summary"]=="Original validated text"
    assert out["chart_interpretation"]["mode"]=="AI_VALIDATED_TEXT"
    assert len(out["chart_interpretation"]["context_explanations"]["contexts"])==4

def test_unknown_is_not_negative():
    row={"context_id":"EXTRA","reception":{"directions":[{"receiver":"Moon","received":"Mars",
        "by_family":{"domicile":False,"triplicity":None}}]}}
    out=context_explanations({"contexts":[row]})["contexts"][0]
    values={f["family"]:f["text"] for f in out["directions"][0]["families"]}
    assert values["domicile"]=="Немає"
    assert values["triplicity"]=="Не оцінено"
    assert values["term"]=="Не оцінено"

def test_no_contexts_no_invented_rows():
    assert context_explanations({})["contexts"]==[]
