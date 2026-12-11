import os
from pathlib import Path
import pytest
from services.horary.models import ChartCalculationRequest,CompletedAnalysis
from services.horary.calculation import calculate
from services.horary.serialization import analysis_sha256
from services.horary.universal_bridge_v73 import build
@pytest.mark.parametrize("name,owner,target",[("DERIVED_PARTNER_MONEY",7,8),("DERIVED_EMPLOYEE_MONEY",6,7)])
def test_v76_owner_route_archive_and_render(name,owner,target):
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
    assert a.final_judgment is None and a.proposition_type=="PROFIT_OR_GAIN"
    assert analysis_sha256(a)==loaded.analysis_sha256
    v=a.model_dump(mode="json")
    row=v["doctrine_comparison"]["v75_contexts"]["owner_event_geometry"]
    assert row["version"]=="HORAR_OWNER_ROUTE_V76"
    assert (row["subject_house"],row["event_house"])==(owner,target)
    assert row["principals"]==[v["significators"]["matter_owner"]["planet"],v["significators"]["quesited"]["planet"]]
    assert v["significators"]["querent"]["radical_house"]==1
    assert not row["prediction_certified"] and not row["event_interpretation_allowed"]
    r=build(v)
    assert r["role_binding"]=="VERIFIED_ARCHIVED_ROLES",r
    assert r["binding_source"]=="V76_ARCHIVED_OWNER_PAIR"
    assert r["status"] in ("OWNER_ROUTE_EVALUATED","SHARED_SIGNIFICATOR")
    assert r["owner_route"]["route_status"]==row["route_status"]
    assert any(s["authority"]=="FORMAL_TRADITIONAL_ROUTE_ONLY" for s in r["sections"])
    if row["status"]=="MATHEMATICAL_EVALUATED":
        j=row["matrix_judgment"]
        assert [j["querent_planet"],j["quesited_planet"]]==row["principals"]
        assert row["perfection"]["perfection_of_matter"]["querent_planet"]==row["principals"][0]
    else:
        assert row["matrix_judgment"] is None
        assert row["route_status"]=="INDETERMINATE"
    print("V76 OWNER ROUTE",name,owner,target,row["principals"],row["route_status"],row["reason"])
