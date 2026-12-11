"""Primary model propagation through actual SQLite and read-only API boundaries.

The archive-based cases use an exported local control chart; the new modern
rows are explicit transport fixtures, not a recalculation or doctrine proof.
"""
import hashlib,json,os
from pathlib import Path
from datetime import datetime,timedelta,timezone
import pytest
from horary_engine.case_database import CaseDatabase
from horary_engine.doctrine_profiles import project_primary_result
from horary_engine.event_identity import make_exact_aspect_event_reference
from services.horary.models import CompletedAnalysis,HoraryAnalysisPayloadV1,ChartCalculationRequest
from services.horary.serialization import analysis_sha256
from services.horary.repository import HoraryRepository
from services.horary.timing_evidence import build_timing_evidence


def modern_report(j=None,branch=None,status=None):
    row=dict(branch or {},judgment=j)
    return {'primary_model':'MODERN_10','status':status or ('MODERN_SOURCE_BOUNDED_JUDGMENT' if j is not None else 'MODERN_SOURCE_BOUNDED_EVIDENCE'),
            'judgment':j,'terminal_authority':False,'systems':{'REGIOMONTANUS':{'PRIMARY':row}}}


def wrapped(modern):
    return {'final_judgment':{'status':'YES'},'doctrine_comparison':{'contextual_judgment_v78':{'modern_primary':modern}}}


def test_projection_and_case_index_fail_closed():
    j={'status':'NO','symbolic_outcome':'OPPOSED','real_event_date':None}
    a=wrapped(modern_report(j));assert project_primary_result(a)['judgment']==j
    for bad in (None,[],{'primary_model':'TRADITIONAL_7'},modern_report(j,status='CALCULATION_ERROR'),
                {**modern_report(j),'systems':[]},{**modern_report(j),'terminal_authority':True},
                modern_report({**j,'real_event_date':'2027-01-01'}),modern_report({'status':[]})):
        q=project_primary_result(wrapped(bad));assert q['status']=='CALCULATION_ERROR' and q['judgment'] is None
    with CaseDatabase(':memory:') as db:
        cl=db.create_client('Synthetic','Test','DE')
        c=db.create_case(client_id=cl.id,original_question_text='test',question_understood_at='2026-01-01T00:00:00+00:00',chart_location='Test',chart_timezone='UTC',chart_latitude=0,chart_longitude=0,chart_datetime='2026-01-01T00:00:00+00:00')
        for modern,expected in [(modern_report(j),'NO'),(modern_report(),'MODERN_SOURCE_BOUNDED_EVIDENCE'),(modern_report(j,status='CALCULATION_ERROR'),'CALCULATION_ERROR')]:
            envelope={'analysis':wrapped(modern),'status':'COMPLETED_ANALYSIS'}
            pred=db.save_calculation(c.id,envelope)
            assert pred.judgment_status=='MODERN_10_SYMBOLIC_'+expected
            assert pred.predicted_datetime is None and pred.perfection_mechanism is None
            assert json.loads(pred.snapshot_json)==envelope
        rows=db.get_case_detail(c.id)['predictions']
        assert len(rows)==3 and {r['judgment_status'] for r in rows}=={'MODERN_10_SYMBOLIC_NO','MODERN_10_SYMBOLIC_MODERN_SOURCE_BOUNDED_EVIDENCE','MODERN_10_SYMBOLIC_CALCULATION_ERROR'}


@pytest.fixture
def original():
    root=os.environ.get('HORAR_V74_AUDIT_DIR','/tmp/horar_v74_audit')
    path=Path(root)/'CAREER.result.archive.json';rp=Path(root)/'CAREER.request.json'
    if not (path.is_file() and rp.is_file()):pytest.skip('Saved CAREER control archive unavailable')
    raw=path.read_bytes();c=CompletedAnalysis.model_validate_json(raw)
    req=ChartCalculationRequest.model_validate_json(rp.read_bytes())
    yield c,req
    assert path.read_bytes()==raw
    assert analysis_sha256(c.analysis)==c.analysis_sha256


def repackage(original,modern):
    payload=original.analysis.model_dump(mode='json')
    payload['doctrine_comparison']={**(payload.get('doctrine_comparison') or {}),'contextual_judgment_v78':{'modern_primary':modern}}
    analysis=HoraryAnalysisPayloadV1.model_validate_json(json.dumps(payload,ensure_ascii=False))
    return CompletedAnalysis(analysis=analysis,analysis_sha256=analysis_sha256(analysis))


def test_archive_envelope_repository_and_api_projection(original,tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routes.horary_api import router
    c,req=original
    assert c.primary_result is None and 'primary_result' not in c.model_dump(mode='json')
    epoch=c.analysis.chart['jd_ut'];jd=epoch+1
    dt=datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(days=jd-2440587.5)
    event=make_exact_aspect_event_reference('Mars','Pluto','TRINE',dt).to_dict();eid=event['event_id']
    j={'status':'NO','symbolic_outcome':'OPPOSED','real_event_date':None}
    b={'direct':[{'event':event,'jd_ut':jd}], 'contact_timing':{'contacts':[{'kind':'DIRECT','contact_ids':[eid],'completion_jd':jd,'days_from_chart':1.,'status':'SUPPORT'}]}}
    m=repackage(c,modern_report(j,b))
    assert m.primary_result['judgment']==j and m.analysis_sha256!=c.analysis_sha256
    roundtrip=CompletedAnalysis.model_validate_json(m.model_dump_json())
    assert roundtrip.primary_result==m.primary_result
    forged=m.model_dump(mode='json');forged['primary_result']['judgment']['status']='YES'
    with pytest.raises(ValueError):CompletedAnalysis.model_validate_json(json.dumps(forged))
    repo=HoraryRepository(tmp_path/'horary.sqlite');repo.initialize();repo.save(req,c);repo.save(req,m)
    assert repo.get(c.analysis_sha256).primary_result is None
    assert repo.get(m.analysis_sha256).primary_result==m.primary_result
    app=FastAPI();app.include_router(router);app.state.horary_worker=object();app.state.horary_repository=repo
    with TestClient(app) as client:
        response=client.get('/api/horary/analyses/'+m.analysis_sha256)
        assert response.status_code==200,response.text
        assert response.json()['primary_result']['judgment']==j
        evidence=client.get('/api/horary/analyses/'+m.analysis_sha256+'/timing-evidence')
        assert evidence.status_code==200,evidence.text
        v=evidence.json();assert v['provenance']['model']=='MODERN_10' and v['provenance']['real_event_date'] is None
        assert v['final_judgment_status']=='NO' and len(v['routes'])==1
        assert v['routes'][0]['evidence_ids']==[eid] and v['routes'][0]['astronomical_time_from_chart_days']==1.
        original_result=client.get('/api/horary/analyses/'+c.analysis_sha256)
        assert original_result.status_code==200 and original_result.json().get('primary_result') is None
    assert analysis_sha256(m.analysis)==m.analysis_sha256


def test_modern_timing_rejects_bad_contact_identity_and_legacy_fallback(original):
    c,_=original
    r=repackage(c,modern_report({'status':'YES'},status='CALCULATION_ERROR'))
    t=build_timing_evidence(r);assert not t.routes and t.final_judgment_status is None
    assert 'MODERN_PRIMARY_CALCULATION_ERROR' in t.unresolved_evidence
    jd=c.analysis.chart['jd_ut']+1
    m=repackage(c,modern_report(branch={'contact_timing':{'contacts':[{'kind':'DIRECT','contact_ids':['invented'],'completion_jd':jd,'days_from_chart':1.,'status':'SUPPORT'}]}}))
    with pytest.raises(ValueError):build_timing_evidence(m)


def test_point_and_symbolic_context_does_not_become_moving_body_route(original):
    c,_=original
    point={'status':'BOUNDED_FIXED_POINT_CHRONOLOGY','fixed_hits':[{'point_contact_id':'CP1-fixture','point':'ASC'}]}
    profile={'status':'CONTEXTUAL_SCALE_ONLY','real_event_date':None}
    m=repackage(c,modern_report(branch={'point_context':point,'timing_profile':profile}))
    t=build_timing_evidence(m)
    assert not t.routes and not t.evidence_ids
    assert t.provenance['chart_relative_context']['PRIMARY']['point_context']==point
    assert t.provenance['chart_relative_context']['PRIMARY']['timing_profile']==profile
    assert t.provenance['real_event_date'] is None
