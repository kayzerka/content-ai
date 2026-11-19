"""V5.4 read-only evidence-based segment suggestions. No outreach permission inferred."""
from fastapi import APIRouter, Depends, HTTPException
from crm_unified_worklist_v49 import build_worklist


def segment_worklist(db, *, limit=100, lifecycle=None):
    result = build_worklist(db, limit=limit, lifecycle=lifecycle)
    for item in result['items']:
        evidence=[]
        if item['verified_payment_count'] > 0:
            evidence.append('PAYMENT_RECORD_PRESENT')
        if item['interest_evidence_count'] > 0:
            evidence.append('INTEREST_RECORDED')
        if item['recommendation_count'] > 0:
            evidence.append('RECOMMENDATION_RECORDED')
        if item['marketing_opt_out']:
            segment='SUPPRESSED'
            rationale=['MARKETING_OPT_OUT']
        elif item['verified_payment_count'] > 0 and item['interest_evidence_count'] > 0:
            segment='HOT_CANDIDATE'
            rationale=['PAYMENT_AND_INTEREST_EVIDENCE']
        elif item['interest_evidence_count'] > 0 or item['verified_payment_count'] > 0:
            segment='WARM_CANDIDATE'
            rationale=['SOME_ENGAGEMENT_EVIDENCE']
        else:
            segment='COLD_CANDIDATE'
            rationale=['NO_POSITIVE_ENGAGEMENT_EVIDENCE']
        item['suggested_segment']=segment
        item['segment_evidence']=evidence
        item['segment_rationale']=rationale
        item['persisted_lifecycle_unchanged']=True
        item['send_eligible']=False
        item['human_review_required']=True
    counts={}
    for item in result['items']:
        s=item['suggested_segment']
        counts[s]=counts.get(s,0)+1
    result['suggested_segment_counts']=counts
    result['segmentation_version']='v54'
    result['notes'].append('HOT_CANDIDATE is a heuristic, not an inferred purchase intent or permission to contact.')
    return result


def make_router(admin_auth, db_connect):
    router=APIRouter()
    @router.get('/unified/segmentation', dependencies=[Depends(admin_auth)])
    def segmentation(limit:int=100, lifecycle:str|None=None):
        db=db_connect()
        try:
            try:
                return segment_worklist(db, limit=limit, lifecycle=lifecycle)
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
        finally:
            db.close()
    return router
