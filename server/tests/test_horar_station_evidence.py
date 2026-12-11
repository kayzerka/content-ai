"""A station's recorded speeds must certify its recorded directions."""
from types import SimpleNamespace
import pytest
from horary_engine.chart import Chart
from horary_engine import dynamic_ephemeris as dynamics
from horary_engine.modern_dynamic_evidence_v1 import _event

@pytest.mark.parametrize('near_speed',[0.0,1e-11,1e-6])
def test_station_fallback_records_certifying_bracket_speeds(monkeypatch,near_speed):
    epoch=2460000.
    chart=Chart(epoch,{},tuple(i*30. for i in range(12)),0.,270.)
    def state(jd,*args):
        speed=-1. if jd==epoch else 1. if jd==epoch+1 else near_speed
        return SimpleNamespace(speed_longitude=speed,longitude=120.)
    monkeypatch.setattr(dynamics,'_profile_state',state)
    monkeypatch.setattr(dynamics,'_bisect_root',lambda *a,**kw:epoch+.5)
    station=dynamics.find_first_dynamic_station(chart,'Mercury',max_days=1.,scan_step_days=1.)
    assert station is not None
    assert station.direction_before=='RETROGRADE' and station.direction_after=='DIRECT'
    assert station.speed_before<0<station.speed_after
    from dataclasses import asdict
    event=_event({**asdict(station),'kind':'STATION','route':['Mercury','STATION']},epoch)
    assert event['speed_before']==-1. and event['speed_after']==1.
