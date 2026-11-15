"""Production-safe lookup of the deployed optional house-system comparison.

When the worker has preloaded a different horary_engine distribution, an
ordinary submodule import may fail even though the extension file was deployed
beside the production server. Import the exact deployed file in that case,
while keeping the existing horary_engine package and its canonical modules.
"""
from __future__ import annotations

from importlib import import_module, util
from pathlib import Path


def compare_house_systems(*args, **kwargs):
    try:
        module = import_module("horary_engine.house_system_comparison")
    except ModuleNotFoundError as exc:
        if exc.name != "horary_engine.house_system_comparison":
            raise
        server_root = Path(__file__).resolve().parents[2]
        path = server_root / "horary_engine" / "house_system_comparison.py"
        if not path.is_file():
            raise RuntimeError(f"Three-house comparison module missing: {path}") from exc
        spec = util.spec_from_file_location("horary_engine.house_system_comparison", path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Cannot load comparison module: {path}") from exc
        module = util.module_from_spec(spec)
        # Import of relative dependencies uses the already-loaded canonical
        # horary_engine package. Do not mutate sys.path or sys.modules.
        spec.loader.exec_module(module)
    return module.compare_house_systems(*args, **kwargs)
