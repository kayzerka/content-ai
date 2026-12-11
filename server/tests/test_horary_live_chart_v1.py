from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.horary.live_chart import LiveChartRequest, calculate_live_chart
from services.horary.serialization import serialize_structure
from horary_engine.event import HoraryEvent
from horary_engine.chart import build_chart_from_event

EVENT = {"datetime":"2026-11-13T13:04:43+01:00","timezone":"Europe/Berlin",
         "latitude":51.658611,"longitude":6.617778,"location_name":"Wesel"}


def test_preview_matches_canonical_engine():
    result=calculate_live_chart(LiveChartRequest.model_validate({"event":EVENT}))
    event=HoraryEvent.from_utc(utc_datetime=datetime.fromisoformat(EVENT["datetime"]).astimezone(timezone.utc),
        timezone_name=EVENT["timezone"],latitude=EVENT["latitude"],longitude=EVENT["longitude"],location_name="Wesel")
    assert result["chart"]==serialize_structure(build_chart_from_event(event))
    assert len(result["chart"]["cusps"])==12
    assert result["preview_only"] is True and result["selected_houses"]==[]


def test_preview_houses_and_route_without_database_or_provider():
    from routes.horary_api import router
    app=FastAPI()
    app.include_router(router)
    app.state.horary_worker=object()
    app.state.horary_repository=object()
    with TestClient(app) as client:
        for house,expected,base in [
            (None,[],None),
            ({"mode":"RADICAL","radical_house":2},[2],None),
            ({"mode":"TURNED","reference_house":7,"turned_house_number":10},[4],7),
        ]:
            response=client.post("/api/horary/chart/preview",json={"event":EVENT,"house":house})
            assert response.status_code==200,response.text
            assert response.json()["selected_houses"]==expected
            assert response.json()["base_house"]==base
        assert client.post("/api/horary/chart/preview",json={"event":EVENT,"role_houses":[2,7]}).json()["selected_houses"]==[2,7]
        assert client.post("/api/horary/chart/preview",json={"event":EVENT,"house":{"mode":"RADICAL","radical_house":13}}).status_code==422
        assert client.post("/api/horary/chart/preview",json={"event":{**EVENT,"timezone":"Wrong/Zone"}}).status_code==422


def test_preview_location_and_time_change_chart():
    first=calculate_live_chart(LiveChartRequest.model_validate({"event":EVENT}))
    second=calculate_live_chart(LiveChartRequest.model_validate({"event":{**EVENT,"latitude":48.8566,"longitude":2.3522,"location_name":"Paris","datetime":"2026-11-13T14:04:43+01:00"}}))
    assert first["chart"]["cusps"]!=second["chart"]["cusps"]
