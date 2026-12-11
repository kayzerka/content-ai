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
