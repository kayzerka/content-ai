"""Regression: provider evidence must remain inspectable, not just counts/IDs."""
from copy import deepcopy
import pytest
from services.horary import modern_expert_prose as prose
from services.horary import modern_evidence_core_bridge_v3 as bridge


def test_writer_retains_independent_author_lunar_timing_and_conditions():
    source = {
        'PRIMARY_CONDITIONS': {'Mars': {'dispositor': 'Venus', 'combustion_within_8_5_deg': True}},
        'LILLY': {'systems': {'REGIOMONTANUS': {'status': 'IMPLEMENTATION_LIMIT', 'direct': [{'id': 'lilly-only'}]}}, 'implementation_limit_meaning': 'unavailable'},
        'FRAWLEY': {'systems': {'PLACIDUS': {'negative_testimonies': [{'id': 'frawley-only'}]}}},
        'PRIMARY_LUNAR_POINTS': {'first': [], 'last': [], 'scope': 'BOUNDED', 'native_evidence': {'lunar': {'void_of_course': True}}},
        'TIMING': {'context': {'candidate_units': ['DAYS', 'WEEKS']}, 'real_event_date': None, 'authority': 'symbolic candidates only'},
    }
    packet = {'version': 'test', 'primary_status': 'INDETERMINATE', 'sections': {}, 'facts': {prose.PREFIX+k: v for k,v in source.items()}}
    original = deepcopy(packet)
    view = prose.writer_view(packet, {})
    for key, value in packet['facts'].items():
        assert view['facts'][key] == value
    view['facts'][prose.PREFIX+'TIMING']['context']['candidate_units'].clear()
    assert packet == original


def test_author_routes_and_unresolved_rules_are_not_counts_only():
    author = {'status': 'IMPLEMENTATION_LIMIT', 'direct': [{'id': 'a'}], 'moon_void_of_course': True}
    assert prose.compact_author(author)['direct'] == author['direct']
    branch = {'judgment': {'status': 'INDETERMINATE', 'unresolved': [{'rule': 'MISSING_RULE'}]}, 'direct': [], 'indirect': {'routes': [{'kind': 'TRANSLATION', 'status': 'UNADMITTED'}]}}
    assert prose.adopted(branch)['unresolved'] == branch['judgment']['unresolved']
    assert prose.compact_mechanisms(branch)['native_evidence']['indirect'] == branch['indirect']


def test_canonical_unknown_and_context_records_survive_transport(monkeypatch):
    monkeypatch.setattr(bridge.core, 'display_synthesis', lambda row: row['synthesis'])
    monkeypatch.setattr(bridge.core, 'witnesses', lambda row, ids: [])
    b = dict(spec={}, pair=['Sun','Moon'], status='INDETERMINATE', reason='UNKNOWN', capacity_status='UNKNOWN', coverage={}, contact_status='BOUNDED', support_ids=[], caution_ids=[], unknown_ids=['u'], context_ids=['c'], event_judgment=None, indirect_context={}, lunar_context={})
    row = dict(synthesis={}, branches={'PRIMARY': b}, planets={p: {'dispositor': 'Sun'} for p in ['Sun','Moon']}, registry={'u': {'kind':'UNRESOLVED', 'reason':'MISSING_RULE'}, 'c': {'kind':'MOTION', 'value':'RETROGRADE'}}, geometry={'PRIMARY': {}})
    packet = {'epoch_jd': 2460000., 'systems': {'REGIOMONTANUS': row}}
    out = bridge.compact(packet)['systems']['REGIOMONTANUS']['branches']['PRIMARY']
    assert out['evidence'] == row['registry']
    assert out['context_ids'] == ['c'] and out['support'] == []
    out['evidence']['u']['reason'] = 'changed'
    assert row['registry']['u']['reason'] == 'MISSING_RULE'
    del row['registry']['u']
    with pytest.raises(KeyError): bridge.compact(packet)

@pytest.mark.parametrize('coverage,kind,code', [
    ({'scope':'UNRESOLVED'}, 'SEMANTIC_SCOPE_UNRESOLVED', 'MODERN_SCOPE_UNRESOLVED'),
    ({'scope':'UNRESOLVED','reason':'Invalid evidence','diagnostic_kind':'PROGRAM_ERROR','diagnostic_code':'MODERN_COMPLETION_EVIDENCE_ERROR'}, 'PROGRAM_ERROR', 'MODERN_COMPLETION_EVIDENCE_ERROR'),
])
def test_scope_fallback_preserves_program_error_diagnosis(monkeypatch,coverage,kind,code):
    from types import SimpleNamespace
    from services.horary import modern_completion_v1 as completion, modern_voc_gate
    monkeypatch.setattr(modern_voc_gate,'archived_gate',lambda a:{'blocked':False})
    monkeypatch.setattr(completion,'scoped_packet',lambda a,c:None)
    completed=SimpleNamespace(analysis=SimpleNamespace(model_dump=lambda **kw:{}))
    result=completion.scoped_interpret(completed,None,None,None,coverage=coverage,compact_payload=None)
    assert result['diagnostic_kind']==kind and result['diagnostic_code']==code
    assert result['client_answer'] and result['mode']=='SERVER_GROUNDED_CLIENT_SUMMARY'

@pytest.mark.parametrize('source,accepted', [('MODERN_CONSULTATION_V1',True),('MODERN_CONSULTATION_V5',True),('UNVERIFIED_MODEL',False)])
def test_active_consultation_version_keeps_server_fallback(source,accepted):
    from services.horary.modern_client_narrative import build_plan
    j={'source':source,'status':'INDETERMINATE','real_event_date':None,'reason':'NO_ROLE_RELEVANT_DIRECTIONAL_TESTIMONY'}
    b={'intent':'EVENT','bound':True,'judgment':j,'binding':{'pair':['Sun','Moon']}}
    m={'primary_model':'MODERN_10','judgment':j,'systems':{'REGIOMONTANUS':{'PRIMARY':b}}}
    result=build_plan({'doctrine_comparison':{'contextual_judgment_v78':{'modern_primary':m}}})
    assert (result is not None)==accepted
    if accepted:
        assert result['status']=='INDETERMINATE' and result['slots'][0]['choices'][0]['text']
