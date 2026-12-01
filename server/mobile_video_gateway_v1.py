"""Private Tailscale-only entrypoint for the shared video editor.

Run on 127.0.0.1:8001 ONLY. Tailscale Serve replaces incoming identity
headers. Do not expose this port via any other tunnel or LAN listener.
The upstream CRM token is used server-side and never returned to a browser.
"""
from pathlib import Path
from contextlib import asynccontextmanager
import argparse
import hmac
import os
import re

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

HERE = Path(__file__).resolve().parent
BASE = "/api/crm/marketing/v1"
KEY = r"[A-Za-z0-9_-]+"
TASK = BASE + rf"/campaigns/{KEY}/content/{KEY}"
READ = [
    BASE + "/campaigns",
    BASE + "/brand-kit",
    BASE + rf"/campaigns/{KEY}/content",
    TASK + r"/studio-assets",
    TASK + rf"/studio-assets/{KEY}",
    TASK + r"/voice",
    TASK + r"/voice/diagnostics",
    TASK + rf"/voice/{KEY}/wav",
    TASK + r"/ai-director/(?:asr-models|progress|project)",
    TASK + rf"/ai-director/(?:cues|source-waveform)/{KEY}",
]
WRITE = [
    TASK + r"/render-card",
    TASK + r"/studio-assets/upload",
    TASK + r"/voice/(?:generate|phrase-phonetics-preview|timeline-word-bounds|word-bounds|replace-word|prosody-original|prosody-word|align-word|timeline-insert-auto|timeline-insert|timeline-region|timeline-edit|timeline-gain|timeline-delete|splice-word|accept-word)",
    TASK + r"/ai-director/(?:analyze-video|extract-source-audio|animation-plan|project|proofread|semantic-plan|semantic-cut)",
]
DELETE = [TASK + rf"/studio-assets/{KEY}", TASK + rf"/voice/layers/{KEY}"]


def allowed(method, path):
    patterns = READ if method in ("GET", "HEAD") else WRITE if method == "POST" else DELETE if method == "DELETE" else []
    return any(re.fullmatch(pattern, path) for pattern in patterns)


def create_app(owner, public_host, token):
    owner = owner.strip().casefold()
    public_host = public_host.strip().lower()
    if not owner or not re.fullmatch(r"[a-z0-9][a-z0-9.-]+\.ts\.net", public_host) or len(token) < 32:
        raise ValueError("Configure a Tailscale login, .ts.net hostname and existing CRM_ADMIN_TOKEN")

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", trust_env=False,
                                     follow_redirects=False, timeout=httpx.Timeout(7200, connect=5)) as client:
            app.state.upstream = client
            yield

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def authorize(request, call_next):
        login = request.headers.get("tailscale-user-login", "").strip().casefold()
        peer = request.client.host if request.client else ""
        if peer not in ("127.0.0.1", "::1") or not hmac.compare_digest(login.encode(), owner.encode()):
            return JSONResponse({"detail": "Open the private editor through your authorized Tailscale account."}, status_code=403)
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("x-crm-local-session") != "1":
                return JSONResponse({"detail": "Same-origin editor request required"}, status_code=403)
            origin = request.headers.get("origin")
            if origin and origin != "https://" + public_host:
                return JSONResponse({"detail": "Invalid editor origin"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/")
    @app.get("/editor")
    async def page():
        return FileResponse(HERE / "static" / "editor.html")

    @app.get("/static/js/marketing-publication-center-v1.js")
    async def bundle():
        return FileResponse(HERE / "static" / "js" / "marketing-publication-center-v1.js", media_type="application/javascript")

    @app.api_route("/api/{rest:path}", methods=["GET", "HEAD", "POST", "DELETE"])
    async def proxy(request: Request, rest: str):
        path = "/api/" + rest
        if not allowed(request.method, path):
            return JSONResponse({"detail": "Route is not part of the video editor"}, status_code=404)
        headers = {"Authorization": "Bearer " + token, "Accept-Encoding": "identity"}
        for name in ("content-type", "content-length", "range", "if-range", "if-none-match", "if-modified-since", "accept"):
            if name in request.headers:
                headers[name] = request.headers[name]
        client = request.app.state.upstream
        url = path + ("?" + request.url.query if request.url.query else "")
        try:
            upstream = await client.send(client.build_request(
                request.method, url, headers=headers,
                content=request.stream() if request.method == "POST" else None), stream=True)
        except httpx.HTTPError:
            return JSONResponse({"detail": "Local AI server on port 8000 is unavailable"}, status_code=502)
        response_headers = {k: v for k, v in upstream.headers.items()
                            if k.lower() in ("content-type", "content-length", "content-range", "accept-ranges",
                                             "content-disposition", "etag", "last-modified", "content-encoding")}

        async def chunks():
            try:
                async for chunk in upstream.aiter_raw():
                    yield chunk
            finally:
                await upstream.aclose()

        return StreamingResponse(chunks(), status_code=upstream.status_code, headers=response_headers)

    return app


if __name__ == "__main__":
    import uvicorn
    load_dotenv(HERE / ".env")
    parser = argparse.ArgumentParser(description="Private mobile AI video editor")
    parser.add_argument("--owner", required=True, help="Authorized Tailscale account login")
    parser.add_argument("--host", required=True, help="Existing HTTPS .ts.net hostname")
    args = parser.parse_args()
    app = create_app(args.owner, args.host, os.getenv("CRM_ADMIN_TOKEN", ""))
    uvicorn.run(app, host="127.0.0.1", port=8001, proxy_headers=False, access_log=False)
