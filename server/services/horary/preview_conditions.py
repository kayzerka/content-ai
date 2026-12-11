"""Preview transport of native Engine conditions; no inferred doctrine."""
from .serialization import serialize_structure
from horary_engine.significator_condition import evaluate_significator_essential_condition
from horary_engine.significator_motion_condition import evaluate_significator_motion_condition

def collect_conditions(chart):
    rows={}
    for planet in chart.planets:
        key=str(getattr(planet,"value",planet)).lower()
        if key not in {"sun","moon","mercury","venus","mars","jupiter","saturn"}:
            continue
        row={}
        for name,fn in (("essential",evaluate_significator_essential_condition),("motion",evaluate_significator_motion_condition)):
            try:
                value=fn(chart,planet)
                row[name]=serialize_structure(value.to_dict() if hasattr(value,"to_dict") else value)
            except Exception as exc:
                row[name+"_error"]=type(exc).__name__+": "+str(exc)
        rows[key]=row
    from .affetics_display import display_affetics
    try:
        display = display_affetics(rows)
    except ValueError as exc:
        display = {}
        for row in rows.values():row["affetics_display_error"]=str(exc)
    for key, value in display.items():rows[key]["affetics_display"]=value
    return rows

# HORAR_ACCIDENTAL_FACTS_V35
_v35_prev_collect=collect_conditions
def collect_conditions(chart):
    from .accidental_facts_v35 import condition
    rows=_v35_prev_collect(chart)
    for p in chart.planets:
        key=str(p).lower()
        if key in rows:
            rows[key]["accidental_v35"]=condition(chart,p)
    return rows
