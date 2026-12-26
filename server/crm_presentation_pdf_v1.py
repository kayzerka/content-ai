"""Private, immutable PDF assets and graph-specific Telegram document payloads.

PDF bytes live in the CRM SQLite database, not a public static directory.
Saved graphs/session snapshots reference an immutable content+name ID; copying
a scenario shares the same asset. Upload/preview never call Telegram.
"""
from datetime import datetime, timezone
import hashlib
import re
import secrets
from urllib.parse import quote

MAX_PDF_BYTES = 50_000_000  # within the hosted Telegram Bot API file limit
MAX_PDF_CAPTION = 1024
ASSETS = "crm_presentation_pdf_assets_v1"
DOCUMENTS = "crm_graph_telegram_documents_v1"


def _exists(db, name):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def safe_filename(name):
    if (not isinstance(name, str) or not name.lower().endswith(".pdf")
            or not 5 <= len(name) <= 180 or len(name.encode("utf-8")) > 240
            or name != name.strip()
            or any(c in name for c in ('/', '\\', '"', '\r', '\n'))
            or any(ord(c) < 32 or ord(c) == 127 for c in name)):
        raise ValueError("invalid_pdf_filename")
    return name


def _asset_id(filename, content_digest):
    return hashlib.sha256((filename + "\0" + content_digest).encode("utf-8")).hexdigest()


def _valid_asset_id(asset_id):
    return isinstance(asset_id, str) and bool(re.fullmatch(r"[a-f0-9]{64}", asset_id))


def pdf_spec(node):
    """Pure reference validation. Legacy presentations continue to use URLs."""
    if node.get("kind") != "presentation":
        return None
    config = node.get("config") or {}
    mode = config.get("presentation_mode", "link")
    if mode == "link":
        return None
    if mode != "pdf":
        raise ValueError("invalid_presentation_mode")
    asset_id = config.get("pdf_asset_id")
    if not _valid_asset_id(asset_id):
        raise ValueError("presentation_pdf_required")
    filename = safe_filename(config.get("pdf_filename"))
    size = config.get("pdf_size")
    if type(size) is not int or not 1 <= size <= MAX_PDF_BYTES:
        raise ValueError("invalid_pdf_size")
    if node.get("attachment"):
        raise ValueError("legacy_attachment_not_supported_use_pdf_upload")
    caption = node.get("text") or "Презентація"
    if not isinstance(caption, str) or not caption.strip() or len(caption) > MAX_PDF_CAPTION:
        raise ValueError("presentation_pdf_caption_limit_1024")
    return {"asset_id": asset_id, "filename": filename, "size": size}


def _schema(db):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {ASSETS} (
        id TEXT PRIMARY KEY, filename TEXT NOT NULL, size INTEGER NOT NULL,
        content_sha256 TEXT NOT NULL, pdf BLOB NOT NULL, created_at TEXT NOT NULL
    )""")


def store_pdf(db, filename, data):
    filename = safe_filename(filename)
    if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_PDF_BYTES:
        raise ValueError("pdf_size_limit_50mb")
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
        raise ValueError("invalid_pdf_file")
    digest = hashlib.sha256(data).hexdigest()
    asset_id = _asset_id(filename, digest)
    with db:
        _schema(db)
        db.execute(f"""INSERT OR IGNORE INTO {ASSETS}
            (id,filename,size,content_sha256,pdf,created_at) VALUES(?,?,?,?,?,?)""",
            (asset_id, filename, len(data), digest, data, datetime.now(timezone.utc).isoformat()))
        # Never overwrite an existing asset or silently accept a changed identity.
        expected = {"asset_id": asset_id, "filename": filename, "size": len(data)}
        if metadata(db, asset_id) != expected:
            raise ValueError("pdf_asset_identity_conflict")
    return expected


def metadata(db, asset_id):
    if not _valid_asset_id(asset_id) or not _exists(db, ASSETS):
        raise ValueError("presentation_pdf_not_found")
    row = db.execute(f"SELECT filename,size,content_sha256,length(pdf) FROM {ASSETS} WHERE id=?", (asset_id,)).fetchone()
    if not row:
        raise ValueError("presentation_pdf_not_found")
    if (_asset_id(row[0], row[2]) != asset_id or row[1] != row[3]
            or not 1 <= row[1] <= MAX_PDF_BYTES):
        raise ValueError("presentation_pdf_integrity_error")
    return {"asset_id": asset_id, "filename": safe_filename(row[0]), "size": row[1]}


def read_pdf(db, asset_id):
    spec = metadata(db, asset_id)
    row = db.execute(f"SELECT pdf,content_sha256 FROM {ASSETS} WHERE id=?", (asset_id,)).fetchone()
    if not row or hashlib.sha256(row[0]).hexdigest() != row[1]:
        raise ValueError("presentation_pdf_integrity_error")
    return spec, bytes(row[0])


def validate_graph_assets(db, graph):
    """Validate metadata on save/start/copy; bytes are checked again before send."""
    for node in graph["nodes"]:
        doc = pdf_spec(node)
        if doc and metadata(db, doc["asset_id"]) != doc:
            raise ValueError("presentation_pdf_metadata_changed")


def document_hash(caption, asset_id):
    # Domain separate from existing text-only outbox hashes.
    return hashlib.sha256(("crm-telegram-pdf-v1\0" + asset_id + "\0" + caption).encode("utf-8")).hexdigest()


def payload_hash(caption, document=None):
    if document:
        return document_hash(caption, document["asset_id"])
    return hashlib.sha256(caption.encode("utf-8")).hexdigest()


def attach_draft(db, draft_id, spec):
    if metadata(db, spec["asset_id"]) != spec:
        raise ValueError("presentation_pdf_metadata_changed")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {DOCUMENTS}(
        draft_id TEXT PRIMARY KEY,
        asset_id TEXT NOT NULL REFERENCES {ASSETS}(id)
    )""")
    db.execute(f"INSERT INTO {DOCUMENTS}(draft_id,asset_id) VALUES(?,?)", (draft_id, spec["asset_id"]))


def draft_document(db, draft_id):
    if not _exists(db, DOCUMENTS):
        return None
    row = db.execute(f"SELECT asset_id FROM {DOCUMENTS} WHERE draft_id=?", (draft_id,)).fetchone()
    return metadata(db, row[0]) if row else None


def build_document_request(db, token, row, document):
    """Build the exact approved request before claiming the outbox row."""
    import urllib.request
    if row["created_by"] != "graph-operator" or row["destination_kind"] != "bot":
        raise ValueError("graph_document_delivery_required")
    caption = row["message_text"]
    if not isinstance(caption, str) or not caption.strip() or len(caption) > MAX_PDF_CAPTION:
        raise ValueError("presentation_pdf_caption_limit_1024")
    if row["message_hash"] != payload_hash(caption, document):
        raise ValueError("graph_delivery_payload_changed")
    spec, data = read_pdf(db, document["asset_id"])
    if spec != document:
        raise ValueError("presentation_pdf_metadata_changed")
    # Random boundary plus safe UTF-8 filename; no parse_mode or URL fetches.
    boundary = "crm-pdf-" + secrets.token_hex(24)
    prefix = b""
    for name, value in (("chat_id", row["chat_id"]), ("caption", caption)):
        prefix += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
                   + str(value) + '\r\n').encode("utf-8")
    prefix += (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
               f'filename="{spec["filename"]}"\r\nContent-Type: application/pdf\r\n\r\n').encode("utf-8")
    body = prefix + data + f"\r\n--{boundary}--\r\n".encode("ascii")
    return urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/sendDocument", data=body, method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary})


def register_pdf_routes(router, auth, connect):
    from fastapi import Depends, HTTPException, Request, Response

    @router.post("/marketing-wizard/v3/presentation-pdfs", dependencies=[Depends(auth)])
    async def upload_pdf(request: Request, filename: str):
        # Use raw request bytes, not multipart parser dependencies or public URLs.
        try:
            safe_filename(filename)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if request.headers.get("content-type", "").split(";")[0].lower() not in (
                "application/pdf", "application/octet-stream"):
            raise HTTPException(415, "pdf_content_type_required")
        length = request.headers.get("content-length")
        if length and (not length.isdecimal() or int(length) > MAX_PDF_BYTES):
            raise HTTPException(413, "pdf_size_limit_50mb")
        buffer = bytearray()
        async for part in request.stream():
            if len(buffer) + len(part) > MAX_PDF_BYTES:
                raise HTTPException(413, "pdf_size_limit_50mb")
            buffer.extend(part)
        db = connect()
        try:
            try:
                result = store_pdf(db, filename, bytes(buffer))
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            return {**result, "outbound": False}
        finally:
            db.close()

    @router.get("/marketing-wizard/v3/presentation-pdfs/{asset_id}", dependencies=[Depends(auth)])
    def preview_pdf(asset_id: str):
        db = connect()
        try:
            try:
                spec, data = read_pdf(db, asset_id)
            except ValueError as exc:
                raise HTTPException(404 if str(exc) == "presentation_pdf_not_found" else 409, str(exc)) from exc
            return Response(content=data, media_type="application/pdf", headers={
                "Content-Disposition": "inline; filename*=UTF-8''" + quote(spec["filename"], safe=""),
                "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
            })
        finally:
            db.close()
