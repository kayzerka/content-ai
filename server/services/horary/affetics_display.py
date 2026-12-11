"""Read-only traditional dignity display, separate from certified judgment."""
RULERS=("Mars","Venus","Mercury","Moon","Sun","Mercury","Venus","Mars","Jupiter","Saturn","Saturn","Jupiter")
EXALT=("Sun","Moon",None,"Jupiter",None,"Mercury","Saturn",None,None,"Mars",None,"Venus")
FAMILIES=("domicile","exaltation","triplicity","term/bound","face/decan","detriment","fall")
WEIGHTS=(5,4,3,2,1,-5,-4)
PLANETS=("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn")

def display_affetics(rows):
    result={}
    for name,row in rows.items():
        d=row.get("essential",{}).get("dignity",{})
        if d.get("availability")!="CERTIFIED" or not set(FAMILIES)<=set(d.get("evaluated_families",[])):
            continue
        lon=float(row["essential"]["longitude"])%360
        i=int(lon//30)
        rulers=[RULERS[i],EXALT[i],d.get("triplicity_ruler"),d.get("term_ruler"),d.get("face_ruler"),RULERS[(i+6)%12],EXALT[(i+6)%12]]
        if any(x not in PLANETS for x in (rulers[0],rulers[2],rulers[3],rulers[4],rulers[5])):continue
        pos=set(d.get("essential_dignities",[]))
        neg=set(d.get("essential_debilities",[]))
        # Verify the explicit display reference against native own-dignity evidence.
        if any((r==d["planet"]) != (f in (pos if w>0 else neg)) for f,w,r in zip(FAMILIES,WEIGHTS,rulers)):
            raise ValueError("Dignity reference disagrees with native Engine: "+name)
        scores={p:sum(w for w,r in zip(WEIGHTS[:5],rulers[:5]) if r==p) for p in PLANETS}
        top=max(scores.values())
        result[name]={"rulers":dict(zip(FAMILIES,rulers)),"almuten":[p for p,v in scores.items() if v==top],"almuten_score":top,"positive":sum(w for f,w in zip(FAMILIES,WEIGHTS) if w>0 and f in pos),"negative":sum(-w for f,w in zip(FAMILIES,WEIGHTS) if w<0 and f in neg),"source":"TRADITIONAL_DISPLAY_V1","accidental_score":None}
    return result
