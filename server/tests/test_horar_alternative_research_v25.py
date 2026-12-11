
from services.horary.alternative_research_v25 import review,lot_dispositors,blocked_role,VERSION
from services.horary.chart_explanation import enrich_payload,chart_summary
from services.horary.explanation import build_grounding_payload
from test_horar_context_evidence_v14 import result

def data():
    chart={"cusps":[float(i*30) for i in range(12)],
           "planets":{"Moon":{"longitude":190.},"Saturn":{"longitude":8.}}}
    # H9 Sagittarius Jupiter, turned H8=H4 Cancer Moon, radical H8 Scorpio Mars.
    rows=[{"context_id":"FRAWLEY","subject_house":9,"event_house":4,"subject_planet":"Jupiter","event_planet":"Moon"},
          {"context_id":"FRAWLEY_H8","subject_house":9,"event_house":8,"subject_planet":"Jupiter","event_planet":"Mars"}]
    check={"context_id":"FRAWLEY","planets":["Jupiter","Moon"],"alternative_significator_review_required":True,
           "status":"BARRIER_BEFORE_OR_AT_CONTACT","contacts":[{"astronomical_elapsed_days":2.}],
           "barriers":[{"planet":"Moon","kind":"STATION","astronomical_elapsed_days":1.}]}
    return chart,{"event_kind":"DEATH_TIMING","frawley_contact_research":[check]},{"contexts":rows}

def test_turned_lot_formulas_and_no_night_reversal():
    c,_,_=data()
    lots=lot_dispositors(c,9)
    assert [r["longitude"] for r in lots]==[140.,268.]
    assert [r["dispositor"] for r in lots]==["Sun","Jupiter"]
    assert all(r["reference_eighth_house"]==4 and not r["night_reversal"] for r in lots)

def test_role_preserved_and_lot_only_not_scanned():
    c,r,x=data();calls=[]
    def evaluate(a,b):
        calls.append((a,b));return {"status":"NO_VERIFIED_CONTACT_IN_SEARCH_HORIZON","contacts":[]}
    v=review(c,r,x,contact_evaluator=evaluate)
    row=v["rows"][0]
    assert row["blocked_planet"]=="Moon" and row["retained_planet"]=="Jupiter"
    assert row["selected_candidate"] is None
    by={z["pair"][1]:z for z in row["candidates"]}
    assert set(by)=={"Mars","Saturn","Sun"}
    assert by["Sun"]["contact_research"]["status"]=="LOT_ONLY_SOURCE_SCOPE_RESTRICTED"
    assert set(calls)=={("Jupiter","Mars"),("Jupiter","Saturn")}
    assert not v["event_judgment_changed"] and not v["event_timing_changed"]

def test_no_root_and_ambiguous_barrier_fail_closed():
    c,r,x=data();check=r["frawley_contact_research"][0]
    check["status"]="NO_VERIFIED_CONTACT_IN_SEARCH_HORIZON"
    assert review(c,r,x)["rows"][0]["status"]=="OBSTRUCTED_ROLE_NOT_ESTABLISHED"
    check["status"]="BARRIER_BEFORE_OR_AT_CONTACT"
    check["barriers"].append({"planet":"Jupiter","kind":"SOLAR_CONJUNCTION","astronomical_elapsed_days":1.5})
    assert blocked_role(check["planets"],check) is None
    check["barriers"].pop()
    check["barriers"][0]["astronomical_elapsed_days"]=3.
    assert blocked_role(check["planets"],check) is None

def test_other_scope_no_lots_and_wrong_ownership_no_scan():
    c,r,x=data()
    x["contexts"][0]["event_house"]=2
    assert review(c,r,x)["rows"][0]["status"]=="HOUSE_OWNERSHIP_NOT_VERIFIED"
    r["event_kind"]="WAR_END"
    assert review(c,r,x)["status"]=="SPECIAL_SOURCE_SCOPE_NOT_APPLICABLE"

def test_cache_no_duplicate_evaluation():
    c,r,x=data()
    r["source_research_v23"]={"alternative_review":[{"candidate_contexts":[{"pair":["Jupiter","Mars"],
        "contact_research":{"status":"TEST_CACHED"}}]}]}
    calls=[]
    v=review(c,r,x,contact_evaluator=lambda a,b:calls.append((a,b)) or {})
    assert calls==[("Jupiter","Saturn")]
    assert v["new_contact_evaluations"]==1

def test_actual_control_chart(result):
    a=result.analysis
    report=a.doctrine_comparison["event_specific_doctrine"]["alternative_research_v25"]
    assert report["schema_version"]==VERSION
    by={r["context_id"]:r for r in report["rows"]}
    assert by["FRAWLEY"]["status"]=="REPLACEMENT_NOT_TRIGGERED"
    assert by["FRAWLEY_H8"]["status"]=="OBSTRUCTED_ROLE_NOT_ESTABLISHED"
    assert report["new_contact_evaluations"]==0
    assert all(not r["candidates"] for r in by.values())
    p=enrich_payload(result,build_grounding_payload(result))
    f=next(f for f in p.qualifying_evidence if f.fact_id=="PARAM:EVENT_DOCTRINE_V22:FRAWLEY")
    assert f.value["value"]["alternative_research_v25"]==report
    panel=chart_summary(result)["chart_interpretation"]["event_interpretation_v22"]
    assert "V25:" in next(s["text"] for s in panel["sections"] if s["section_id"]=="FRAWLEY")
    assert a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
