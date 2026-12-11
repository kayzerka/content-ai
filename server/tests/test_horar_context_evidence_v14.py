import pytest
from services.horary.context_evidence import position_dignities, pair_reception, solar_sect, TERMS, POLICY
from services.horary.explanation import build_grounding_payload
from services.horary.chart_explanation import enrich_payload,chart_summary
import test_horar_derived_house_timing_v7 as v7

def test_all_term_boundaries_and_sect():
    for sign,terms in enumerate(TERMS):
        start=0
        for planet,end in terms:
            assert end>start
            assert position_dignities(sign*30+start,"DAY")["term"]==planet
            assert position_dignities(sign*30+end-0.000001,"NIGHT")["term"]==planet
            start=end
        assert start==30
    assert position_dignities(2,"DAY")["triplicity"]=="Sun"
    assert position_dignities(2,"NIGHT")["triplicity"]=="Jupiter"
    assert position_dignities(2,"UNRESOLVED")["triplicity"] is None
    assert position_dignities(90,"DAY")["triplicity"]==position_dignities(90,"NIGHT")["triplicity"]=="Mars"
    assert position_dignities(52,"DAY")["term"]=="Saturn"

def test_reception_directions_and_partial():
    chart={"planets":{"Moon":{"longitude":192.04250796123208},"Mars":{"longitude":152.93918174414333}}}
    r=pair_reception(chart,"Moon","Mars","NIGHT")
    assert r["status"]=="COMPLETE"
    assert r["directions"][0]["reception_types"]==["triplicity"]
    assert r["directions"][1]["reception_types"]==[]
    assert not r["mutual_in_evaluated_families"]
    assert pair_reception(chart,"Moon","Mars","UNRESOLVED")["status"]=="PARTIAL"
    assert pair_reception(chart,"Moon","Moon","NIGHT")["status"]=="NOT_EVALUABLE"

@pytest.fixture(scope="module")
def result():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(v7,"EVENT",{**v7.EVENT,"datetime":"2026-12-03T19:28:11.785893+01:00"})
        return v7.result.__wrapped__()

def test_all_contexts_are_separate_and_visible(result):
    a=result.analysis
    report=a.doctrine_comparison["context_evidence"]
    rows={r["context_id"]:r for r in report["contexts"]}
    assert set(rows)=={"GENERIC_QUERY","LILLY","FRAWLEY","FRAWLEY_H8"}
    assert report["sect"]["sect"]=="NIGHT"
    assert report["sect"]["solar_true_altitude_deg"]==pytest.approx(-27.1448478,abs=0.01)
    expected={"GENERIC_QUERY":("Moon","Mars",["triplicity"],[]),
              "LILLY":("Jupiter","Mars",[],["term","face"]),
              "FRAWLEY":("Jupiter","Moon",["term"],[]),
              "FRAWLEY_H8":("Jupiter","Saturn",["triplicity"],[])}
    for key,(a_planet,b_planet,ab,ba) in expected.items():
        row=rows[key]
        assert (row["subject_planet"],row["event_planet"])==(a_planet,b_planet)
        assert row["reception"]["directions"][0]["reception_types"]==ab
        assert row["reception"]["directions"][1]["reception_types"]==ba
        assert row["reception"]["policy"]==POLICY
        assert not row["event_interpretation_allowed"]
    p=enrich_payload(result,build_grounding_payload(result))
    for key in rows:
        assert "PARAM:CONTEXT:"+key in p.fact_ids
    view=chart_summary(result)["chart_interpretation"]
    assert view["doctrine_contexts"]==report
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    assert a.final_judgment["authority_scope"]=="EVENT_SPECIFIC_DOCTRINE_UNRESOLVED"
