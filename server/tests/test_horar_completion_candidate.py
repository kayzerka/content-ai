from datetime import datetime, timezone
from services.horary.timing_evidence import _event_datetime, _event_jd
from services.horary.contextual_bridge_v78 import attach_contact_timing
from test_horar_r3_repair import collection, EPOCH


def test_exact_utc_and_jd():
    dt=datetime(1970,1,1,tzinfo=timezone.utc)
    assert _event_datetime({'exact_datetime':'1970-01-01T01:00:00+01:00','exact_jd_ut':2440587.5})==dt
    assert _event_datetime({'exact_jd_ut':2440587.5})==dt
    assert _event_datetime({'exact_datetime':'1970-01-01T00:00:00'}) is None
    assert _event_datetime({'exact_datetime':'1970-01-02T00:00:00Z','exact_jd_ut':2440587.5}) is None
    assert _event_datetime({'exact_datetime':'bad'}) is None
    assert _event_jd({'jd_ut':True}) is None
    assert _event_jd({'jd_ut':float('nan')}) is None


def test_simple_contact_timing_only_admitted_route():
    report={'models':{'ENGINE':{'route_ids':['r']},'LILLY':{'admitted_routes':[]}}}
    r=attach_contact_timing(report,collection(),EPOCH,'WHEN')['models']
    t=r['ENGINE']['contact_timing']
    assert t['earliest_days']==t['latest_days']==2
    assert t['real_event_date'] is None and not t['symbolic_calendar_authority']
    assert r['LILLY']['contact_timing']['earliest_days'] is None
    report['models']['ENGINE']['route_ids']=[]
    assert attach_contact_timing(report,collection(),EPOCH,'WHEN')['models']['ENGINE']['contact_timing']['earliest_days'] is None
