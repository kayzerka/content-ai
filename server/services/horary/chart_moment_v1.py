"""Record the actual accepted chart moment, not a browser display timestamp."""
from datetime import timezone
from zoneinfo import ZoneInfo
VERSION="HORAR_CHART_MOMENT_V1"
def moment_packet(request):
    e=request.event;t=e.datetime
    if t.tzinfo is None or t.utcoffset() is None:raise ValueError("Naive chart moment")
    utc=t.astimezone(timezone.utc);local=utc.astimezone(ZoneInfo(e.timezone))
    if local.replace(tzinfo=None)!=t.replace(tzinfo=None) or local.utcoffset()!=t.utcoffset():raise ValueError("Civil time inconsistent with zone")
    understood=request.question_understood_at
    if understood is not None and understood.astimezone(timezone.utc)!=utc:raise ValueError("Chart/understood instant mismatch")
    source=request.chart_time_source
    ui=(getattr(request,"semantic_metadata",{}) or {}).get("chart_moment_ui_mode")
    if source=="SERVER_NOW":ui="AUTO_SERVER_REQUEST"
    elif ui not in ("LOCKED","RETAINED_QUESTION","MANUAL"):ui="MANUAL"
    return {"version":VERSION,"chart_time_source":source,"ui_selection":ui,"utc_datetime":utc.isoformat(),"local_datetime":local.isoformat(),"timezone":e.timezone,"question_understood_at":understood.astimezone(timezone.utc).isoformat() if understood is not None else None,"authority":"ACCEPTED_CALCULATION_EVENT"}
