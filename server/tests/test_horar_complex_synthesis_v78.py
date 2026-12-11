import pytest
from services.horary.complex_synthesis_v78 import aggregate_event,compare_options,influence,canonical_contacts,author_contacts

def b(i,kind='SUPPORT',t=101.,pair=None,contact=None):
    pair=pair or (['Sun','Venus'] if i=='a' else ['Mars','Jupiter'])
    status,outcome,reason={'SUPPORT':('DETERMINATE','PERFECTION_SUPPORTED','CANONICAL_MATRIX_ROUTE_AGREEMENT'),'BLOCK':('DETERMINATE','VERIFIED_ROUTES_BLOCKED','CANONICAL_MATRIX_CLOSED_ROUTE_AGREEMENT'),'UNRESOLVED':('IMPLEMENTATION_LIMIT',None,'NO_ADMISSIBLE_CURRENT_BRANCH'),'CONDITIONAL':('CONDITIONAL','EXACT_ROUTE_CONDITIONALLY_AVAILABLE','CONTEXT_REQUIRED'),'CONFLICT':('MIXED','CONFLICTING_ROUTE_TESTIMONY','CONFLICT')}[kind]
    return {'id':i,'model':{'status':status,'symbolic_outcome':outcome,'reason':reason,'pair':pair,'route_ids':[i]},'contacts':[{'contact_ids':[contact or i],'completion_jd':t}] if kind=='SUPPORT' else []}
@pytest.mark.parametrize('logic,a,z,expected',[("ALL","SUPPORT","SUPPORT","SUPPORTING_TESTIMONY"),("ALL","SUPPORT","UNRESOLVED","UNRESOLVED_TESTIMONY"),("ALL","SUPPORT","BLOCK","BLOCKING_TESTIMONY"),("ALL","SUPPORT","CONDITIONAL","CONDITIONAL_TESTIMONY"),("ANY","SUPPORT","UNRESOLVED","SUPPORTING_TESTIMONY"),("ANY","BLOCK","UNRESOLVED","UNRESOLVED_TESTIMONY"),("ANY","BLOCK","BLOCK","BLOCKING_TESTIMONY"),("ANY","BLOCK","CONFLICT","CONFLICTING_TESTIMONY"),("ANY","BLOCK","CONDITIONAL","CONDITIONAL_TESTIMONY")])
def test_logic(logic,a,z,expected):assert aggregate_event([b('a',a),b('b',z)],logic,[],100.)['status']==expected
@pytest.mark.parametrize('t,u,expected',[(101,102,'SUPPORTING_TESTIMONY'),(103,102,'ORDER_CONTRADICTORY_TESTIMONY'),(101,101,'UNRESOLVED_TESTIMONY'),(101,None,'UNRESOLVED_TESTIMONY')])
def test_order(t,u,expected):assert aggregate_event([b('a',t=t),b('b',t=u)],'SEQUENCE',['a','b'],100.)['status']==expected
@pytest.mark.parametrize('collision',[True,False])
def test_collision(collision):
    x=b('a');y=b('b',pair=x['model']['pair'] if collision else None,contact='b' if collision else 'a')
    assert aggregate_event([x,y],'ALL',[],100.)['status']=='UNRESOLVED_TESTIMONY'
def v(i,planet,positive,negative,unknown=(),house='ANGULAR',motion='DIRECT'):
    return dict(id=i,planet=planet,positive_families=positive,negative_families=negative,unevaluated_families=list(unknown),house_class=house,motion=motion,essential_band='X')
def test_preference():
    a=v('a','Sun',['domicile','face'],[]);z=v('b','Mars',['face'],['fall'])
    assert compare_options([a,z],'ESSENTIAL_CONDITION','ENGINE')['preferred_id']=='a'
    assert compare_options([a,{**z,'planet':'Sun'}],'ESSENTIAL_CONDITION','ENGINE')['preferred_id'] is None
    assert compare_options([a,{**z,'positive_families':['exaltation']}],'ESSENTIAL_CONDITION','ENGINE')['preferred_id'] is None
    assert compare_options([a,{**z,'unevaluated_families':['term']}],'ESSENTIAL_CONDITION','ENGINE')['preferred_id'] is None
    assert compare_options([a,z],'GENERAL_CONDITION','FRAWLEY')['preferred_id'] is None

def test_direction():
    a=v('a','Sun',['domicile'],[]);z=v('b','Mars',[],[])
    rec={'directions':[{'actor':'Sun','toward':'Mars','positive_families':['face'],'negative_families':['fall']}]}
    result=influence({'source_id':'a','affected_id':'b'},[a,z],[{'from_id':'a','to_id':'b','reception':rec}],'FRAWLEY')
    assert result['status']=='MIXED_RECEPTION' and result['real_world_effect'] is None

def test_projection():
    p={'perfection_of_matter':{'certified_route_ids':['r'],'direct':{'route_id':'r','status':'CERTIFIED','mechanism_type':'DIRECT','required_event_ids':['x']}},'direct':{'direct_perfection_verified':True,'primary_dynamic_event':{'dynamically_verified':True,'jd_ut':101.}}}
    assert canonical_contacts(p,100.)[0]['completion_jd']==101.
    p['direct']['primary_dynamic_event']['dynamically_verified']=False
    assert canonical_contacts(p,100.)[0]['completion_jd'] is None
    assert author_contacts({'admitted_routes':[{'status':'ADMITTED_HISTORICAL_ROUTE','contact_ids':['Moon|Sun|TRINE|101.0']}]},100.)[0]['completion_jd']==101.
