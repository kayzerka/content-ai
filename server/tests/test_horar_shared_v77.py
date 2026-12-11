import os
from pathlib import Path
import pytest
from services.horary.models import ChartCalculationRequest,CompletedAnalysis
from services.horary.calculation import calculate
from services.horary.serialization import analysis_sha256
from services.horary.universal_bridge_v73 import build
@pytest.mark.parametrize("name,owner,target,pair,moon",[
    ("MONEY",1,2,["Saturn","Jupiter"],"QUERENT_CO_SIGNIFICATOR"),
    ("DERIVED_PARTNER_MONEY",7,8,["Saturn","Jupiter"],"QUERENT_ONLY_NOT_THIRD_PARTY_SUBJECT"),
    ("DERIVED_EMPLOYEE_MONEY",6,7,["Mercury","Moon"],"PRIMARY_QUESITED"),
])
def test_v77_live_engine_recorded_pair(name,owner,target,pair,moon):
    root=Path(os.environ.get("HORAR_V75_SOURCE","/tmp/horar_v74_audit"))
    f=root/(name+".request.json")
    if not f.exists():
        if "HORAR_V75_SOURCE" in os.environ:pytest.fail("Missing "+str(f))
        pytest.skip("Recorded fixture unavailable")
    req=ChartCalculationRequest.model_validate_json(f.read_text())
    res=calculate(req)
    assert isinstance(res,CompletedAnalysis),res
    loaded=CompletedAnalysis.model_validate_json(res.model_dump_json())
    a=loaded.analysis
    assert a.proposition_type=="PROFIT_OR_GAIN"
    assert analysis_sha256(a)==loaded.analysis_sha256
    v=a.model_dump(mode="json")
    row=v["doctrine_comparison"]["shared_ruler_v77"]
    assert row["status"]=="ALTERNATIVE_ROUTE_EVALUATED",row
    assert row["selected_pair"]==pair and row["moon_role"]==moon,row
    assert (row["subject_house"],row["matter_house"])==(owner,target)
    assert row["primary_pair"]==[pair[0],pair[0]]
    assert row["method"]=="NEXT_SIGN_RULER"
    assert not row["terminal_authority"] and not row["event_prediction_certified"]
    assert not row["canonical_judgment_changed"]
    assert not any("AUTHOR_ROLES_NOT_CONFIRMED" in route["blockers"] for route in row["direct"]+row["indirect"])
    if owner!=1:
        assert a.final_judgment is None
        assert v["significators"]["matter_owner"]["planet"]==pair[0]
    else:
        assert v["significators"]["querent"]["planet"]==pair[0]
        assert v["final_judgment"]["status"]=="INDETERMINATE"
    assert v["significators"]["quesited"]["planet"]==pair[0]
    r=build(v)
    assert r["frawley_shared_ruler"]["selected_pair"]==pair,r
    assert any(s["authority"]=="SOURCE_SCOPED_HISTORICAL_ROUTE_ONLY" for s in r["sections"])
    print("V77 AUTHOR ROUTE",name,row["primary_pair"],row["selected_pair"],row["route_status"],
        "direct",len(row["direct"]),"indirect",len(row["indirect"]),
        "admitted",len(row["admitted_routes"]),"blockers",row["unresolved"])
