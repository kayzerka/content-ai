import pytest
from scripts.horar_local_expert_v41_axes import project,validate,review_packet,AXES,FIELDS

def fixture():
    facts=[{"id":"ADVISORY:ROLES","values":{"subject_planet":"Jupiter","event_planet":"Mercury","subject_house":1,"event_house":10},"text":"Roles"}]
    for key,(_,ids) in AXES.items():
        for fid in ids:
            facts.append({"id":fid,"values":{"test":fid},"text":"Readable "+fid})
    sources=[{"profile":"MARINA_TSAKHLO","facet":facet,"source_id":sid,"body":{"answer":"test "+facet}}
             for facet,sid in (("CONDITION","T:D-MIDDLE"),("RECEPTION","T:R-RECEPTION"),("CONTACT","T:A-APPLY"),("SYNTHESIS","T:S-THREE"))]
    return {"profile":"MARINA_TSAKHLO","question":"Test","factors":facts,"sources":sources}

def test_axis_partition_and_full_fact_values():
    data=fixture()
    wire,scope=project(data)
    for key,(facet,ids) in AXES.items():
        assert scope[key]["fact_ids"]==list(ids)
        assert [x["values"]["test"] for x in wire["axes"][key]["facts"]]==list(ids)
    assert "subject_house" not in wire["roles"]
    assert len(scope["synthesis"]["source_ids"])==4

def test_missing_or_different_sources_fail_closed():
    data=fixture();data["sources"][0]["source_id"]="T:other"
    with pytest.raises(ValueError):project(data)
    data=fixture();data["factors"]=[f for f in data["factors"] if f["id"]!="ADVISORY:CONTACT"]
    with pytest.raises(ValueError):project(data)

def test_contract_and_review_not_automatic_approval():
    raw={k:"draft "+k for k in FIELDS}
    assert validate(raw)["semantic_validated"] is False
    wire,scope=project(fixture())
    report=review_packet(raw,wire,scope)
    assert report["training_eligible"] is False and report["approved"] is False
    assert set(report["review"])==set(FIELDS)

@pytest.mark.parametrize("changes",[{"capacity":[]},{"contact":""},{"synthesis":"draft capacity"},{"status":"INTERPRETED"}])
def test_bad_structure(changes):
    raw={k:"draft "+k for k in FIELDS}
    raw.update(changes)
    with pytest.raises(ValueError):validate(raw)
