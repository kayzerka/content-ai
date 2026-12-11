"""Local installation runtime pin. No archive or database changes."""
import sys
from pathlib import Path
import importlib

EXPECTED_VERSION = "MODERN_CONSULTATION_V5"
ENGINE_ROOT = Path('/Volumes/B/Regresolog/Horar_MODERN_V5').resolve()

def pin_engine():
    if not (ENGINE_ROOT/"horary_engine"/"modern_consultation.py").is_file():
        raise RuntimeError("HORAR_PIN_ENGINE_MISSING: "+str(ENGINE_ROOT))
    # Never unload/reload an old package: mixed module graphs are unsafe.
    for name,module in tuple(sys.modules.items()):
        if name=="horary_engine" or name.startswith("horary_engine."):
            file=getattr(module,"__file__",None)
            if not file or not Path(file).resolve().is_relative_to(ENGINE_ROOT):
                raise RuntimeError("HORAR_PIN_ALREADY_IMPORTED_WRONG_ENGINE: "+name+" "+str(file))
    sys.path[:]=[p for p in sys.path if Path(p or ".").resolve()!=ENGINE_ROOT]
    sys.path.insert(0,str(ENGINE_ROOT))
    engine=importlib.import_module("horary_engine")
    consultation=importlib.import_module("horary_engine.modern_consultation")
    if not Path(engine.__file__).resolve().is_relative_to(ENGINE_ROOT) or not Path(consultation.__file__).resolve().is_relative_to(ENGINE_ROOT):
        raise RuntimeError("HORAR_PIN_WRONG_ENGINE_PATH")
    if consultation.VERSION!=EXPECTED_VERSION:
        raise RuntimeError("HORAR_PIN_VERSION_MISMATCH: "+str(consultation.VERSION))
    return {"version":consultation.VERSION,"engine":str(Path(engine.__file__).resolve()),
            "consultation":str(Path(consultation.__file__).resolve())}
