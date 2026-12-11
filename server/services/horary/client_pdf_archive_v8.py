
"""Local-only client PDF archive; no chart or interpretation changes."""
import base64
import binascii
import fcntl
import hashlib
import ipaddress
import json
import os
import re
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from services.horary.access import guard_operator

ARCHIVE_ROOT = Path(__file__).resolve().parents[3] / "Звіти клієнтів"
MAX_PDF = 24 * 1024 * 1024
MAX_BODY = ((MAX_PDF + 2) // 3) * 4 + 4096
HASH = re.compile(r"[a-f0-9]{64}\Z")

def normalized(value):
    return " ".join(unicodedata.normalize("NFC", value).split()).casefold()

def identity_value(value):
    if not isinstance(value, str):
        raise ValueError("Вкажіть ім’я та місто клієнта.")
    value = " ".join(unicodedata.normalize("NFC", value).split())
    if not value or len(value) > 80 or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError("Некоректне ім’я або місто клієнта.")
    if normalized(value) in {"не вказано","клієнт без імені","особистий хорар","unknown","none","—"}:
        raise ValueError("Вкажіть ім’я та місто клієнта.")
    return value

def component(value):
    value = re.sub(r'[\\/:*?"<>|]', " ", value)
    value = " ".join(value.split()).strip(" .")
    # Keep UTF-8 filenames comfortably below the filesystem component limit.
    while len(value.encode("utf-8")) > 130:
        value = value[:-1]
    if not value or value in {".",".."}:
        raise ValueError("Некоректна назва папки.")
    return value

def ensure_directory(path):
    if path.is_symlink():
        raise ValueError("Символьні посилання у папці звітів не дозволені.")
    path.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Папка звітів недоступна.")

def atomic_new_file(path, data):
    fd, temporary = tempfile.mkstemp(prefix=".report-", dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        # Atomic publication without replacing any existing path.
        os.link(temporary,path)
    finally:
        Path(temporary).unlink(missing_ok=True)

def archive_pdf(root, name, city, analysis_hash, moment, pdf, *, document_identity=None):
    name,city=identity_value(name),identity_value(city)
    if not HASH.fullmatch(analysis_hash):
        raise ValueError("Некоректний ідентифікатор карти.")
    if not isinstance(pdf,bytes) or not 100 <= len(pdf) <= MAX_PDF or not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise ValueError("Некоректний PDF або перевищено розмір файлу.")
    key = [normalized(name),normalized(city)]
    label=component(name+" "+city)
    document_label=label
    if document_identity is not None:
        document_label=component(identity_value(document_identity["name"])+" "+identity_value(document_identity["city"]))
    ensure_directory(root)
    lock_fd=os.open(root/".archive.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(lock_fd,fcntl.LOCK_EX)
        folder=None
        for candidate in root.iterdir():
            if candidate.is_symlink() or not candidate.is_dir():
                continue
            marker=candidate/".client_identity.json"
            if marker.is_symlink() or not marker.is_file():
                continue
            try:
                stored=json.loads(marker.read_text(encoding="utf-8"))
            except (OSError,ValueError):
                continue
            if stored.get("key")==key:
                folder=candidate
                break
        if folder is None:
            folder=root/label
            suffix=hashlib.sha256(json.dumps(key,ensure_ascii=False).encode()).hexdigest()[:10]
            if folder.exists() or folder.is_symlink():
                folder=root/(label+"-"+suffix)
                n=2
                while folder.exists() or folder.is_symlink():
                    folder=root/(label+"-"+suffix+"-"+str(n));n+=1
            folder.mkdir(mode=0o700)
            try:
                atomic_new_file(folder/".client_identity.json",json.dumps({"key":key,"name":name,"city":city},ensure_ascii=False).encode())
            except BaseException:
                folder.rmdir()
                raise
        ensure_directory(folder)
        date_label=moment.strftime("%Y-%m-%d_%H-%M-%S")
        stem="Карта питання для "+document_label+" "+date_label+" "+analysis_hash[:12]
        # Distinct questions never overwrite. Identical repeat exports reuse
        # their exact file; a changed report gets a numbered suffix.
        n=1
        while True:
            path=folder/(stem+("" if n==1 else " ("+str(n)+")")+".pdf")
            if path.is_symlink():
                n+=1;continue
            if path.is_file() and path.stat().st_size==len(pdf) and path.read_bytes()==pdf:
                return path,True
            try:
                atomic_new_file(path,pdf)
                return path,False
            except FileExistsError:
                n+=1
    finally:
        os.close(lock_fd)

def error(status,message):
    return JSONResponse(status_code=status,content={"status":"ERROR","message":message})

async def local_guard(request):
    try:
        peer=ipaddress.ip_address(request.client.host)
        host=urlsplit(str(request.url)).hostname
        local_host=host in {"localhost","127.0.0.1","::1"}
        origin=f"{request.url.scheme}://{request.url.netloc}"
        if not peer.is_loopback or not local_host or request.headers.get("x-horary-request")!="1":
            return error(403,"Збереження дозволене лише з локальної програми.")
        if request.headers.get("sec-fetch-site","same-origin") not in {"same-origin","none"}:
            return error(403,"Недозволене джерело запиту.")
        if request.method=="POST" and (request.headers.get("origin")!=origin or request.headers.get("content-type","").split(";")[0]!="application/json"):
            return error(403,"Недозволене джерело запиту.")
    except (ValueError,AttributeError):
        return error(403,"Збереження дозволене лише з локальної програми.")
    if getattr(request.app.state,"horary_access",None) is not None:
        return await guard_operator(request)
    return None

def matching_identities(database, analysis_hash):
    if database is None:
        return []
    # Only the exact immutable stored hash can supply a client name.
    rows=database.connection.execute(
        """SELECT DISTINCT cl.display_name, cl.city
           FROM predictions p JOIN horary_cases c ON c.id=p.case_id
           JOIN clients cl ON cl.id=c.client_id
           WHERE CASE WHEN json_valid(p.snapshot_json)
                THEN json_extract(p.snapshot_json,'$.analysis_sha256')=? ELSE 0 END""",
        (analysis_hash,)).fetchall()
    result={}
    for row in rows:
        try:
            name,city=identity_value(row[0]),identity_value(row[1])
        except ValueError:
            continue
        result[(normalized(name),normalized(city))]={"name":name,"city":city}
    return list(result.values())

async def lookup(request, analysis_hash):
    if not HASH.fullmatch(analysis_hash):
        return None,error(400,"Некоректний ідентифікатор карти.")
    repo=getattr(request.app.state,"horary_repository",None)
    if repo is None:
        return None,error(503,"Архів карт недоступний.")
    item=await run_in_threadpool(repo.get,analysis_hash)
    if item is None:
        return None,error(404,"Збережену карту не знайдено.")
    return item,None

async def report_identity(request,analysis_hash):
    denied=await local_guard(request)
    if denied is not None:return denied
    item,denied=await lookup(request,analysis_hash)
    if denied is not None:return denied
    rows=await run_in_threadpool(matching_identities,getattr(request.app.state,"case_database",None),analysis_hash)
    return {"identity":rows[0] if len(rows)==1 else None,"ambiguous":len(rows)>1}

async def save_report(request,analysis_hash):
    denied=await local_guard(request)
    if denied is not None:return denied
    item,denied=await lookup(request,analysis_hash)
    if denied is not None:return denied
    try:
        body=bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>MAX_BODY:
                return error(413,"Звіт перевищує дозволений розмір.")
            body.extend(chunk)
        payload=json.loads(body)
        if not isinstance(payload,dict) or set(payload) not in ({"name","city","pdf_base64"},{"name","city","pdf_base64","archive_identity"}):
            return error(400,"Некоректні дані звіту.")
        name,city=identity_value(payload["name"]),identity_value(payload["city"])
        rows=await run_in_threadpool(matching_identities,getattr(request.app.state,"case_database",None),analysis_hash)
        document_identity={"name":name,"city":city}
        original=payload.get("archive_identity")
        if "archive_identity" in payload:
            if not isinstance(original,dict) or set(original)!={"name","city"}:
                return error(400,"Некоректна прив’язка документа до клієнта.")
            original_key=(normalized(identity_value(original["name"])),normalized(identity_value(original["city"])))
            # The edit is permitted only for an unambiguous original client.
            # Neither the CRM record nor the original chart is modified.
            if len(rows)!=1 or original_key!=(normalized(rows[0]["name"]),normalized(rows[0]["city"])):
                return error(409,"Прив’язка клієнта змінилась. Відкрийте звіт повторно.")
            name,city=rows[0]["name"],rows[0]["city"]
        elif rows:
            matches=[x for x in rows if (normalized(x["name"]),normalized(x["city"]))==(normalized(name),normalized(city))]
            if not matches:return error(409,"Ім’я або місто не відповідає збереженій карті.")
            name,city=matches[0]["name"],matches[0]["city"]
            document_identity=None
        encoded=payload["pdf_base64"]
        if not isinstance(encoded,str) or len(encoded)>((MAX_PDF+2)//3)*4:
            return error(413,"Звіт перевищує дозволений розмір.")
        pdf=base64.b64decode(encoded,validate=True)
        record=item.model_dump(mode="json") if hasattr(item,"model_dump") else item
        analysis=record.get("analysis") or {}
        event=analysis.get("event") or analysis.get("chart",{}).get("event") or {}
        raw=event.get("local_datetime") or event.get("datetime") or event.get("utc_datetime")
        moment=datetime.fromisoformat(raw.replace("Z","+00:00")) if isinstance(raw,str) else datetime.now()
        path,reused=await run_in_threadpool(archive_pdf,ARCHIVE_ROOT,name,city,analysis_hash,moment,pdf,document_identity=document_identity)
        return {"status":"SAVED","path":str(path),"reused":reused}
    except (ValueError,TypeError,binascii.Error,UnicodeError):
        return error(400,"Некоректні дані PDF або назва клієнта.")
    except OSError:
        return error(500,"Не вдалося записати PDF у папку звітів.")




# HORAR_CLIENT_PDF_SVG_V11
import secrets
import threading
import time
import xml.etree.ElementTree as ET
from fastapi.responses import Response

_svg_lock_v11=threading.Lock()
_svg_cache_v11={}
_svg_limit_v11=2*1024*1024
_svg_ns_v11="http://www.w3.org/2000/svg"
_svg_tags_v11={"svg","g","defs","title","desc","path","line","polyline","polygon","rect","circle","ellipse","text","tspan","clipPath","mask","linearGradient","radialGradient","stop","pattern","symbol","use","marker","filter","feGaussianBlur","feOffset","feBlend","feColorMatrix","feMerge","feMergeNode","feComposite","feFlood"}
_svg_ref_v11=re.compile(r"""url\s*\(\s*['"]?(#[A-Za-z0-9_.:-]+)['"]?\s*\)""",re.I)

def sanitize_report_svg_v11(value):
    if not isinstance(value,str):
        raise ValueError("SVG відсутній.")
    raw=value.encode("utf-8")
    if len(raw)>_svg_limit_v11 or re.search(br"<!\s*(?:DOCTYPE|ENTITY)",raw,re.I):
        raise ValueError("Некоректний розмір або структура SVG.")
    root=ET.fromstring(raw)
    if root.tag!="{"+_svg_ns_v11+"}svg":
        raise ValueError("Неправильний тип графічного документа.")
    count=0
    for node in root.iter():
        count+=1
        if count>30000:raise ValueError("Завелика кількість елементів SVG.")
        if not isinstance(node.tag,str) or not node.tag.startswith("{"+_svg_ns_v11+"}") or node.tag.split("}",1)[1] not in _svg_tags_v11:
            raise ValueError("Непідтримуваний елемент SVG.")
        for attr,text in node.attrib.items():
            name=attr.split("}",1)[-1].lower()
            if name.startswith("on") or name in {"src","base"}:
                raise ValueError("Недозволений атрибут SVG.")
            if name=="href" and not re.fullmatch(r"#[A-Za-z0-9_.:-]+",text):
                raise ValueError("Зовнішнє посилання у SVG.")
            rest=_svg_ref_v11.sub("",text)
            if re.search(r"url\s*\(|@import|expression\s*\(|javascript\s*:",rest,re.I):
                raise ValueError("Зовнішній ресурс у SVG.")
    # Return original verified XML; retain original namespace prefixes and
    # Unicode text exactly rather than reserialize through ElementTree.
    return raw

def _purge_svg_v11(now):
    for key,(expires,_) in list(_svg_cache_v11.items()):
        if expires<=now:_svg_cache_v11.pop(key,None)

async def prepare_report_svg_v11(request):
    denied=await local_guard(request)
    if denied is not None:return denied
    try:
        body=bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>_svg_limit_v11*6+4096:return error(413,"Завеликий SVG.")
            body.extend(chunk)
        payload=json.loads(body)
        if not isinstance(payload,dict) or set(payload)!={"svg"}:return error(400,"Некоректний SVG-запит.")
        raw=await run_in_threadpool(sanitize_report_svg_v11,payload["svg"])
        token=secrets.token_hex(32)
        with _svg_lock_v11:
            now=time.monotonic();_purge_svg_v11(now)
            if len(_svg_cache_v11)>=32:
                _svg_cache_v11.pop(next(iter(_svg_cache_v11)))
            _svg_cache_v11[token]=(now+60,raw)
        return {"token":token}
    except (ValueError,TypeError,UnicodeError,ET.ParseError):
        return error(400,"Графічний документ не пройшов перевірку SVG.")

async def read_report_svg_v11(request,token):
    try:
        if (not ipaddress.ip_address(request.client.host).is_loopback or
            urlsplit(str(request.url)).hostname not in {"localhost","127.0.0.1","::1"} or
            request.headers.get("sec-fetch-site") not in {"same-origin","none"} or
            request.headers.get("sec-fetch-dest")!="image"):
            return error(403,"Недозволене джерело зображення.")
    except (ValueError,AttributeError):
        return error(403,"Недозволене джерело зображення.")
    if getattr(request.app.state,"horary_access",None) is not None:
        denied=await guard_operator(request)
        if denied is not None:return denied
    if not HASH.fullmatch(token):return error(404,"Зображення недоступне.")
    with _svg_lock_v11:
        _purge_svg_v11(time.monotonic())
        item=_svg_cache_v11.pop(token,None)
    if item is None:return error(404,"Зображення недоступне.")
    return Response(content=item[1],media_type="image/svg+xml",
        headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
                 "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; sandbox",
                 "Cross-Origin-Resource-Policy":"same-origin"})

