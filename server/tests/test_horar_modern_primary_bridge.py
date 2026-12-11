from dataclasses import asdict
import pytest
from horary_engine.chart import Chart,PlanetPosition
from horary_engine.doctrine_profiles import MODERN_10,TRADITIONAL_7,get_doctrine_profile
from services.horary import modern_primary_bridge as bridge


def sample():
    p={n:PlanetPosition(n,10.,0.,1.,1.) for n in get_doctrine_profile(TRADITIONAL_7).planets}
    c=Chart(2461381.5,p,tuple(float(i*30) for i in range(12)),0.,270.)
    facts={n:{'planet':n,'doctrine_id':MODERN_10,'jd_ut':c.jd_ut,'longitude':10.,'latitude':0.,'distance':1.,'speed_longitude':1.}
           for n in get_doctrine_profile(MODERN_10).planets}
    s={'planet_facts':facts,'cusps':list(c.cusps),'asc':c.asc,'mc':c.mc}
    a={'chart':asdict(c),'doctrine_comparison':{'profile_evidence_v31':{'systems':{'REGIOMONTANUS':s,'WHOLE_SIGN':s.copy()}}}}
    r={'status':'EVALUATED_WITH_EXPLICIT_SCOPE','owner':11,'target':12,'intent':'STATE','binding':'VERIFIED','systems':{'REGIOMONTANUS':{},'WHOLE_SIGN':{}}}
    return a,r


def test_state_uses_ten_planets_and_is_not_legacy():
    a,r=sample();result=bridge.build(a,r)
    assert result['primary_model']==MODERN_10 and result['legacy_model']=='TRADITIONAL_7_LEGACY_ENGINE'
    assert result['systems']['REGIOMONTANUS']['PRIMARY']['binding']['pair']==['Uranus','Neptune']
    assert len(result['systems']['WHOLE_SIGN']['PRIMARY']['conditions'])==10
    assert result['judgment'] is None
    assert 'modern_primary' not in a['doctrine_comparison']


def test_shared_inventory_across_branches_and_houses(monkeypatch):
    a,r=sample();calls=[];sentinel={}
    monkeypatch.setattr(bridge,'doctrine_contact_inventory',lambda *args:(calls.append('inventory') or sentinel))
    def evaluate(ch,*args,**kw):
        assert kw['shared_inventory'] is sentinel and len(ch.planets)==10
        calls.append(args);return {'judgment':None}
    monkeypatch.setattr(bridge,'evaluate_modern_primary',evaluate)
    r.update(complex=True,status='COMPLEX_SYMBOLIC_ASSESSED',plan={'branches':[
        {'id':'a','subject_house':1,'matter_house':8,'intent':'EVENT'},
        {'id':'b','subject_house':1,'matter_house':11,'intent':'EVENT'}]})
    result=bridge.build(a,r)
    assert calls.count('inventory')==1 and len(calls)==5
    assert set(result['systems']['WHOLE_SIGN'])=={'a','b'}


def test_bad_profile_is_not_silently_traditional():
    a,r=sample();del a['doctrine_comparison']['profile_evidence_v31']['systems']['REGIOMONTANUS']['planet_facts']['Pluto']
    assert bridge.safe_build(a,r)['status']=='CALCULATION_ERROR'
    assert bridge.safe_build(a,r)['judgment'] is None


def test_server_rows_do_not_relabel_legacy_or_old_archives():
    a,r=sample()
    assert bridge.summary_rows(r)==[]
    r['modern_primary']=bridge.build(a,r)
    rows=bridge.summary_rows(r)
    assert rows[0]['id']=='MODERN_PRIMARY_SCOPE' and 'не модерновим' in rows[0]['text']
    assert len(rows)==3 and all(x['authority']=='SOURCE_BOUNDED_MODERN_TESTIMONY' for x in rows)
    assert 'MODERN_10' in rows[1]['title']


def test_modern_sequence_and_shared_contact_are_not_terminal():
    from services.horary.modern_primary_bridge import synthesize
    from horary_engine.dual_aspect_evidence import evaluate_modern_primary
    a,_=sample();ch=bridge.chart_views(a)['REGIOMONTANUS']
    def row(h,jd,identity):
        r=evaluate_modern_primary(ch,1,h,bound=True,intent='STATE')
        r.update(intent='EVENT',symbolic_testimony='SUPPORTING',direct=[dict(event=dict(event_id=identity),jd_ut=jd,testimony='SUPPORT',intervening_context=[])])
        return r
    p=dict(branches=[dict(id='a'),dict(id='b')],logic='SEQUENCE',order=['a','b'],intent='EVENT')
    rows={'a':row(8,ch.jd_ut+1,'first'),'b':row(11,ch.jd_ut+2,'second')}
    r=synthesize(rows,p,ch.jd_ut)
    assert r['event']['timing']['status']=='CONTACT_ORDER_CONSISTENT'
    assert r['event']['authority']=='CONTACT_TESTIMONY_ONLY_NOT_TERMINAL' and r['judgment'] is None
    rows['b']['direct'][0]['event']['event_id']='first'
    assert synthesize(rows,p,ch.jd_ut)['event']['status']=='UNRESOLVED_TESTIMONY'
    rows['b']['direct'][0]['event']['event_id']='second'
    rows['b']['direct'][0]['jd_ut']=ch.jd_ut+.5
    assert synthesize(rows,p,ch.jd_ut)['event']['status']=='ORDER_CONTRADICTORY_TESTIMONY'
    rows['a']['symbolic_testimony']='OBSTRUCTIVE'
    r=synthesize(rows,p,ch.jd_ut)
    assert r['event']['branches'][0]['state']=='UNRESOLVED' and r['judgment'] is None


def test_modern_non_event_axes_and_direction_do_not_infer_world_effects():
    a,r=sample();r.update(complex=True,status='COMPLEX_SYMBOLIC_ASSESSED',plan={
        'branches':[{'id':'a','label':'A','owner_id':'ROOT','subject_house':1,'matter_house':11,'intent':'QUALITY'},
                    {'id':'b','label':'B','owner_id':'ROOT','subject_house':1,'matter_house':12,'intent':'QUALITY'}],
        'root_id':'ROOT','root_house':1,'logic':'INDEPENDENT','order':[],'intent':'COMPARISON','axis':'GEOMETRIC_POSITION'})
    r['modern_primary']=bridge.build(a,r)
    result=r['modern_primary']['synthesis']['REGIOMONTANUS']
    assert result['comparison']['status']=='DESCRIPTIVE_AXIS_ONLY'
    assert result['comparison']['real_world_winner'] is None
    assert len(bridge.summary_rows(r))==7
    r['plan']['axis']='ESSENTIAL_CONDITION'
    assert bridge.build(a,r)['synthesis']['REGIOMONTANUS']['comparison']['selected'] is None
    r['plan'].update(intent='BENEFIT_HARM',direction={'source_id':'a','affected_id':'b'})
    result=bridge.build(a,r)['synthesis']['REGIOMONTANUS']['influence']
    assert (result['source_planet'],result['affected_planet'])==('Uranus','Neptune')
    assert result['status']=='DOMICILE_RELATION_ONLY' and result['real_world_effect'] is None


def test_modern_input_does_not_depend_on_legacy_result():
    from types import SimpleNamespace
    a,_=sample();s=a['doctrine_comparison']['profile_evidence_v31']['systems'];s.pop('WHOLE_SIGN')
    a['house_resolution']={'radical_house':12}
    a['semantic_metadata']={'semantic_contract_v75':{'status':'NON_EVENT_SYMBOLIC_ONLY','source':'INTEGRITY_CHECKED_HOUSE_HYPOTHESIS',
        'intent':'STATE','subject_house':11,'matter_house':12,'matter_code':'CAREER'},
        'semantic_graph_v3':{'schema_version':'HORAR_SEMANTIC_QUESTION_GRAPH_V3','question_intent':'STATE','matter_code':'CAREER'}}
    request=SimpleNamespace(include_house_system_comparison=False,semantic_metadata={},house_selection_source="AI_RECOMMENDED")
    a['final_judgment']={'status':'CALCULATION_ERROR','pair':['Saturn','Jupiter']}
    r=bridge.build_from_analysis(a,request)
    assert r['systems']['REGIOMONTANUS']['PRIMARY']['binding']['pair']==['Uranus','Neptune']
    assert not r['systems']['REGIOMONTANUS']['PRIMARY']['bound']
    a['final_judgment']={'status':'YES','pair':['Saturn','Jupiter']}
    assert bridge.build_from_analysis(a,request)==r
    a['semantic_metadata']['semantic_contract_v75']['intent']='EVENT'
    assert bridge.build_from_analysis(a,request)['status']=='DOCTRINE_UNRESOLVED'


def test_sensitive_typed_event_remains_descriptive():
    from types import SimpleNamespace
    a,_=sample();a['doctrine_comparison']['profile_evidence_v31']['systems'].pop('WHOLE_SIGN')
    a['house_resolution']={'radical_house':8}
    a['semantic_metadata']={'semantic_contract_v75':{'status':'MEDICAL_SYMBOLIC_ONLY','source':'RECOMPUTED_TYPED_GRAPH',
        'intent':'EVENT','subject_house':1,'matter_house':8,'matter_code':'DEATH','proposition':'EVENT_OCCURRENCE'},
        'semantic_graph_v3':{'schema_version':'HORAR_SEMANTIC_QUESTION_GRAPH_V3','question_intent':'EVENT','matter_code':'DEATH'}}
    r=bridge.build_from_analysis(a,SimpleNamespace(include_house_system_comparison=False,semantic_metadata={},house_selection_source="AI_RECOMMENDED"))
    assert r['systems']['REGIOMONTANUS']['PRIMARY']['intent']=='STATE'
    assert not r['systems']['REGIOMONTANUS']['PRIMARY']['direct']


def test_recovery_judgment_survives_server_projection(monkeypatch):
    from horary_engine import modern_recovery_judgment as recovery
    from horary_engine.aspects import MAJOR_ASPECTS
    monkeypatch.setattr(recovery,'chart_sect',lambda c:'DAY')
    a,r=sample();jd=a['chart']['jd_ut']
    positions={'Mars':(10.,1.),'Venus':(135.,0.),'Moon':(31.,13.),'Jupiter':(164.,0.),'Sun':(200.,0.)}
    for p,(lon,speed) in positions.items():
        a['chart']['planets'][p].update(longitude=lon,speed_longitude=speed)
        for row in a['doctrine_comparison']['profile_evidence_v31']['systems'].values():
            row['planet_facts'][p].update(longitude=lon,speed_longitude=speed)
    def root(x,y,days,lx,ly,sx,sy):
        return dict(kind='ASPECT',planet_a=x,planet_b=y,aspect_name='TRINE',aspect_angle_deg=120.,
                    jd_ut=jd+days,longitude_a=lx,longitude_b=ly,speed_a=sx,speed_b=sy,dynamically_verified=True)
    events=[root('Mars','Venus',5,15.,135.,1.,0.),root('Moon','Jupiter',1,44.,164.,13.,0.),
            dict(kind='INGRESS',planet='Moon',jd_ut=jd+2.25,dynamically_verified=True,from_sign='Taurus',to_sign='Gemini')]
    inventory=dict(contract='BOUNDED_CHRONOLOGY_V45',authority='ASTRONOMICAL_ONLY',doctrine_id=MODERN_10,
        epoch_jd=jd,planet_scope=list(get_doctrine_profile(MODERN_10).planets),aspect_scope=MAJOR_ASPECTS,
        past_days=2.,future_days=35.,events=events,truncated_routes=[],completeness='BOUNDED_NUMERICAL_SEARCH_NOT_EXHAUSTIVE')
    monkeypatch.setattr(bridge,'doctrine_contact_inventory',lambda *args:inventory)
    r.update(owner=1,target=2,intent='EVENT',matter='OWNED_MOVABLE',proposition='RECOVERY')
    a['final_judgment']={'status':'NO'}
    result=bridge.build(a,r)
    assert result['status']=='MODERN_SOURCE_BOUNDED_JUDGMENT'
    assert result['judgment']==result['systems']['REGIOMONTANUS']['PRIMARY']['judgment']
    assert result['judgment']['status']=='YES' and result['terminal_authority'] is False
    assert a['final_judgment']=={'status':'NO'}
    r['modern_primary']=result
    assert 'повернення речі: підтримано' in bridge.summary_rows(r)[1]['text']
    assert 'не сертифікована' in bridge.summary_rows(r)[0]['text']
    r.update(proposition='EVENT_OCCURRENCE')
    generic=bridge.build(a,r)
    assert generic['judgment']['status']=='CONDITIONAL'
    assert generic['judgment']['source']=='MODERN_CONSULTATION_V5'
    assert generic['judgment']['real_event_date'] is None
    r['modern_primary']=generic
    assert 'Є сприятливі свідчення' in bridge.summary_rows(r)[1]['text']
    a['doctrine_comparison']['contextual_judgment_v78']=r
    assert bridge.primary_projection(a)['judgment']==generic['judgment']


def test_primary_projection_never_falls_back_to_legacy():
    a,r=sample();a['final_judgment']={'status':'YES'}
    original=bridge.primary_projection(a)
    assert original['historical'] and original['judgment']['status']=='YES'
    r['modern_primary']=bridge.build(a,r)
    a['doctrine_comparison']['contextual_judgment_v78']=r
    new=bridge.primary_projection(a)
    assert new['model']=='MODERN_10' and new['judgment'] is None and not new['historical']
    r['modern_primary']={'primary_model':'MODERN_10','status':'CALCULATION_ERROR','judgment':None}
    assert bridge.primary_projection(a)['judgment'] is None
    r['modern_primary']['judgment']={'status':'NO'}
    assert bridge.primary_projection(a)['judgment'] is None
    j={'status':'NO','real_event_date':None}
    r['modern_primary']={'primary_model':'MODERN_10','status':'MODERN_SOURCE_BOUNDED_JUDGMENT',
        'terminal_authority':False,'judgment':j,'systems':{'REGIOMONTANUS':{'PRIMARY':{'judgment':j}}}}
    assert bridge.primary_projection(a)['judgment']['status']=='NO'
    assert a['final_judgment']['status']=='YES'


def test_modern_narration_cannot_choose_legacy_clause():
    from services.horary.comparison_context_v71 import _complex_clauses,complex_grounding,V78_FACT_ID,validate_complex_prose
    from services.horary.explanation import GroundedFact
    from types import SimpleNamespace
    rows=[{'id':'MODERN_PRIMARY_SCOPE','title':'MODERN_10','authority':'SOURCE_BOUNDED_MODERN_TESTIMONY','text':'Модернове судження не визначено.'},
          {'id':'REGIOMONTANUS_ENGINE','title':'Legacy','text':'Традиційне судження підтримано.'},
          {'id':'REGIOMONTANUS_MODERN_PRIMARY_0','title':'MODERN_10','authority':'SOURCE_BOUNDED_MODERN_TESTIMONY','text':'Сигніфікатори Уран та Нептун.'}]
    value={'primary_model':'MODERN_10','complex':False,'event_prediction_certified':False,'rows':rows}
    fact=GroundedFact(fact_id=V78_FACT_ID,category='PARAMETER',value={'value':value},source='analysis.doctrine_comparison.contextual_judgment_v78')
    payload=SimpleNamespace(decisive_evidence=(),qualifying_evidence=(fact,),fact_ids={V78_FACT_ID})
    assert complex_grounding(payload)==value
    assert set(_complex_clauses(value))=={'MODERN_PRIMARY_SCOPE','REGIOMONTANUS_MODERN_PRIMARY_0'}
    assert 'REGIOMONTANUS_ENGINE' not in _complex_clauses(value)


def test_source_employee_cusp_comparison_in_existing_reducer():
    from dataclasses import replace
    from horary_engine.dual_aspect_evidence import evaluate_modern_primary
    a,_=sample();c=bridge.chart_views(a)['REGIOMONTANUS']
    cusps=tuple(float((250+30*i)%360) for i in range(12))
    positions={**c.planets,**{p:PlanetPosition(p,307.,0.,1.,speed) for p,speed in [('Moon',13.),('Jupiter',1.)]}}
    c=replace(c,planets=positions,cusps=cusps,asc=250.,mc=160.)
    branches=[{'id':'one','matter_code':'SERVICE_EMPLOYEE','matter_house':6,'subject_house':1},
              {'id':'two','matter_code':'SERVICE_EMPLOYEE','matter_house':11,'subject_house':1}]
    rows={b['id']:evaluate_modern_primary(c,1,b['matter_house'],bound=True,intent='QUALITY') for b in branches}
    plan={'branches':branches,'intent':'COMPARISON','axis':'MOTION','logic':'INDEPENDENT','order':[]}
    out=bridge.synthesize(rows,plan,c.jd_ut)
    v=out['comparison'];assert v['axis']=='MOTION' and v['real_world_winner'] is None
    assert v['source_cusp_comparison']['symbolic_preference']=='two'
    assert out['judgment'] is None and not out['terminal_authority']
