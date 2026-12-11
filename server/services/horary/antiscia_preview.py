"""Geometric antiscia evidence for preview; no prediction or judgment."""
from itertools import combinations
from math import isfinite

def norm(x):
    return float(x) % 360.0

def distance(a,b):
    return abs((a-b+180.0)%360.0-180.0)

def antiscia_evidence(chart, orb=1.0):
    # Explicit preview setting, not a certified perfection threshold.
    if not isfinite(orb) or not 0 <= orb <= 5:
        raise ValueError("Invalid antiscia preview orb")
    planets={str(k):norm(v["longitude"]) for k,v in chart["planets"].items()}
    points={k:{"longitude":v,"antiscia":norm(180-v),"contra_antiscia":norm(-v)} for k,v in planets.items()}
    contacts=[]
    for a,b in combinations(points,2):
        for kind in ("antiscia","contra_antiscia"):
            separation=distance(points[a][kind],planets[b])
            if separation <= orb+1e-10:
                contacts.append({"planet_a":a,"planet_b":b,"kind":kind.upper(),"orb":separation,"longitude_a":planets[a],"longitude_b":planets[b],"polarity":"UNASSESSED"})
    return {"source":"SERVER_PREVIEW_GEOMETRY","orb_limit":orb,"points":points,"contacts":contacts}

def five_degree_preview(chart):
    # Independent visual reference implementing the supplied lecture;
    # NOT an override of the Engine's effective-house judgment.
    cusps=[norm(c) for c in chart["cusps"]]
    if len(cusps)!=12:
        raise ValueError("Expected 12 cusps")
    rows={}
    for name,p in chart["planets"].items():
        lon=norm(p["longitude"])
        for i,c in enumerate(cusps):
            nxt=cusps[(i+1)%12]
            if (lon-c)%360 < (nxt-c)%360:
                gap=(nxt-lon)%360
                same=int(lon//30)==int(nxt//30)
                shifted=0<gap<=5 and same
                rows[name]={"raw_house":i+1,"effective_house":((i+1)%12)+1 if shifted else i+1,"distance_to_next_cusp":gap,"same_sign":same,"shifted":shifted}
                break
    return {"source":"LECTURE_REFERENCE_NOT_ENGINE_JUDGMENT","rows":rows}
