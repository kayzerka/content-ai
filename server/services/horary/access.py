"""Single-operator HTTP Basic boundary; no accounts, cookies, or browser secrets."""

import base64
from dataclasses import dataclass
import getpass
import hashlib
import hmac
import os
import re
import secrets
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool


def password_hash(password: str) -> str:
    if len(password) < 16:
        raise ValueError("Use an operator password of at least 16 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


@dataclass(frozen=True)
class OperatorAccess:
    username: str
    password_hash: str
    origin: str

    def __post_init__(self):
        if not self.username or len(self.username) > 128 or any(c in self.username for c in ":\r\n"):
            raise ValueError("Invalid HORARY_OPERATOR_USERNAME")
        if not re.fullmatch(r"scrypt\$16384\$8\$1\$[0-9a-f]{32}\$[0-9a-f]{64}", self.password_hash):
            raise ValueError("Invalid HORARY_OPERATOR_PASSWORD_HASH")
        parsed = urlsplit(self.origin)
        if (not parsed.hostname or parsed.username or parsed.password or parsed.path
                or parsed.query or parsed.fragment or self.origin != f"{parsed.scheme}://{parsed.netloc}"):
            raise ValueError("HORARY_OPERATOR_ORIGIN must be an origin without path or credentials")
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
        ):
            raise ValueError("HTTPS is required outside loopback development")

    @classmethod
    def from_env(cls):
        names = ("HORARY_OPERATOR_USERNAME", "HORARY_OPERATOR_PASSWORD_HASH", "HORARY_OPERATOR_ORIGIN")
        values = [os.environ.get(name, "") for name in names]
        if not any(values):
            return None  # Fail closed; never make the API public by omission.
        if not all(values):
            raise ValueError("All three HORARY_OPERATOR access settings are required")
        return cls(*values)

    def verify(self, authorization: str) -> bool:
        try:
            if len(authorization) > 8192:
                return False
            scheme, encoded = authorization.split(" ", 1)
            if scheme.lower() != "basic":
                return False
            username, password = base64.b64decode(encoded, validate=True).decode("utf-8").split(":", 1)
            _, _, _, _, salt, expected = self.password_hash.split("$")
            actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32)
            correct_password = hmac.compare_digest(actual, bytes.fromhex(expected))
            correct_username = hmac.compare_digest(username.encode(), self.username.encode())
            return correct_password and correct_username
        except (ValueError, UnicodeError):
            return False


def configure_access(app):
    app.state.horary_access = OperatorAccess.from_env()


def secure_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Authorization"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def access_error(code, status, *, challenge=False):
    messages = {
        "HORAR_ACCESS_UNAVAILABLE": "Operator access is not configured.",
        "HORAR_AUTH_REQUIRED": "Operator authentication is required.",
        "HORAR_ORIGIN_REJECTED": "This request origin is not allowed.",
        "HORAR_CSRF_REJECTED": "The request failed the same-origin submission check.",
    }
    response = JSONResponse(status_code=status, content={
        "status": "ERROR", "code": code, "stage": "access",
        "engine_candidate_status": None, "message": messages[code],
    })
    if challenge:
        response.headers["WWW-Authenticate"] = 'Basic realm="Horary operator", charset="UTF-8"'
    return secure_headers(response)


async def guard_operator(request, *, challenge=False):
    access = getattr(request.app.state, "horary_access", None)
    if access is None:
        return access_error("HORAR_ACCESS_UNAVAILABLE", 503)
    # Trust only the ASGI scheme/host. Proxy headers must be validated by the
    # deployment server; arbitrary X-Forwarded-* headers are never read here.
    origin = f"{request.url.scheme}://{request.url.netloc}"
    if origin != access.origin:
        return access_error("HORAR_ORIGIN_REJECTED", 403)
    if not await run_in_threadpool(access.verify, request.headers.get("authorization", "")):
        return access_error("HORAR_AUTH_REQUIRED", 401, challenge=challenge)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if (request.headers.get("x-horary-request") != "1"
                or request.headers.get("content-type", "").split(";")[0].strip() != "application/json"
                or request.headers.get("origin", access.origin) != access.origin
                or request.headers.get("sec-fetch-site", "same-origin") not in {"same-origin", "none"}):
            return access_error("HORAR_CSRF_REJECTED", 403)
    return None


if __name__ == "__main__":
    # Interactive helper never places the password on the command line.
    print(password_hash(getpass.getpass("New operator password (16+ characters): ")))
