"""Prevent duplicate report state/MutationObservers caused by divergent ESM URLs."""
import re
from pathlib import Path

SERVER=Path(__file__).parents[1]
JS=SERVER/"static/js"

def test_report_module_has_one_production_import():
    app=(JS/"horary.js").read_text()
    renderer=(JS/"horary-render.js").read_text()
    template=(SERVER/"templates/horary.html").read_text()
    pattern=r"(?:from\s*|import\s*\(\s*)['\"]([^'\"]*horary-techreport-v1\.js[^'\"]*)['\"]"
    assert re.findall(pattern,app)==[]
    assert re.findall(pattern,renderer)==["./horary-techreport-v1.js?v=horar-pdf-identity-edit-20261211"]
    assert re.search(r"export\s*\{\s*bootTechnicalReport,\s*invalidateTechnicalReport\s*\}",renderer)
    assert re.search(r"import\s*\{[^}]*bootTechnicalReport[^}]*invalidateTechnicalReport[^}]*\}\s*from\s*['\"]\./horary-render\.js\?v=horar-relocation-comparison-20261211",app)
    assert "horary.js?v=horar-relocation-comparison-20261211" in template

def test_report_module_imports_are_not_independently_versioned():
    pattern=r"(?:from\s*|import\s*\(\s*)['\"]([^'\"]*horary-techreport-v1\.js[^'\"]*)['\"]"
    imports=[(p.name,url) for p in JS.glob("horary*.js") for url in re.findall(pattern,p.read_text())]
    assert len({url for _,url in imports})==1,imports
