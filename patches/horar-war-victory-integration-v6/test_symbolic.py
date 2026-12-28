"""Pure reducer regression; no astronomical engine or network."""
import importlib.util
from pathlib import Path
import sys
from copy import deepcopy
p=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent.parent/"server/services/horary/war_victory_judgment_v4.py"
spec=importlib.util.spec_from_file_location("victory",p);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
def base():
    pairs={k:{"status":"NO_ADMITTED_CONTACT","admitted_contacts":[]} for k in v.PAIRS}
    cs={str(h):{"planet":str(h),"dignities":[],"debilities":[],"unevaluated":[],"motion":"DIRECT","house_class":"ANGULAR"} for h in (1,7,10,4)}
    return pairs,cs
def contact():
    return {"status":"CONTACT_TIMING_AVAILABLE","admitted_contacts":[{"kind":"DIRECT","aspect":"TRINE","reason":"SUPPORT","contact_ids":["fixture"]}]}
for author in v.AUTHORS:
    p,c=base();assert v.compare(author,p,c)["status"]=="INDETERMINATE"
    p["H1_H10"]=contact();assert v.compare(author,p,c)["status"]=="SUBJECT_CONTACT_ADVANTAGE"
    p["H7_H4"]=contact();assert v.compare(author,p,c)["status"]=="MIXED_TESTIMONY"
    p,c=base();p["H7_H4"]=contact();assert v.compare(author,p,c)["status"]=="OPPONENT_CONTACT_ADVANTAGE"
    p["H1_H10"]["status"]="CONTACT_CONTEXT_REQUIRED";assert v.compare(author,p,c)["status"]=="INDETERMINATE"
    p,c=base();c["1"]["dignities"]=["domicile"];assert v.compare(author,p,c)["status"]=="SUBJECT_CONDITION_ADVANTAGE"
    c["7"]["dignities"]=["exaltation"];assert v.compare(author,p,c)["status"]=="INDETERMINATE"
    c["1"]["motion"]="RETROGRADE";assert v.compare(author,p,c)["status"]=="OPPONENT_CONDITION_ADVANTAGE"
    p["H1_H7"]["status"]="NATIVE_SEARCH_PARTIAL";assert v.compare(author,p,c)["status"]=="PARTIAL_EVIDENCE"
    p,c=base();p["H1_H10"]=contact();p["H1_H10"]["admitted_contacts"][0]["aspect"]="SQUARE";assert v.compare(author,p,c)["status"]=="INDETERMINATE"
    p,c=base();p["H1_H10"]=contact();p["H7_H4"]["status"]="SHARED_RULER";assert v.compare(author,p,c)["status"]=="INDETERMINATE"
m={a:{"judgment":{"status":"SUBJECT_CONTACT_ADVANTAGE"}} for a in v.AUTHORS}
assert v.consensus(m)=="SUBJECT_CONTACT_ADVANTAGE"
m["FRAWLEY"]["judgment"]["status"]="OPPONENT_CONTACT_ADVANTAGE";assert v.consensus(m)=="MIXED_TESTIMONY"
print("PASS SYMBOLIC REDUCER: two-sided contacts, conditions, uncertainty, missing routes and disagreement")

for author in v.AUTHORS:
    p,c=base();c["1"]["solar"]="COMBUST";c["7"]["solar"]="OUTSIDE_BEAMS"
    assert v.compare(author,p,c)["condition_axes"]["parties"]["solar"]=="OPPONENT"
    assert v.compare(author,p,c)["status"]=="OPPONENT_CONDITION_ADVANTAGE"
    c["7"]["solar"]=None
    assert v.compare(author,p,c)["condition_axes"]["parties"]["solar"] is None
    def rc(pair,good):
        actor,host=pair
        basis="ACTOR_IN_OTHER_DIGNITY" if author=="FRAWLEY" else "HOST_RECEIVES" if author=="MODERN_10" else "RECEIVER_DIGNITIES"
        x,y=(actor,host) if author=="FRAWLEY" else (host,actor)
        return {"pair":pair,"receptions":{"directions":[{"from":x,"to":y,"basis":basis,"positive":["domicile"] if good else [],"negative":[]},{"from":y,"to":x,"basis":basis,"positive":[],"negative":[]}]} }
    p,c=base()
    p["H1_H10"].update(rc(["1","10"],True));p["H7_H4"].update(rc(["7","4"],False))
    assert v.compare(author,p,c)["condition_axes"]["receptions"]["own_goal_major_reception"]=="SUBJECT"
    p["H7_H4"]["receptions"]["directions"].pop()
    assert v.compare(author,p,c)["condition_axes"]["receptions"]["own_goal_major_reception"] is None
print("PASS V6: solar, directional reception and incomplete evidence")
