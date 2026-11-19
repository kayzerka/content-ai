"""Read-only runtime identity; no environment loading or mutable engine knobs."""

import hashlib
from importlib.metadata import version
from pathlib import Path
import platform
from dataclasses import dataclass
import math
import os
from dotenv import load_dotenv

import horary_engine


# The primary application env is adjacent to ``server/``.  Loading it here
# makes the Horar runtime independent of the process working directory and is
# shared by C39 and C40 provider adapters.
APPLICATION_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(APPLICATION_ENV_PATH, override=False)


def deepseek_settings() -> dict[str, str]:
    """Return non-secret provider settings; the key is never exposed."""
    return {
        "api_key": os.getenv("DEEPSEEK_API_KEY", "").strip(),
        "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat",
        "base_url": os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com").strip() or "https://api.deepseek.com",
    }

SCHEMA_VERSION = "1.0"
ENGINE_DISTRIBUTION = "horar-engine"
LIMITATIONS = (
    "FINAL_JUDGMENT_API_UNAVAILABLE",
    "OUTCOME_TIMING_API_UNAVAILABLE",
    "CHART_PIPELINE_REQUIRES_DIRECT_PERFECTION_CANDIDATE",
    "ACTUAL_EPHEMERIS_BACKEND_NOT_EXPOSED",
)


@dataclass(frozen=True)
class HorarySettings:
    """Operational settings only; no engine calculation options."""

    db_path: Path
    max_workers: int = 1
    calculation_timeout_seconds: float = 30.0
    location_cache_path: Path | None = None

    def __post_init__(self):
        path = Path(self.db_path)
        if not path.is_absolute():
            raise ValueError("HORARY_DB_PATH must be absolute")
        if type(self.max_workers) is not int or not 1 <= self.max_workers <= 32:
            raise ValueError("HORARY_MAX_WORKERS must be an integer from 1 to 32")
        timeout = self.calculation_timeout_seconds
        if (type(timeout) not in (int, float) or not math.isfinite(timeout)
                or not 0 < timeout <= 3600):
            raise ValueError("HORARY_CALCULATION_TIMEOUT_SECONDS must be finite and in (0, 3600]")
        object.__setattr__(self, "db_path", path)
        if self.location_cache_path is not None:
            object.__setattr__(self, "location_cache_path", Path(self.location_cache_path))

    @classmethod
    def from_env(cls):
        path = os.environ.get("HORARY_DB_PATH", "")
        if not path:
            raise ValueError("HORARY_DB_PATH is required")
        try:
            workers = int(os.environ.get("HORARY_MAX_WORKERS", "1"))
            timeout = float(os.environ.get("HORARY_CALCULATION_TIMEOUT_SECONDS", "30"))
        except ValueError as exc:
            raise ValueError("Invalid horary worker configuration") from exc
        cache = os.environ.get("HORARY_LOCATION_CACHE_PATH")
        return cls(Path(path), workers, timeout, Path(cache) if cache else Path(path).with_name("horary_location_cache.json"))


def engine_identity() -> dict[str, str]:
    """Digest installed Python source, independent of checkout/install path.

    Algorithm: sorted relative POSIX paths, each followed by NUL, its ASCII
    SHA-256 hex digest, and LF. Hash that manifest as UTF-8. No dataset, pyc,
    mtime, source location, or unverified Git identity participates.
    """
    from horary_engine import chart_perfection
    engine_file = getattr(chart_perfection, "__file__", None)

    if not engine_file:
        raise RuntimeError(
            "HORARY_ENGINE_ENTRYPOINT_FILE_UNAVAILABLE"
        )

    root = Path(engine_file).resolve().parent
    paths = sorted(root.rglob("*.py"), key=lambda path: path.relative_to(root).as_posix())
    if not paths:
        raise RuntimeError("Horar Python source unavailable for identity verification")
    manifest = "".join(
        f"{path.relative_to(root).as_posix()}\0"
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}\n"
        for path in paths
    )
    return {
        "package_name": ENGINE_DISTRIBUTION,
        "package_version": version(ENGINE_DISTRIBUTION),
        "python_version": platform.python_version(),
        "pyswisseph_version": version("pyswisseph"),
        "integration_schema_version": SCHEMA_VERSION,
        "source_sha256": hashlib.sha256(manifest.encode("utf-8")).hexdigest(),
        "source_digest_algorithm": "sha256-sorted-python-manifest-v1",
        "entry_point": "horary_engine.chart_perfection.evaluate_chart_perfection",
    }
