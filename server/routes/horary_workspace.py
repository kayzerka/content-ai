"""Protected static workspace; no calculation or interpretation logic."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse

from services.horary.access import secure_headers

router = APIRouter(tags=["horary-workspace"])
PAGE = Path(__file__).resolve().parent.parent / "templates" / "horary.html"


@router.get("/horary", include_in_schema=False)
async def horary_page(request: Request):
    response = secure_headers(FileResponse(PAGE))
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    return response


@router.get("/horary/access", include_in_schema=False)
async def navigation_access(request: Request):
    return secure_headers(JSONResponse({"authorized": True}))
