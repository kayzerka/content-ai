"""Private, content-addressed analysis cache. No original media is modified."""
import hashlib
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import fcntl

LOG = logging.getLogger("uvicorn.error")
MAX_JSON = 8 * 1024 * 1024


def fingerprint(path):
    path = Path(path)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_identity(path):
    path = Path(path).resolve()
    st = path.stat()
    return [str(path), st.st_size, st.st_mtime_ns]


def cached_analysis(path, namespace, config, compute, validate, on_status=lambda hit: None):
    """Atomic writes, per-key process lock; corrupt entries are recomputed.
    Cache only successful validated data, never raw WAV or model credentials.
    """
    root = Path(os.getenv("AI_DIRECTOR_CACHE_DIR", str(Path(__file__).parent / "data/marketing_director_cache_v1")))
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = hashlib.sha256(json.dumps([namespace, fingerprint(path), config],
                                     sort_keys=True, allow_nan=False).encode()).hexdigest()
    entry = root / (key + ".json")
    lock_path = root / (key + ".lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            if entry.is_file():
                try:
                    if entry.stat().st_size > MAX_JSON:
                        raise ValueError("oversized cache")
                    raw = json.loads(entry.read_text())
                    if raw["key"] != key:
                        raise ValueError("cache key mismatch")
                    result = validate(raw["data"])
                except (ValueError, KeyError, TypeError, OSError, OverflowError):
                    LOG.warning("director cache invalid namespace=%s", namespace)
                else:
                    on_status(True)
                    return result, True
            on_status(False)
            raw = compute()
            result = validate(raw)
            payload = json.dumps({"key":key,"data":raw}, ensure_ascii=False, allow_nan=False).encode()
            if len(payload) <= MAX_JSON:
                temporary = None
                try:
                    with NamedTemporaryFile(dir=root, prefix=".tmp-", delete=False) as out:
                        temporary = Path(out.name)
                        out.write(payload)
                        out.flush()
                        os.fsync(out.fileno())
                    os.replace(temporary, entry)
                finally:
                    if temporary:
                        temporary.unlink(missing_ok=True)
            return result, False
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def validate_visual(samples):
    import math
    if not isinstance(samples,list) or not 1<=len(samples)<=301:
        raise ValueError("invalid visual cache")
    fields={"time","brightness","contrast","edge_detail","frame_change","clipped_fraction"}
    for i, sample in enumerate(samples):
        if not isinstance(sample,dict) or set(sample)!=fields or sample["time"]!=i*2:
            raise ValueError("invalid visual cache fields")
        for field in fields-{"time"}:
            value=sample[field]
            if field=="frame_change" and i==0 and value is None:
                continue
            if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=(1 if field=="clipped_fraction" else 255):
                raise ValueError("invalid visual cache value")
    return samples
