
"""Diagnostic-only primary projection comparison. Never authorize a result."""
import json
from pathlib import Path

def first_diff(a,b,path="$",limit=12):
    out=[]
    def walk(x,y,p):
        if len(out)>=limit:return
        if isinstance(x,dict) and isinstance(y,dict):
            for k in sorted(x.keys()-y.keys()):out.append([p+"."+k,"CHILD_ONLY"])
            for k in sorted(y.keys()-x.keys()):out.append([p+"."+k,"PARENT_ONLY"])
            for k in sorted(x.keys()&y.keys()):walk(x[k],y[k],p+"."+k)
        elif isinstance(x,(list,tuple)) and isinstance(y,(list,tuple)):
            if len(x)!=len(y):out.append([p,"LENGTH",len(x),len(y)])
            for i,(l,r) in enumerate(zip(x,y)):walk(l,r,p+"["+str(i)+"]")
        elif type(x)!=type(y) and x==y:
            out.append([p,"TYPE",type(x).__name__,type(y).__name__])
        elif x!=y:
            out.append([p,"VALUE_MISMATCH"])
    walk(a,b,path)
    return out[:limit]

def diagnose(stdout,*,trace=False):
    """Report only structural paths, public code statuses and engine identity."""
    try:
        from .models import HoraryAnalysisPayloadV1
        from .serialization import analysis_sha256,serialize_structure
        from .config import engine_identity
        from horar_runtime_pin_v1 import pin_engine
        from horary_engine import doctrine_profiles as profiles
        import horary_engine.modern_universal_role_graph_v1 as roles
        import sys
        raw=json.loads(stdout)
        payload=HoraryAnalysisPayloadV1.model_validate_json(json.dumps(raw["analysis"],ensure_ascii=False,allow_nan=False))
        child=raw.get("primary_result")
        events=[]
        def tracer(frame,event,arg):
            if event=="exception" and frame.f_globals.get("__name__","").startswith("horary_engine."):
                cls,exc,_=arg
                if issubclass(cls,(ValueError,TypeError,KeyError,AttributeError,IndexError)):
                    item=[Path(frame.f_code.co_filename).name,frame.f_code.co_name,frame.f_lineno,cls.__name__]
                    # Report only the program-defined validation message, not
                    # arbitrary user values or the immutable chart contents.
                    msg=str(exc)
                    if isinstance(exc,ValueError) and len(msg)<140 and "\n" not in msg and not any(ch.isdigit() for ch in msg):
                        item.append(msg)
                    if item not in events and len(events)<30:events.append(item)
            return tracer
        previous=sys.gettrace()
        if trace:sys.settrace(tracer)
        try:expected=profiles.project_primary_result(payload)
        finally:
            if trace:sys.settrace(previous)
        if expected.get("historical"):expected=None
        c=child if isinstance(child,dict) else {}
        p=expected if isinstance(expected,dict) else {}
        runtime=pin_engine()
        return {
            "analysis_hash_ok":analysis_sha256(payload)==raw.get("analysis_sha256"),
            "child_status":c.get("status"),"parent_status":p.get("status"),
            "child_financial_status":c.get("financial_symbolic_status"),
            "parent_financial_status":p.get("financial_symbolic_status"),
            "parent_reason":p.get("reason"),
            "json_structurally_equal":serialize_structure(child)==serialize_structure(expected),
            "first_differences":first_diff(child,expected),
            "child_engine_sha":raw["analysis"].get("engine",{}).get("source_sha256"),
            "parent_disk_engine_sha":engine_identity().get("source_sha256"),
            "engine_path":runtime["engine"],
            "validator_loaded_from":roles.__file__,
            "validator_has_nested_owner_fix":"MATTER" in roles._check_network.__code__.co_consts and
                "OWNER" in roles._check_network.__code__.co_consts and
                any(getattr(x,"co_name",None)=="<genexpr>" for x in roles._check_network.__code__.co_consts),
            "validator_exceptions":events,
        }
    except Exception as exc:
        return {"diagnostic_error":type(exc).__name__}
