"""Explicit operator-confirmed historical scope, never AI-generated authority."""
from horary_engine.author_terminal_v63 import assess_primary,assess_indirect,historical_judgment
from horary_engine.author_admission_v61 import assess_direct
from horary_engine.author_marriage_v64 import marriage_judgment
from horary_engine.integration import chart_cusp_signs
from horary_engine.rulership import domicile_ruler

def scope_context(request,v50,resolved_proposition=None):
    ctx=getattr(request,"author_event_context_v63",None)
    subject=getattr(request,"subject_perspective",None)
    if ctx is None or subject is None or subject.accepted is not True:
        return None
    # V64: never recast an unsupported question into event occurrence.
    if getattr(request,"proposition_type",None)!=resolved_proposition:return None
    if ctx.matter=="MARRIAGE":
        if resolved_proposition!="RELATIONSHIP_UNION" or ctx.subject_house!=1 or ctx.matter_house!=7:return None
    elif resolved_proposition!="EVENT_OCCURRENCE" or getattr(ctx,"marriage_intended",False):return None
    if subject.subject_base_house is None or ctx.subject_house!=subject.subject_base_house:return None
    operator=v50["frawley_house_context"]["operator_target"]
    if ctx.matter_house!=operator["radical_house"]:return None
    return ctx

def build(chart,report,pair,request,v50,resolved_proposition=None):
    ctx=scope_context(request,v50,resolved_proposition)
    mapped=report.get("mapped_roles_v60")
    scope=bool(ctx and mapped and not mapped["collision"]
        and mapped["subject_house"]==ctx.subject_house and mapped["matter_house"]==ctx.matter_house
        and report["frawley_house_selection"].get("matter")==ctx.matter)
    mediators={}
    if scope:
        signs=chart_cusp_signs(chart)
        for item in ctx.mediators:
            planet=domicile_ruler(signs[item.radical_house-1])
            if planet in report["principals"] or planet in mediators:
                # Duplicate role identity is ambiguous, not a way to bypass ownership.
                scope=False
                break
            mediators[planet]=item.role
    direct=report.get("frawley_contacts")
    paths=report.get("frawley_paths")
    moon=report.get("moon_contacts")
    context=report.get("frawley_context_v62") or {}
    moon_role=context.get("moon_role")
    results={}
    for author in ("LILLY","FRAWLEY"):
        same_pair=report["principals"]==[pair.querent.planet,pair.quesited.planet]
        confirmed=scope and (author=="FRAWLEY" or same_pair)
        primary=[]
        if direct:
            admission=assess_direct(chart,direct,author=author,roles_confirmed=confirmed)
            primary=assess_primary(chart,direct,admission,author=author,roles_confirmed=confirmed)
        indirect=assess_indirect(paths,author=author,roles_confirmed=confirmed,
            mediators=mediators if confirmed else {},moon_role=moon_role)
        lunar=[]
        if moon and author=="FRAWLEY":
            moon_confirmed=confirmed and moon_role=="QUERENT_CO_SIGNIFICATOR"
            admission=assess_direct(chart,moon,author=author,roles_confirmed=moon_confirmed)
            lunar=assess_primary(chart,moon,admission,author=author,roles_confirmed=moon_confirmed)
        if ctx is not None and ctx.matter=="MARRIAGE":
            results[author.lower()]=marriage_judgment(chart,author=author,
                roles_confirmed=confirmed,subject_house=ctx.subject_house,matter_house=ctx.matter_house,
                marriage_intended=ctx.marriage_intended,primary=primary,indirect=indirect,
                direct_report=direct,moon=lunar)
        else:
            results[author.lower()]=historical_judgment(author=author,
                proposition_type=resolved_proposition,
                roles_confirmed=confirmed,primary=primary,indirect=indirect,moon=lunar)
    return {"contract":"AUTHOR_TERMINAL_COMPARISON_V63","operator_scope_confirmed":scope,
            "results":results,"canonical_judgment_changed":False,
            "proposition_type":resolved_proposition,
            "coverage_v64":{"EVENT_OCCURRENCE":"RESTRICTED_CONFIRMED_MATTER",
                "RELATIONSHIP_UNION":"EXPLICIT_RADICAL_MARRIAGE_ONLY",
                "other":"EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED",
                "generic_negative":"NOT_CERTIFIED"},
            "complete_author_doctrine":False,"event_prediction_certified":False}
