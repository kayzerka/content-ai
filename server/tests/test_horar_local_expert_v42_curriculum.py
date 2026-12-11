import json
import pytest
from scripts.horar_local_expert_v42_curriculum import (
    SOURCE_IDS, PROFILE, build_rows, score, SOURCE_MAP,
)

def cards():
    return [{"source_id":sid,"profile":PROFILE,"case_only":False,
             "source_body":{"answer":"test source "+sid}} for sid in SOURCE_IDS]

def test_split_counts_and_axis_balance():
    parts=build_rows(cards())
    assert {k:len(v) for k,v in parts.items()}=={"train":12,"validation":4,"challenge":8}
    assert len({r["id"] for rows in parts.values() for r in rows})==24
    for split,rows in parts.items():
        labels=[json.loads(r["messages"][-1]["content"])["axis"] for r in rows]
        assert set(labels)==set(SOURCE_MAP)
        assert all(labels.count(k)==len(rows)//4 for k in SOURCE_MAP)
        assert all(not r["expert_approved"] for r in rows)

def test_source_profile_and_case_rejection():
    data=cards();data[0]["profile"]="OTHER"
    with pytest.raises(ValueError):build_rows(data)
    data=cards();data[0]["case_only"]=True
    with pytest.raises(ValueError):build_rows(data)

def test_evaluation_distinguishes_format_and_labels():
    r=build_rows(cards())["validation"][0]
    target=r["messages"][-1]["content"]
    assert score(r,target)["joint_correct"] is True
    bad=json.loads(target);bad["status"]="SUPPORTED" if bad["status"]=="UNSUPPORTED" else "UNSUPPORTED"
    assert score(r,json.dumps(bad))["contract_valid"] is True
    assert score(r,json.dumps(bad))["joint_correct"] is False
    assert score(r,'{"axis":"CAPACITY","axis":"CAPACITY"}')["json_valid"] is False

def test_validation_never_sent_as_supervised_train():
    parts=build_rows(cards())
    q=lambda r:r["messages"][-2]["content"]
    sets=[{q(r) for r in rows} for rows in parts.values()]
    assert not sets[0]&sets[1] and not sets[0]&sets[2] and not sets[1]&sets[2]
