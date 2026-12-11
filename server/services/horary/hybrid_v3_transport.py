"""Local-only candidate transport. No network client or cloud fallback.

Protocol: one UTF-8 JSON request on stdin, one JSON envelope on stdout.
A native persistent worker may be connected via an operator-provided bridge
implementing this contract. The reference bridge uses the known local
llama-completion executable; it reloads the model per call.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
from time import monotonic
from uuid import uuid4

logger = logging.getLogger(__name__)
PROTOCOL = "HORAR_HYBRID_V3_IPC_V1"
_LOCK = threading.Lock()
MAX_RESPONSE_BYTES = 1024 * 1024

class HybridTransportError(RuntimeError):
    pass

def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result

def _nonfinite(_):
    raise ValueError("Nonfinite JSON value")

def strict_json(data):
    return json.loads(data, object_pairs_hook=_pairs, parse_constant=_nonfinite)

def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))

def provider_mode():
    value = os.getenv("HORAR_AI_PROVIDER", "deepseek").strip().lower()
    if value not in {"deepseek", "disabled", "hybrid_v3_trial"}:
        logger.error("HORAR unknown provider mode; disabling AI instead of falling back")
        return "disabled"
    return value

def default_command():
    script = Path(__file__).resolve().parents[2] / "scripts" / "horar_hybrid_v3_llama_bridge.py"
    return [sys.executable, str(script)]

class LocalTransport:
    def __init__(self, command=None, timeout=None, max_request_bytes=None):
        value = os.getenv("HORAR_HYBRID_V3_COMMAND_JSON", "").strip()
        self.command = command if command is not None else (strict_json(value) if value else default_command())
        if (type(self.command) is not list or not self.command
                or any(type(s) is not str or not s or "\x00" in s for s in self.command)
                or not Path(self.command[0]).is_absolute()):
            raise HybridTransportError("HYBRID_COMMAND_INVALID")
        self.timeout = float(timeout if timeout is not None else os.getenv("HORAR_HYBRID_V3_TIMEOUT", "600"))
        self.max_request_bytes = int(max_request_bytes if max_request_bytes is not None
                                     else os.getenv("HORAR_HYBRID_V3_MAX_REQUEST_BYTES", "90000"))
        if not (1 <= self.timeout <= 1800 and 4096 <= self.max_request_bytes <= 500000):
            raise HybridTransportError("HYBRID_TRANSPORT_LIMIT_INVALID")

    def complete(self, operation, prompt, data, schema):
        request_id = uuid4().hex
        request = {"protocol": PROTOCOL, "request_id": request_id, "operation": operation,
                   "system_prompt": prompt, "data": data, "response_schema": schema}
        wire = encode(request).encode("utf-8")
        if len(wire) > self.max_request_bytes:
            raise HybridTransportError("HYBRID_CONTEXT_BUDGET_EXCEEDED")
        # Serialize requests to one local GPU. No retries on a rejected or timed-out result.
        if not _LOCK.acquire(timeout=min(self.timeout, 10)):
            raise HybridTransportError("HYBRID_LOCAL_BUSY")
        started = monotonic()
        status = "REJECTED"
        proc = None
        try:
            env = {k:v for k,v in os.environ.items()
                   if not k.upper().endswith(("_API_KEY","_TOKEN","_PASSWORD","_SECRET"))}
            proc = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=env, shell=False,
                                    start_new_session=(os.name == "posix"))
            try:
                output, _ = proc.communicate(input=wire, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    proc.kill()
                proc.communicate()
                raise HybridTransportError("HYBRID_LOCAL_TIMEOUT") from None
            if proc.returncode:
                raise HybridTransportError("HYBRID_WORKER_EXIT_" + str(proc.returncode))
            if len(output) > MAX_RESPONSE_BYTES:
                raise HybridTransportError("HYBRID_RESPONSE_TOO_LARGE")
            envelope = strict_json(output.decode("utf-8"))
            if (not isinstance(envelope,dict) or set(envelope) != {"protocol","request_id","result"}
                    or envelope["protocol"] != PROTOCOL or envelope["request_id"] != request_id
                    or not isinstance(envelope["result"],dict)):
                raise HybridTransportError("HYBRID_RESPONSE_IDENTITY_OR_SCHEMA_INVALID")
            status = "TRANSPORT_OK"
            return envelope["result"]
        except (OSError,ValueError,TypeError,UnicodeError) as exc:
            raise HybridTransportError("HYBRID_TRANSPORT_INVALID:" + type(exc).__name__) from None
        finally:
            _LOCK.release()
            logger.info("HORAR_LOCAL_PROVIDER operation=%s request_id=%s elapsed_s=%.3f status=%s retries=0",
                        operation,request_id,monotonic()-started,status)
