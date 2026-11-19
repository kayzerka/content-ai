"""Replay the six C42.11 rejected provider responses through the real explanation API route."""
from __future__ import annotations
import json, re, sys
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / 'server'
sys.path.insert(0, str(SERVER))
from services.horary.config import HorarySettings
from routes.horary_api import router, start_horary, stop_horary

IDS = ['002','004','006','010','012','019']
RAW_DIR = ROOT / 'docs' / 'audit' / 'c42_11'
AUDIT_RECORDS = {r['case_id']: r for r in json.loads((ROOT / 'docs' / 'C42.9_FULL_HORARY_AUDIT.json').read_text())['records']}
OUT = ROOT / 'docs' / 'C42.13_SIX_REJECTED_REPLAY.json'

class PreservedProvider:
    model = 'deepseek-chat-replay'
    def __init__(self, raw): self.raw = raw; self.calls = 0
    def generate(self, *, system_prompt, payload):
        self.calls += 1
        return self.raw

def calc_payload(question):
    return {
      'question': question,
      'event': {'datetime':'2026-09-26T12:00:00+02:00','timezone':'Europe/Berlin','latitude':51.65769,'longitude':6.61709,'location_name':'Wesel'},
      'house': {'mode':'RADICAL','radical_house':2},
      'proposition_type':'PROFIT_OR_GAIN'
    }

def main():
    @asynccontextmanager
    async def lifespan(app):
        await start_horary(app, HorarySettings(Path('/tmp/c4213-horary.sqlite')))
        try: yield
        finally: await stop_horary(app)
    app = FastAPI(lifespan=lifespan); app.include_router(router)
    rows=[]
    with TestClient(app, base_url='http://localhost', headers={'Authorization':'Basic b3BlcmF0b3I6Y29ycmVjdCBob3JzZSBiYXR0ZXJ5IHN0YXBsZQ==','X-Horary-Request':'1','Origin':'http://localhost'}) as client:
      for cid in IDS:
        raw = json.loads((RAW_DIR/f'AI_RAW_OUTPUT_C42.9-{cid}.json').read_text())
        validation = json.loads((RAW_DIR/f'AI_VALIDATION_C42.9-{cid}.json').read_text())
        provider = PreservedProvider(raw); app.state.horary_explanation_provider = provider
        created = client.post('/api/horary/analyze', json=calc_payload(f'Replay C42.11 rejected case {cid}'))
        assert created.status_code == 200, created.text
        sha = created.json()['analysis_sha256']
        response = client.post(f'/api/horary/analyses/{sha}/explanation')
        body = response.json()
        reload_response = client.get(f'/api/horary/analyses/{sha}')
        listed_response = client.get(f'/api/horary/analyses/{sha}/explanations')
        rows.append({
          'case_id': f'C42.9-{cid}', 'question': AUDIT_RECORDS.get(f'C42.9-{cid}', {}).get('question'), 'source_analysis_hash': AUDIT_RECORDS.get(f'C42.9-{cid}', {}).get('analysis_sha256'),
          'replay_analysis_hash': sha, 'analysis_payload': created.json(), 'raw_provider_response': raw,
          'original_validator_code': validation.get('code'),
          'original_validator_message': validation.get('message'),
          'provider_calls_in_route': provider.calls,
          'api_status': response.status_code, 'api_body': body,
          'final_explanation_status': body.get('validation_status'),
          'fallback': body.get('validation_status') == 'SAFE_FALLBACK',
          'renderable_contract': response.status_code == 200 and isinstance(body.get('explanation'), dict),
          'reload_status': reload_response.status_code,
          'reload_hash_matches': reload_response.status_code == 200 and reload_response.json().get('analysis_sha256') == sha,
          'explanations_reload_status': listed_response.status_code, 'persisted_explanation_count': len(listed_response.json().get('explanations', [])) if listed_response.status_code == 200 else None,
          'final_user_visible_text': ' '.join(str((body.get('explanation') or {}).get(k, '')) for k in ('summary','judgment_explanation','timing_explanation','practical_interpretation')),
          'unsupported_claims': (body.get('explanation') or {}).get('unsupported_claims', []),
        })
    OUT.write_text(json.dumps({'cases':rows,'count':len(rows),'api_path':'POST /api/horary/analyses/{analysis_sha256}/explanation','replay_mode':'preserved raw provider response through real FastAPI route'},ensure_ascii=False,indent=2))
    print(json.dumps({'count':len(rows),'statuses':{s:sum(r['final_explanation_status']==s for r in rows) for s in sorted({r['final_explanation_status'] for r in rows})},'http':{str(s):sum(r['api_status']==s for r in rows) for s in sorted({r['api_status'] for r in rows})}},ensure_ascii=False))
if __name__=='__main__': main()
