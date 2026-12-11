"""Mandatory consultation policy, independent of AI or historical school.

VOC means no exact MAJOR planetary aspect from chart epoch until the Moon
leaves its current sign, within the verified bounded MODERN_10 search.
An exact aspect at epoch is conservatively NOT_VOC. Fixed angles, lots
and node contacts are recorded separately and do not override this gate.
This is the operator's consultation policy, not a universal author claim.
"""
from math import isfinite
import logging

VERSION="MODERN_10_PLANETARY_VOC_STOP_V1"
STOP="Місяць без курсу. За обраним правилом хорарної консультації на цей момент відповіді не визначено. Карту розраховано, автоматичне трактування зупинено."
UNKNOWN="Місяць без курсу: статус не підтверджено. Не вдалося завершити перевірку місячної хронології."
EPS=1e-7
PLANETS={"Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Uranus","Neptune","Pluto"}
ASPECTS={"CONJUNCTION","SEXTILE","SQUARE","TRINE","OPPOSITION"}

def gate(status,reason,**evidence):
    if status not in ("VOC","NOT_VOC","UNKNOWN"):raise ValueError("VOC status")
    return {"policy":VERSION,"model":"MODERN_10","status":status,
            "is_void_of_course":True if status=="VOC" else False if status=="NOT_VOC" else None,
            "blocked":status=="VOC","reason":reason,
            "warning":STOP if status=="VOC" else UNKNOWN if status=="UNKNOWN" else None,
            "scope":"TEN_PLANETS_FIVE_MAJOR_ASPECTS_BEFORE_SIGN_EXIT",
            "points_override":False,"evidence":evidence}

def classify(epoch,exit_jd,contacts,*,complete,source):
    if not all(type(x) in (float,int) and isfinite(x) for x in (epoch,exit_jd)) or not epoch<exit_jd<=epoch+4:
        return gate("UNKNOWN","SIGN_EXIT_UNAVAILABLE",source=source)
    if not complete:return gate("UNKNOWN","LUNAR_SEARCH_INCOMPLETE",source=source,sign_exit_jd=exit_jd)
    if any(type(x) not in (float,int) or not isfinite(x) for x in contacts):
        return gate("UNKNOWN","INVALID_CONTACT_TIME",source=source)
    qualifying=sorted(x for x in contacts if epoch-EPS<=x<exit_jd-EPS)
    return gate("NOT_VOC" if qualifying else "VOC",
        "PLANETARY_CONTACT_AT_OR_BEFORE_SIGN_EXIT" if qualifying else "NO_MAJOR_PLANETARY_CONTACT_BEFORE_SIGN_EXIT",
        source=source,epoch_jd=epoch,sign_exit_jd=exit_jd,first_contact_jd=qualifying[0] if qualifying else None,
        contact_count=len(qualifying))

def from_inventory(chart,data):
    if not isinstance(data,dict) or data.get("contract")!="BOUNDED_CHRONOLOGY_V45" or data.get("doctrine_id")!="MODERN_10" or data.get("epoch_jd")!=chart.jd_ut:
        return gate("UNKNOWN","INVENTORY_IDENTITY_MISSING")
    if set(data.get("planet_scope",[]))!=PLANETS or {x[0] for x in data.get("aspect_scope",[])}!=ASPECTS:
        return gate("UNKNOWN","INVENTORY_SCOPE_MISMATCH")
    from horary_engine.modern_primary_context import sign
    epoch=chart.jd_ut
    events=data["events"]
    exits=[e for e in events if e["kind"]=="INGRESS" and e["planet"]=="Moon" and e["jd_ut"]>epoch]
    first=min(exits,key=lambda e:e["jd_ut"]) if exits else None
    if first is None or first["from_sign"]!=sign(chart.planets["Moon"].longitude) or first.get("dynamically_verified") is not True:
        return gate("UNKNOWN","SIGN_EXIT_UNAVAILABLE")
    end=first["jd_ut"]
    relevant=[e for e in events if e["kind"]=="ASPECT" and "Moon" in (e["planet_a"],e["planet_b"]) and epoch-EPS<=e["jd_ut"]<end-EPS]
    complete=(not any("Moon" in route for route in data.get("truncated_routes",[]))
        and end<=epoch+data["future_days"] and all(e.get("dynamically_verified") is True for e in relevant))
    # The long inventory starts before epoch and may step over an exact
    # root at epoch; use static chart geometry as conservative protection.
    from horary_engine.aspects import MAJOR_ASPECTS
    moon=chart.planets["Moon"].longitude
    exact=any(abs(abs((p.longitude-moon+180)%360-180)-angle)<=1e-5
        for n,p in chart.planets.items() if n!="Moon" for _,angle in MAJOR_ASPECTS)
    return classify(epoch,end,[e["jd_ut"] for e in relevant]+([epoch] if exact else []),complete=complete,source="SHARED_MODERN_INVENTORY")

def scan_chart(chart):
    """For descriptive/unbound charts only: scan Moon x nine planets x five aspects."""
    from horary_engine.aspects import MAJOR_ASPECTS
    from horary_engine.dynamic_ephemeris import find_dynamic_exact_aspect,find_first_dynamic_sign_ingress
    from horary_engine.modern_primary_context import sign
    if set(chart.planets)!=PLANETS:return gate("UNKNOWN","MODERN_PLANET_SCOPE")
    ingress=find_first_dynamic_sign_ingress(chart,"Moon",max_days=4,doctrine_id="MODERN_10")
    if ingress is None or ingress.from_sign!=sign(chart.planets["Moon"].longitude):
        return gate("UNKNOWN","SIGN_EXIT_UNAVAILABLE")
    epoch=chart.jd_ut;end=ingress.jd_ut
    if not epoch<end<=epoch+4:return gate("UNKNOWN","INVALID_SIGN_EXIT")
    times=[]
    for p in sorted(PLANETS-{"Moon"}):
        for name,angle in MAJOR_ASPECTS:
            hit=find_dynamic_exact_aspect(chart,"Moon",p,aspect_name=name,aspect_angle_deg=angle,
                max_days=end-epoch,doctrine_id="MODERN_10")
            if hit is not None:
                if hit.dynamically_verified is not True:return gate("UNKNOWN","UNVERIFIED_ROOT")
                times.append(hit.jd_ut)
    return classify(epoch,end,times,complete=True,source="TARGETED_MODERN_MOON_SCAN")

def safe_chart_gate(chart,data=None):
    try:
        if isinstance(data,dict) and data.get("contract")=="BOUNDED_CHRONOLOGY_V45":
            return from_inventory(chart,data)
        return scan_chart(chart)
    except Exception as exc:
        logging.getLogger(__name__).exception("MODERN_VOC_CHECK_FAILED")
        return gate("UNKNOWN","LUNAR_CHECK_FAILED",error_type=type(exc).__name__)

def archived_gate(analysis):
    """Read immutable new policy; support old event archives without recalculation."""
    m=((analysis.get("doctrine_comparison") or {}).get("contextual_judgment_v78") or {}).get("modern_primary") or {}
    if m.get("primary_model")!="MODERN_10":return gate("UNKNOWN","MODERN_PRIMARY_NOT_AVAILABLE")
    current=m.get("consultation_gate")
    if isinstance(current,dict) and current.get("policy")==VERSION and current.get("status") in ("VOC","NOT_VOC","UNKNOWN"):
        return gate(current["status"],current.get("reason","ARCHIVED_POLICY"),**(current.get("evidence") or {}))
    branches=(m.get("systems") or {}).get("REGIOMONTANUS") or {}
    states=set()
    for r in branches.values():
        lunar=r.get("lunar") or {}
        h=lunar.get("history") or {}
        if lunar.get("contacts") or h.get("exact_at_epoch"):states.add("NOT_VOC")
        elif h.get("planetary_void_candidate") is True and h.get("no_future_planetary_major_contact") is True and type(lunar.get("sign_exit_jd")) in (float,int):
            states.add("VOC")
    if len(states)==1:return gate(next(iter(states)),"LEGACY_MODERN_LUNAR_HISTORY")
    return gate("UNKNOWN","LEGACY_LUNAR_HISTORY_UNAVAILABLE_OR_INCONSISTENT")

def completed_gate(completed):
    return archived_gate(completed.analysis.model_dump(mode="json"))

def blocked_result(g):
    return {"version":"HORAR_EXPERT_PROSE_V24","mode":"BLOCKED_MOON_VOID_OF_COURSE",
            "reason":"MOON_VOID_OF_COURSE","client_answer":g["warning"],
            "consultation_gate":g,"sections":[{"id":"voc_stop","title":"Місяць без курсу — STOP",
            "authority":"OPERATOR_CONSULTATION_POLICY","paragraphs":[{"text":g["warning"],"fact_ids":[]}]}],
            "cited_fact_ids":[]}

# HORAR_VOC_INTERVAL_V1
# Extend the existing status, never reclassify it. All times are tied to
# the accepted chart epoch; the current server clock is not consulted.
from dataclasses import replace as _voc_replace
from datetime import datetime as _voc_datetime, timezone as _voc_timezone
from zoneinfo import ZoneInfo as _voc_zoneinfo
from copy import deepcopy as _voc_copy
_VOC_INTERVAL_KEY="interval_v1"
_VOC_INTERVAL_VERSION="HORAR_VOC_INTERVAL_V1"

def _voc_utc(jd):
    return _voc_datetime.fromtimestamp(round((jd-2440587.5)*86400),_voc_timezone.utc)

def _voc_interval(chart,g):
    from horary_engine.aspects import MAJOR_ASPECTS
    from horary_engine.dynamic_ephemeris import find_dynamic_exact_aspect,find_first_dynamic_sign_ingress,dynamic_planet_state
    from horary_engine.modern_primary_context import sign
    epoch=chart.jd_ut
    ev=g.get("evidence") or {}
    end=ev.get("sign_exit_jd")
    if ev.get("epoch_jd")!=epoch or type(end) not in (int,float) or not epoch<end<=epoch+4 or set(chart.planets)!=PLANETS:
        raise ValueError("VOC interval epoch or scope")
    # Recover the entry into the current lunar sign by forward searches
    # from a bounded past epoch. Four days covers a lunar sign traversal.
    current_sign=sign(chart.planets["Moon"].longitude)
    cursor=epoch-4.0
    entered=None
    for _ in range(8):
        if cursor>=epoch:break
        hit=find_first_dynamic_sign_ingress(_voc_replace(chart,jd_ut=cursor),"Moon",max_days=epoch-cursor,doctrine_id="MODERN_10")
        if hit is None:break
        if not hit.dynamically_verified or not cursor<hit.jd_ut<=epoch+EPS:raise ValueError("Invalid past lunar ingress")
        entered=hit
        cursor=hit.jd_ut+1e-5
    else:raise ValueError("Lunar ingress search truncated")
    if entered is None or entered.to_sign!=current_sign or entered.direction!="DIRECT":
        raise ValueError("Current sign entry unavailable")
    entry=entered.jd_ut
    if not epoch-4<entry<epoch:raise ValueError("Invalid current sign entry")
    # Independent end-boundary identity check on the same native ephemeris.
    exit_hit=find_first_dynamic_sign_ingress(chart,"Moon",max_days=4,doctrine_id="MODERN_10")
    if exit_hit is None or not exit_hit.dynamically_verified or exit_hit.from_sign!=current_sign or abs(exit_hit.jd_ut-end)>2e-6:
        raise ValueError("Lunar sign exit identity mismatch")
    contacts=[]
    for p in sorted(PLANETS-{"Moon"}):
        for name,angle in MAJOR_ASPECTS:
            cursor=entry
            for _ in range(8):
                if cursor>=epoch:break
                h=find_dynamic_exact_aspect(_voc_replace(chart,jd_ut=cursor),"Moon",p,aspect_name=name,aspect_angle_deg=angle,max_days=epoch-cursor,doctrine_id="MODERN_10")
                if h is None:break
                if not h.dynamically_verified or not cursor-EPS<=h.jd_ut<=epoch+EPS or abs(h.signed_error_deg)>1e-4:
                    raise ValueError("Unverified preceding lunar aspect")
                if h.jd_ut>=entry-EPS:
                    contacts.append(h)
                cursor=max(cursor,h.jd_ut)+1e-5
            else:raise ValueError("Past lunar contact search truncated")
    last=max(contacts,key=lambda h:h.jd_ut) if contacts else None
    start=max(entry,last.jd_ut) if last else entry
    if not entry-EPS<=start<epoch<end:raise ValueError("VOC interval does not contain chart epoch")
    # If the last contact is at the chart epoch, it contradicts the old
    # conservative exact-at-epoch gate. Do not fabricate an interval.
    if last and epoch-last.jd_ut<=EPS:raise ValueError("Contact at chart epoch")
    return {"version":_VOC_INTERVAL_VERSION,"status":"VERIFIED_BOUNDED","epoch_jd":epoch,
        "start_jd":start,"end_jd":end,"sign_entry_jd":entry,
        "start_utc":_voc_utc(start).isoformat(),"end_utc":_voc_utc(end).isoformat(),
        "start_basis":"LAST_EXACT_MAJOR_ASPECT" if last else "SIGN_ENTRY_NO_MAJOR_ASPECT",
        "start_inclusive":last is None,"end_inclusive":False,"lunar_sign":current_sign,
        "last_aspect":({"planet":last.planet_b,"aspect":last.aspect_name,"jd_ut":last.jd_ut} if last else None),
        "scope":"TEN_PLANETS_FIVE_MAJOR_ASPECTS_WITHIN_CURRENT_SIGN",
        "search_scope":"BOUNDED_NATIVE_NUMERICAL_SEARCH"}

def with_voc_interval_v1(chart,g):
    if g.get("status")!="VOC" or g.get("blocked") is not True:return g
    if _VOC_INTERVAL_KEY in (g.get("evidence") or {}):return g
    out=_voc_copy(g)
    try:
        interval=_voc_interval(chart,g)
    except Exception as exc:
        logging.getLogger(__name__).exception("MODERN_VOC_INTERVAL_UNAVAILABLE")
        interval={"version":_VOC_INTERVAL_VERSION,"status":"UNAVAILABLE","reason":type(exc).__name__}
    out.setdefault("evidence",{})[_VOC_INTERVAL_KEY]=interval
    return out

def display_voc_interval_v1(g,analysis):
    if g.get("status")!="VOC" or g.get("blocked") is not True:return g
    event=analysis.get("event") or {}
    interval=(g.get("evidence") or {}).get(_VOC_INTERVAL_KEY)
    if not isinstance(interval,dict) or interval.get("version")!=_VOC_INTERVAL_VERSION:return g
    out=_voc_copy(g);i=out["evidence"][_VOC_INTERVAL_KEY]
    if i.get("status")!="VERIFIED_BOUNDED":
        out["warning"]=STOP+" Початок періоду не підтверджено."
        return out
    # Format from exact stored chart instants and timezone, including DST
    # offsets for each endpoint. UTC fallback is explicitly identified.
    try:
        zone=_voc_zoneinfo(event["timezone"])
        zone_name=event["timezone"]
    except Exception:
        zone=_voc_timezone.utc;zone_name="UTC"
    epoch=(out.get("evidence") or {}).get("epoch_jd")
    if (i.get("epoch_jd")!=epoch or i.get("end_jd")!=out["evidence"].get("sign_exit_jd")
        or not i["start_jd"]<epoch<i["end_jd"] or i["start_utc"]!=_voc_utc(i["start_jd"]).isoformat()
        or i["end_utc"]!=_voc_utc(i["end_jd"]).isoformat()):
        out["warning"]=STOP+" Межі періоду не підтверджено."
        i.pop("display_text",None)
        return out
    def fmt(jd):
        dt=_voc_utc(jd).astimezone(zone);off=dt.strftime("%z")
        return dt.strftime("%d.%m.%Y о %H:%M:%S")+" (UTC"+off[:3]+":"+off[3:]+")"
    text="Період Місяця без курсу: з "+fmt(i["start_jd"])+" до "+fmt(i["end_jd"])+". Часовий пояс карти: "+zone_name+"."
    i.update(timezone=zone_name,display_text=text)
    out["warning"]=STOP+" "+text
    return out

_before_interval_safe_chart_gate_v1=safe_chart_gate
def safe_chart_gate(chart,data=None):
    return with_voc_interval_v1(chart,_before_interval_safe_chart_gate_v1(chart,data))

_before_interval_archived_gate_v1=archived_gate
def archived_gate(analysis):
    # Re-render a stored, verified interval. Do not recalculate or silently
    # manufacture a missing beginning for old immutable archives.
    return display_voc_interval_v1(_before_interval_archived_gate_v1(analysis),analysis)
