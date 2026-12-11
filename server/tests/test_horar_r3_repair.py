"""Regression against the installed R3 source and archived synthetic BENEFIT.
No network calls, no ephemeris fallback, no client archive mutation.
"""
import json, os
from pathlib import Path
import pytest
from services.horary.complex_synthesis_v78 import aggregate_event,canonical_contacts,timing
from services.horary.comparison_context_v71 import (
    catalogue,complex_grounding,_complex_clauses,V78_FACT_ID,server_required_sections,
)
from services.horary.expert_prose_v24 import interpret
from services.horary.models import CompletedAnalysis
from services.horary.chart_explanation import parameter_only_payload,chart_citation_tokens
from services.horary.serialization import analysis_sha256
from horary_engine.contextual_judgment_v78 import reduce_routes
from horary_engine.interference_ownership import exact_event_reference
from types import SimpleNamespace


def route(ids,qualifier='NONE'):
    return {'status':'ADMITTED_HISTORICAL_ROUTE','contact_ids':ids,'qualifier':qualifier}


def test_native_preserves_overlap_alternatives():
    a=reduce_routes([route(['a','x']),route(['b','x']),route(['x','a'])],'GENERIC_OCCURRENCE')
    assert len(a['admitted_routes'])==2
    assert a['status']=='DETERMINATE'
    r=reduce_routes([route(['a']),route(['a'],'DELAY')],'GENERIC_OCCURRENCE')
    assert r['status']=='CONDITIONAL' and r['admitted_routes'][0]['alternative_qualifiers']==['DELAY','NONE']


def branch(i,t,contact=None,state='SUPPORT'):
    x={'SUPPORT':('DETERMINATE','PERFECTION_SUPPORTED','CANONICAL_MATRIX_ROUTE_AGREEMENT'),
       'BLOCK':('DETERMINATE','VERIFIED_ROUTES_BLOCKED','CANONICAL_MATRIX_CLOSED_ROUTE_AGREEMENT'),
       'UNRESOLVED':('IMPLEMENTATION_LIMIT',None,'NO_ADMISSIBLE_CURRENT_BRANCH')}[state]
    return {'id':i,'model':dict(status=x[0],symbolic_outcome=x[1],reason=x[2],pair=['Sun','Venus'] if i=='a' else ['Mars','Jupiter'],route_ids=[i]),
        'contacts':[{'contact_ids':[contact or i],'completion_jd':t}] if state=='SUPPORT' else []}


def test_independent_alternative_survives_collision():
    a,b=branch('a',101),branch('b',102,'a')
    assert aggregate_event([a,b],'ALL',[],100)['status']=='UNRESOLVED_TESTIMONY'
    b['contacts'].append({'contact_ids':['b'],'completion_jd':103})
    r=aggregate_event([a,b],'ALL',[],100)
    assert r['status']=='SUPPORTING_TESTIMONY' and r['route_assignment']['count']==1
    assert r['event_prediction_certified'] is False


def test_sequence_alternative_order_conflict():
    a,b=branch('a',101),branch('b',102)
    a['contacts'].append({'contact_ids':['c'],'completion_jd':103})
    r=aggregate_event([a,b],'SEQUENCE',['a','b'],100)
    assert r['status']=='UNRESOLVED_TESTIMONY' and r['route_assignment']['orders']==['ORDERED','REVERSED']


def test_any_not_double_counting():
    assert aggregate_event([branch('a',101),branch('b',102,'a')],'ANY',[],100)['status']=='SUPPORTING_TESTIMONY'


@pytest.mark.parametrize('t,u,state1,state2,expected',[(101,102,'SUPPORT','SUPPORT','DEPENDENCY_ORDER_COMPATIBLE_TESTIMONY'),(103,102,'SUPPORT','SUPPORT','DEPENDENCY_ORDER_CONTRADICTORY_TESTIMONY'),(101,101,'SUPPORT','SUPPORT','DEPENDENCY_UNRESOLVED'),(101,102,'BLOCK','SUPPORT','ANTECEDENT_BLOCKING_TESTIMONY'),(101,102,'SUPPORT','BLOCK','CONSEQUENT_BLOCKING_TESTIMONY'),(101,102,'UNRESOLVED','SUPPORT','DEPENDENCY_UNRESOLVED')])
def test_dependency_does_not_infer_causation(t,u,state1,state2,expected):
    r=aggregate_event([branch('a',t,state=state1),branch('b',u,state=state2)],'DEPENDENCY',['a','b'],100)
    assert r['dependency']['status']==expected and r['dependency']['causal_direction_certified'] is False
    assert r['event_prediction_certified'] is False and r['symbolic_outcome'] is None


EPOCH=2461381.5

def collection():
    c={'route_id':'r','status':'COLLECTION_VERIFIED','querent_planet':'Sun','quesited_planet':'Venus','collector':'Saturn',
       'gate_provenance':{'querent_aspect':'TRINE','quesited_aspect':'SEXTILE',
       'querent_exactness':{'jd_ut':EPOCH+1,'time_from_chart_days':1.,'aspect':'TRINE'},
       'quesited_exactness':{'jd_ut':EPOCH+2,'time_from_chart_days':2.,'aspect':'SEXTILE'}}}
    for k in ('collection_verified','dynamic_contacts_verified','motion_gate_passed','refranation_clear','reception_gate_passed','strength_gate_passed'):c[k]=True
    return {'querent_planet':'Sun','quesited_planet':'Venus','perfection_of_matter':{'certified_route_ids':['r'],'collections':[{'route_id':'r','status':'CERTIFIED','mechanism_type':'COLLECTION','required_event_ids':[]}]},'collections':[c]}


def test_collection_uses_actual_native_event_identity():
    r=canonical_contacts(collection(),EPOCH)[0]
    refs=[exact_event_reference(SimpleNamespace(planet_a=p,planet_b='Saturn',aspect_name=a,jd_ut=EPOCH+t)).event_id for p,a,t in [('Sun','TRINE',1),('Venus','SEXTILE',2)]]
    assert r['contact_ids']==refs and r['completion_jd']==EPOCH+2
    assert timing([r],EPOCH)['real_event_date'] is None


@pytest.mark.parametrize('defect',['unverified','missing_contact','wrong_pair','wrong_epoch','wrong_aspect','tie','duplicate','uncertified'])
def test_collection_rejects_bad_evidence(defect):
    p=collection();c=p['collections'][0];g=c['gate_provenance']
    if defect=='unverified':c['reception_gate_passed']=False
    if defect=='missing_contact':del g['quesited_exactness']
    if defect=='wrong_pair':c['querent_planet']='Mars'
    if defect=='wrong_epoch':g['quesited_exactness']['time_from_chart_days']=5
    if defect=='wrong_aspect':g['quesited_aspect']='SQUARE'
    if defect=='tie':g['quesited_exactness'].update(jd_ut=EPOCH+1,time_from_chart_days=1.)
    if defect=='duplicate':p['collections'].append(c.copy())
    if defect=='uncertified':p['perfection_of_matter']['certified_route_ids']=[]
    rows=canonical_contacts(p,EPOCH)
    assert not rows or rows[0]['completion_jd'] is None and not rows[0]['contact_ids']


@pytest.fixture(scope='module')
def benefit():
    path=os.environ.get('HORAR_R3_BENEFIT_ARCHIVE')
    if not path:pytest.skip('Set HORAR_R3_BENEFIT_ARCHIVE to saved BENEFIT_case.json')
    raw=Path(path).read_bytes();archive=CompletedAnalysis.model_validate_json(json.dumps(json.loads(raw)['analysis']))
    assert analysis_sha256(archive.analysis)==archive.analysis_sha256
    p=parameter_only_payload(archive);value=complex_grounding(p)
    assert value is not None
    yield p,value
    assert Path(path).read_bytes()==raw
    assert analysis_sha256(archive.analysis)==archive.analysis_sha256


class Provider:
    def __init__(self,result):self.result=result;self.calls=0
    def generate(self,**kwargs):
        self.calls+=1
        assert 'HORAR V78 COMPLEX PROSE CONTRACT' in kwargs['system_prompt']
        assert 'R3 complex canonical prose scope' not in kwargs['system_prompt']
        if isinstance(self.result,Exception):raise self.result
        return self.result


@pytest.mark.parametrize('citation',['full','token'])
def test_actual_benefit_archive_selection_cited(benefit,citation):
    p,value=benefit
    token=next(k for k,v in chart_citation_tokens(p).items() if v==V78_FACT_ID)
    text=next(iter(_complex_clauses(value).values()))
    provider=Provider({'text':text,'cited_fact_ids':[token if citation=='token' else V78_FACT_ID],'comparison_ids':[]})
    r=interpret(p,provider)
    assert provider.calls==1 and r['mode']=='AI_VALIDATED_SELECTION'
    assert r['cited_fact_ids']==[V78_FACT_ID]
    required,refs=server_required_sections(p)
    assert r['sections'][1:]==required and r['server_cited_fact_ids']==refs
    assert r['sections'][0]['paragraphs'][0]['text']==text
    assert r['sections'][0]['authority']=='AI_VALIDATED_ARCHIVE_CLAUSE_SELECTION'


@pytest.mark.parametrize('kind',['provider_error','invented','unknown_citation','unknown_selection','no_provider','legacy_sentence'])
def test_actual_benefit_archive_failure_preserves_sections(benefit,kind):
    p,value=benefit;text=next(iter(_complex_clauses(value).values()))
    raw={'text':text,'cited_fact_ids':[V78_FACT_ID],'comparison_ids':[]}
    if kind=='invented':raw['text']+=' Реальна подія гарантована.'
    if kind=='unknown_citation':raw['cited_fact_ids']=['INVENTED']
    if kind=='unknown_selection':raw['comparison_ids']=['INVENTED']
    if kind=='legacy_sentence':raw['text']='Окремі ролі карти оцінено у структурованих розділах. Реальна подія та практичний вибір не визначені цим розрахунком.'
    provider=None if kind=='no_provider' else Provider(RuntimeError('provider unavailable') if kind=='provider_error' else raw)
    r=interpret(p,provider);required,refs=server_required_sections(p)
    assert r['mode']==('UNAVAILABLE' if provider is None else 'REJECTED')
    assert r['sections']==required and r['server_cited_fact_ids']==refs
    assert not r['cited_fact_ids'] and r['section_authority']=='ARCHIVE_GROUNDED_SERVER'
