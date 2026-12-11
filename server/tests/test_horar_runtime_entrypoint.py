"""Every service entry point must use the same engine as the web process."""
import os
from pathlib import Path
import subprocess
import sys

SERVER = Path(__file__).parents[1]

def run(code):
    return subprocess.run([sys.executable, '-c', code], cwd=SERVER,
                          env={**os.environ, 'PYTHONPATH': str(SERVER)}, capture_output=True, text=True)

def test_service_import_pins_engine_without_app_startup():
    result=run('from services import horary; import horary_engine; from horar_runtime_pin_v1 import ENGINE_ROOT; from pathlib import Path; assert Path(horary_engine.__file__).resolve().is_relative_to(ENGINE_ROOT)')
    assert result.returncode==0,result.stderr

def test_preloaded_foreign_engine_is_rejected_not_reloaded():
    result=run("import sys, types; m=types.ModuleType('horary_engine'); m.__file__='/tmp/foreign/horary_engine/__init__.py'; sys.modules['horary_engine']=m; import services.horary")
    assert result.returncode!=0
    assert 'HORAR_PIN_ALREADY_IMPORTED_WRONG_ENGINE' in result.stderr
