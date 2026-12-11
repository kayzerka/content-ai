import json
from datetime import datetime
from pathlib import Path
from services.horary.client_pdf_archive_v8 import archive_pdf

def test_document_identity_preserves_original_folder(tmp_path):
    root=tmp_path/"archive";pdf=b"%PDF-1.4\n"+b" "*100+b"\n%%EOF"
    name,city="Original Name","Original City"
    path,reused=archive_pdf(root,name,city,"a"*64,datetime(2026,12,10),pdf,
        document_identity={"name":"Corrected Name","city":"Corrected City"})
    assert not reused
    assert path.parent.name=="Original Name Original City"
    assert "Corrected Name Corrected City" in path.name
    assert path.read_bytes()==pdf
    identity=json.loads((path.parent/".client_identity.json").read_text())
    assert identity["name"]==name and identity["city"]==city
    same,reused=archive_pdf(root,name,city,"a"*64,datetime(2026,12,10),pdf,
        document_identity={"name":"Corrected Name","city":"Corrected City"})
    assert reused and same==path
    assert len(list(root.glob("*/.client_identity.json")))==1


def test_endpoint_saves_document_edit_only_for_verified_identity(tmp_path,monkeypatch):
    import asyncio,base64
    from types import SimpleNamespace
    from services.horary import client_pdf_archive_v8 as mod
    pdf=b"%PDF-1.4\n"+b" "*100+b"\n%%EOF"
    original={"name":"Original Name","city":"Original City"}
    rows=[original]
    async def guard(request):return None
    async def lookup(request,digest):return {"analysis":{"event":{"local_datetime":"2026-12-10T16:57:00+02:00"}}},None
    monkeypatch.setattr(mod,"local_guard",guard)
    monkeypatch.setattr(mod,"lookup",lookup)
    monkeypatch.setattr(mod,"matching_identities",lambda db,h:list(rows))
    monkeypatch.setattr(mod,"ARCHIVE_ROOT",tmp_path/"archive")
    class Request:
        app=SimpleNamespace(state=SimpleNamespace(case_database=None))
        def __init__(self,payload):self.payload=payload
        async def stream(self):yield json.dumps(self.payload).encode()
    payload={"name":"Corrected Name","city":"Corrected City","pdf_base64":base64.b64encode(pdf).decode(),"archive_identity":original.copy()}
    result=asyncio.run(mod.save_report(Request(payload),"a"*64))
    assert result["status"]=="SAVED"
    assert Path(result["path"]).parent.name=="Original Name Original City"
    assert rows==[original] and Path(result["path"]).read_bytes()==pdf
    wrong={**payload,"archive_identity":{"name":"Wrong","city":"City"}}
    assert asyncio.run(mod.save_report(Request(wrong),"a"*64)).status_code==409
    rows.append({"name":"Other","city":"City"})
    assert asyncio.run(mod.save_report(Request(payload),"a"*64)).status_code==409
