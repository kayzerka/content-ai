"""Read-only bounded archive replay with a failing mock provider, no paid calls."""
import json, sqlite3, tempfile
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
from services.horary.models import ChartCalculationRequest, CompletedAnalysis
from services.horary.calculation import calculate
from services.horary.chart_explanation import parameter_only_payload
from services.horary.modern_expert_prose import interpret
from services.horary.modern_client_narrative import _server_narrative
from services.horary.expert_prose_v24 import interpret as previous_interpret
from services.horary.repository import HoraryRepository
from services.horary.serialization import analysis_sha256
from routes.horary_api import router

class OfflineProvider:
    def __init__(self): self.calls=0
    def generate(self, **kw):
        self.calls+=1
        assert kw['payload'].fact_ids
        raise RuntimeError('MOCK_PROVIDER_OFFLINE')

def check(req, result):
    assert isinstance(result,CompletedAnalysis)
    assert analysis_sha256(result.analysis)==result.analysis_sha256
    a=result.analysis.model_dump(mode='json')
    modern=a['doctrine_comparison']['contextual_judgment_v78']['modern_primary']
    assert modern['status']!='CALCULATION_ERROR',modern.get('reason')
    dynamic=modern.get('modern_dynamic_evidence_v1',{})
    assert dynamic.get('status')!='DYNAMIC_UNAVAILABLE',dynamic.get('reason')
    assert set(modern['systems'])=={'REGIOMONTANUS','PLACIDUS','WHOLE_SIGN'}
    for branches in modern['systems'].values():
        for branch in branches.values(): assert len(branch['conditions'])==10
    provider=OfflineProvider()
    output=interpret(result,parameter_only_payload(result),provider,previous_interpret,fallback=_server_narrative)
    assert output.get('client_answer')
    assert output.get('mode')!='AI_VALIDATED_PROSE'
    if provider.calls: assert output.get('diagnostic')
    with tempfile.TemporaryDirectory() as tmp:
        repo=HoraryRepository(Path(tmp)/'test.sqlite3');repo.initialize();repo.save(req,result)
        app=FastAPI();app.include_router(router);app.state.horary_worker=object();app.state.horary_repository=repo
        with TestClient(app) as client:
            response=client.get('/api/horary/analyses/'+result.analysis_sha256)
            assert response.status_code==200,response.text
            assert response.json()['primary_result']==json.loads(result.model_dump_json())['primary_result']
    return {'status':modern['status'],'systems':list(modern['systems']), 'mode':output['mode'], 'mock_calls':provider.calls,'diagnostic':output.get('diagnostic'),'api_roundtrip':'PASS'}

if __name__=='__main__':
    db=Path(__file__).parents[2]/'data/horary_cases.sqlite3'
    with sqlite3.connect(f'file:{db}?mode=ro',uri=True) as conn:
        rows=conn.execute('select analysis_sha256,request_json from horary_analyses order by created_at desc limit 40').fetchall()
    # Explicit bounded archive cases: manual event, multi-role comparison,
    # ordinary career event. Do not select or rewrite the archive by outcome.
    import sys
    for prefix in (sys.argv[1:] or ('fdb30783f703','7a6a1dc4b830','afcfc6ad2674')):
        h,raw=next((h,r) for h,r in rows if h.startswith(prefix))
        req=ChartCalculationRequest.model_validate_json(raw)
        cache=Path('/tmp/horar-current-recalculated.json')
        print('START',prefix,flush=True)
        result=CompletedAnalysis.model_validate_json(cache.read_text()) if prefix=='fdb30783f703' and cache.exists() else calculate(req)
        Path('/tmp/horar-replay-'+prefix+'.json').write_text(result.model_dump_json())
        print('PASS',prefix,json.dumps(check(req,result),ensure_ascii=False),flush=True)
