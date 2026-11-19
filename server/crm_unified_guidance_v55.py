"""Read-only operator guidance. Never infers consent or initiates outreach."""
from fastapi import APIRouter, Depends, HTTPException
from crm_unified_segmentation_v54 import segment_worklist
from crm_unified_pipeline_v50 import inspect_candidate

GUIDANCE = {
    'COLD_CANDIDATE': 'REVIEW_PROFILE_AND_INTERESTS',
    'WARM_CANDIDATE': 'REVIEW_PERSONAL_RECOMMENDATION',
    'HOT_CANDIDATE': 'REVIEW_CONSULTATION_FIT',
    'SUPPRESSED': 'RESPECT_OPT_OUT',
}

def build_guidance(db, *, limit=100, lifecycle=None):
    result = segment_worklist(db, limit=limit, lifecycle=lifecycle)
    for item in result['items']:
        segment = item['suggested_segment']
        readiness = inspect_candidate(db, item['contact_id'])
        blockers = list(readiness['blockers'])
        next_step = GUIDANCE[segment]
        if segment == 'SUPPRESSED':
            next_step = 'RESPECT_OPT_OUT'
        elif 'NAME_MISSING' in blockers:
            next_step = 'REVIEW_CONTACT_NAME'
        elif 'INTEREST_EVIDENCE_MISSING' in blockers:
            next_step = 'REVIEW_INTEREST_EVIDENCE'
        elif readiness['latest_plan']:
            status = readiness['latest_plan']['status']
            next_step = 'OPERATOR_REVIEW_EXISTING_PLAN' if status in ('DRAFT', 'PENDING_APPROVAL') else 'REVIEW_EXISTING_PLAN_OUTCOME'
        elif segment in ('WARM_CANDIDATE','HOT_CANDIDATE'):
            next_step = 'OPERATOR_MAY_PREPARE_GROWTH_PLAN'
        item['guidance_v55'] = {
            'suggested_action': next_step,
            'segment_context': GUIDANCE[segment],
            'growth_readiness': readiness,
            'evidence': {
                'interest_evidence_count': item['interest_evidence_count'],
                'payment_record_count': item['verified_payment_count'],
                'recommendation_count': item['recommendation_count'],
                'latest_plan': item['latest_plan'],
            },
            'operator_review_required': True,
            'marketing_consent_verified': False,
            'customer_send_allowed': False,
            'auto_prepare': False,
        }
    result['guidance_version'] = 'v55'
    result['notes'].append('Guidance is advisory; growth preparation requires a separate operator-confirmed API request.')
    return result

def make_router(admin_auth, db_connect):
    router = APIRouter()
    @router.get('/unified/guidance', dependencies=[Depends(admin_auth)])
    def guidance(limit:int=100, lifecycle:str|None=None):
        db = db_connect()
        try:
            try:
                return build_guidance(db, limit=limit, lifecycle=lifecycle)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        finally:
            db.close()
    return router
