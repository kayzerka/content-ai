"""Chart-epoch Black Moon reference, not an eleventh planet or aspect body.

Swiss Ephemeris mean lunar apogee and osculating lunar apogee are separate
mathematical conventions. Tsakhlo's supplied note does not choose one.
Archive both, and admit house context only when both agree.
"""
from math import isfinite
import swisseph as swe
from horary_engine.ephemeris_runtime import configure_ephemeris,validate_ephemeris_flags

VERSION="MODERN_LILITH_HOUSE_CONTEXT_V1"
SOURCE="https://www.astro.com/swisseph/swisseph.htm"
def snapshot(jd):
    if type(jd) not in (int,float) or not isfinite(jd):raise ValueError("Invalid apogee epoch")
    out={"version":VERSION,"epoch_jd":jd,"source":"SWISS_EPHEMERIS","reference":SOURCE,
         "convention":"UNSELECTED","variants":{},"unavailable":{},"terminal_authority":False}
    try:configure_ephemeris()
    except (RuntimeError,ValueError,OSError) as exc:
        out["unavailable"]={"MEAN":str(exc)[:160],"OSCULATING":str(exc)[:160]}
        return out
    for name,code in (("MEAN",swe.MEAN_APOG),("OSCULATING",swe.OSCU_APOG)):
        try:
            values,flags=swe.calc_ut(jd,code,swe.FLG_SWIEPH|swe.FLG_SPEED)
            validate_ephemeris_flags("LILITH_"+name,flags)
            if flags & (swe.FLG_JPLEPH|swe.FLG_MOSEPH):raise ValueError("Unexpected ephemeris fallback")
            if len(values)!=6 or not all(isfinite(v) for v in values) or not 0<=values[0]<360:
                raise ValueError("Invalid apogee coordinates")
            out["variants"][name]={"longitude":values[0],"latitude":values[1],"distance":values[2],
                                  "speed_longitude":values[3],"flags":int(flags),"body_code":int(code)}
        except (swe.Error,RuntimeError,ValueError) as exc:
            out["unavailable"][name]=str(exc)[:160]
    return out

def context(raw,cusps,role_houses,epoch,house_at):
    result={"version":VERSION,"status":"UNAVAILABLE_IN_ARCHIVE","variants":{},"roles":[],
            "symbolic_direction":None,"authority":"QUESTION_HOUSE_CONTEXT_ONLY_NOT_EVENT_VETO",
            "source":"TSAKHLO_CONFLICT_PRIORITY_V1_PAGE_4"}
    if not isinstance(raw,dict) or raw.get("version")!=VERSION or raw.get("source")!="SWISS_EPHEMERIS":return result
    if type(raw.get("epoch_jd")) not in (float,int) or abs(raw["epoch_jd"]-epoch)>1e-8:
        result["status"]="EPOCH_MISMATCH";return result
    for name,code in (("MEAN",swe.MEAN_APOG),("OSCULATING",swe.OSCU_APOG)):
        v=(raw.get("variants") or {}).get(name)
        if not isinstance(v,dict) or v.get("body_code")!=code:continue
        flags=v.get("flags")
        if type(flags) is not int or not flags&swe.FLG_SWIEPH or flags&(swe.FLG_JPLEPH|swe.FLG_MOSEPH):continue
        lon=v.get("longitude")
        if type(lon) not in (int,float) or not isfinite(lon) or not 0<=lon<360:continue
        h=house_at(lon,cusps)
        result["variants"][name]={"house":h,"roles":[r for r,n in role_houses.items() if h==n],"longitude":lon}
    rows=result["variants"]
    if set(rows)!={"MEAN","OSCULATING"}:
        result["status"]="UNRESOLVED_MISSING_VARIANT";return result
    if rows["MEAN"]["house"]!=rows["OSCULATING"]["house"]:
        result["status"]="UNRESOLVED_VARIANT_DISAGREEMENT";return result
    result["roles"]=rows["MEAN"]["roles"]
    result["status"]="AGREED_IN_QUESTION_HOUSE" if result["roles"] else "AGREED_OUTSIDE_QUESTION"
    # The note mentions possible illusion/hidden motivation, but provides no
    # universal polarity or specific diagnostic. No real motive is asserted.
    if result["roles"]:result["symbolic_direction"]="CONTEXT_REQUIRES_CAUTION"
    return result
