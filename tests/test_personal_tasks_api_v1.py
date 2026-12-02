import asyncio
import sys
from pathlib import Path
import httpx
from fastapi import FastAPI

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0,str(SERVER))
from routes import personal_tasks_api_v1 as tasks
from mobile_video_standalone_v1 import create_app


def test_desktop_and_mobile_share_tasks_and_protect_access(tmp_path,monkeypatch):
    monkeypatch.setattr(tasks,"DB_PATH",tmp_path/"personal_tasks.sqlite3")
    monkeypatch.delenv("RENDER",raising=False)
    monkeypatch.delenv("RENDER_SERVICE_ID",raising=False)
    desktop=FastAPI()
    desktop.include_router(tasks.router)
    owner="editor@example.test"
    host="mac-pro.tailtest.ts.net"
    mobile=create_app(owner,host,tmp_path/"mobile")
    route="/api/personal-tasks"
    auth={"Tailscale-User-Login":owner}
    write={**auth,"X-Mobile-Editor":"1","Origin":"https://"+host}
    task={"due_date":"2026-12-03","owner":"Дарія","title":"Підготувати урок","status":"planned"}
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=desktop,client=("127.0.0.1",50000)),base_url="http://localhost:8000") as d, httpx.AsyncClient(transport=httpx.ASGITransport(app=mobile,client=("127.0.0.1",50001)),base_url="https://"+host) as m:
            assert (await m.get("/tasks")).status_code==403
            assert (await m.get(route)).status_code==403
            assert (await m.get(route,headers={"Tailscale-User-Login":"other@example.test"})).status_code==403
            assert (await m.get("/tasks",headers=auth)).status_code==200
            assert (await m.get("/personal-tasks.js",headers=auth)).status_code==200
            assert 'href="/tasks"' in (await m.get("/",headers=auth)).text
            assert (await m.post(route,headers=auth,json=task)).status_code==403
            response=await m.post(route,headers=write,json=task)
            assert response.status_code==201,response.text
            saved=response.json()
            assert (await d.get(route)).json()["tasks"]==[saved]
            headers={"X-Personal-Tasks":"1","Origin":"http://localhost:8000"}
            response=await d.put(route+"/"+saved["id"],headers=headers,json={**task,"owner":"Олексій","status":"done"})
            assert response.status_code==200,response.text
            assert (await m.get(route,headers=auth)).json()["tasks"][0]["status"]=="done"
            assert (await m.post(route,headers=write,json={**task,"owner":"Інший"})).status_code==422
            assert (await m.delete(route+"/"+saved["id"],headers=write)).status_code==200
            assert (await d.get(route)).json()["tasks"]==[]
            assert (await d.get(route,headers={"Host":"public.example.test"})).status_code==403
    asyncio.run(run())
