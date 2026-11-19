"""Tarot expert module: restricted, read-only API."""
import json
from pathlib import Path
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/tarot", tags=["tarot"])

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "info_Baza_Taro/chrzanowska_expert_module"
C4 = MODULE / "psychological_portrait"
PACKAGE = C4 / "C4_V15_EXPERT_REVIEW_PACKAGE"

@router.get("/status")
def tarot_status():
    manifest_path = PACKAGE / "C4_V15_MANIFEST.json"
    if not manifest_path.is_file():
        raise HTTPException(status_code=503, detail="C4 manifest unavailable")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    return {
        "module": "chrzanowska_tarot",
        "available": True,
        "mode": "REVIEW_ONLY",
        "total_rules": manifest.get("total_rules"),
        "expert_approval": manifest.get("expert_approval"),
        "publication_allowed": False,
        "public_interpretations_enabled": False
    }

@router.get("/sources")
def tarot_sources():
    registry = MODULE / "sources.json"
    if not registry.is_file():
        raise HTTPException(status_code=503, detail="Source registry unavailable")

    data = json.loads(registry.read_text(encoding="utf-8"))

    return {
        "primary_author": data.get("primary_author"),
        "source_priority": data.get("source_priority"),
        "human_approval_required": True,
        "sources": [
            {
                "id": source.get("id"),
                "title": source.get("title"),
                "priority": source.get("priority"),
                "evidence_level": source.get("evidence_level")
            }
            for source in data.get("sources", [])
        ]
    }

# CHRZANOWSKA_PROD_CONNECTOR_V1
from fastapi import Query as _TarotQuery
import sys as _tarot_sys
_tarot_sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[2] / "info_Baza_Taro")
)
from chrzanowska_expert_module import ChrzanowskaExpert as _TarotExpert

def _tarot_db():
    return _TarotExpert()

@router.get("/expert/health")
def tarot_db_health():
    return _tarot_db().health()

@router.get("/expert/search")
def tarot_db_search(q: str = _TarotQuery(min_length=1), limit: int = 5):
    try:
        return _tarot_db().search(q, limit=max(1, min(limit, 20)))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Tarot retrieval error: {type(exc).__name__}")

@router.get("/expert/pair")
def tarot_db_pair(left: str, right: str):
    return _tarot_db().interpret_pair(left, right)

@router.get("/expert/page/{page}")
def tarot_db_page(page: int):
    if not 7 <= page <= 208:
        raise HTTPException(status_code=404, detail="Page not in interpretation corpus")
    result = _tarot_db().read_page(page)
    if result is None:
        raise HTTPException(status_code=404, detail="Page not found")
    return result
