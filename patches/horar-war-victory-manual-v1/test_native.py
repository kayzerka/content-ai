"""No database, no network: pinned engine and actual local calculation contract."""
import json
from services.horary.war_victory_v1 import classify, recommend, roles
from services.horary.house_assistant import HouseAssistantRequest
from services.horary.models import ChartCalculationRequest
from services.horary.calculation import calculate

Q="Чи переможе Америка у війні з Кубою?"
for q in (Q,"Чи переможуть США у війні з Кубою?","Чи переможе Україна у війні з Росією?",
          "Чи переможе Росія у війні з Україною?","Чи виграє Франція у війні з Німеччиною?",
          "Will USA win the war against Cuba?"):
    e=classify(q)
    assert e and [x["radical_house"] for x in roles(e)]==[1,7,10,4],q
for q in ("Чи почнеться війна між Україною та Росією?","Чи переможе Америка у війні з Америкою?",
          "Чи переможе мій чоловік у війні з Кубою?"):
    assert classify(q) is None,q
rec=recommend(HouseAssistantRequest(question=Q,questioner_perspective="ASTROLOGER_IS_QUERENT"))
assert rec.proposition_type=="WAR_VICTORY" and len(rec.role_bindings)==4 and rec.recommendation_hash
event={"datetime":"2026-12-28T15:00:00+01:00","timezone":"Europe/Berlin","latitude":51.658,"longitude":6.617}
for manual in (True,False):
    base={"question":Q,"event":event,"house":{"mode":"TURNED","reference_house":7,"turned_house_number":10} if manual else {"mode":"RADICAL","radical_house":10},"house_selection_source":"MANUAL" if manual else "AI_RECOMMENDED_ACCEPTED","questioner_perspective":"ASTROLOGER_IS_QUERENT","subject_mode":"OTHER"}
    if not manual:
        base.update(house_recommendation_hash=rec.recommendation_hash,house_assistant_version=rec.assistant_version,
                    proposition_type="WAR_VICTORY",subject_entity_v2_1=rec.semantic_result.model_dump(mode="json"),
                    semantic_metadata={"house_assistant":rec.model_dump(mode="json")})
    request=ChartCalculationRequest.model_validate_json(json.dumps(base))
    result=calculate(request)
    assert result.status=="COMPLETED_ANALYSIS",result
    a=result.analysis
    assert a.chart_calculation=="SUCCESS" and a.final_judgment is None and not a.capabilities.final_judgment
    assert a.house_resolution["radical_house"]==(4 if manual else 10)
    geo=a.semantic_metadata["war_victory_v1"]
    assert len(geo["roles"])==(0 if manual else 4)
    print("PASS NATIVE:", "manual TURNED H7/10 -> H4" if manual else "automatic four roles + H10 chart", flush=True)
print("PASS: native semantic and chart tests",flush=True)
