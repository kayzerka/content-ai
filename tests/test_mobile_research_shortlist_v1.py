import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server"))
import mobile_competitor_research_v1 as r

def row(group,name,followers,interactions=10,eligible=True):
    return {"group":group,"username":name,"profile":{"followers":followers},
            "selected":[{"public_interactions":interactions}] if eligible else []}

def test_shortlist_caps_each_category_before_paid_processing():
    rows=[row("sales","small",100),row("sales","large",500),row("sales","mid",200),
          row("niche","one",50),row("niche","two",70),row("niche","three",60),
          row("niche","unknown",None),row("niche","no_video",9999,eligible=False)]
    assert [x["username"] for x in r.select_authors(rows,1)]==["large","two"]
    assert [x["username"] for x in r.select_authors(rows,2)]==["large","mid","two","three"]

def test_ties_use_observed_public_interactions():
    assert r.select_authors([row("sales","a",100,1),row("sales","b",100,50)],1)[0]["username"]=="b"
